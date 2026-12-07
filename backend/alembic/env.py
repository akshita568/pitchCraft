"""Alembic migration environment configured from PitchCraft application settings."""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool

from app.config import Settings
from app.database import Base, build_engine
import app.models  # noqa: F401

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def get_database_url() -> str:
    """Resolve fresh database URL from PitchCraft settings (environment overrides alembic.ini)."""
    return Settings().database_url


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode without opening a DB connection."""
    url = get_database_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        render_as_batch=url.startswith("sqlite"),
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode against SQLite or PostgreSQL."""
    settings = Settings()
    settings.ensure_sqlite_dir()
    url = settings.database_url
    connectable = build_engine(url, db_settings=settings) if not url.startswith("sqlite") else (
        __import__("sqlalchemy").create_engine(url, poolclass=pool.NullPool)
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            render_as_batch=url.startswith("sqlite"),
        )

        with context.begin_transaction():
            context.run_migrations()

    connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
