"""Pydantic schemas for Indian startups and provenance validation."""

from datetime import datetime
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.utils.validation import validate_http_url

ProvenanceLevel = Literal["verified", "publicly_listed", "unverified", "missing"]


class StartupFounderCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    role: str = Field(min_length=2, max_length=150)
    linkedin_url: Optional[str] = Field(default=None, max_length=500)
    education: List[str] = Field(default_factory=list)
    experience: List[str] = Field(default_factory=list)
    biography: str = Field(default="", max_length=4000)
    email: Optional[str] = Field(default=None, max_length=255)
    email_status: str = Field(default="missing", max_length=80)
    source_url: Optional[str] = Field(default=None, max_length=500)
    provenance_status: ProvenanceLevel = Field(default="publicly_listed")
    field_provenance: Dict[str, ProvenanceLevel] = Field(default_factory=dict)

    @field_validator("linkedin_url", "source_url")
    @classmethod
    def check_urls(cls, value: Optional[str]) -> Optional[str]:
        return validate_http_url(value)


class StartupCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    website: Optional[str] = Field(default=None, max_length=500)
    industry: str = Field(min_length=2, max_length=120)
    headquarters: str = Field(min_length=2, max_length=120)
    description: str = Field(min_length=10, max_length=5000)
    stage: str = Field(default="Undisclosed", min_length=2, max_length=80)
    source_url: Optional[str] = Field(default=None, max_length=500)
    date_researched: str = Field(default="", max_length=32)
    provenance_status: ProvenanceLevel = Field(default="publicly_listed")
    is_demo: bool = Field(default=True)
    check_robots: bool = Field(default=False)
    founders: List[StartupFounderCreate] = Field(default_factory=list)

    @field_validator("website", "source_url")
    @classmethod
    def check_urls(cls, value: Optional[str]) -> Optional[str]:
        return validate_http_url(value)


class StartupSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    website: Optional[str] = None
    industry: str
    headquarters: str
    description: str
    stage: str
    source_url: Optional[str] = None
    date_researched: str
    provenance_status: str
    is_demo: bool
    created_at: datetime


class FounderBriefOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    role: str
    linkedin_url: Optional[str] = None
    email: Optional[str] = None
    email_status: str
    provenance_status: str
    source_url: Optional[str] = None
    is_demo: bool


class StartupOut(StartupSummaryOut):
    founder_count: int = 0
    founders: List[FounderBriefOut] = Field(default_factory=list)
