"""SQLAlchemy database engine, session management, and schema initialization."""

from collections.abc import Generator
from pathlib import Path
import re

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

ALLOWED_MIGRATION_TABLES = {
    "profiles",
    "startups",
    "founders",
    "founder_sources",
    "founder_contacts",
    "contact_verification_records",
    "connected_email_accounts",
    "automation_settings",
    "automation_jobs",
    "email_drafts",
    "outreach_events",
}
SAFE_IDENTIFIER_RE = re.compile(r"^[a-z_][a-z0-9_]*$")


class Base(DeclarativeBase):
    """Base declarative class for all LaunchReach SQLAlchemy ORM models."""


def build_engine(database_url: str, db_settings=None):
    """Create a SQLAlchemy engine configured for SQLite (local/tests) or pooled PostgreSQL (production)."""
    cfg = db_settings or get_settings()
    if database_url.startswith("sqlite"):
        db_engine = create_engine(
            database_url,
            connect_args={"check_same_thread": False},
            future=True,
        )

        @event.listens_for(db_engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA busy_timeout=5000")
            cursor.close()

        return db_engine

    return create_engine(
        database_url,
        pool_pre_ping=True,
        pool_size=cfg.db_pool_size,
        max_overflow=cfg.db_max_overflow,
        pool_recycle=cfg.db_pool_recycle,
        future=True,
    )


settings = get_settings()
engine = build_engine(settings.database_url)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)


def _add_missing_columns(target_engine, table_name: str, desired_columns: dict[str, str]) -> None:
    if table_name not in ALLOWED_MIGRATION_TABLES or not SAFE_IDENTIFIER_RE.fullmatch(table_name):
        raise ValueError(f"Refusing schema migration on non-allowlisted table '{table_name}'.")
    with target_engine.begin() as conn:
        rows = conn.execute(text(f"PRAGMA table_info({table_name})")).fetchall()
        existing = {row[1] for row in rows}
        for col_name, col_def in desired_columns.items():
            if not SAFE_IDENTIFIER_RE.fullmatch(col_name):
                raise ValueError(f"Unsafe column identifier '{col_name}'.")
            if col_name not in existing:
                conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_def}"))


def _ensure_sqlite_migrations(target_engine) -> None:
    """Safely add newly introduced columns to existing SQLite tables."""
    if not str(target_engine.url).startswith("sqlite"):
        return

    _add_missing_columns(
        target_engine,
        "profiles",
        {
            "email": "VARCHAR(255) NOT NULL DEFAULT ''",
            "phone": "VARCHAR(50) NOT NULL DEFAULT ''",
            "university": "VARCHAR(255) NOT NULL DEFAULT ''",
            "degree": "VARCHAR(150) NOT NULL DEFAULT ''",
            "graduation_year": "VARCHAR(20) NOT NULL DEFAULT ''",
            "programming_languages": "JSON NOT NULL DEFAULT '[]'",
            "frameworks": "JSON NOT NULL DEFAULT '[]'",
            "tools": "JSON NOT NULL DEFAULT '[]'",
            "internships": "JSON NOT NULL DEFAULT '[]'",
            "extracurriculars": "JSON NOT NULL DEFAULT '[]'",
            "flagged_fields": "JSON NOT NULL DEFAULT '[]'",
        },
    )
    _add_missing_columns(
        target_engine,
        "startups",
        {
            "date_researched": "VARCHAR(32) NOT NULL DEFAULT ''",
            "provenance_status": "VARCHAR(40) NOT NULL DEFAULT 'publicly_listed'",
        },
    )
    _add_missing_columns(
        target_engine,
        "founders",
        {
            "achievements": "JSON NOT NULL DEFAULT '[]'",
            "provenance_status": "VARCHAR(40) NOT NULL DEFAULT 'publicly_listed'",
            "field_provenance": "JSON NOT NULL DEFAULT '{}'",
        },
    )
    _add_missing_columns(
        target_engine,
        "founder_sources",
        {
            "provenance_status": "VARCHAR(40) NOT NULL DEFAULT 'publicly_listed'",
        },
    )
    _add_missing_columns(
        target_engine,
        "email_drafts",
        {
            "tone": "VARCHAR(80) NOT NULL DEFAULT 'Concise Founder Note'",
            "personalisation_explanation": "TEXT NOT NULL DEFAULT ''",
            "facts_referenced": "JSON NOT NULL DEFAULT '[]'",
            "word_count": "INTEGER NOT NULL DEFAULT 0",
            "notes": "TEXT NOT NULL DEFAULT ''",
            "test_sent_at": "DATETIME",
            "test_delivery_mode": "VARCHAR(40)",
            "test_recipient_used": "VARCHAR(255)",
            "last_smtp_result": "TEXT",
            "last_activity_at": "DATETIME NOT NULL DEFAULT '2026-01-01 00:00:00'",
            "approved_at": "DATETIME",
            "send_idempotency_key": "VARCHAR(128)",
            "provider_used": "VARCHAR(40)",
            "provider_message_id": "VARCHAR(255)",
            "sender_email_used": "VARCHAR(255)",
            "recipient_email_used": "VARCHAR(255)",
            "recipient_source_url": "VARCHAR(500)",
            "submitted_at": "DATETIME",
            "last_send_error": "TEXT",
            "send_attempts": "INTEGER NOT NULL DEFAULT 0",
            "is_followup": "BOOLEAN NOT NULL DEFAULT 0",
            "parent_draft_id": "INTEGER",
            "suggested_followup_at": "DATETIME",
            "followup_status": "VARCHAR(40) NOT NULL DEFAULT 'none'",
        },
    )
    _add_missing_columns(
        target_engine,
        "outreach_events",
        {
            "delivery_mode": "VARCHAR(40)",
            "provider": "VARCHAR(40)",
            "provider_message_id": "VARCHAR(255)",
            "idempotency_key": "VARCHAR(128)",
            "smtp_result": "TEXT",
        },
    )
    with target_engine.begin() as conn:
        conn.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS ix_email_drafts_send_idempotency_key "
                "ON email_drafts (send_idempotency_key)"
            )
        )
    _add_missing_columns(
        target_engine,
        "founder_contacts",
        {
            "verification_notes": "TEXT NOT NULL DEFAULT ''",
            "is_primary": "BOOLEAN NOT NULL DEFAULT 1",
        },
    )
    _add_missing_columns(
        target_engine,
        "contact_verification_records",
        {
            "mx_hosts": "JSON NOT NULL DEFAULT '[]'",
            "provider_name": "VARCHAR(80)",
        },
    )

    # Idempotently repair legacy SQL NULL or JSON 'null' values in profiles without touching valid data
    profile_list_cols = (
        "education",
        "skills",
        "programming_languages",
        "frameworks",
        "tools",
        "experience",
        "internships",
        "projects",
        "extracurriculars",
        "interests",
        "flagged_fields",
    )
    profile_str_cols = (
        "full_name",
        "email",
        "phone",
        "university",
        "degree",
        "graduation_year",
        "career_goals",
    )
    with target_engine.begin() as conn:
        for col in profile_list_cols:
            conn.execute(
                text(
                    f"UPDATE profiles SET {col} = '[]' "
                    f"WHERE {col} IS NULL OR TRIM(CAST({col} AS TEXT)) IN ('', 'null', 'NULL')"
                )
            )
        for col in profile_str_cols:
            conn.execute(text(f"UPDATE profiles SET {col} = '' WHERE {col} IS NULL"))


def init_db(target_engine=None) -> None:
    """Import all models and initialize/upgrade database schema reliably."""
    import app.models  # noqa: F401

    chosen = target_engine or engine
    if str(chosen.url).startswith("sqlite"):
        db_file = chosen.url.database
        if db_file and db_file != ":memory:":
            Path(db_file).parent.mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(bind=chosen)
    _ensure_sqlite_migrations(chosen)


def get_db() -> Generator[Session, None, None]:
    """Yield a SQLAlchemy session per FastAPI request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
