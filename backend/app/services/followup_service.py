"""Follow-up assistance service: date suggestions, grounded follow-up drafts, and duplicate prevention."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import Settings
from app.models.automation import AutomationSettings
from app.models.email_draft import EmailDraft
from app.models.founder import Founder
from app.models.outreach import OutreachEvent
from app.models.profile import Profile
from app.services.email_generator import count_words


class FollowUpConflictError(ValueError):
    """Raised when follow-up preconditions fail or a duplicate follow-up is prevented."""

    def __init__(self, message: str, status_code: int = 409) -> None:
        super().__init__(message)
        self.status_code = status_code


def apply_post_send_followup_state(db: Session, *, draft: EmailDraft) -> None:
    """Record suggested follow-up timing after initial email submission, or finalize parent follow-up."""
    submitted_at = draft.submitted_at or datetime.now(timezone.utc)

    if draft.is_followup and draft.parent_draft_id:
        parent = db.get(EmailDraft, draft.parent_draft_id)
        if parent is not None:
            parent.followup_status = "sent"
            parent.last_activity_at = submitted_at
        return

    if draft.followup_status in {"canceled", "sent"}:
        return

    settings_row = db.scalar(
        select(AutomationSettings)
        .where(AutomationSettings.profile_id == draft.profile_id)
        .order_by(AutomationSettings.updated_at.desc(), AutomationSettings.id.desc())
        .limit(1)
    )
    if settings_row is None:
        settings_row = db.scalar(
            select(AutomationSettings).order_by(AutomationSettings.id.desc()).limit(1)
        )

    enabled = settings_row.auto_followup_suggestions_enabled if settings_row else True
    delay_days = settings_row.suggested_followup_days if settings_row else 4

    if enabled:
        draft.suggested_followup_at = submitted_at + timedelta(days=max(1, delay_days))
        draft.followup_status = "suggested"


def _build_grounded_followup_text(
    *,
    profile: Profile,
    founder: Founder,
    parent_draft: EmailDraft,
) -> tuple[str, str, str, list[str]]:
    """Build a concise, polite, grounded 1-to-1 follow-up draft referencing verified context only."""
    first_name = founder.full_name.split()[0] if founder.full_name else "there"
    company = founder.startup.name if founder.startup else "your team"
    sender_first = profile.full_name.split()[0] if profile.full_name else profile.full_name
    sent_date_label = (
        parent_draft.submitted_at.strftime("%b %d")
        if parent_draft.submitted_at
        else "recently"
    )
    clean_orig_subject = parent_draft.subject.strip()
    subject = (
        clean_orig_subject
        if clean_orig_subject.lower().startswith("re:")
        else f"Re: {clean_orig_subject}"
    )[:300]

    skill_note = ""
    skills = list(profile.programming_languages or []) + list(profile.frameworks or []) + list(profile.skills or [])
    if skills:
        skill_note = f" working across {', '.join(skills[:2])}"

    body = (
        f"Hi {first_name},\n\n"
        f"Wanted to share a quick, polite bump on my note from {sent_date_label} about {company}. "
        f"I understand things move quickly for a {founder.role.lower() or 'founder'}, so no pressure at all.\n\n"
        f"If exploring an early-career builder{skill_note} could ever be helpful for upcoming work at {company}, "
        f"I'd appreciate a brief reply whenever timing makes sense.\n\n"
        f"Best regards,\n"
        f"{profile.full_name or sender_first}"
    )

    explanation = (
        f"Follow-up draft referencing your submitted pitch ('{clean_orig_subject}') sent {sent_date_label} "
        f"to {founder.full_name} ({company}). Requires explicit user approval before sending."
    )
    facts = [
        f"Founder: {founder.full_name} ({founder.role})",
        f"Startup: {company}",
        f"Initial email subject: {clean_orig_subject}",
    ]
    return subject, body, explanation, facts


def generate_followup_draft(
    db: Session,
    *,
    parent_draft: EmailDraft,
    settings: Optional[Settings] = None,
) -> EmailDraft:
    """Generate a single non-duplicative follow-up draft in 'needs_review' status."""
    if parent_draft.is_followup:
        raise FollowUpConflictError(
            "Repeated follow-ups are disabled: cannot generate a follow-up from another follow-up.",
            status_code=400,
        )

    if parent_draft.status not in {"submitted", "follow_up_due"}:
        raise FollowUpConflictError(
            f"Follow-ups can only be generated after the initial pitch has been submitted (current status: '{parent_draft.status}').",
            status_code=400,
        )

    if parent_draft.followup_status == "canceled":
        raise FollowUpConflictError(
            "Follow-up suggestion was canceled by the user.",
            status_code=409,
        )

    if parent_draft.followup_status == "sent":
        raise FollowUpConflictError(
            "A follow-up email has already been submitted for this founder pitch.",
            status_code=409,
        )

    existing_child = db.scalar(
        select(EmailDraft).where(
            EmailDraft.parent_draft_id == parent_draft.id,
            EmailDraft.status != "archived",
        )
    )
    if existing_child is not None:
        raise FollowUpConflictError(
            "A follow-up draft already exists for this pitch. Repeated follow-up drafts are prevented.",
            status_code=409,
        )

    profile = db.get(Profile, parent_draft.profile_id)
    founder = db.scalar(
        select(Founder)
        .options(selectinload(Founder.startup))
        .where(Founder.id == parent_draft.founder_id)
    )
    if profile is None or founder is None:
        raise FollowUpConflictError(
            "Profile or founder for this draft could not be loaded.", status_code=404
        )

    subject, body, explanation, facts = _build_grounded_followup_text(
        profile=profile,
        founder=founder,
        parent_draft=parent_draft,
    )
    now = datetime.now(timezone.utc)

    followup_draft = EmailDraft(
        profile_id=parent_draft.profile_id,
        founder_id=parent_draft.founder_id,
        subject=subject,
        body=body,
        tone="Concise Founder Note",
        generation_method="template_fallback",
        personalisation_explanation=explanation,
        facts_referenced=facts,
        word_count=count_words(body),
        status="needs_review",
        approved_at=None,
        is_followup=True,
        parent_draft_id=parent_draft.id,
        followup_status="none",
        last_activity_at=now,
    )
    db.add(followup_draft)
    db.flush()

    parent_draft.followup_status = "draft_created"
    parent_draft.last_activity_at = now
    db.add(
        OutreachEvent(
            draft_id=parent_draft.id,
            event_type="followup_draft_created",
            delivery_mode="automation",
            notes=f"Generated follow-up draft #{followup_draft.id} (Needs review; not auto-sent).",
            event_timestamp=now,
        )
    )
    db.add(
        OutreachEvent(
            draft_id=followup_draft.id,
            event_type="draft_created",
            delivery_mode="automation",
            notes=f"Follow-up draft for pitch #{parent_draft.id} — requires explicit user approval before sending.",
            event_timestamp=now,
        )
    )
    db.commit()
    db.refresh(followup_draft)
    return followup_draft


def cancel_suggested_followup(db: Session, *, parent_draft: EmailDraft) -> EmailDraft:
    """Cancel a suggested follow-up so PitchCraft will not prompt or generate follow-ups again."""
    now = datetime.now(timezone.utc)
    parent_draft.followup_status = "canceled"
    parent_draft.suggested_followup_at = None
    parent_draft.last_activity_at = now
    db.add(
        OutreachEvent(
            draft_id=parent_draft.id,
            event_type="followup_canceled",
            delivery_mode="manual",
            notes="User dismissed/canceled suggested follow-up.",
            event_timestamp=now,
        )
    )
    db.commit()
    db.refresh(parent_draft)
    return parent_draft
