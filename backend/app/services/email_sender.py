"""Strict single-recipient SMTP test dispatcher with safe simulated fallback.

SECURITY & ASSIGNMENT INVARIANT:
- Real startup founders may NEVER receive emails from this application.
- Outbound SMTP only sends to the single backend-configured TEST_RECIPIENT_EMAIL.
- Request-body recipient overrides are rejected with RecipientNotAllowedError (HTTP 403).
- When SMTP is unconfigured, simulated mode logs an explicit non-delivered result.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
from email.message import EmailMessage
import logging
import smtplib
from typing import Literal, Optional

from app.config import Settings

logger = logging.getLogger(__name__)


class RecipientNotAllowedError(PermissionError):
    """Raised when no TEST_RECIPIENT_EMAIL is set or a non-matching recipient is attempted."""


class SmtpConfigurationError(RuntimeError):
    """Raised when explicit real SMTP send is required without configuration."""


class SmtpDeliveryError(RuntimeError):
    """Raised when SMTP rejects or fails to deliver the test email."""


@dataclass(frozen=True)
class TestSendOutcome:
    recipient_email: str
    delivery_mode: Literal["smtp", "simulated"]
    status: Literal["sent", "simulated"]
    smtp_host: str
    smtp_result: str
    sent_at: datetime


def resolve_and_validate_test_recipient(
    settings: Settings,
    requested_recipient: Optional[str] = None,
) -> str:
    """Resolve TEST_RECIPIENT_EMAIL strictly from settings and block any override."""
    configured = settings.resolved_test_recipient_email
    if not configured:
        raise RecipientNotAllowedError(
            "TEST_RECIPIENT_EMAIL is not configured on the backend. "
            "All test and outbound emails are blocked until TEST_RECIPIENT_EMAIL is set."
        )

    if requested_recipient is not None:
        cleaned = requested_recipient.strip().lower()
        if cleaned != configured:
            raise RecipientNotAllowedError(
                f"Recipient '{cleaned or '<empty>'}' rejected. "
                f"Only the server-configured TEST_RECIPIENT_EMAIL ('{configured}') may receive test emails; "
                "real founder addresses and request-body overrides are strictly blocked."
            )

    return configured


def dispatch_test_email(
    *,
    settings: Settings,
    subject: str,
    body: str,
    requested_recipient: Optional[str] = None,
) -> TestSendOutcome:
    """Dispatch a test email strictly to TEST_RECIPIENT_EMAIL (SMTP or clearly labeled simulation)."""
    target_recipient = resolve_and_validate_test_recipient(
        settings=settings,
        requested_recipient=requested_recipient,
    )
    now = datetime.now(timezone.utc)

    if not settings.smtp_configured:
        return TestSendOutcome(
            recipient_email=target_recipient,
            delivery_mode="simulated",
            status="simulated",
            smtp_host="unconfigured (simulated)",
            smtp_result=(
                f"SIMULATED ONLY (SMTP not configured): Preview validated for TEST_RECIPIENT_EMAIL={target_recipient}. "
                "No real email was delivered."
            ),
            sent_at=now,
        )

    smtp_host = settings.smtp_host.strip()
    sender_email = settings.effective_smtp_from_email

    msg = EmailMessage()
    msg["Subject"] = f"[PitchCraft Test] {subject}"
    msg["From"] = sender_email
    msg["To"] = target_recipient
    msg.set_content(body)

    try:
        with smtplib.SMTP(smtp_host, settings.smtp_port, timeout=15) as server:
            server.ehlo()
            if settings.smtp_use_tls:
                server.starttls()
                server.ehlo()
            if settings.smtp_username.strip():
                server.login(settings.smtp_username.strip(), settings.smtp_password)
            refused = server.send_message(msg)
            if refused:
                raise SmtpDeliveryError(f"SMTP refused recipient(s): {refused}")
            noop_code, noop_msg = server.noop()
            decoded_noop = noop_msg.decode("utf-8", errors="replace") if isinstance(noop_msg, bytes) else str(noop_msg)
    except SmtpDeliveryError:
        raise
    except (smtplib.SMTPException, OSError) as exc:
        logger.warning("SMTP test delivery failed (%s:%s): %s", smtp_host, settings.smtp_port, type(exc).__name__)
        raise SmtpDeliveryError(
            f"SMTP delivery failed for {smtp_host}:{settings.smtp_port} ({type(exc).__name__})."
        ) from exc

    return TestSendOutcome(
        recipient_email=target_recipient,
        delivery_mode="smtp",
        status="sent",
        smtp_host=smtp_host,
        smtp_result=(
            f"SMTP delivered to {target_recipient} via {smtp_host}:{settings.smtp_port} "
            f"(server status {noop_code} {decoded_noop.strip()})."
        ),
        sent_at=now,
    )


def send_verified_test_email(
    recipient_email: str,
    subject: str,
    body: str,
    settings: Settings,
) -> TestSendOutcome:
    """Validate recipient against TEST_RECIPIENT_EMAIL and dispatch via SMTP or simulation."""
    return dispatch_test_email(
        settings=settings,
        subject=subject,
        body=body,
        requested_recipient=recipient_email,
    )
