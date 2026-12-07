"""SQLAlchemy ORM model for user professional profiles."""

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Profile(Base):
    """User professional background extracted from resume or entered manually."""

    __tablename__ = "profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    full_name: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    email: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    phone: Mapped[str] = mapped_column(String(50), nullable=False, default="")
    university: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    degree: Mapped[str] = mapped_column(String(150), nullable=False, default="")
    graduation_year: Mapped[str] = mapped_column(String(20), nullable=False, default="")
    education: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)
    skills: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    programming_languages: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    frameworks: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    tools: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    experience: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)
    internships: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)
    projects: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)
    extracurriculars: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    interests: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    career_goals: Mapped[str] = mapped_column(Text, nullable=False, default="")
    flagged_fields: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    resume_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    resume_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    user = relationship("User", back_populates="profiles")
    matches = relationship("Match", back_populates="profile", cascade="all, delete-orphan")
    email_drafts = relationship("EmailDraft", back_populates="profile", cascade="all, delete-orphan")
