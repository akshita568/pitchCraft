"""Pydantic schemas for founders, provenance sources, shortlists, notes, and matching."""

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.startup import StartupSummaryOut


class FounderSourceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    founder_id: int
    source_url: Optional[str] = None
    source_type: str
    provenance_status: str
    claim_supported: str
    last_verified_at: datetime


class FounderNoteCreate(BaseModel):
    content: str = Field(min_length=1, max_length=2000)


class FounderNoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    founder_id: int
    content: str
    created_at: datetime


class ShortlistToggleResponse(BaseModel):
    founder_id: int
    is_shortlisted: bool
    shortlisted_at: Optional[datetime] = None


class FounderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    startup_id: int
    full_name: str
    role: str
    linkedin_url: Optional[str] = None
    education: List[Any] = Field(default_factory=list)
    experience: List[Any] = Field(default_factory=list)
    achievements: List[str] = Field(default_factory=list)
    biography: str = ""
    email: Optional[str] = None
    email_status: str = "missing"
    source_url: Optional[str] = None
    provenance_status: str = "publicly_listed"
    field_provenance: Dict[str, str] = Field(default_factory=dict)
    is_demo: bool = False
    is_shortlisted: bool = False
    startup: Optional[StartupSummaryOut] = None

    @field_validator("education", "experience", "achievements", mode="before")
    @classmethod
    def coerce_none_list(cls, value: Any) -> List[Any]:
        if value is None:
            return []
        return list(value)

    @field_validator("field_provenance", mode="before")
    @classmethod
    def coerce_none_dict(cls, value: Any) -> Dict[str, str]:
        if value is None:
            return {}
        return dict(value)

    @field_validator("biography", mode="before")
    @classmethod
    def coerce_none_str(cls, value: Any) -> str:
        return "" if value is None else str(value)


class MatchGenerateRequest(BaseModel):
    profile_id: int = Field(gt=0)
    founder_ids: Optional[List[int]] = None


class MatchResultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    profile_id: int
    founder_id: int
    overall_score: float
    match_category: str = "Moderate"
    skills_score: float
    industry_score: float
    education_score: float
    interests_score: float
    career_fit_score: float
    match_reasons: List[str] = Field(default_factory=list)
    scoring_method: str
    created_at: datetime
    founder: Optional[FounderOut] = None


class ContactVerificationRecordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    contact_id: int
    verification_method: str
    verification_status: str
    confidence_level: float
    details: str
    mx_hosts: List[str] = Field(default_factory=list)
    provider_name: Optional[str] = None
    verified_at: datetime


class FounderContactOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    founder_id: int
    startup_id: int
    email: str
    source_url: Optional[str] = None
    source_type: str
    date_discovered: datetime
    verification_method: str
    verification_timestamp: Optional[datetime] = None
    confidence_level: float
    verification_status: str
    verification_notes: str = ""
    is_primary: bool = True
    verifications: List[ContactVerificationRecordOut] = Field(default_factory=list)


class ProviderOutcomeOut(BaseModel):
    provider_id: str
    provider_name: str
    status: str
    message: str


class ContactDiscoveryResponse(BaseModel):
    founder_id: int
    startup_id: int
    discovered_count: int
    newly_created_count: int
    contacts: List[FounderContactOut] = Field(default_factory=list)
    provider_outcomes: List[ProviderOutcomeOut] = Field(default_factory=list)
    message: str


class FounderDetailOut(FounderOut):
    sources: List[FounderSourceOut] = Field(default_factory=list)
    is_shortlisted: bool = False
    notes: List[FounderNoteOut] = Field(default_factory=list)
    contacts: List[FounderContactOut] = Field(default_factory=list)
    match: Optional[MatchResultOut] = None
