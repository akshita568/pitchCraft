"""Pydantic schemas for user profiles and PDF resume parsing."""

from datetime import datetime
from typing import Any, List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.utils.validation import is_valid_email


class ProfileBase(BaseModel):
    full_name: str = Field(default="", max_length=200)
    email: str = Field(default="", max_length=255)
    phone: str = Field(default="", max_length=50)
    university: str = Field(default="", max_length=255)
    degree: str = Field(default="", max_length=150)
    graduation_year: str = Field(default="", max_length=20)
    education: List[Any] = Field(default_factory=list)
    skills: List[str] = Field(default_factory=list)
    programming_languages: List[str] = Field(default_factory=list)
    frameworks: List[str] = Field(default_factory=list)
    tools: List[str] = Field(default_factory=list)
    experience: List[Any] = Field(default_factory=list)
    internships: List[Any] = Field(default_factory=list)
    projects: List[Any] = Field(default_factory=list)
    extracurriculars: List[str] = Field(default_factory=list)
    interests: List[str] = Field(default_factory=list)
    career_goals: str = Field(default="", max_length=5000)
    flagged_fields: List[str] = Field(default_factory=list)

    @field_validator(
        "full_name",
        "email",
        "phone",
        "university",
        "degree",
        "graduation_year",
        "career_goals",
        mode="before",
    )
    @classmethod
    def coerce_none_str(cls, value: Any) -> str:
        return "" if value is None else str(value)

    @field_validator(
        "education",
        "skills",
        "programming_languages",
        "frameworks",
        "tools",
        "experience",
        "internships",
        "projects",
        "extracurriculars",
        "interests",
        "flagged_fields",
        mode="before",
    )
    @classmethod
    def coerce_none_list(cls, value: Any) -> Any:
        if value is None:
            return []
        return value

    @field_validator("email")
    @classmethod
    def check_optional_email(cls, value: str) -> str:
        cleaned = value.strip()
        if cleaned and not is_valid_email(cleaned):
            raise ValueError("Invalid email address format.")
        return cleaned


class ProfileCreate(ProfileBase):
    user_id: Optional[int] = None
    user_name: Optional[str] = Field(default=None, max_length=200)
    user_email: Optional[str] = Field(default=None, max_length=255)
    resume_filename: Optional[str] = Field(default=None, max_length=255)
    resume_text: Optional[str] = None


class ProfileUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, max_length=200)
    email: Optional[str] = Field(default=None, max_length=255)
    phone: Optional[str] = Field(default=None, max_length=50)
    university: Optional[str] = Field(default=None, max_length=255)
    degree: Optional[str] = Field(default=None, max_length=150)
    graduation_year: Optional[str] = Field(default=None, max_length=20)
    education: Optional[List[Any]] = None
    skills: Optional[List[str]] = None
    programming_languages: Optional[List[str]] = None
    frameworks: Optional[List[str]] = None
    tools: Optional[List[str]] = None
    experience: Optional[List[Any]] = None
    internships: Optional[List[Any]] = None
    projects: Optional[List[Any]] = None
    extracurriculars: Optional[List[str]] = None
    interests: Optional[List[str]] = None
    career_goals: Optional[str] = Field(default=None, max_length=5000)
    flagged_fields: Optional[List[str]] = None
    resume_filename: Optional[str] = Field(default=None, max_length=255)
    resume_text: Optional[str] = None

    @field_validator("email")
    @classmethod
    def check_optional_email(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        if cleaned and not is_valid_email(cleaned):
            raise ValueError("Invalid email address format.")
        return cleaned


class ProfileOut(ProfileBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: Optional[int] = None
    resume_filename: Optional[str] = None
    resume_text: Optional[str] = None
    updated_at: datetime


class ExtractedProfilePreview(ProfileBase):
    """Structured extraction preview returned before or alongside persistence."""

    resume_filename: str
    resume_text: str


class ResumeUploadResponse(BaseModel):
    profile: Optional[ProfileOut] = None
    extracted: ExtractedProfilePreview
    extracted_char_count: int
    page_count: int
    used_local_llm: bool = False
    flagged_fields: List[str] = Field(default_factory=list)
    parser_notes: List[str] = Field(default_factory=list)
