"""FastAPI application entrypoint for LaunchReach."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.config import get_settings
from app.database import SessionLocal, init_db
from app.routers import (
    automation,
    dashboard,
    email_accounts,
    emails,
    founders,
    matching,
    outreach,
    profiles,
    startups,
)
from app.services.importer import import_curated_dataset, load_curated_dataset
from app.services.seed_data import seed_demo_data

CURATED_DATASET_PATH = Path(__file__).resolve().parent.parent / "data" / "curated_indian_startups.json"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize SQLite schema and load curated startup dataset (or demo fallback)."""
    settings = get_settings()
    init_db()
    db = SessionLocal()
    try:
        if CURATED_DATASET_PATH.exists():
            dataset = load_curated_dataset(CURATED_DATASET_PATH)
            if dataset.startups:
                import_curated_dataset(db, dataset, replace_demo=True)
        elif settings.seed_demo_data:
            seed_demo_data(db)
    finally:
        db.close()
    yield


def create_app() -> FastAPI:
    """Construct and configure the FastAPI application with Swagger docs."""
    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "LaunchReach SaaS MVP Backend — Profile & PyMuPDF resume extraction, "
            "curated Indian startup & founder directory with provenance tracking, "
            "Sentence Transformer explainable matching, local Ollama cold-email "
            "generation with template fallback, and allowlist-enforced SMTP test sending."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_origin_regex=settings.cors_origin_regex.strip() or None,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization"],
    )

    app.include_router(dashboard.router)
    app.include_router(automation.router)
    app.include_router(email_accounts.router)
    app.include_router(profiles.router)
    app.include_router(startups.router)
    app.include_router(founders.router)
    app.include_router(matching.router)
    app.include_router(emails.router)
    app.include_router(outreach.router)

    @app.exception_handler(SQLAlchemyError)
    async def handle_database_error(_request: Request, _exc: SQLAlchemyError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"detail": "A database error occurred while processing your request. Please retry."},
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_request: Request, _exc: Exception) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "An unexpected server error occurred while processing your request."},
        )

    return app


app = create_app()
