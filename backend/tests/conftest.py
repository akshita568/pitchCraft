"""Shared pytest fixtures for LaunchReach backend tests."""

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings, get_settings
from app.database import Base, build_engine, get_db, init_db
from app.main import create_app
from app.services.seed_data import seed_demo_data


@pytest.fixture()
def test_settings(tmp_path: Path) -> Settings:
    """Create isolated settings pointing to a temporary SQLite database."""
    db_file = tmp_path / "test_launchreach.db"
    return Settings(
        app_env="test",
        database_url=f"sqlite:///{db_file.as_posix()}",
        seed_demo_data=True,
        verified_test_emails="verified.user@example.com, QA@example.com",
        ollama_base_url="http://127.0.0.1:19999",
        smtp_host="",
        smtp_from_email="",
    )


@pytest.fixture()
def client(test_settings: Settings) -> Generator[TestClient, None, None]:
    """Yield a FastAPI TestClient wired to an isolated seeded test SQLite DB."""
    engine = build_engine(test_settings.database_url)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
    init_db(engine)

    with TestingSessionLocal() as seed_db:
        seed_demo_data(seed_db)

    def override_get_db() -> Generator[Session, None, None]:
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    def override_get_settings() -> Settings:
        return test_settings

    app = create_app()
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = override_get_settings

    with TestClient(app) as test_client:
        yield test_client

    Base.metadata.drop_all(bind=engine)
    engine.dispose()
