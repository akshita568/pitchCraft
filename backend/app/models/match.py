"""SQLAlchemy ORM model for explainable profile-to-founder matches."""

from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Match(Base):
    """Persisted weighted match score and reasons between a Profile and a Founder."""

    __tablename__ = "matches"
    __table_args__ = (UniqueConstraint("profile_id", "founder_id", name="uq_profile_founder_match"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    profile_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    founder_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("founders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    overall_score: Mapped[float] = mapped_column(Float, nullable=False)
    skills_score: Mapped[float] = mapped_column(Float, nullable=False)
    industry_score: Mapped[float] = mapped_column(Float, nullable=False)
    education_score: Mapped[float] = mapped_column(Float, nullable=False)
    interests_score: Mapped[float] = mapped_column(Float, nullable=False)
    career_fit_score: Mapped[float] = mapped_column(Float, nullable=False)
    match_reasons: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    scoring_method: Mapped[str] = mapped_column(String(80), nullable=False, default="sentence_transformers+weighted")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    profile = relationship("Profile", back_populates="matches")
    founder = relationship("Founder", back_populates="matches")
