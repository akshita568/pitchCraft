"""Extensible OAuth 2.0 outbound email provider abstraction with official Gmail API support."""

from __future__ import annotations

from abc import ABC, abstractmethod
import base64
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from typing import List, Optional
from urllib.parse import urlencode

import httpx

from app.config import Settings

GMAIL_MINIMUM_SCOPES: List[str] = [
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/gmail.send",
]


class ProviderNotConfiguredError(RuntimeError):
    """Raised when OAuth client credentials are not configured on the backend."""


class TokenExpiredOrRevokedError(PermissionError):
    """Raised when an OAuth access/refresh token is expired or revoked and requires reconnect."""


class ProviderRateLimitError(RuntimeError):
    """Raised when the mail provider enforces a quota or rate limit (retryable)."""


class ProviderTimeoutError(TimeoutError):
    """Raised on network timeout when external submission outcome is ambiguous."""


class ProviderTransientError(RuntimeError):
    """Raised on retryable HTTP 5xx or transient transport error."""


class ProviderPermanentError(ValueError):
    """Raised on permanent provider rejection (e.g., invalid message or malformed recipient)."""


@dataclass
class OAuthTokenBundle:
    """Normalized OAuth 2.0 token response paired with verified sender identity."""

    provider: str
    email: str
    display_name: str
    access_token: str
    refresh_token: Optional[str]
    expires_at: Optional[datetime]
    scopes: List[str] = field(default_factory=list)


@dataclass(frozen=True)
class ProviderSendResult:
    """Verified provider submission confirmation returned after HTTP 2xx API acceptance."""

    provider: str
    provider_message_id: str
    accepted_at: datetime
    summary: str


class OutboundEmailProvider(ABC):
    """Abstract provider interface enabling Gmail now and Outlook/Microsoft Graph later."""

    provider_id: str
    display_name: str

    @abstractmethod
    def build_authorization_url(self, *, state: str, settings: Settings) -> str:
        """Return the official OAuth 2.0 consent URL requesting minimal send scopes."""

    @abstractmethod
    def exchange_code_for_tokens(self, *, code: str, settings: Settings) -> OAuthTokenBundle:
        """Exchange an OAuth authorization code for tokens and verified sender email."""

    @abstractmethod
    def refresh_access_token(self, *, refresh_token: str, settings: Settings) -> OAuthTokenBundle:
        """Refresh an expired access token silently using a stored refresh token."""

    @abstractmethod
    def revoke_token(self, *, token: str, settings: Settings) -> tuple[bool, str]:
        """Revoke an active OAuth token with the provider during disconnect."""

    @abstractmethod
    def send_message(
        self,
        *,
        access_token: str,
        sender_email: str,
        sender_name: str,
        recipient_email: str,
        subject: str,
        body: str,
        idempotency_key: str,
        settings: Settings,
    ) -> ProviderSendResult:
        """Send one authorised email through the connected provider API."""


def append_compliance_footer(body: str) -> str:
    """Append a respectful 1-to-1 opt-out line if the draft does not already mention opting out."""
    cleaned = (body or "").rstrip()
    lower = cleaned.lower()
    if any(kw in lower for kw in ("unsubscribe", "opt out", "opt-out", "no thanks", "prefer not")):
        return cleaned
    return (
        f"{cleaned}\n\n"
        "---\n"
        "Sent personally via PitchCraft. If you'd prefer not to receive follow-ups, reply \"no thanks\" anytime."
    )


def build_rfc2822_raw_email(
    *,
    sender_email: str,
    sender_name: str,
    recipient_email: str,
    subject: str,
    body: str,
    idempotency_key: str,
) -> str:
    """Build a base64url-encoded RFC 2822 UTF-8 MIME message for Gmail users.messages.send."""
    msg = EmailMessage()
    formatted_from = f"{sender_name.strip()} <{sender_email}>" if sender_name.strip() else sender_email
    msg["From"] = formatted_from
    msg["To"] = recipient_email
    msg["Subject"] = subject.strip()
    msg["X-PitchCraft-Idempotency-Key"] = idempotency_key
    msg.set_content(append_compliance_footer(body))
    return base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")


class GmailOAuthProvider(OutboundEmailProvider):
    """Official Google OAuth 2.0 + Gmail API v1 outbound sender (zero password collection)."""

    provider_id = "gmail"
    display_name = "Gmail (Google OAuth 2.0)"

    AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
    TOKEN_URL = "https://oauth2.googleapis.com/token"
    REVOKE_URL = "https://oauth2.googleapis.com/revoke"
    USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
    GMAIL_SEND_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"

    def build_authorization_url(self, *, state: str, settings: Settings) -> str:
        if not settings.google_oauth_configured:
            raise ProviderNotConfiguredError(
                "Google OAuth credentials (GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET) are not configured on the backend."
            )
        params = {
            "client_id": settings.google_client_id.strip(),
            "redirect_uri": settings.google_oauth_redirect_uri.strip(),
            "response_type": "code",
            "scope": " ".join(GMAIL_MINIMUM_SCOPES),
            "access_type": "offline",
            "prompt": "consent",
            "include_granted_scopes": "true",
            "state": state,
        }
        return f"{self.AUTH_URL}?{urlencode(params)}"

    def exchange_code_for_tokens(self, *, code: str, settings: Settings) -> OAuthTokenBundle:
        if not settings.google_oauth_configured:
            raise ProviderNotConfiguredError(
                "Google OAuth credentials are not configured on the backend."
            )

        try:
            with httpx.Client(timeout=settings.oauth_provider_timeout_seconds) as client:
                token_resp = client.post(
                    self.TOKEN_URL,
                    data={
                        "code": code.strip(),
                        "client_id": settings.google_client_id.strip(),
                        "client_secret": settings.google_client_secret.strip(),
                        "redirect_uri": settings.google_oauth_redirect_uri.strip(),
                        "grant_type": "authorization_code",
                    },
                )
                if token_resp.status_code >= 400:
                    raise ProviderPermanentError(
                        f"Google token exchange failed (HTTP {token_resp.status_code})."
                    )
                token_data = token_resp.json()
                access_token = str(token_data.get("access_token") or "").strip()
                if not access_token:
                    raise ProviderPermanentError("Google token response omitted access_token.")

                refresh_token = str(token_data.get("refresh_token") or "").strip() or None
                expires_in = int(token_data.get("expires_in") or 3600)
                scopes = str(token_data.get("scope") or "").split() or list(GMAIL_MINIMUM_SCOPES)

                user_resp = client.get(
                    self.USERINFO_URL,
                    headers={"Authorization": f"Bearer {access_token}"},
                )
                if user_resp.status_code >= 400:
                    raise ProviderPermanentError(
                        f"Could not fetch authenticated Google user profile (HTTP {user_resp.status_code})."
                    )
                user_data = user_resp.json()
                email = str(user_data.get("email") or "").strip().lower()
                if not email:
                    raise ProviderPermanentError("Google account profile did not include an email address.")
                display_name = str(user_data.get("name") or "").strip()

                return OAuthTokenBundle(
                    provider=self.provider_id,
                    email=email,
                    display_name=display_name,
                    access_token=access_token,
                    refresh_token=refresh_token,
                    expires_at=datetime.now(timezone.utc) + timedelta(seconds=max(60, expires_in - 30)),
                    scopes=scopes,
                )
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError("Timed out exchanging Google OAuth authorization code.") from exc
        except httpx.RequestError as exc:
            raise ProviderTransientError(
                f"Network error contacting Google OAuth ({type(exc).__name__})."
            ) from exc

    def refresh_access_token(self, *, refresh_token: str, settings: Settings) -> OAuthTokenBundle:
        if not settings.google_oauth_configured:
            raise ProviderNotConfiguredError("Google OAuth credentials are not configured.")
        if not refresh_token:
            raise TokenExpiredOrRevokedError("No refresh token is stored. Please reconnect Gmail.")

        try:
            with httpx.Client(timeout=settings.oauth_provider_timeout_seconds) as client:
                resp = client.post(
                    self.TOKEN_URL,
                    data={
                        "client_id": settings.google_client_id.strip(),
                        "client_secret": settings.google_client_secret.strip(),
                        "refresh_token": refresh_token,
                        "grant_type": "refresh_token",
                    },
                )
            if resp.status_code in {400, 401}:
                raise TokenExpiredOrRevokedError(
                    "Gmail refresh token is expired or revoked. Please reconnect your Gmail account."
                )
            if resp.status_code == 429:
                raise ProviderRateLimitError("Google OAuth token refresh rate-limited (HTTP 429).")
            if resp.status_code >= 500:
                raise ProviderTransientError(f"Google OAuth refresh server error (HTTP {resp.status_code}).")

            payload = resp.json()
            new_access = str(payload.get("access_token") or "").strip()
            if not new_access:
                raise TokenExpiredOrRevokedError("Google did not return a refreshed access token.")
            expires_in = int(payload.get("expires_in") or 3600)
            return OAuthTokenBundle(
                provider=self.provider_id,
                email="",
                display_name="",
                access_token=new_access,
                refresh_token=refresh_token,
                expires_at=datetime.now(timezone.utc) + timedelta(seconds=max(60, expires_in - 30)),
                scopes=str(payload.get("scope") or "").split() or list(GMAIL_MINIMUM_SCOPES),
            )
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError("Timed out refreshing Gmail OAuth token.") from exc
        except httpx.RequestError as exc:
            raise ProviderTransientError(
                f"Network error refreshing Gmail OAuth token ({type(exc).__name__})."
            ) from exc

    def revoke_token(self, *, token: str, settings: Settings) -> tuple[bool, str]:
        if not token:
            return True, "No active provider token required revocation."
        try:
            with httpx.Client(timeout=min(settings.oauth_provider_timeout_seconds, 6.0)) as client:
                resp = client.post(
                    self.REVOKE_URL,
                    params={"token": token},
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                )
            if resp.status_code in {200, 400}:
                return True, "Provider OAuth access revoked cleanly."
            return False, f"Provider revocation returned HTTP {resp.status_code}; local credentials cleared."
        except httpx.RequestError as exc:
            return False, f"Could not reach Google revocation endpoint ({type(exc).__name__}); local credentials cleared."

    def send_message(
        self,
        *,
        access_token: str,
        sender_email: str,
        sender_name: str,
        recipient_email: str,
        subject: str,
        body: str,
        idempotency_key: str,
        settings: Settings,
    ) -> ProviderSendResult:
        raw_mime = build_rfc2822_raw_email(
            sender_email=sender_email,
            sender_name=sender_name,
            recipient_email=recipient_email,
            subject=subject,
            body=body,
            idempotency_key=idempotency_key,
        )
        try:
            with httpx.Client(timeout=settings.oauth_provider_timeout_seconds) as client:
                resp = client.post(
                    self.GMAIL_SEND_URL,
                    headers={
                        "Authorization": f"Bearer {access_token}",
                        "Content-Type": "application/json",
                    },
                    json={"raw": raw_mime},
                )

            if resp.status_code == 401:
                raise TokenExpiredOrRevokedError(
                    "Gmail OAuth token expired or was revoked (HTTP 401)."
                )
            if resp.status_code == 429:
                raise ProviderRateLimitError(
                    "Gmail API rate limit reached (HTTP 429). Wait before retrying."
                )
            if resp.status_code == 403:
                text_low = resp.text.lower()
                if "ratelimit" in text_low or "quota" in text_low or "userratelimitexceeded" in text_low:
                    raise ProviderRateLimitError("Gmail API sending quota exceeded (HTTP 403).")
                raise TokenExpiredOrRevokedError(
                    "Gmail API permission denied or scope revoked (HTTP 403). Reconnect Gmail."
                )
            if resp.status_code >= 500:
                raise ProviderTransientError(
                    f"Gmail service temporarily unavailable (HTTP {resp.status_code})."
                )
            if resp.status_code >= 400:
                raise ProviderPermanentError(
                    f"Gmail rejected the email request (HTTP {resp.status_code})."
                )

            payload = resp.json()
            msg_id = str(payload.get("id") or "").strip() if isinstance(payload, dict) else ""
            if not msg_id:
                raise ProviderPermanentError("Gmail API returned 200 OK without a provider message ID.")

            accepted_at = datetime.now(timezone.utc)
            return ProviderSendResult(
                provider=self.provider_id,
                provider_message_id=msg_id,
                accepted_at=accepted_at,
                summary=f"Accepted by Gmail API for delivery (message ID {msg_id}). Inbox placement is not tracked.",
            )
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError(
                "Timed out waiting for Gmail API response — delivery outcome is ambiguous. "
                "Check your Gmail Sent folder before retrying to avoid duplicate messages."
            ) from exc
        except httpx.RequestError as exc:
            raise ProviderTransientError(
                f"Network error calling Gmail API ({type(exc).__name__})."
            ) from exc


_PROVIDERS: dict[str, OutboundEmailProvider] = {
    "gmail": GmailOAuthProvider(),
}


def get_email_provider(provider_id: str) -> OutboundEmailProvider:
    """Resolve registered outbound email provider plugin ('gmail', future 'outlook')."""
    cleaned = (provider_id or "").strip().lower()
    provider = _PROVIDERS.get(cleaned)
    if provider is None:
        raise ProviderNotConfiguredError(
            f"Email provider '{provider_id}' is not enabled yet. Supported providers: {', '.join(sorted(_PROVIDERS))}."
        )
    return provider
