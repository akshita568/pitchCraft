"""Pydantic schemas for OAuth 2.0 connected email accounts (zero token exposure)."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class ConnectedEmailAccountOut(BaseModel):
    """Non-secret summary of a connected outbound email account."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    provider: str
    email: str
    display_name: str = ""
    scopes: List[str] = Field(default_factory=list)
    status: str
    token_expires_at: Optional[datetime] = None
    last_error: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    revoked_at: Optional[datetime] = None


class OAuthStartResponse(BaseModel):
    provider: str
    authorization_url: str
    scopes: List[str] = Field(default_factory=list)


class OAuthCallbackCodeRequest(BaseModel):
    code: str = Field(min_length=2, max_length=2000)
    state: str = Field(min_length=4, max_length=2000)


class DisconnectAccountRequest(BaseModel):
    revoke_remote: bool = Field(default=True)


class DisconnectAccountResponse(BaseModel):
    account: ConnectedEmailAccountOut
    revoked_remote: bool
    message: str


class EmailAccountStatusResponse(BaseModel):
    google_oauth_configured: bool
    active_account: Optional[ConnectedEmailAccountOut] = None
    accounts: List[ConnectedEmailAccountOut] = Field(default_factory=list)
    rate_limit_per_hour: int
    min_interval_seconds: int
    allowed_verification_statuses: List[str] = Field(default_factory=list)
