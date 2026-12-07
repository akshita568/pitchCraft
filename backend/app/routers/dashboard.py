"""Dashboard statistics, health checks, and non-secret runtime readiness endpoints."""

import httpx
from fastapi import APIRouter, Depends
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import get_db
from app.models.email_draft import EmailDraft
from app.models.founder import Founder, FounderShortlist
from app.models.match import Match
from app.models.outreach import OutreachEvent
from app.models.profile import Profile
from app.models.startup import Startup
from app.schemas.common import HealthResponse, RuntimeConfigStatus
from app.schemas.outreach import DashboardStatsOut
from app.services.real_email_sender import get_primary_email_account

router = APIRouter(tags=["system"])


def _check_ollama_reachable(base_url: str) -> tuple[bool, str | None]:
    """Probe the local Ollama /api/tags endpoint without raising."""
    cleaned = base_url.strip()
    if not cleaned:
        return False, None
    url = f"{cleaned.rstrip('/')}/api/tags"
    try:
        with httpx.Client(timeout=0.4, trust_env=False) as client:
            resp = client.get(url)
            if resp.status_code == 200:
                return True, None
            return False, f"Ollama returned HTTP {resp.status_code}"
    except httpx.RequestError as exc:
        return False, f"Ollama unreachable ({type(exc).__name__})"


@router.get("/health", response_model=HealthResponse)
@router.get("/api/health", response_model=HealthResponse)
def health_check(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> HealthResponse:
    """Return service and SQLite connectivity health."""
    db_ok = False
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False

    return HealthResponse(
        status="ok" if db_ok else "degraded",
        app_name=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        database_ok=db_ok,
    )


@router.get("/api/config/status", response_model=RuntimeConfigStatus)
def runtime_config_status(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RuntimeConfigStatus:
    """Expose non-secret capability readiness flags for the frontend UI."""
    ollama_ok, ollama_err = _check_ollama_reachable(settings.ollama_base_url)
    active_account = get_primary_email_account(db)

    return RuntimeConfigStatus(
        app_env=settings.app_env,
        embedding_model_name=settings.embedding_model_name,
        ollama_configured=bool(settings.ollama_base_url.strip()),
        ollama_reachable=ollama_ok,
        ollama_model=settings.ollama_model,
        ollama_error=ollama_err,
        smtp_configured=settings.smtp_configured,
        smtp_host=settings.smtp_host.strip() or None,
        smtp_port=settings.smtp_port,
        test_recipient_email=settings.resolved_test_recipient_email,
        verified_test_emails=settings.verified_test_email_list,
        simulated_mode_active=not settings.smtp_configured,
        real_sending_enabled=bool(active_account and active_account.status == "connected"),
        test_only_enforcement=True,
        hunter_configured=settings.hunter_configured,
        custom_enrichment_configured=settings.custom_enrichment_configured,
        google_oauth_configured=settings.google_oauth_configured,
        connected_email_account=active_account.email if active_account else None,
        connected_email_provider=active_account.provider if active_account else None,
        real_send_rate_limit_per_hour=settings.real_send_rate_limit_per_hour,
    )


@router.get("/api/dashboard/stats", response_model=DashboardStatsOut)
def get_dashboard_stats(db: Session = Depends(get_db)) -> DashboardStatsOut:
    """Return real database aggregate counts for the dashboard overview."""
    profiles_count = db.scalar(select(func.count(Profile.id))) or 0
    startups_count = db.scalar(select(func.count(Startup.id))) or 0
    founders_count = db.scalar(select(func.count(Founder.id))) or 0
    shortlisted_count = db.scalar(select(func.count(FounderShortlist.id))) or 0
    matches_count = db.scalar(select(func.count(Match.id))) or 0
    strong_matches_count = (
        db.scalar(select(func.count(Match.id)).where(Match.overall_score >= 70.0)) or 0
    )
    drafts_count = db.scalar(select(func.count(EmailDraft.id))) or 0
    ready_for_review_count = (
        db.scalar(
            select(func.count(EmailDraft.id)).where(
                EmailDraft.status.in_(["needs_review", "ready_for_review", "reviewed"])
            )
        )
        or 0
    )
    approved_count = (
        db.scalar(select(func.count(EmailDraft.id)).where(EmailDraft.status == "approved"))
        or 0
    )
    submitted_count = (
        db.scalar(select(func.count(EmailDraft.id)).where(EmailDraft.status == "submitted"))
        or 0
    )
    failed_count = (
        db.scalar(select(func.count(EmailDraft.id)).where(EmailDraft.status == "failed"))
        or 0
    )
    follow_up_due_count = (
        db.scalar(select(func.count(EmailDraft.id)).where(EmailDraft.status == "follow_up_due"))
        or 0
    )
    # Count strictly verified real SMTP test sends — never simulated runs.
    test_emails_sent_count = (
        db.scalar(
            select(func.count(OutreachEvent.id)).where(
                OutreachEvent.event_type == "test_email_sent"
            )
        )
        or 0
    )
    simulated_tests_count = (
        db.scalar(
            select(func.count(OutreachEvent.id)).where(
                OutreachEvent.event_type == "test_email_simulated"
            )
        )
        or 0
    )
    replied_count = (
        db.scalar(select(func.count(EmailDraft.id)).where(EmailDraft.status == "replied"))
        or 0
    )
    meetings_scheduled_count = (
        db.scalar(
            select(func.count(EmailDraft.id)).where(EmailDraft.status == "meeting_scheduled")
        )
        or 0
    )
    archived_count = (
        db.scalar(select(func.count(EmailDraft.id)).where(EmailDraft.status == "archived"))
        or 0
    )
    outreach_events_count = db.scalar(select(func.count(OutreachEvent.id))) or 0
    demo_count = (
        db.scalar(select(func.count(Startup.id)).where(Startup.is_demo.is_(True))) or 0
    )

    return DashboardStatsOut(
        profiles_count=profiles_count,
        startups_count=startups_count,
        founders_count=founders_count,
        shortlisted_count=shortlisted_count,
        matches_count=matches_count,
        strong_matches_count=strong_matches_count,
        drafts_count=drafts_count,
        ready_for_review_count=ready_for_review_count,
        needs_review_count=ready_for_review_count,
        approved_count=approved_count,
        submitted_count=submitted_count,
        failed_count=failed_count,
        follow_up_due_count=follow_up_due_count,
        test_emails_sent_count=test_emails_sent_count,
        simulated_tests_count=simulated_tests_count,
        replied_count=replied_count,
        meetings_scheduled_count=meetings_scheduled_count,
        archived_count=archived_count,
        outreach_events_count=outreach_events_count,
        demo_records_present=demo_count > 0,
    )
