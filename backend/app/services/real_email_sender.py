"""Secure user-authorised email account & real sending orchestration service."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.models.email_account import ConnectedEmailAccount
from app.models.email_draft import EmailDraft
from app.models.founder import Founder
from app.models.founder_contact import FounderContact
from app.models.outreach import OutreachEvent
from app.services.email_providers import (
    ProviderPermanentError,
    ProviderRateLimitError,
    ProviderTimeoutError,
    ProviderTransientError,
    TokenExpiredOrRevokedError,
    get_email_provider,
)
from app.services.followup_service import apply_post_send_followup_state
from app.services.token_crypto import decrypt_secret, encrypt_secret
from app.utils.validation import is_valid_email


class SendPreconditionError(ValueError):
    """Raised when explicit approval, verification, duplicate check, or account rules fail."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


class SendRateLimitError(RuntimeError):
    """Raised when workspace real-send rate limit or cooldown is exceeded."""


def _utc_aware(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def upsert_connected_account_from_bundle(
    db: Session,
    *,
    provider: str,
    email: str,
    display_name: str,
    access_token: str,
    refresh_token: Optional[str],
    expires_at: Optional[datetime],
    scopes: list[str],
    settings: Settings,
) -> ConnectedEmailAccount:
    """Store or update OAuth connection with Fernet-encrypted tokens at rest."""
    normalized_email = email.strip().lower()
    now = datetime.now(timezone.utc)

    # Mark other active accounts disconnected so there is one clear active sender per workspace
    other_active = list(
        db.scalars(
            select(ConnectedEmailAccount).where(
                ConnectedEmailAccount.status == "connected",
                ConnectedEmailAccount.email != normalized_email,
            )
        ).all()
    )
    for other in other_active:
        other.status = "disconnected"
        other.updated_at = now

    existing = db.scalar(
        select(ConnectedEmailAccount).where(
            ConnectedEmailAccount.provider == provider,
            ConnectedEmailAccount.email == normalized_email,
        )
    )
    enc_access = encrypt_secret(access_token, settings)
    enc_refresh = encrypt_secret(refresh_token, settings) if refresh_token else None

    if existing is None:
        account = ConnectedEmailAccount(
            provider=provider,
            email=normalized_email,
            display_name=display_name.strip(),
            scopes=list(scopes),
            encrypted_access_token=enc_access,
            encrypted_refresh_token=enc_refresh,
            token_expires_at=_utc_aware(expires_at),
            status="connected",
            last_error=None,
            revoked_at=None,
        )
        db.add(account)
    else:
        account = existing
        account.display_name = display_name.strip() or account.display_name
        account.scopes = list(scopes)
        account.encrypted_access_token = enc_access
        if enc_refresh is not None:
            account.encrypted_refresh_token = enc_refresh
        account.token_expires_at = _utc_aware(expires_at)
        account.status = "connected"
        account.last_error = None
        account.revoked_at = None
        account.updated_at = now

    db.commit()
    db.refresh(account)
    return account


def get_primary_email_account(db: Session) -> Optional[ConnectedEmailAccount]:
    """Return the latest non-revoked/connected OAuth account for status & sending checks."""
    return db.scalar(
        select(ConnectedEmailAccount)
        .where(ConnectedEmailAccount.status.in_(["connected", "expired"]))
        .order_by(ConnectedEmailAccount.updated_at.desc(), ConnectedEmailAccount.id.desc())
        .limit(1)
    )


def disconnect_email_account(
    db: Session,
    *,
    account: ConnectedEmailAccount,
    revoke_remote: bool,
    settings: Settings,
) -> tuple[ConnectedEmailAccount, str]:
    """Disconnect an account cleanly, optionally revoking OAuth access with provider, and wipe tokens."""
    note = "Disconnected locally; encrypted tokens cleared."
    if revoke_remote:
        provider = get_email_provider(account.provider)
        token_to_revoke = decrypt_secret(account.encrypted_refresh_token, settings) or decrypt_secret(
            account.encrypted_access_token, settings
        )
        ok, msg = provider.revoke_token(token=token_to_revoke or "", settings=settings)
        note = msg if ok else msg
        account.status = "revoked"
        account.revoked_at = datetime.now(timezone.utc)
    else:
        account.status = "disconnected"

    account.encrypted_access_token = None
    account.encrypted_refresh_token = None
    account.token_expires_at = None
    account.last_error = None
    account.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(account)
    return account, note


def resolve_verified_recipient(
    db: Session,
    *,
    founder: Founder,
    settings: Settings,
) -> tuple[str, Optional[str], str]:
    """Strictly resolve and validate a verified recipient email for a founder server-side.

    Returns (recipient_email, source_url, verification_status).
    Never allows missing, invalid, unverified, syntax-only, or MX-only contacts.
    """
    allowed_statuses = settings.allowed_real_send_verification_set

    contacts = list(
        db.scalars(
            select(FounderContact)
            .where(FounderContact.founder_id == founder.id)
            .order_by(FounderContact.is_primary.desc(), FounderContact.confidence_level.desc())
        ).all()
    )

    if contacts:
        eligible = [
            c
            for c in contacts
            if c.verification_status.strip().lower() in allowed_statuses
            and is_valid_email(c.email)
        ]
        if eligible:
            best = eligible[0]
            return best.email.strip().lower(), best.source_url or founder.source_url, best.verification_status

        statuses_seen = ", ".join(sorted({c.verification_status for c in contacts}))
        raise SendPreconditionError(
            f"Recipient contact is not eligible for real sending (status: {statuses_seen}). "
            "Only third-party verified or officially listed public founder contacts may receive real emails.",
            status_code=400,
        )

    # Legacy Founder record without FounderContact rows yet: permit only if explicitly verified/publicly_listed
    if founder.email and is_valid_email(founder.email):
        st = (founder.email_status or "missing").strip().lower()
        if st in allowed_statuses or st == "verified":
            return founder.email.strip().lower(), founder.source_url, st
        raise SendPreconditionError(
            f"Founder email '{founder.email}' has status '{founder.email_status}' and cannot be sent real emails until verified.",
            status_code=400,
        )

    raise SendPreconditionError(
        "No verified founder email address is available for this founder. Discover and verify a public contact first.",
        status_code=400,
    )


def enforce_send_rate_limits(db: Session, settings: Settings) -> None:
    """Apply per-hour cap and minimum interval cooldown across real OAuth sends."""
    now = datetime.now(timezone.utc)
    one_hour_ago = now - timedelta(hours=1)

    recent_events = list(
        db.scalars(
            select(OutreachEvent)
            .where(
                OutreachEvent.event_type == "email_submitted",
                OutreachEvent.event_timestamp >= one_hour_ago,
            )
            .order_by(OutreachEvent.event_timestamp.desc())
        ).all()
    )
    if len(recent_events) >= settings.real_send_rate_limit_per_hour:
        raise SendRateLimitError(
            f"Hourly real-send limit reached ({settings.real_send_rate_limit_per_hour}/hour). "
            "Please wait before sending another founder pitch."
        )

    if recent_events and settings.real_send_min_interval_seconds > 0:
        latest_ts = _utc_aware(recent_events[0].event_timestamp)
        if latest_ts is not None:
            elapsed = (now - latest_ts).total_seconds()
            if elapsed < settings.real_send_min_interval_seconds:
                wait_sec = int(settings.real_send_min_interval_seconds - elapsed) + 1
                raise SendRateLimitError(
                    f"Cooldown active to protect sender reputation. Please wait {wait_sec}s before sending again."
                )


def _ensure_valid_access_token(
    db: Session,
    *,
    account: ConnectedEmailAccount,
    settings: Settings,
    force_refresh: bool = False,
) -> str:
    provider = get_email_provider(account.provider)
    access_token = decrypt_secret(account.encrypted_access_token, settings)
    refresh_token = decrypt_secret(account.encrypted_refresh_token, settings)
    expires_at = _utc_aware(account.token_expires_at)

    needs_refresh = (
        force_refresh
        or not access_token
        or (expires_at is not None and expires_at <= datetime.now(timezone.utc) + timedelta(seconds=30))
    )

    if not needs_refresh and access_token:
        return access_token

    if not refresh_token:
        account.status = "expired"
        account.last_error = "OAuth token expired and no refresh token is available. Please reconnect your email account."
        db.commit()
        raise TokenExpiredOrRevokedError(account.last_error)

    try:
        refreshed = provider.refresh_access_token(refresh_token=refresh_token, settings=settings)
    except TokenExpiredOrRevokedError as exc:
        account.status = "expired"
        account.last_error = str(exc)
        db.commit()
        raise

    account.encrypted_access_token = encrypt_secret(refreshed.access_token, settings)
    account.token_expires_at = _utc_aware(refreshed.expires_at)
    account.status = "connected"
    account.last_error = None
    account.updated_at = datetime.now(timezone.utc)
    db.commit()
    return refreshed.access_token


def send_approved_draft_via_oauth(
    db: Session,
    *,
    draft: EmailDraft,
    settings: Settings,
    confirm_send: bool,
    requested_recipient: Optional[str] = None,
    confirm_ambiguous_retry: bool = False,
) -> EmailDraft:
    """Safely send an explicitly approved draft through the user's connected email provider."""
    if not confirm_send:
        raise SendPreconditionError(
            "Explicit final user confirmation (confirm_send=true) is required before sending.",
            status_code=400,
        )

    if draft.status == "submitted" or draft.provider_message_id:
        raise SendPreconditionError(
            f"Duplicate send blocked: this pitch was already submitted (provider ID: {draft.provider_message_id}).",
            status_code=409,
        )

    if draft.status == "sending":
        raise SendPreconditionError(
            "This pitch is currently in flight ('sending'). Duplicate submission blocked.",
            status_code=409,
        )

    # Check if previous attempt failed ambiguously (e.g., timeout) and guard duplicate retry
    if draft.status == "failed":
        if (
            draft.last_send_error
            and "ambiguous" in draft.last_send_error.lower()
            and not confirm_ambiguous_retry
        ):
            raise SendPreconditionError(
                "Previous attempt timed out with an ambiguous outcome. Confirm you checked your Sent folder "
                "(confirm_ambiguous_retry=true) before retrying.",
                status_code=409,
            )
    elif draft.status != "approved" or draft.approved_at is None:
        raise SendPreconditionError(
            f"Draft status is '{draft.status}'. Explicit user approval ('approved') is required before real sending.",
            status_code=400,
        )

    founder = draft.founder or db.get(Founder, draft.founder_id)
    if founder is None:
        raise SendPreconditionError("Founder associated with this draft no longer exists.", status_code=404)

    verified_email, source_url, verification_status = resolve_verified_recipient(
        db, founder=founder, settings=settings
    )
    if requested_recipient is not None and requested_recipient.strip().lower() != verified_email:
        raise SendPreconditionError(
            "Client-supplied recipient mismatches the founder's verified address and was rejected.",
            status_code=403,
        )

    account = get_primary_email_account(db)
    if account is None or account.status in {"revoked", "disconnected"}:
        raise SendPreconditionError(
            "No connected email account found. Connect your Gmail account before sending real emails.",
            status_code=401,
        )

    enforce_send_rate_limits(db, settings)
    access_token = _ensure_valid_access_token(db, account=account, settings=settings)

    # Lock draft in 'sending' state and allocate unique idempotency key before external API call
    idempotency_key = f"pitch-{draft.id}-{uuid.uuid4().hex}"
    now = datetime.now(timezone.utc)
    draft.status = "sending"
    draft.send_idempotency_key = idempotency_key
    draft.send_attempts = (draft.send_attempts or 0) + 1
    draft.last_send_error = None
    draft.recipient_email_used = verified_email
    draft.recipient_source_url = source_url
    draft.sender_email_used = account.email
    draft.provider_used = account.provider
    draft.last_activity_at = now
    db.add(
        OutreachEvent(
            draft_id=draft.id,
            event_type="email_send_started",
            recipient_email=verified_email,
            delivery_mode="oauth",
            provider=account.provider,
            idempotency_key=idempotency_key,
            notes=f"Sending via {account.provider} ({account.email}) to {verified_email} [{verification_status}].",
            event_timestamp=now,
        )
    )
    db.commit()

    provider = get_email_provider(account.provider)

    def _attempt_send(token_str: str):
        return provider.send_message(
            access_token=token_str,
            sender_email=account.email,
            sender_name=account.display_name,
            recipient_email=verified_email,
            subject=draft.subject,
            body=draft.body,
            idempotency_key=idempotency_key,
            settings=settings,
        )

    try:
        try:
            result = _attempt_send(access_token)
        except TokenExpiredOrRevokedError:
            # Retry once after silent refresh
            fresh_token = _ensure_valid_access_token(
                db, account=account, settings=settings, force_refresh=True
            )
            result = _attempt_send(fresh_token)
    except TokenExpiredOrRevokedError as exc:
        account.status = "expired"
        account.last_error = str(exc)
        fail_ts = datetime.now(timezone.utc)
        draft.status = "failed"
        draft.last_send_error = str(exc)
        draft.last_activity_at = fail_ts
        db.add(
            OutreachEvent(
                draft_id=draft.id,
                event_type="email_send_failed",
                recipient_email=verified_email,
                delivery_mode="oauth",
                provider=account.provider,
                idempotency_key=idempotency_key,
                notes=str(exc),
                event_timestamp=fail_ts,
            )
        )
        db.commit()
        raise SendPreconditionError(str(exc), status_code=401) from exc
    except ProviderTimeoutError as exc:
        fail_ts = datetime.now(timezone.utc)
        draft.status = "failed"
        draft.last_send_error = str(exc)
        draft.last_activity_at = fail_ts
        db.add(
            OutreachEvent(
                draft_id=draft.id,
                event_type="email_send_timeout",
                recipient_email=verified_email,
                delivery_mode="oauth",
                provider=account.provider,
                idempotency_key=idempotency_key,
                notes=str(exc),
                event_timestamp=fail_ts,
            )
        )
        db.commit()
        raise SendPreconditionError(str(exc), status_code=504) from exc
    except ProviderRateLimitError as exc:
        fail_ts = datetime.now(timezone.utc)
        draft.status = "failed"
        draft.last_send_error = str(exc)
        draft.last_activity_at = fail_ts
        db.add(
            OutreachEvent(
                draft_id=draft.id,
                event_type="email_send_failed",
                recipient_email=verified_email,
                delivery_mode="oauth",
                provider=account.provider,
                idempotency_key=idempotency_key,
                notes=str(exc),
                event_timestamp=fail_ts,
            )
        )
        db.commit()
        raise SendRateLimitError(str(exc)) from exc
    except (ProviderTransientError, ProviderPermanentError) as exc:
        fail_ts = datetime.now(timezone.utc)
        draft.status = "failed"
        draft.last_send_error = str(exc)
        draft.last_activity_at = fail_ts
        db.add(
            OutreachEvent(
                draft_id=draft.id,
                event_type="email_send_failed",
                recipient_email=verified_email,
                delivery_mode="oauth",
                provider=account.provider,
                idempotency_key=idempotency_key,
                notes=str(exc),
                event_timestamp=fail_ts,
            )
        )
        db.commit()
        code = 400 if isinstance(exc, ProviderPermanentError) else 502
        raise SendPreconditionError(str(exc), status_code=code) from exc

    # Mark submitted ONLY after confirmed provider API acceptance with message ID
    draft.status = "submitted"
    draft.provider_message_id = result.provider_message_id
    draft.submitted_at = result.accepted_at
    draft.last_send_error = None
    draft.last_activity_at = result.accepted_at
    apply_post_send_followup_state(db, draft=draft)
    db.add(
        OutreachEvent(
            draft_id=draft.id,
            event_type="email_submitted",
            recipient_email=verified_email,
            delivery_mode="oauth",
            provider=result.provider,
            provider_message_id=result.provider_message_id,
            idempotency_key=idempotency_key,
            smtp_result=result.summary,
            notes=result.summary,
            event_timestamp=result.accepted_at,
        )
    )
    db.commit()
    db.refresh(draft)
    return draft
