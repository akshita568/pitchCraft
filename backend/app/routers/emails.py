"""Cold email draft generation, regeneration, editing, and TEST_RECIPIENT_EMAIL-only test sending."""

from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import Settings, get_settings
from app.database import get_db
from app.models.email_draft import EmailDraft
from app.models.founder import Founder
from app.models.match import Match
from app.models.outreach import OutreachEvent
from app.models.profile import Profile
from app.routers.outreach import normalize_draft_status, validate_manual_status_change
from app.schemas.email import (
    EmailApproveRequest,
    EmailDraftOut,
    EmailDraftUpdate,
    EmailGenerateRequest,
    EmailRegenerateRequest,
    RealEmailSendRequest,
    RealEmailSendResponse,
    TestEmailSendRequest,
    TestEmailSendResponse,
)
from app.services.email_generator import count_words, generate_personalized_email
from app.services.email_sender import (
    RecipientNotAllowedError,
    SmtpDeliveryError,
    dispatch_test_email,
)
from app.services.followup_service import (
    FollowUpConflictError,
    cancel_suggested_followup,
    generate_followup_draft,
)
from app.services.matching_service import compute_founder_match
from app.services.real_email_sender import (
    SendPreconditionError,
    SendRateLimitError,
    send_approved_draft_via_oauth,
)

router = APIRouter(prefix="/api/emails", tags=["emails"])


def _resolve_match_context(
    db: Session,
    profile: Profile,
    founder: Founder,
    settings: Settings,
) -> tuple[Optional[float], List[str]]:
    existing_match = db.scalar(
        select(Match).where(
            Match.profile_id == profile.id,
            Match.founder_id == founder.id,
        )
    )
    if existing_match is not None and existing_match.match_reasons:
        return existing_match.overall_score, list(existing_match.match_reasons)

    computed = compute_founder_match(
        profile=profile,
        founder=founder,
        startup=founder.startup,
        embedding_model_name=settings.embedding_model_name,
    )
    return computed.overall_score, computed.match_reasons


def _serialize_draft(
    draft: EmailDraft,
    match_score: Optional[float] = None,
    match_reasons: Optional[List[str]] = None,
) -> EmailDraftOut:
    reasons = match_reasons or []
    return EmailDraftOut(
        id=draft.id,
        profile_id=draft.profile_id,
        founder_id=draft.founder_id,
        subject=draft.subject,
        body=draft.body,
        tone=draft.tone or "Concise Founder Note",
        generation_method=draft.generation_method,
        personalisation_explanation=draft.personalisation_explanation or "",
        facts_referenced=list(draft.facts_referenced or []),
        word_count=draft.word_count or count_words(draft.body),
        status=normalize_draft_status(draft.status),
        notes=draft.notes or "",
        test_sent_at=draft.test_sent_at,
        test_delivery_mode=draft.test_delivery_mode,
        test_recipient_used=draft.test_recipient_used,
        last_smtp_result=draft.last_smtp_result,
        approved_at=draft.approved_at,
        provider_used=draft.provider_used,
        provider_message_id=draft.provider_message_id,
        sender_email_used=draft.sender_email_used,
        recipient_email_used=draft.recipient_email_used,
        recipient_source_url=draft.recipient_source_url,
        submitted_at=draft.submitted_at,
        last_send_error=draft.last_send_error,
        send_attempts=draft.send_attempts or 0,
        is_followup=bool(draft.is_followup),
        parent_draft_id=draft.parent_draft_id,
        suggested_followup_at=draft.suggested_followup_at,
        followup_status=draft.followup_status or "none",
        created_at=draft.created_at,
        updated_at=draft.updated_at,
        last_activity_at=draft.last_activity_at or draft.updated_at,
        match_score=match_score,
        match_reasons=reasons,
        commonalities_used=reasons or list(draft.facts_referenced or []),
        founder=draft.founder,
    )


@router.post("/generate", response_model=EmailDraftOut, status_code=status.HTTP_201_CREATED)
def generate_email_draft(
    payload: EmailGenerateRequest,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> EmailDraftOut:
    """Generate and persist a personalized cold email draft (reusing active drafts to avoid duplicates)."""
    profile = db.get(Profile, payload.profile_id)
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Profile {payload.profile_id} not found.",
        )

    founder = db.scalar(
        select(Founder)
        .options(selectinload(Founder.startup))
        .where(Founder.id == payload.founder_id)
    )
    if founder is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Founder {payload.founder_id} not found.",
        )

    match_score, reasons = _resolve_match_context(db, profile, founder, settings)

    existing_draft = db.scalar(
        select(EmailDraft)
        .options(selectinload(EmailDraft.founder).selectinload(Founder.startup))
        .where(
            EmailDraft.profile_id == payload.profile_id,
            EmailDraft.founder_id == payload.founder_id,
            EmailDraft.status != "archived",
        )
        .order_by(EmailDraft.updated_at.desc(), EmailDraft.id.desc())
    )
    if existing_draft is not None:
        response.status_code = status.HTTP_200_OK
        return _serialize_draft(existing_draft, match_score=match_score, match_reasons=reasons)
    generated = generate_personalized_email(
        profile=profile,
        founder=founder,
        startup=founder.startup,
        match_reasons=reasons,
        tone=payload.tone,
        settings=settings,
        prefer_ollama=payload.prefer_ollama,
        match_score=match_score,
    )

    now = datetime.now(timezone.utc)
    draft = EmailDraft(
        profile_id=profile.id,
        founder_id=founder.id,
        subject=generated.subject,
        body=generated.body,
        tone=payload.tone,
        generation_method=generated.generation_method,
        personalisation_explanation=generated.personalisation_explanation,
        facts_referenced=generated.facts_referenced,
        word_count=generated.word_count,
        status="draft",
        last_activity_at=now,
    )
    db.add(draft)
    db.flush()

    db.add(
        OutreachEvent(
            draft_id=draft.id,
            event_type="draft_created",
            delivery_mode="system",
            notes=f"Generated via {generated.generation_method} ({payload.tone}, {generated.word_count} words).",
            event_timestamp=now,
        )
    )
    db.commit()

    refreshed = db.scalar(
        select(EmailDraft)
        .options(selectinload(EmailDraft.founder).selectinload(Founder.startup))
        .where(EmailDraft.id == draft.id)
    )
    assert refreshed is not None
    return _serialize_draft(refreshed, match_score=match_score, match_reasons=reasons)


@router.post("/{draft_id}/regenerate", response_model=EmailDraftOut)
def regenerate_email_draft(
    draft_id: int,
    payload: EmailRegenerateRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> EmailDraftOut:
    """Regenerate subject, body, and personalisation explanation for an existing draft."""
    draft = db.scalar(
        select(EmailDraft)
        .options(selectinload(EmailDraft.founder).selectinload(Founder.startup))
        .where(EmailDraft.id == draft_id)
    )
    if draft is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Email draft {draft_id} not found.",
        )

    profile = db.get(Profile, draft.profile_id)
    if profile is None or draft.founder is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Associated profile or founder record no longer exists.",
        )

    effective_tone = payload.tone or draft.tone or "Concise Founder Note"
    match_score, reasons = _resolve_match_context(db, profile, draft.founder, settings)
    generated = generate_personalized_email(
        profile=profile,
        founder=draft.founder,
        startup=draft.founder.startup,
        match_reasons=reasons,
        tone=effective_tone,
        settings=settings,
        prefer_ollama=payload.prefer_ollama,
        match_score=match_score,
    )

    now = datetime.now(timezone.utc)
    draft.subject = generated.subject
    draft.body = generated.body
    draft.tone = effective_tone
    draft.generation_method = generated.generation_method
    draft.personalisation_explanation = generated.personalisation_explanation
    draft.facts_referenced = generated.facts_referenced
    draft.word_count = generated.word_count
    draft.last_activity_at = now
    if draft.status == "test_sent":
        draft.status = "draft"

    db.add(
        OutreachEvent(
            draft_id=draft.id,
            event_type="draft_regenerated",
            delivery_mode="system",
            notes=f"Regenerated via {generated.generation_method} ({effective_tone}, {generated.word_count} words).",
            event_timestamp=now,
        )
    )
    db.commit()
    db.refresh(draft)
    return _serialize_draft(draft, match_score=match_score, match_reasons=reasons)


@router.get("", response_model=List[EmailDraftOut])
def list_email_drafts(
    profile_id: Optional[int] = Query(default=None, gt=0),
    founder_id: Optional[int] = Query(default=None, gt=0),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
) -> List[EmailDraftOut]:
    """List saved cold email drafts with optional profile, founder, and status filters."""
    stmt = (
        select(EmailDraft)
        .options(selectinload(EmailDraft.founder).selectinload(Founder.startup))
        .order_by(EmailDraft.updated_at.desc(), EmailDraft.id.desc())
    )
    if profile_id is not None:
        stmt = stmt.where(EmailDraft.profile_id == profile_id)
    if founder_id is not None:
        stmt = stmt.where(EmailDraft.founder_id == founder_id)
    if status_filter:
        cleaned = normalize_draft_status(status_filter)
        if cleaned == "ready_for_review":
            stmt = stmt.where(EmailDraft.status.in_(["ready_for_review", "reviewed"]))
        else:
            stmt = stmt.where(EmailDraft.status == cleaned)

    drafts = list(db.scalars(stmt).all())
    match_rows = list(db.scalars(select(Match)).all())
    match_lookup = {(m.profile_id, m.founder_id): m for m in match_rows}

    result: List[EmailDraftOut] = []
    for d in drafts:
        m = match_lookup.get((d.profile_id, d.founder_id))
        result.append(
            _serialize_draft(
                d,
                match_score=m.overall_score if m else None,
                match_reasons=list(m.match_reasons or []) if m else [],
            )
        )
    return result


@router.get("/{draft_id}", response_model=EmailDraftOut)
def get_email_draft(draft_id: int, db: Session = Depends(get_db)) -> EmailDraftOut:
    """Retrieve a single email draft by ID."""
    draft = db.scalar(
        select(EmailDraft)
        .options(selectinload(EmailDraft.founder).selectinload(Founder.startup))
        .where(EmailDraft.id == draft_id)
    )
    if draft is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Email draft {draft_id} not found.",
        )

    match_row = db.scalar(
        select(Match).where(
            Match.profile_id == draft.profile_id,
            Match.founder_id == draft.founder_id,
        )
    )
    return _serialize_draft(
        draft,
        match_score=match_row.overall_score if match_row else None,
        match_reasons=list(match_row.match_reasons or []) if match_row else [],
    )


@router.put("/{draft_id}", response_model=EmailDraftOut)
def update_email_draft(
    draft_id: int,
    payload: EmailDraftUpdate,
    db: Session = Depends(get_db),
) -> EmailDraftOut:
    """Edit an email draft's subject, body, tone, notes, or allowed manual status."""
    draft = db.scalar(
        select(EmailDraft)
        .options(selectinload(EmailDraft.founder).selectinload(Founder.startup))
        .where(EmailDraft.id == draft_id)
    )
    if draft is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Email draft {draft_id} not found.",
        )

    updates = payload.model_dump(exclude_unset=True)
    current_status = normalize_draft_status(draft.status)
    status_changed_to: Optional[str] = None
    now = datetime.now(timezone.utc)

    content_changed = (
        ("subject" in updates and updates["subject"] is not None and updates["subject"].strip() != draft.subject)
        or ("body" in updates and updates["body"] is not None and updates["body"].strip() != draft.body)
    )

    if "subject" in updates and updates["subject"] is not None:
        draft.subject = updates["subject"].strip()
    if "body" in updates and updates["body"] is not None:
        draft.body = updates["body"].strip()
        draft.word_count = count_words(draft.body)
    if "tone" in updates and updates["tone"] is not None:
        draft.tone = updates["tone"]
    if "notes" in updates and updates["notes"] is not None:
        draft.notes = updates["notes"].strip()

    if "status" in updates and updates["status"] is not None:
        validated = validate_manual_status_change(current_status, updates["status"])
        if validated != current_status:
            draft.status = validated
            status_changed_to = validated
        if validated == "approved":
            draft.approved_at = now
        elif validated in {"draft", "needs_review", "ready_for_review"}:
            draft.approved_at = None
    elif content_changed and current_status == "approved":
        # Editing content invalidates prior approval until explicitly re-approved
        draft.status = "needs_review"
        draft.approved_at = None
        status_changed_to = "needs_review"

    draft.last_activity_at = now

    event_type = "draft_edited"
    if status_changed_to == "archived":
        event_type = "draft_archived"
    elif status_changed_to is not None and set(updates.keys()) == {"status"}:
        event_type = "status_changed"

    db.add(
        OutreachEvent(
            draft_id=draft.id,
            event_type=event_type,
            delivery_mode="manual",
            notes=(
                f"Status updated to '{status_changed_to}'."
                if status_changed_to
                else f"Updated fields: {', '.join(sorted(updates.keys())) or 'none'}"
            ),
            event_timestamp=now,
        )
    )
    db.commit()
    db.refresh(draft)

    match_row = db.scalar(
        select(Match).where(
            Match.profile_id == draft.profile_id,
            Match.founder_id == draft.founder_id,
        )
    )
    return _serialize_draft(
        draft,
        match_score=match_row.overall_score if match_row else None,
        match_reasons=list(match_row.match_reasons or []) if match_row else [],
    )


@router.delete("/{draft_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_email_draft(draft_id: int, db: Session = Depends(get_db)) -> Response:
    """Delete an email draft and its outreach history from the database."""
    draft = db.get(EmailDraft, draft_id)
    if draft is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Email draft {draft_id} not found.",
        )
    db.delete(draft)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{draft_id}/send-test", response_model=TestEmailSendResponse)
def send_test_email_for_draft(
    draft_id: int,
    payload: Optional[TestEmailSendRequest] = Body(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TestEmailSendResponse:
    """Dispatch a test email strictly to TEST_RECIPIENT_EMAIL (SMTP or clearly labeled simulation)."""
    draft = db.get(EmailDraft, draft_id)
    if draft is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Email draft {draft_id} not found.",
        )

    requested_recipient = payload.recipient_email if payload is not None else None
    now = datetime.now(timezone.utc)

    try:
        outcome = dispatch_test_email(
            settings=settings,
            subject=draft.subject,
            body=draft.body,
            requested_recipient=requested_recipient,
        )
    except RecipientNotAllowedError as exc:
        draft.last_activity_at = now
        db.add(
            OutreachEvent(
                draft_id=draft.id,
                event_type="test_email_blocked",
                recipient_email=requested_recipient,
                delivery_mode="blocked",
                smtp_result=str(exc),
                notes=str(exc),
                event_timestamp=now,
            )
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except SmtpDeliveryError as exc:
        draft.last_smtp_result = str(exc)
        draft.last_activity_at = now
        db.add(
            OutreachEvent(
                draft_id=draft.id,
                event_type="test_email_failed",
                recipient_email=settings.resolved_test_recipient_email,
                delivery_mode="smtp",
                smtp_result=str(exc),
                notes=str(exc),
                event_timestamp=now,
            )
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

    draft.test_delivery_mode = outcome.delivery_mode
    draft.test_recipient_used = outcome.recipient_email
    draft.last_smtp_result = outcome.smtp_result
    draft.last_activity_at = outcome.sent_at

    if outcome.delivery_mode == "simulated":
        # Safe simulated mode: NEVER mark status as 'test_sent' or set test_sent_at.
        db.add(
            OutreachEvent(
                draft_id=draft.id,
                event_type="test_email_simulated",
                recipient_email=outcome.recipient_email,
                delivery_mode="simulated",
                smtp_result=outcome.smtp_result,
                notes=outcome.smtp_result,
                event_timestamp=outcome.sent_at,
            )
        )
        db.commit()
        return TestEmailSendResponse(
            draft_id=draft.id,
            recipient_email=outcome.recipient_email,
            smtp_host=outcome.smtp_host,
            delivery_mode="simulated",
            status="simulated",
            smtp_result=outcome.smtp_result,
            draft_status=normalize_draft_status(draft.status),
            message=(
                f"SIMULATED TEST MODE (SMTP not configured): Preview verified for {outcome.recipient_email}. "
                "No real email was delivered."
            ),
            sent_at=outcome.sent_at,
        )

    draft.status = "test_sent"
    draft.test_sent_at = outcome.sent_at
    db.add(
        OutreachEvent(
            draft_id=draft.id,
            event_type="test_email_sent",
            recipient_email=outcome.recipient_email,
            delivery_mode="smtp",
            smtp_result=outcome.smtp_result,
            notes=outcome.smtp_result,
            event_timestamp=outcome.sent_at,
        )
    )
    db.commit()

    return TestEmailSendResponse(
        draft_id=draft.id,
        recipient_email=outcome.recipient_email,
        smtp_host=outcome.smtp_host,
        delivery_mode="smtp",
        status="sent",
        smtp_result=outcome.smtp_result,
        draft_status="test_sent",
        message=f"Verified test email delivered via SMTP to {outcome.recipient_email}.",
        sent_at=outcome.sent_at,
    )


@router.post("/{draft_id}/approve", response_model=EmailDraftOut)
def approve_email_draft(
    draft_id: int,
    payload: Optional[EmailApproveRequest] = Body(default=None),
    db: Session = Depends(get_db),
) -> EmailDraftOut:
    """Explicitly approve an email draft before real OAuth sending is unlocked."""
    if payload is not None and not payload.confirm_approve:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit approval confirmation is required.",
        )

    draft = db.scalar(
        select(EmailDraft)
        .options(selectinload(EmailDraft.founder).selectinload(Founder.startup))
        .where(EmailDraft.id == draft_id)
    )
    if draft is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Email draft {draft_id} not found.",
        )
    if draft.status == "submitted":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This draft has already been submitted.",
        )

    now = datetime.now(timezone.utc)
    draft.status = "approved"
    draft.approved_at = now
    draft.last_activity_at = now
    db.add(
        OutreachEvent(
            draft_id=draft.id,
            event_type="draft_approved",
            delivery_mode="manual",
            notes="Draft explicitly approved by user for review/dispatch.",
            event_timestamp=now,
        )
    )
    db.commit()
    db.refresh(draft)

    match_row = db.scalar(
        select(Match).where(
            Match.profile_id == draft.profile_id,
            Match.founder_id == draft.founder_id,
        )
    )
    return _serialize_draft(
        draft,
        match_score=match_row.overall_score if match_row else None,
        match_reasons=list(match_row.match_reasons or []) if match_row else [],
    )


@router.post("/{draft_id}/send", response_model=RealEmailSendResponse)
def send_real_email_for_draft(
    draft_id: int,
    payload: RealEmailSendRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RealEmailSendResponse:
    """Send an explicitly approved draft to a verified founder via connected OAuth provider."""
    draft = db.scalar(
        select(EmailDraft)
        .options(selectinload(EmailDraft.founder).selectinload(Founder.startup))
        .where(EmailDraft.id == draft_id)
    )
    if draft is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Email draft {draft_id} not found.",
        )

    try:
        updated = send_approved_draft_via_oauth(
            db,
            draft=draft,
            settings=settings,
            confirm_send=payload.confirm_send,
            requested_recipient=payload.recipient_email,
            confirm_ambiguous_retry=payload.confirm_ambiguous_retry,
        )
    except SendRateLimitError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
    except SendPreconditionError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    return RealEmailSendResponse(
        draft_id=updated.id,
        provider=updated.provider_used or "gmail",
        provider_message_id=updated.provider_message_id or "",
        sender_email=updated.sender_email_used or "",
        recipient_email=updated.recipient_email_used or "",
        recipient_source_url=updated.recipient_source_url,
        draft_status=updated.status,
        submitted_at=updated.submitted_at or datetime.now(timezone.utc),
        message=(
            f"Submitted via {updated.provider_used or 'gmail'} from {updated.sender_email_used} "
            f"to {updated.recipient_email_used} (provider message ID: {updated.provider_message_id}). "
            "Provider acceptance does not guarantee recipient inbox placement."
        ),
    )


@router.post("/{draft_id}/retry", response_model=RealEmailSendResponse)
def retry_failed_email_for_draft(
    draft_id: int,
    payload: RealEmailSendRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RealEmailSendResponse:
    """Safely retry a previously failed pitch with explicit user confirmation."""
    draft = db.scalar(
        select(EmailDraft)
        .options(selectinload(EmailDraft.founder).selectinload(Founder.startup))
        .where(EmailDraft.id == draft_id)
    )
    if draft is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Email draft {draft_id} not found.",
        )
    if draft.status != "failed":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Only 'failed' drafts can be retried (current status: '{draft.status}').",
        )

    try:
        updated = send_approved_draft_via_oauth(
            db,
            draft=draft,
            settings=settings,
            confirm_send=payload.confirm_send,
            requested_recipient=payload.recipient_email,
            confirm_ambiguous_retry=payload.confirm_ambiguous_retry,
        )
    except SendRateLimitError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
    except SendPreconditionError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    return RealEmailSendResponse(
        draft_id=updated.id,
        provider=updated.provider_used or "gmail",
        provider_message_id=updated.provider_message_id or "",
        sender_email=updated.sender_email_used or "",
        recipient_email=updated.recipient_email_used or "",
        recipient_source_url=updated.recipient_source_url,
        draft_status=updated.status,
        submitted_at=updated.submitted_at or datetime.now(timezone.utc),
        message=(
            f"Retry succeeded: submitted via {updated.provider_used or 'gmail'} to "
            f"{updated.recipient_email_used} (provider message ID: {updated.provider_message_id})."
        ),
    )


@router.post("/{draft_id}/followup/generate", response_model=EmailDraftOut, status_code=status.HTTP_201_CREATED)
def generate_followup_for_draft(
    draft_id: int,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> EmailDraftOut:
    """Generate a single grounded follow-up draft in 'needs_review' status without auto-sending."""
    parent_draft = db.scalar(
        select(EmailDraft)
        .options(selectinload(EmailDraft.founder).selectinload(Founder.startup))
        .where(EmailDraft.id == draft_id)
    )
    if parent_draft is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Email draft {draft_id} not found.",
        )

    try:
        created = generate_followup_draft(db, parent_draft=parent_draft, settings=settings)
    except FollowUpConflictError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    refreshed = db.scalar(
        select(EmailDraft)
        .options(selectinload(EmailDraft.founder).selectinload(Founder.startup))
        .where(EmailDraft.id == created.id)
    )
    assert refreshed is not None
    return _serialize_draft(refreshed)


@router.post("/{draft_id}/followup/cancel", response_model=EmailDraftOut)
def cancel_followup_for_draft(
    draft_id: int,
    db: Session = Depends(get_db),
) -> EmailDraftOut:
    """Cancel/dismiss a suggested follow-up so no follow-up is prompted again."""
    draft = db.scalar(
        select(EmailDraft)
        .options(selectinload(EmailDraft.founder).selectinload(Founder.startup))
        .where(EmailDraft.id == draft_id)
    )
    if draft is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Email draft {draft_id} not found.",
        )
    updated = cancel_suggested_followup(db, parent_draft=draft)
    return _serialize_draft(updated)
