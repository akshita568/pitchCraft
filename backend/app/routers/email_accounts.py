"""OAuth 2.0 connection, callback, status, and disconnect/revocation routes."""

from typing import Optional
from urllib.parse import urlencode

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import get_db
from app.models.email_account import ConnectedEmailAccount
from app.schemas.email_account import (
    ConnectedEmailAccountOut,
    DisconnectAccountRequest,
    DisconnectAccountResponse,
    EmailAccountStatusResponse,
    OAuthCallbackCodeRequest,
    OAuthStartResponse,
)
from app.services.email_providers import (
    GMAIL_MINIMUM_SCOPES,
    ProviderNotConfiguredError,
    ProviderPermanentError,
    ProviderTimeoutError,
    ProviderTransientError,
    get_email_provider,
)
from app.services.real_email_sender import (
    disconnect_email_account,
    get_primary_email_account,
    upsert_connected_account_from_bundle,
)
from app.services.token_crypto import sign_oauth_state, verify_oauth_state

router = APIRouter(prefix="/api/email-accounts", tags=["email-accounts"])


@router.get("/status", response_model=EmailAccountStatusResponse)
def get_email_accounts_status(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> EmailAccountStatusResponse:
    """Return non-secret OAuth provider configuration and connected account status."""
    accounts = list(
        db.scalars(
            select(ConnectedEmailAccount).order_by(
                ConnectedEmailAccount.updated_at.desc(), ConnectedEmailAccount.id.desc()
            )
        ).all()
    )
    active = get_primary_email_account(db)
    return EmailAccountStatusResponse(
        google_oauth_configured=settings.google_oauth_configured,
        active_account=ConnectedEmailAccountOut.model_validate(active) if active else None,
        accounts=[ConnectedEmailAccountOut.model_validate(a) for a in accounts],
        rate_limit_per_hour=settings.real_send_rate_limit_per_hour,
        min_interval_seconds=settings.real_send_min_interval_seconds,
        allowed_verification_statuses=sorted(settings.allowed_real_send_verification_set),
    )


@router.post("/gmail/connect-url", response_model=OAuthStartResponse)
def start_gmail_oauth(
    settings: Settings = Depends(get_settings),
) -> OAuthStartResponse:
    """Create an HMAC-signed Gmail OAuth 2.0 authorization URL with minimum send scopes."""
    provider = get_email_provider("gmail")
    state = sign_oauth_state("gmail", settings=settings)
    try:
        auth_url = provider.build_authorization_url(state=state, settings=settings)
    except ProviderNotConfiguredError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    return OAuthStartResponse(
        provider="gmail",
        authorization_url=auth_url,
        scopes=list(GMAIL_MINIMUM_SCOPES),
    )


def _complete_gmail_exchange(
    *,
    code: str,
    state: str,
    db: Session,
    settings: Settings,
) -> ConnectedEmailAccount:
    ok, state_reason = verify_oauth_state(state, expected_provider="gmail", settings=settings)
    if not ok:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=state_reason)

    provider = get_email_provider("gmail")
    try:
        bundle = provider.exchange_code_for_tokens(code=code, settings=settings)
    except ProviderNotConfiguredError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except ProviderTimeoutError as exc:
        raise HTTPException(status_code=status.HTTP_504_GATEWAY_TIMEOUT, detail=str(exc)) from exc
    except (ProviderPermanentError, ProviderTransientError) as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

    return upsert_connected_account_from_bundle(
        db,
        provider=bundle.provider,
        email=bundle.email,
        display_name=bundle.display_name,
        access_token=bundle.access_token,
        refresh_token=bundle.refresh_token,
        expires_at=bundle.expires_at,
        scopes=bundle.scopes,
        settings=settings,
    )


@router.get("/gmail/callback")
def gmail_oauth_browser_callback(
    code: Optional[str] = Query(default=None),
    state: Optional[str] = Query(default=None),
    error: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Handle Google OAuth browser redirect, persist encrypted tokens, and return to UI."""
    frontend_base = settings.oauth_frontend_redirect_url.strip() or "http://127.0.0.1:5173/settings"
    if error:
        qs = urlencode({"oauth": "error", "reason": error})
        return RedirectResponse(url=f"{frontend_base}?{qs}", status_code=status.HTTP_302_FOUND)

    if not code or not state:
        qs = urlencode({"oauth": "error", "reason": "Missing authorization code or state."})
        return RedirectResponse(url=f"{frontend_base}?{qs}", status_code=status.HTTP_302_FOUND)

    try:
        account = _complete_gmail_exchange(code=code, state=state, db=db, settings=settings)
    except HTTPException as exc:
        qs = urlencode({"oauth": "error", "reason": str(exc.detail)})
        return RedirectResponse(url=f"{frontend_base}?{qs}", status_code=status.HTTP_302_FOUND)

    qs = urlencode({"oauth": "connected", "provider": account.provider, "email": account.email})
    return RedirectResponse(url=f"{frontend_base}?{qs}", status_code=status.HTTP_302_FOUND)


@router.post("/gmail/callback", response_model=ConnectedEmailAccountOut)
def gmail_oauth_api_callback(
    payload: OAuthCallbackCodeRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ConnectedEmailAccountOut:
    """Exchange an authorization code via JSON API and store encrypted OAuth credentials."""
    account = _complete_gmail_exchange(
        code=payload.code,
        state=payload.state,
        db=db,
        settings=settings,
    )
    return ConnectedEmailAccountOut.model_validate(account)


@router.post("/{account_id}/disconnect", response_model=DisconnectAccountResponse)
def disconnect_connected_email_account(
    account_id: int,
    payload: Optional[DisconnectAccountRequest] = Body(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DisconnectAccountResponse:
    """Disconnect a connected account, optionally revoking provider access, and clear encrypted tokens."""
    account = db.get(ConnectedEmailAccount, account_id)
    if account is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Connected email account {account_id} not found.",
        )

    revoke_remote = payload.revoke_remote if payload is not None else True
    updated, msg = disconnect_email_account(
        db,
        account=account,
        revoke_remote=revoke_remote,
        settings=settings,
    )
    return DisconnectAccountResponse(
        account=ConnectedEmailAccountOut.model_validate(updated),
        revoked_remote=revoke_remote,
        message=msg,
    )
