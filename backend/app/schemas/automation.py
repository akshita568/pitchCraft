"""Pydantic schemas for outreach automation settings and background jobs."""

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class AutomationSettingsUpdate(BaseModel):
    profile_id: Optional[int] = Field(default=None, gt=0)
    discovery_enabled: bool = True
    preferred_industries: List[str] = Field(default_factory=list)
    preferred_locations: List[str] = Field(default_factory=list)
    startup_stages: List[str] = Field(default_factory=list)
    keywords: List[str] = Field(default_factory=list)
    min_match_score: float = Field(default=55.0, ge=0.0, le=100.0)
    max_founders_per_job: int = Field(default=10, ge=1, le=50)
    contact_enrichment_enabled: bool = True
    auto_draft_enabled: bool = True
    auto_followup_suggestions_enabled: bool = True
    suggested_followup_days: int = Field(default=4, ge=1, le=30)


class AutomationSettingsOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    profile_id: Optional[int] = None
    discovery_enabled: bool
    preferred_industries: List[str] = Field(default_factory=list)
    preferred_locations: List[str] = Field(default_factory=list)
    startup_stages: List[str] = Field(default_factory=list)
    keywords: List[str] = Field(default_factory=list)
    min_match_score: float
    max_founders_per_job: int
    contact_enrichment_enabled: bool
    auto_draft_enabled: bool
    auto_followup_suggestions_enabled: bool
    suggested_followup_days: int
    updated_at: datetime


class AutomationJobCreateRequest(BaseModel):
    profile_id: Optional[int] = Field(default=None, gt=0)
    discovery_enabled: Optional[bool] = None
    industries: Optional[List[str]] = None
    locations: Optional[List[str]] = None
    stages: Optional[List[str]] = None
    keywords: Optional[List[str]] = None
    min_match_score: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    max_founders_per_job: Optional[int] = Field(default=None, ge=1, le=50)
    contact_enrichment_enabled: Optional[bool] = None
    auto_draft_enabled: Optional[bool] = None


class AutomationJobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    profile_id: int
    status: str
    progress_percent: int
    current_step: str
    search_criteria: Dict[str, Any] = Field(default_factory=dict)
    founders_discovered: int
    founders_matched: int
    contacts_found: int
    drafts_generated: int
    failed_tasks_count: int
    failed_tasks: List[Dict[str, Any]] = Field(default_factory=list)
    transparency_log: Dict[str, Any] = Field(default_factory=dict)
    error_message: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
