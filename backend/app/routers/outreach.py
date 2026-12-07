"""Outreach tracking table, manual status updates, follow-up notes, and timeline routes."""

from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.models.email_draft import EmailDraft
from app.models.founder import Founder
from app.models.outreach import OutreachEvent
from app.schemas.outreach import (
    BulkOutreachStatusRequest,
    BulkOutreachStatusResponse,
    OutreachEventCreate,
    OutreachEventOut,
    OutreachNoteCreate,
    OutreachRecordOut,
    OutreachRecordUpdate,
)

router = APIRouter(prefix="/api/outreach", tags=["outreach"])

MANUAL_ALLOWED_STATUSES = {
    "draft",
    "needs_review",
    "ready_for_review",
    "reviewed",
    "approved",
    "replied",
    "meeting_scheduled",
    "follow_up_due",
    "archived",
}


def normalize_draft_status(raw_status: str) -> str:
    """Normalize status slugs and guard disabled/protected status transitions."""
    cleaned = raw_status.strip().lower()
    if cleaned == "reviewed":
        return "ready_for_review"
    return cleaned


def validate_manual_status_change(current_status: str, next_status_raw: str) -> str:
    """Validate manual status transitions while protecting automated system send states."""
    normalized = normalize_draft_status(next_status_raw)
    if normalized == "sent":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Status 'sent' is reserved; use explicit OAuth approval and /send to submit real outreach.",
        )
    if normalized == "test_sent" and current_status != "test_sent":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Status 'test_sent' can only be recorded automatically after verified SMTP test delivery.",
        )
    if normalized in {"sending", "submitted", "failed"} and normalized != current_status:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Status '{normalized}' is managed automatically by the outbound sending workflow.",
        )
    if normalized != current_status and normalized not in MANUAL_ALLOWED_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Invalid outreach status '{next_status_raw}'. Allowed manual statuses: "
                "draft, needs_review, approved, replied, meeting_scheduled, follow_up_due, archived."
            ),
        )
    return normalized


def _serialize_event(ev: OutreachEvent) -> OutreachEventOut:
    draft = ev.draft
    founder = draft.founder if draft else None
    startup = founder.startup if founder else None
    return OutreachEventOut(
        id=ev.id,
        draft_id=ev.draft_id,
        event_type=ev.event_type,
        recipient_email=ev.recipient_email,
        delivery_mode=ev.delivery_mode,
        provider=ev.provider,
        provider_message_id=ev.provider_message_id,
        smtp_result=ev.smtp_result,
        notes=ev.notes,
        event_timestamp=ev.event_timestamp,
        draft_subject=draft.subject if draft else None,
        founder_name=founder.full_name if founder else None,
        startup_name=startup.name if startup else None,
        draft_status=normalize_draft_status(draft.status) if draft else None,
    )


def _serialize_record(draft: EmailDraft) -> OutreachRecordOut:
    founder = draft.founder
    startup = founder.startup if founder else None
    sorted_events = sorted(
        draft.outreach_events or [],
        key=lambda ev: (ev.event_timestamp, ev.id),
        reverse=True,
    )
    timeline = [_serialize_event(ev) for ev in sorted_events]

    return OutreachRecordOut(
        id=draft.id,
        draft_id=draft.id,
        founder_id=draft.founder_id,
        founder_name=founder.full_name if founder else f"Founder #{draft.founder_id}",
        founder_role=founder.role if founder else "Founder",
        startup_id=founder.startup_id if founder else 0,
        company_name=startup.name if startup else "Startup",
        startup_industry=startup.industry if startup else "Indian Startup",
        email_subject=draft.subject,
        email_status=normalize_draft_status(draft.status),
        date_created=draft.created_at,
        date_test_sent=draft.test_sent_at,
        date_submitted=draft.submitted_at,
        last_activity=draft.last_activity_at or draft.updated_at,
        test_delivery_mode=draft.test_delivery_mode,
        test_recipient_used=draft.test_recipient_used,
        provider_used=draft.provider_used,
        provider_message_id=draft.provider_message_id,
        sender_email_used=draft.sender_email_used,
        recipient_email_used=draft.recipient_email_used,
        last_send_error=draft.last_send_error,
        last_smtp_result=draft.last_smtp_result,
        is_followup=bool(draft.is_followup),
        parent_draft_id=draft.parent_draft_id,
        suggested_followup_at=draft.suggested_followup_at,
        followup_status=draft.followup_status or "none",
        notes=draft.notes or "",
        timeline=timeline,
    )


@router.get("", response_model=List[OutreachEventOut])
def list_outreach_events(
    draft_id: Optional[int] = Query(default=None, gt=0),
    event_type: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> List[OutreachEventOut]:
    """List outreach audit events joined with draft, founder, and startup metadata."""
    stmt = (
        select(OutreachEvent)
        .options(
            selectinload(OutreachEvent.draft)
            .selectinload(EmailDraft.founder)
            .selectinload(Founder.startup)
        )
        .order_by(OutreachEvent.event_timestamp.desc(), OutreachEvent.id.desc())
    )
    if draft_id is not None:
        stmt = stmt.where(OutreachEvent.draft_id == draft_id)
    if event_type:
        stmt = stmt.where(OutreachEvent.event_type == event_type.strip())

    events = list(db.scalars(stmt).all())
    return [_serialize_event(ev) for ev in events]


@router.get("/records", response_model=List[OutreachRecordOut])
def list_outreach_records(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    q: Optional[str] = Query(default=None),
    include_archived: bool = Query(default=True),
    db: Session = Depends(get_db),
) -> List[OutreachRecordOut]:
    """List tracked outreach draft rows with full event timelines, searchable and filterable."""
    stmt = (
        select(EmailDraft)
        .options(
            selectinload(EmailDraft.founder).selectinload(Founder.startup),
            selectinload(EmailDraft.outreach_events),
        )
        .order_by(EmailDraft.last_activity_at.desc(), EmailDraft.updated_at.desc(), EmailDraft.id.desc())
    )
    drafts = list(db.scalars(stmt).all())

    normalized_filter = normalize_draft_status(status_filter) if status_filter else None
    search_term = q.strip().lower() if q else ""

    records: List[OutreachRecordOut] = []
    for draft in drafts:
        row_status = normalize_draft_status(draft.status)
        if not include_archived and row_status == "archived" and normalized_filter != "archived":
            continue
        if normalized_filter and normalized_filter != "all" and row_status != normalized_filter:
            continue

        record = _serialize_record(draft)
        if search_term:
            haystack = " ".join(
                [
                    record.founder_name,
                    record.company_name,
                    record.email_subject,
                    record.notes,
                    record.startup_industry,
                ]
            ).lower()
            if search_term not in haystack:
                continue
        records.append(record)

    return records


@router.patch("/records/{draft_id}", response_model=OutreachRecordOut)
def update_outreach_record(
    draft_id: int,
    payload: OutreachRecordUpdate,
    db: Session = Depends(get_db),
) -> OutreachRecordOut:
    """Manually update an outreach record's status or follow-up notes and log timeline events."""
    draft = db.scalar(
        select(EmailDraft)
        .options(
            selectinload(EmailDraft.founder).selectinload(Founder.startup),
            selectinload(EmailDraft.outreach_events),
        )
        .where(EmailDraft.id == draft_id)
    )
    if draft is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Outreach draft {draft_id} not found.",
        )

    now = datetime.now(timezone.utc)
    if payload.email_status is not None:
        next_status = validate_manual_status_change(
            normalize_draft_status(draft.status),
            payload.email_status,
        )
        if next_status != normalize_draft_status(draft.status):
            prev_status = normalize_draft_status(draft.status)
            draft.status = next_status
            if next_status == "approved":
                draft.approved_at = now
            elif next_status in {"draft", "needs_review", "ready_for_review"}:
                draft.approved_at = None
            event_type = "draft_archived" if next_status == "archived" else "status_changed"
            db.add(
                OutreachEvent(
                    draft_id=draft.id,
                    event_type=event_type,
                    delivery_mode="manual",
                    notes=f"Manual status changed from '{prev_status}' to '{next_status}'.",
                    event_timestamp=now,
                )
            )

    if payload.notes is not None:
        cleaned_notes = payload.notes.strip()
        if cleaned_notes != (draft.notes or "").strip():
            draft.notes = cleaned_notes
            db.add(
                OutreachEvent(
                    draft_id=draft.id,
                    event_type="follow_up_note_updated",
                    delivery_mode="manual",
                    notes=cleaned_notes or "Cleared outreach notes.",
                    event_timestamp=now,
                )
            )

    draft.last_activity_at = now
    db.commit()

    refreshed = db.scalar(
        select(EmailDraft)
        .options(
            selectinload(EmailDraft.founder).selectinload(Founder.startup),
            selectinload(EmailDraft.outreach_events),
        )
        .where(EmailDraft.id == draft_id)
    )
    assert refreshed is not None
    return _serialize_record(refreshed)


BULK_ORGANIZE_ALLOWED = {"needs_review", "ready_for_review", "follow_up_due", "archived"}


@router.post("/bulk-status", response_model=BulkOutreachStatusResponse)
def bulk_organize_outreach_records(
    payload: BulkOutreachStatusRequest,
    db: Session = Depends(get_db),
) -> BulkOutreachStatusResponse:
    """Organize multiple drafts into workspace buckets while requiring individual approval before sending."""
    normalized = normalize_draft_status(payload.email_status)
    if normalized in {"approved", "sent", "submitted", "sending", "test_sent"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bulk approval and bulk sending are disabled; each email must be reviewed and approved individually.",
        )
    if normalized not in BULK_ORGANIZE_ALLOWED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Bulk status '{payload.email_status}' is not allowed. Allowed: needs_review, follow_up_due, archived.",
        )

    target_status = "needs_review" if normalized == "ready_for_review" else normalized
    rows = list(
        db.scalars(select(EmailDraft).where(EmailDraft.id.in_(payload.draft_ids))).all()
    )
    now = datetime.now(timezone.utc)
    updated_ids: List[int] = []
    for draft in rows:
        if draft.status in {"submitted", "sending"} and target_status != "archived":
            continue
        draft.status = target_status
        if target_status == "needs_review":
            draft.approved_at = None
        draft.last_activity_at = now
        updated_ids.append(draft.id)
        db.add(
            OutreachEvent(
                draft_id=draft.id,
                event_type="bulk_organized",
                delivery_mode="manual",
                notes=f"Organized in bulk workspace action to '{target_status}'.",
                event_timestamp=now,
            )
        )

    db.commit()
    return BulkOutreachStatusResponse(
        updated_count=len(updated_ids),
        draft_ids=updated_ids,
        email_status=target_status,
    )


@router.post("/records/{draft_id}/notes", response_model=OutreachRecordOut, status_code=status.HTTP_201_CREATED)
def add_outreach_follow_up_note(
    draft_id: int,
    payload: OutreachNoteCreate,
    db: Session = Depends(get_db),
) -> OutreachRecordOut:
    """Append a timestamped follow-up note to an outreach record and its timeline."""
    draft = db.scalar(
        select(EmailDraft)
        .options(
            selectinload(EmailDraft.founder).selectinload(Founder.startup),
            selectinload(EmailDraft.outreach_events),
        )
        .where(EmailDraft.id == draft_id)
    )
    if draft is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Outreach draft {draft_id} not found.",
        )

    cleaned_note = payload.note.strip()
    if not cleaned_note:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Follow-up note cannot be empty.",
        )

    now = datetime.now(timezone.utc)
    draft.notes = cleaned_note
    draft.last_activity_at = now
    db.add(
        OutreachEvent(
            draft_id=draft.id,
            event_type="follow_up_note_added",
            delivery_mode="manual",
            notes=cleaned_note,
            event_timestamp=now,
        )
    )
    db.commit()

    refreshed = db.scalar(
        select(EmailDraft)
        .options(
            selectinload(EmailDraft.founder).selectinload(Founder.startup),
            selectinload(EmailDraft.outreach_events),
        )
        .where(EmailDraft.id == draft_id)
    )
    assert refreshed is not None
    return _serialize_record(refreshed)


@router.post("/events", response_model=OutreachEventOut, status_code=status.HTTP_201_CREATED)
def create_outreach_event(
    payload: OutreachEventCreate,
    db: Session = Depends(get_db),
) -> OutreachEventOut:
    """Record an outreach tracking event (follow-up note, review marker, etc.)."""
    blocked_event_types = {"test_email_sent", "test_email_simulated"}
    if payload.event_type.strip().lower() in blocked_event_types:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot log test send events directly; use POST /api/emails/{id}/send-test.",
        )

    draft = db.get(EmailDraft, payload.draft_id)
    if draft is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Email draft {payload.draft_id} not found.",
        )

    now = datetime.now(timezone.utc)
    event = OutreachEvent(
        draft_id=draft.id,
        event_type=payload.event_type.strip(),
        recipient_email=payload.recipient_email,
        delivery_mode="manual",
        notes=payload.notes.strip() if payload.notes else None,
        event_timestamp=now,
    )
    draft.last_activity_at = now
    db.add(event)
    db.commit()

    refreshed = db.scalar(
        select(OutreachEvent)
        .options(
            selectinload(OutreachEvent.draft)
            .selectinload(EmailDraft.founder)
            .selectinload(Founder.startup)
        )
        .where(OutreachEvent.id == event.id)
    )
    assert refreshed is not None
    return _serialize_event(refreshed)
