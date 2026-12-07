"""SQLAlchemy ORM models for outreach automation settings and background discovery jobs."""

from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class AutomationSettings(Base):
    """User-configurable controls governing discovery, matching, enrichment, drafts, and follow-ups."""

    __tablename__ = "automation_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    profile_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True, index=True
    )
    discovery_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    preferred_industries: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    preferred_locations: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    startup_stages: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    keywords: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    min_match_score: Mapped[float] = mapped_column(Float, nullable=False, default=55.0)
    max_founders_per_job: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    contact_enrichment_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    auto_draft_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    auto_followup_suggestions_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True
    )
    suggested_followup_days: Mapped[int] = mapped_column(Integer, nullable=False, default=4)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )


class AutomationJob(Base):
    """Background outreach automation job with progress tracking and full transparency report."""

    __tablename__ = "automation_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    profile_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="queued", index=True)
    progress_percent: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    current_step: Mapped[str] = mapped_column(String(120), nullable=False, default="Queued")
    search_criteria: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    founders_discovered: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    founders_matched: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    contacts_found: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    drafts_generated: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_tasks_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_tasks: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    transparency_log: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    profile = relationship("Profile")
