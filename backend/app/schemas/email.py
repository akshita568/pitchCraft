"""Pydantic schemas for cold email generation, editing, and test sending."""

from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.founder import FounderOut
from app.utils.validation import is_valid_email

DraftStatusLiteral = Literal[
    "draft",
    "needs_review",
    "ready_for_review",
    "reviewed",
    "approved",
    "sending",
    "submitted",
    "failed",
    "test_sent",
    "sent",
    "replied",
    "meeting_scheduled",
    "follow_up_due",
    "archived",
]
EmailToneLiteral = Literal["Concise Founder Note", "Project Hook", "Product Feedback"]


class EmailGenerateRequest(BaseModel):
    profile_id: int = Field(gt=0)
    founder_id: int = Field(gt=0)
    tone: EmailToneLiteral = Field(default="Concise Founder Note")
    prefer_ollama: bool = Field(default=True)


class EmailRegenerateRequest(BaseModel):
    tone: Optional[EmailToneLiteral] = None
    prefer_ollama: bool = Field(default=True)


class EmailDraftUpdate(BaseModel):
    subject: Optional[str] = Field(default=None, min_length=3, max_length=300)
    body: Optional[str] = Field(default=None, min_length=10, max_length=10000)
    tone: Optional[EmailToneLiteral] = None
    status: Optional[DraftStatusLiteral] = None
    notes: Optional[str] = Field(default=None, max_length=4000)


class EmailDraftOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    profile_id: int
    founder_id: int
    subject: str
    body: str
    tone: str = "Concise Founder Note"
    generation_method: str
    personalisation_explanation: str = ""
    facts_referenced: List[str] = Field(default_factory=list)
    word_count: int = 0
    status: str
    notes: str = ""
    test_sent_at: Optional[datetime] = None
    test_delivery_mode: Optional[str] = None
    test_recipient_used: Optional[str] = None
    last_smtp_result: Optional[str] = None
    approved_at: Optional[datetime] = None
    provider_used: Optional[str] = None
    provider_message_id: Optional[str] = None
    sender_email_used: Optional[str] = None
    recipient_email_used: Optional[str] = None
    recipient_source_url: Optional[str] = None
    submitted_at: Optional[datetime] = None
    last_send_error: Optional[str] = None
    send_attempts: int = 0
    is_followup: bool = False
    parent_draft_id: Optional[int] = None
    suggested_followup_at: Optional[datetime] = None
    followup_status: str = "none"
    created_at: datetime
    updated_at: datetime
    last_activity_at: Optional[datetime] = None
    match_score: Optional[float] = None
    match_reasons: List[str] = Field(default_factory=list)
    commonalities_used: List[str] = Field(default_factory=list)
    founder: Optional[FounderOut] = None


class TestEmailSendRequest(BaseModel):
    """Test-send request body; never permits overriding backend TEST_RECIPIENT_EMAIL."""

    model_config = ConfigDict(extra="forbid")

    recipient_email: Optional[str] = Field(default=None, max_length=255)

    @field_validator("recipient_email")
    @classmethod
    def check_email(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip().lower()
        if not cleaned or not is_valid_email(cleaned):
            raise ValueError("Invalid recipient email address.")
        return cleaned


class TestEmailSendResponse(BaseModel):
    draft_id: int
    recipient_email: str
    smtp_host: str
    delivery_mode: Literal["smtp", "simulated"]
    status: Literal["sent", "simulated"]
    smtp_result: str
    draft_status: str
    message: str
    sent_at: datetime


class EmailApproveRequest(BaseModel):
    confirm_approve: bool = Field(default=True)


class RealEmailSendRequest(BaseModel):
    """Explicit final send confirmation payload; server enforces verified founder email & active OAuth."""

    model_config = ConfigDict(extra="forbid")

    confirm_send: bool = Field(default=False)
    recipient_email: Optional[str] = Field(default=None, max_length=255)
    confirm_ambiguous_retry: bool = Field(default=False)

    @field_validator("recipient_email")
    @classmethod
    def check_optional_recipient(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip().lower()
        if not cleaned or not is_valid_email(cleaned):
            raise ValueError("Invalid recipient email address.")
        return cleaned


class RealEmailSendResponse(BaseModel):
    draft_id: int
    provider: str
    provider_message_id: str
    sender_email: str
    recipient_email: str
    recipient_source_url: Optional[str] = None
    draft_status: str
    submitted_at: datetime
    message: str
