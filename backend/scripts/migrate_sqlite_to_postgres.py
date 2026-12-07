"""Non-destructive migration utility to copy PitchCraft data from SQLite to PostgreSQL.

This script opens the source SQLite database in read-only mode (never modifying or deleting
local development data) and idempotently copies all tables into the target PostgreSQL
database while normalizing legacy NULL JSON lists and syncing PostgreSQL ID sequences.

Usage:
    python scripts/migrate_sqlite_to_postgres.py --postgres-url postgresql+psycopg://...
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Any, Iterable

from sqlalchemy import MetaData, create_engine, func, select, text
from sqlalchemy.engine import Engine

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import BACKEND_DIR as CFG_BACKEND_DIR  # noqa: E402
from app.database import Base, init_db  # noqa: E402
import app.models  # noqa: F401,E402

TABLE_COPY_ORDER = [
    "users",
    "startups",
    "founders",
    "profiles",
    "founder_sources",
    "founder_shortlists",
    "founder_notes",
    "founder_contacts",
    "contact_verification_records",
    "connected_email_accounts",
    "automation_settings",
    "matches",
    "email_drafts",
    "outreach_events",
    "automation_jobs",
]

PROFILE_LIST_COLUMNS = {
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
}


def _normalize_postgres_url(raw_url: str) -> str:
    cleaned = raw_url.strip()
    if cleaned.startswith("postgres://"):
        return "postgresql+psycopg://" + cleaned[len("postgres://") :]
    if cleaned.startswith("postgresql://"):
        return "postgresql+psycopg://" + cleaned[len("postgresql://") :]
    return cleaned


def _normalize_row(table_name: str, row_dict: dict[str, Any]) -> dict[str, Any]:
    cleaned = dict(row_dict)
    if table_name == "profiles":
        for col in PROFILE_LIST_COLUMNS:
            if col in cleaned and cleaned[col] is None:
                cleaned[col] = []
        for col in (
            "full_name",
            "email",
            "phone",
            "university",
            "degree",
            "graduation_year",
            "career_goals",
        ):
            if col in cleaned and cleaned[col] is None:
                cleaned[col] = ""
    if table_name == "founders":
        for col in ("education", "experience", "achievements"):
            if col in cleaned and cleaned[col] is None:
                cleaned[col] = []
        if "field_provenance" in cleaned and cleaned["field_provenance"] is None:
            cleaned["field_provenance"] = {}
        if "biography" in cleaned and cleaned["biography"] is None:
            cleaned["biography"] = ""
    return cleaned


def copy_sqlite_to_postgres(
    sqlite_path: Path,
    postgres_url: str,
    *,
    ensure_target_schema: bool = False,
) -> dict[str, int]:
    """Copy existing PitchCraft rows from SQLite into an empty/target PostgreSQL DB safely."""
    if not sqlite_path.exists():
        raise FileNotFoundError(f"Source SQLite database not found: {sqlite_path}")

    src_engine = create_engine(f"sqlite:///{sqlite_path.as_posix()}", future=True)
    dst_engine = create_engine(_normalize_postgres_url(postgres_url), pool_pre_ping=True, future=True)

    try:
        if ensure_target_schema:
            init_db(dst_engine)

        src_meta = MetaData()
        src_meta.reflect(bind=src_engine)
        dst_meta = Base.metadata

        copied_counts: dict[str, int] = {}

        with src_engine.connect() as src_conn, dst_engine.begin() as dst_conn:
            for table_name in TABLE_COPY_ORDER:
                if table_name not in src_meta.tables or table_name not in dst_meta.tables:
                    continue

                src_table = src_meta.tables[table_name]
                dst_table = dst_meta.tables[table_name]

                existing_target = dst_conn.execute(select(func.count()).select_from(dst_table)).scalar_one()
                if existing_target > 0:
                    raise RuntimeError(
                        f"Target table '{table_name}' already contains {existing_target} rows. "
                        "Refusing to overwrite existing target records."
                    )

                dst_cols = {c.name for c in dst_table.columns}
                rows: Iterable[Any] = src_conn.execute(select(src_table)).mappings().all()
                payload = [
                    _normalize_row(
                        table_name,
                        {k: v for k, v in dict(row).items() if k in dst_cols},
                    )
                    for row in rows
                ]

                if payload:
                    # Insert parent-referencing drafts cleanly before child follow-up drafts
                    if table_name == "email_drafts":
                        payload.sort(key=lambda r: (0 if r.get("parent_draft_id") is None else 1, r.get("id", 0)))
                    dst_conn.execute(dst_table.insert(), payload)

                if dst_engine.dialect.name == "postgresql" and "id" in dst_cols:
                    max_id = dst_conn.execute(select(func.max(dst_table.c.id))).scalar_one() or 0
                    if max_id > 0:
                        dst_conn.execute(
                            text(
                                f"SELECT setval(pg_get_serial_sequence('{table_name}', 'id'), :max_id, true)"
                            ),
                            {"max_id": int(max_id)},
                        )

                copied_counts[table_name] = len(payload)

        return copied_counts
    finally:
        src_engine.dispose()
        dst_engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description="Copy PitchCraft SQLite data safely to PostgreSQL.")
    parser.add_argument(
        "--sqlite-path",
        type=Path,
        default=CFG_BACKEND_DIR / "data" / "launchreach.db",
        help="Path to the source SQLite database (read-only).",
    )
    parser.add_argument(
        "--postgres-url",
        required=True,
        help="Target PostgreSQL SQLAlchemy URL (postgresql+psycopg://...).",
    )
    parser.add_argument(
        "--init-schema",
        action="store_true",
        help="Initialize schema on target DB if Alembic migrations have not been run yet.",
    )
    args = parser.parse_args()

    counts = copy_sqlite_to_postgres(
        args.sqlite_path,
        args.postgres_url,
        ensure_target_schema=args.init_schema,
    )
    print("Migration completed cleanly (source SQLite unchanged):")
    for table_name, count in counts.items():
        print(f"  {table_name}: {count} rows")


if __name__ == "__main__":
    main()
