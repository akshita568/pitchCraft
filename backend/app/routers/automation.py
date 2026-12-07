"""Routes for outreach automation controls and non-blocking background discovery jobs."""

from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings, get_settings
from app.database import get_db
from app.models.automation import AutomationJob
from app.models.profile import Profile
from app.schemas.automation import (
    AutomationJobCreateRequest,
    AutomationJobOut,
    AutomationSettingsOut,
    AutomationSettingsUpdate,
)
from app.services.automation_runner import (
    AutomationRunner,
    get_automation_runner,
    get_or_create_automation_settings,
)
from app.utils.validation import normalize_string_list

router = APIRouter(prefix="/api/automation", tags=["automation"])


def _resolve_target_profile(db: Session, requested_id: Optional[int]) -> Profile:
    if requested_id is not None:
        profile = db.get(Profile, requested_id)
        if profile is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Profile {requested_id} not found.",
            )
        return profile

    latest = db.scalar(
        select(Profile).order_by(Profile.updated_at.desc(), Profile.id.desc()).limit(1)
    )
    if latest is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please upload your resume or save a profile before starting an outreach automation job.",
        )
    return latest


@router.get("/settings", response_model=AutomationSettingsOut)
def read_automation_settings(
    profile_id: Optional[int] = Query(default=None, gt=0),
    db: Session = Depends(get_db),
) -> AutomationSettingsOut:
    """Return user automation configuration defaults and preferences."""
    row = get_or_create_automation_settings(db, profile_id=profile_id)
    return AutomationSettingsOut.model_validate(row)


@router.put("/settings", response_model=AutomationSettingsOut)
def save_automation_settings(
    payload: AutomationSettingsUpdate,
    db: Session = Depends(get_db),
) -> AutomationSettingsOut:
    """Persist automation controls for discovery, matching, enrichment, drafting, and follow-ups."""
    row = get_or_create_automation_settings(db, profile_id=payload.profile_id)
    if payload.profile_id is not None:
        row.profile_id = payload.profile_id
    row.discovery_enabled = payload.discovery_enabled
    row.preferred_industries = normalize_string_list(payload.preferred_industries)
    row.preferred_locations = normalize_string_list(payload.preferred_locations)
    row.startup_stages = normalize_string_list(payload.startup_stages)
    row.keywords = normalize_string_list(payload.keywords)
    row.min_match_score = payload.min_match_score
    row.max_founders_per_job = payload.max_founders_per_job
    row.contact_enrichment_enabled = payload.contact_enrichment_enabled
    row.auto_draft_enabled = payload.auto_draft_enabled
    row.auto_followup_suggestions_enabled = payload.auto_followup_suggestions_enabled
    row.suggested_followup_days = payload.suggested_followup_days
    row.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(row)
    return AutomationSettingsOut.model_validate(row)


@router.post("/jobs", response_model=AutomationJobOut, status_code=status.HTTP_202_ACCEPTED)
def start_automation_job(
    payload: Optional[AutomationJobCreateRequest] = None,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    runner: AutomationRunner = Depends(get_automation_runner),
) -> AutomationJobOut:
    """Queue a non-blocking background discovery, matching, enrichment, and drafting job."""
    body = payload or AutomationJobCreateRequest()
    profile = _resolve_target_profile(db, body.profile_id)
    cfg_row = get_or_create_automation_settings(db, profile_id=profile.id)

    search_criteria = {
        "discovery_enabled": (
            body.discovery_enabled if body.discovery_enabled is not None else cfg_row.discovery_enabled
        ),
        "industries": (
            normalize_string_list(body.industries)
            if body.industries is not None
            else list(cfg_row.preferred_industries or [])
        ),
        "locations": (
            normalize_string_list(body.locations)
            if body.locations is not None
            else list(cfg_row.preferred_locations or [])
        ),
        "stages": (
            normalize_string_list(body.stages)
            if body.stages is not None
            else list(cfg_row.startup_stages or [])
        ),
        "keywords": (
            normalize_string_list(body.keywords)
            if body.keywords is not None
            else list(cfg_row.keywords or [])
        ),
        "min_match_score": (
            body.min_match_score if body.min_match_score is not None else cfg_row.min_match_score
        ),
        "max_founders_per_job": (
            body.max_founders_per_job
            if body.max_founders_per_job is not None
            else cfg_row.max_founders_per_job
        ),
        "contact_enrichment_enabled": (
            body.contact_enrichment_enabled
            if body.contact_enrichment_enabled is not None
            else cfg_row.contact_enrichment_enabled
        ),
        "auto_draft_enabled": (
            body.auto_draft_enabled
            if body.auto_draft_enabled is not None
            else cfg_row.auto_draft_enabled
        ),
    }

    job = AutomationJob(
        profile_id=profile.id,
        status="queued",
        progress_percent=0,
        current_step="Queued",
        search_criteria=search_criteria,
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    bind = db.get_bind()
    session_factory = sessionmaker(autocommit=False, autoflush=False, bind=bind, future=True)
    runner.submit_job(job_id=job.id, session_factory=session_factory, settings=settings)

    return AutomationJobOut.model_validate(job)


@router.get("/jobs", response_model=List[AutomationJobOut])
def list_automation_jobs(
    limit: int = Query(default=15, ge=1, le=50),
    db: Session = Depends(get_db),
) -> List[AutomationJobOut]:
    """List background outreach automation jobs in descending recency order."""
    rows = list(
        db.scalars(
            select(AutomationJob)
            .order_by(AutomationJob.created_at.desc(), AutomationJob.id.desc())
            .limit(limit)
        ).all()
    )
    return [AutomationJobOut.model_validate(r) for r in rows]


@router.get("/jobs/{job_id}", response_model=AutomationJobOut)
def get_automation_job(job_id: int, db: Session = Depends(get_db)) -> AutomationJobOut:
    """Get live progress, counts, errors, and transparency report for an automation job."""
    job = db.get(AutomationJob, job_id)
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Automation job {job_id} not found.",
        )
    return AutomationJobOut.model_validate(job)


@router.post("/jobs/{job_id}/retry", response_model=AutomationJobOut, status_code=status.HTTP_202_ACCEPTED)
def retry_automation_job(
    job_id: int,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    runner: AutomationRunner = Depends(get_automation_runner),
) -> AutomationJobOut:
    """Re-queue a failed or partial background automation job without duplicating existing drafts."""
    job = db.get(AutomationJob, job_id)
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Automation job {job_id} not found.",
        )
    if job.status in {"queued", "running"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Job {job_id} is currently {job.status}.",
        )

    job.status = "queued"
    job.progress_percent = 0
    job.current_step = "Queued for retry"
    job.error_message = None
    job.completed_at = None
    job.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(job)

    bind = db.get_bind()
    session_factory = sessionmaker(autocommit=False, autoflush=False, bind=bind, future=True)
    runner.submit_job(job_id=job.id, session_factory=session_factory, settings=settings)

    return AutomationJobOut.model_validate(job)
