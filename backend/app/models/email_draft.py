"""SQLAlchemy ORM model for generated and edited cold email drafts."""

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class EmailDraft(Base):
    """Cold email draft generated for a founder and tracked through outreach."""

    __tablename__ = "email_drafts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    profile_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    founder_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("founders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    subject: Mapped[str] = mapped_column(String(300), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    tone: Mapped[str] = mapped_column(String(80), nullable=False, default="Concise Founder Note")
    generation_method: Mapped[str] = mapped_column(String(80), nullable=False, default="template_fallback")
    personalisation_explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    facts_referenced: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    word_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="draft", index=True)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    test_sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    test_delivery_mode: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    test_recipient_used: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    last_smtp_result: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    send_idempotency_key: Mapped[Optional[str]] = mapped_column(
        String(128), nullable=True, unique=True, index=True
    )
    provider_used: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    provider_message_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    sender_email_used: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    recipient_email_used: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    recipient_source_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    submitted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_send_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    send_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_followup: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    parent_draft_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("email_drafts.id", ondelete="SET NULL"), nullable=True, index=True
    )
    suggested_followup_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    followup_status: Mapped[str] = mapped_column(String(40), nullable=False, default="none")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )
    last_activity_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    profile = relationship("Profile", back_populates="email_drafts")
    founder = relationship("Founder", back_populates="email_drafts")
    outreach_events = relationship("OutreachEvent", back_populates="draft", cascade="all, delete-orphan")
