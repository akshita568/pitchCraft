"""Tests for system health, Swagger docs, dashboard stats, and config redaction."""

from fastapi.testclient import TestClient

from app.config import Settings


def test_health_endpoints_ok(client: TestClient) -> None:
    for path in ("/health", "/api/health"):
        response = client.get(path)
        assert response.status_code == 200
        payload = response.json()
        assert payload["status"] == "ok"
        assert payload["database_ok"] is True
        assert payload["environment"] == "test"


def test_swagger_openapi_docs_available(client: TestClient) -> None:
    docs_resp = client.get("/docs")
    assert docs_resp.status_code == 200
    openapi_resp = client.get("/openapi.json")
    assert openapi_resp.status_code == 200
    paths = openapi_resp.json()["paths"]
    assert "/api/profiles/upload-resume" in paths
    assert "/api/matching/generate" in paths
    assert "/api/emails/generate" in paths
    assert "/api/outreach/events" in paths


def test_config_status_normalizes_allowlist_and_hides_secrets(client: TestClient) -> None:
    response = client.get("/api/config/status")
    assert response.status_code == 200
    payload = response.json()

    assert payload["test_only_enforcement"] is True
    assert payload["verified_test_emails"] == ["verified.user@example.com", "qa@example.com"]
    assert payload["smtp_configured"] is False
    assert payload["ollama_reachable"] is False
    assert "smtp_password" not in payload


def test_dashboard_stats_reflects_seeded_demo_data(client: TestClient) -> None:
    response = client.get("/api/dashboard/stats")
    assert response.status_code == 200
    stats = response.json()
    assert stats["startups_count"] == 6
    assert stats["founders_count"] == 6
    assert stats["demo_records_present"] is True
    assert stats["test_emails_sent_count"] == 0


def test_settings_deduplicates_verified_emails() -> None:
    settings = Settings(verified_test_emails=" A@Example.com , a@example.com, invalid_email, b@test.org ")
    assert settings.verified_test_email_list == ["a@example.com", "b@test.org"]


def test_production_database_url_token_key_and_alembic_migration(tmp_path) -> None:
    from pathlib import Path
    import pytest
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import sessionmaker

    from app.database import init_db
    from app.models.profile import Profile
    from app.models.user import User
    from app.services.token_crypto import decrypt_secret, encrypt_secret
    from scripts.migrate_sqlite_to_postgres import copy_sqlite_to_postgres

    pg_legacy = Settings(database_url="postgres://u:p@db.example:5432/pitchcraft")
    assert pg_legacy.database_url == "postgresql+psycopg://u:p@db.example:5432/pitchcraft"

    pg_std = Settings(database_url="postgresql://u:p@db.example:5432/pitchcraft?sslmode=require")
    assert pg_std.database_url == "postgresql+psycopg://u:p@db.example:5432/pitchcraft?sslmode=require"

    # Production requires explicit OAUTH_TOKEN_ENCRYPTION_KEY rather than writing ephemeral disk keys
    prod_missing_key = Settings(app_env="production", oauth_token_encryption_key="")
    with pytest.raises(RuntimeError):
        encrypt_secret("secret-token", settings=prod_missing_key)

    prod_with_key = Settings(
        app_env="production",
        oauth_token_encryption_key="super-strong-prod-secret-value-at-least-32-chars",
    )
    cipher = encrypt_secret("ya29.test-token", settings=prod_with_key)
    assert cipher and decrypt_secret(cipher, settings=prod_with_key) == "ya29.test-token"

    # Source SQLite DB -> Target Alembic-migrated DB copy test
    src_db = tmp_path / "src.db"
    dst_db = tmp_path / "dst.db"

    src_eng = create_engine(f"sqlite:///{src_db.as_posix()}", connect_args={"check_same_thread": False})
    init_db(src_eng)
    SrcSession = sessionmaker(bind=src_eng, autoflush=False, autocommit=False)
    with SrcSession() as s:
        u = User(name="Prod Candidate", email="prod.candidate@example.com")
        s.add(u)
        s.flush()
        s.add(Profile(user_id=u.id, full_name="Prod Candidate", email="prod.candidate@example.com"))
        s.commit()
    src_eng.dispose()

    backend_root = Path(__file__).resolve().parent.parent
    alembic_cfg = Config(str(backend_root / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_root / "alembic"))

    import os
    old_db_env = os.environ.get("DATABASE_URL")
    try:
        os.environ["DATABASE_URL"] = f"sqlite:///{dst_db.as_posix()}"
        command.upgrade(alembic_cfg, "head")
    finally:
        if old_db_env is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = old_db_env

    copied = copy_sqlite_to_postgres(src_db, f"sqlite:///{dst_db.as_posix()}", ensure_target_schema=False)
    assert copied["users"] == 1
    assert copied["profiles"] == 1

    dst_eng = create_engine(f"sqlite:///{dst_db.as_posix()}", connect_args={"check_same_thread": False})
    DstSession = sessionmaker(bind=dst_eng, autoflush=False, autocommit=False)
    with DstSession() as d:
        prof = d.scalar(select(Profile))
        assert prof is not None
        assert prof.full_name == "Prod Candidate"
        assert prof.internships == []
    dst_eng.dispose()
