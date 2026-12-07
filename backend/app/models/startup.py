"""SQLAlchemy ORM model for curated Indian startups."""

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Startup(Base):
    """Startup company record with explicit provenance and research date."""

    __tablename__ = "startups"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    website: Mapped[str | None] = mapped_column(String(500), nullable=True)
    industry: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    headquarters: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    stage: Mapped[str] = mapped_column(String(80), nullable=False, default="Undisclosed")
    source_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    date_researched: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    provenance_status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="publicly_listed", index=True
    )
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    founders = relationship("Founder", back_populates="startup", cascade="all, delete-orphan")
