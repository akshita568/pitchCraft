"""Export Pydantic schemas."""

from app.schemas.common import HealthResponse, RuntimeConfigStatus
from app.schemas.email import (
    EmailDraftOut,
    EmailDraftUpdate,
    EmailGenerateRequest,
    TestEmailSendRequest,
    TestEmailSendResponse,
)
from app.schemas.founder import (
    FounderDetailOut,
    FounderOut,
    FounderSourceOut,
    MatchGenerateRequest,
    MatchResultOut,
)
from app.schemas.outreach import DashboardStatsOut, OutreachEventCreate, OutreachEventOut
from app.schemas.profile import ProfileCreate, ProfileOut, ProfileUpdate, ResumeUploadResponse
from app.schemas.startup import StartupCreate, StartupOut, StartupSummaryOut

__all__ = [
    "HealthResponse",
    "RuntimeConfigStatus",
    "ProfileCreate",
    "ProfileUpdate",
    "ProfileOut",
    "ResumeUploadResponse",
    "StartupCreate",
    "StartupOut",
    "StartupSummaryOut",
    "FounderOut",
    "FounderDetailOut",
    "FounderSourceOut",
    "MatchGenerateRequest",
    "MatchResultOut",
    "EmailGenerateRequest",
    "EmailDraftUpdate",
    "EmailDraftOut",
    "TestEmailSendRequest",
    "TestEmailSendResponse",
    "OutreachEventCreate",
    "OutreachEventOut",
    "DashboardStatsOut",
]
