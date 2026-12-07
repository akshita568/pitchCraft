"""Pydantic schemas for outreach tracking records, timeline events, and dashboard stats."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.utils.validation import is_valid_email


class OutreachEventCreate(BaseModel):
    draft_id: int = Field(gt=0)
    event_type: str = Field(min_length=2, max_length=80)
    recipient_email: Optional[str] = Field(default=None, max_length=255)
    notes: Optional[str] = Field(default=None, max_length=2000)

    @field_validator("recipient_email")
    @classmethod
    def check_optional_email(cls, value: Optional[str]) -> Optional[str]:
        if value is None or not value.strip():
            return None
        cleaned = value.strip().lower()
        if not is_valid_email(cleaned):
            raise ValueError("Invalid email format for recipient_email.")
        return cleaned


class OutreachEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    draft_id: int
    event_type: str
    recipient_email: Optional[str] = None
    delivery_mode: Optional[str] = None
    provider: Optional[str] = None
    provider_message_id: Optional[str] = None
    smtp_result: Optional[str] = None
    notes: Optional[str] = None
    event_timestamp: datetime
    draft_subject: Optional[str] = None
    founder_name: Optional[str] = None
    startup_name: Optional[str] = None
    draft_status: Optional[str] = None


class OutreachRecordUpdate(BaseModel):
    email_status: Optional[str] = Field(default=None, min_length=2, max_length=50)
    notes: Optional[str] = Field(default=None, max_length=4000)


class BulkOutreachStatusRequest(BaseModel):
    draft_ids: List[int] = Field(min_length=1, max_length=100)
    email_status: str = Field(min_length=2, max_length=50)


class BulkOutreachStatusResponse(BaseModel):
    updated_count: int
    draft_ids: List[int]
    email_status: str


class OutreachNoteCreate(BaseModel):
    note: str = Field(min_length=1, max_length=4000)


class OutreachRecordOut(BaseModel):
    id: int
    draft_id: int
    founder_id: int
    founder_name: str
    founder_role: str
    startup_id: int
    company_name: str
    startup_industry: str
    email_subject: str
    email_status: str
    date_created: datetime
    date_test_sent: Optional[datetime] = None
    date_submitted: Optional[datetime] = None
    last_activity: datetime
    test_delivery_mode: Optional[str] = None
    test_recipient_used: Optional[str] = None
    provider_used: Optional[str] = None
    provider_message_id: Optional[str] = None
    sender_email_used: Optional[str] = None
    recipient_email_used: Optional[str] = None
    last_send_error: Optional[str] = None
    last_smtp_result: Optional[str] = None
    is_followup: bool = False
    parent_draft_id: Optional[int] = None
    suggested_followup_at: Optional[datetime] = None
    followup_status: str = "none"
    notes: str
    timeline: List[OutreachEventOut] = Field(default_factory=list)


class DashboardStatsOut(BaseModel):
    profiles_count: int
    startups_count: int
    founders_count: int
    shortlisted_count: int = 0
    matches_count: int
    strong_matches_count: int
    drafts_count: int
    ready_for_review_count: int = 0
    needs_review_count: int = 0
    approved_count: int = 0
    submitted_count: int = 0
    failed_count: int = 0
    follow_up_due_count: int = 0
    test_emails_sent_count: int
    simulated_tests_count: int = 0
    replied_count: int = 0
    meetings_scheduled_count: int = 0
    archived_count: int = 0
    outreach_events_count: int
    demo_records_present: bool
