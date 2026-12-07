"""SQLAlchemy ORM models for discovered founder contacts and verification audit records."""

from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


VERIFICATION_STATUSES = (
    "syntax_checked",
    "mx_checked",
    "provider_verified",
    "publicly_listed",
    "unverified",
    "invalid",
)


class FounderContact(Base):
    """Publicly discovered or provider-enriched professional contact with full source provenance."""

    __tablename__ = "founder_contacts"
    __table_args__ = (
        UniqueConstraint("founder_id", "email", name="uq_founder_contact_email"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    founder_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("founders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    startup_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("startups.id", ondelete="CASCADE"), nullable=False, index=True
    )
    email: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    source_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    source_type: Mapped[str] = mapped_column(String(80), nullable=False, default="official_website")
    date_discovered: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    verification_method: Mapped[str] = mapped_column(
        String(80), nullable=False, default="pending"
    )
    verification_timestamp: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    confidence_level: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    verification_status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="unverified", index=True
    )
    verification_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    founder = relationship("Founder", back_populates="contacts")
    startup = relationship("Startup")
    verifications = relationship(
        "ContactVerificationRecord",
        back_populates="contact",
        cascade="all, delete-orphan",
        order_by="ContactVerificationRecord.verified_at.desc()",
    )


class ContactVerificationRecord(Base):
    """Immutable verification attempt record for auditability and source transparency."""

    __tablename__ = "contact_verification_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    contact_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("founder_contacts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    verification_method: Mapped[str] = mapped_column(String(80), nullable=False)
    verification_status: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    confidence_level: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    details: Mapped[str] = mapped_column(Text, nullable=False, default="")
    mx_hosts: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    provider_name: Mapped[str | None] = mapped_column(String(80), nullable=True)
    verified_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    contact = relationship("FounderContact", back_populates="verifications")
