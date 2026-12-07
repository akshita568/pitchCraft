"""SQLAlchemy ORM models for startup founders, source citations, shortlists, and notes."""

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Founder(Base):
    """Startup founder profile with field-level provenance and contact status."""

    __tablename__ = "founders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    startup_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("startups.id", ondelete="CASCADE"), nullable=False, index=True
    )
    full_name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(150), nullable=False)
    linkedin_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    education: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)
    experience: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)
    achievements: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    biography: Mapped[str] = mapped_column(Text, nullable=False, default="")
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    email_status: Mapped[str] = mapped_column(String(80), nullable=False, default="missing")
    source_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    provenance_status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="publicly_listed", index=True
    )
    field_provenance: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False, default=dict)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)

    startup = relationship("Startup", back_populates="founders")
    sources = relationship("FounderSource", back_populates="founder", cascade="all, delete-orphan")
    matches = relationship("Match", back_populates="founder", cascade="all, delete-orphan")
    email_drafts = relationship("EmailDraft", back_populates="founder", cascade="all, delete-orphan")
    shortlist_entries = relationship(
        "FounderShortlist", back_populates="founder", cascade="all, delete-orphan"
    )
    notes = relationship("FounderNote", back_populates="founder", cascade="all, delete-orphan")
    contacts = relationship(
        "FounderContact",
        back_populates="founder",
        cascade="all, delete-orphan",
        order_by="FounderContact.is_primary.desc(), FounderContact.confidence_level.desc()",
    )


class FounderSource(Base):
    """Provenance citation supporting claims about a founder or startup."""

    __tablename__ = "founder_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    founder_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("founders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    source_type: Mapped[str] = mapped_column(String(80), nullable=False, default="public_directory")
    provenance_status: Mapped[str] = mapped_column(String(40), nullable=False, default="publicly_listed")
    claim_supported: Mapped[str] = mapped_column(Text, nullable=False)
    last_verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    founder = relationship("Founder", back_populates="sources")


class FounderShortlist(Base):
    """Saved shortlist bookmark for a founder."""

    __tablename__ = "founder_shortlists"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    founder_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("founders.id", ondelete="CASCADE"), nullable=False, unique=True, index=True
    )
    profile_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    founder = relationship("Founder", back_populates="shortlist_entries")


class FounderNote(Base):
    """User-authored research or outreach note attached to a founder."""

    __tablename__ = "founder_notes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    founder_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("founders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    founder = relationship("Founder", back_populates="notes")
