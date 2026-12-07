"""Shared system and health schemas."""

from typing import List, Optional

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """API health check response."""

    status: str
    app_name: str
    version: str
    environment: str
    database_ok: bool


class RuntimeConfigStatus(BaseModel):
    """Non-secret runtime readiness indicators for the frontend UI."""

    app_env: str
    embedding_model_name: str
    ollama_configured: bool
    ollama_reachable: bool
    ollama_model: str
    ollama_error: Optional[str] = None
    smtp_configured: bool
    smtp_host: Optional[str] = None
    smtp_port: int
    test_recipient_email: Optional[str] = None
    verified_test_emails: List[str]
    simulated_mode_active: bool = True
    real_sending_enabled: bool = False
    test_only_enforcement: bool = True
    hunter_configured: bool = False
    custom_enrichment_configured: bool = False
    google_oauth_configured: bool = False
    connected_email_account: Optional[str] = None
    connected_email_provider: Optional[str] = None
    real_send_rate_limit_per_hour: int = 10
