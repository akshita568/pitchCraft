"""Curated startup & founder JSON/CSV dataset validator and SQLite importer."""

import csv
from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.founder import Founder, FounderSource
from app.models.startup import Startup
from app.utils.validation import is_valid_email, validate_http_url

ProvenanceStatus = Literal["verified", "publicly_listed", "unverified", "missing"]


class CuratedSourceRecord(BaseModel):
    source_url: Optional[str] = None
    source_type: str = Field(default="public_directory", max_length=80)
    provenance_status: ProvenanceStatus = "publicly_listed"
    claim_supported: str = Field(min_length=3, max_length=1000)

    @field_validator("source_url")
    @classmethod
    def check_url(cls, value: Optional[str]) -> Optional[str]:
        return validate_http_url(value)


class CuratedFounderRecord(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    role: str = Field(min_length=2, max_length=150)
    linkedin_url: Optional[str] = None
    education: List[str] = Field(default_factory=list)
    experience: List[str] = Field(default_factory=list)
    biography: str = Field(default="", max_length=4000)
    email: Optional[str] = None
    email_status: ProvenanceStatus = "missing"
    email_verification_evidence: Optional[str] = None
    source_url: str
    provenance_status: ProvenanceStatus = "publicly_listed"
    field_provenance: Dict[str, ProvenanceStatus] = Field(default_factory=dict)
    sources: List[CuratedSourceRecord] = Field(default_factory=list)

    @field_validator("linkedin_url", "source_url")
    @classmethod
    def check_urls(cls, value: Optional[str]) -> Optional[str]:
        return validate_http_url(value)

    @field_validator("email")
    @classmethod
    def check_email(cls, value: Optional[str]) -> Optional[str]:
        if value is None or not value.strip():
            return None
        cleaned = value.strip()
        if not is_valid_email(cleaned):
            raise ValueError(f"Invalid email format in curated dataset: {cleaned}")
        return cleaned


class CuratedStartupRecord(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    website: Optional[str] = None
    industry: str = Field(min_length=2, max_length=120)
    headquarters: str = Field(min_length=2, max_length=120)
    description: str = Field(min_length=10, max_length=5000)
    stage: str = Field(default="Undisclosed", min_length=2, max_length=80)
    source_url: str
    date_researched: str = Field(min_length=8, max_length=32)
    provenance_status: ProvenanceStatus = "publicly_listed"
    founders: List[CuratedFounderRecord] = Field(default_factory=list)

    @field_validator("website", "source_url")
    @classmethod
    def check_urls(cls, value: Optional[str]) -> Optional[str]:
        return validate_http_url(value)


class CuratedDataset(BaseModel):
    dataset_version: str = "1.0"
    researched_at: str = ""
    startups: List[CuratedStartupRecord] = Field(default_factory=list)


@dataclass
class ImportSummary:
    startups_created: int
    startups_updated: int
    founders_created: int
    founders_updated: int
    sources_written: int
    demo_startups_removed: int


def _load_curated_from_csv(file_path: Path) -> CuratedDataset:
    """Parse a flat CSV with startup + founder columns into CuratedDataset."""
    grouped: Dict[str, CuratedStartupRecord] = {}
    with file_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            startup_name = (row.get("startup_name") or row.get("name") or "").strip()
            if not startup_name:
                continue

            if startup_name not in grouped:
                grouped[startup_name] = CuratedStartupRecord(
                    name=startup_name,
                    website=(row.get("website") or "").strip() or None,
                    industry=(row.get("industry") or "").strip(),
                    headquarters=(row.get("location") or row.get("headquarters") or "").strip(),
                    description=(row.get("description") or "").strip(),
                    stage=(row.get("stage") or "Undisclosed").strip() or "Undisclosed",
                    source_url=(row.get("startup_source_url") or row.get("source_url") or "").strip(),
                    date_researched=(row.get("date_researched") or "").strip(),
                    provenance_status=(row.get("startup_provenance") or "publicly_listed").strip(),  # type: ignore[arg-type]
                    founders=[],
                )

            founder_name = (row.get("founder_name") or "").strip()
            if founder_name:
                raw_email = (row.get("founder_email") or "").strip() or None
                raw_email_status = (row.get("email_status") or ("publicly_listed" if raw_email else "missing")).strip()
                grouped[startup_name].founders.append(
                    CuratedFounderRecord(
                        full_name=founder_name,
                        role=(row.get("founder_role") or "Founder").strip(),
                        linkedin_url=(row.get("linkedin_url") or "").strip() or None,
                        education=[e.strip() for e in (row.get("education") or "").split("|") if e.strip()],
                        experience=[e.strip() for e in (row.get("experience") or "").split("|") if e.strip()],
                        biography=(row.get("biography") or "").strip(),
                        email=raw_email,
                        email_status=raw_email_status,  # type: ignore[arg-type]
                        source_url=(row.get("founder_source_url") or row.get("source_url") or "").strip(),
                        provenance_status=(row.get("founder_provenance") or "publicly_listed").strip(),  # type: ignore[arg-type]
                    )
                )

    return CuratedDataset(startups=list(grouped.values()))


def load_curated_dataset(file_path: Path) -> CuratedDataset:
    """Load and validate a curated JSON or CSV startup dataset."""
    suffix = file_path.suffix.lower()
    if suffix == ".json":
        raw: Any = json.loads(file_path.read_text(encoding="utf-8"))
        if isinstance(raw, list):
            return CuratedDataset(startups=raw)
        return CuratedDataset.model_validate(raw)
    if suffix == ".csv":
        return _load_curated_from_csv(file_path)
    raise ValueError(f"Unsupported curated dataset format '{suffix}'. Use .json or .csv.")


def import_curated_dataset(
    db: Session,
    dataset: CuratedDataset,
    replace_demo: bool = False,
) -> ImportSummary:
    """Idempotently import curated startups, founders, and provenance sources into SQLite."""
    demo_removed = 0
    if replace_demo:
        demo_ids = list(db.scalars(select(Startup.id).where(Startup.is_demo.is_(True))).all())
        if demo_ids:
            db.execute(delete(Startup).where(Startup.id.in_(demo_ids)))
            demo_removed = len(demo_ids)

    startups_created = 0
    startups_updated = 0
    founders_created = 0
    founders_updated = 0
    sources_written = 0

    for s_rec in dataset.startups:
        existing_startup = db.scalar(
            select(Startup).where(Startup.name == s_rec.name, Startup.is_demo.is_(False))
        )
        if existing_startup is None:
            startup = Startup(
                name=s_rec.name,
                website=s_rec.website,
                industry=s_rec.industry,
                headquarters=s_rec.headquarters,
                description=s_rec.description,
                stage=s_rec.stage or "Undisclosed",
                source_url=s_rec.source_url,
                date_researched=s_rec.date_researched,
                provenance_status=s_rec.provenance_status,
                is_demo=False,
            )
            db.add(startup)
            db.flush()
            startups_created += 1
        else:
            startup = existing_startup
            startup.website = s_rec.website
            startup.industry = s_rec.industry
            startup.headquarters = s_rec.headquarters
            startup.description = s_rec.description
            startup.stage = s_rec.stage or "Undisclosed"
            startup.source_url = s_rec.source_url
            startup.date_researched = s_rec.date_researched
            startup.provenance_status = s_rec.provenance_status
            startups_updated += 1

        for f_rec in s_rec.founders:
            # Strict honesty guard: never allow "verified" email without verification evidence
            effective_email = f_rec.email
            if not effective_email:
                effective_email_status = "missing"
            elif f_rec.email_status == "verified" and not f_rec.email_verification_evidence:
                effective_email_status = "publicly_listed"
            else:
                effective_email_status = f_rec.email_status

            field_prov = dict(f_rec.field_provenance)
            field_prov.setdefault("email", effective_email_status)
            field_prov.setdefault("linkedin_url", "publicly_listed" if f_rec.linkedin_url else "missing")
            field_prov.setdefault("education", "verified" if f_rec.education else "missing")
            field_prov.setdefault("experience", "verified" if f_rec.experience else "missing")
            field_prov.setdefault("stage", "publicly_listed" if s_rec.stage != "Undisclosed" else "missing")

            existing_founder = db.scalar(
                select(Founder).where(
                    Founder.startup_id == startup.id,
                    Founder.full_name == f_rec.full_name,
                )
            )
            if existing_founder is None:
                founder = Founder(
                    startup_id=startup.id,
                    full_name=f_rec.full_name,
                    role=f_rec.role,
                    linkedin_url=f_rec.linkedin_url,
                    education=f_rec.education,
                    experience=f_rec.experience,
                    biography=f_rec.biography,
                    email=effective_email,
                    email_status=effective_email_status,
                    source_url=f_rec.source_url,
                    provenance_status=f_rec.provenance_status,
                    field_provenance=field_prov,
                    is_demo=False,
                )
                db.add(founder)
                db.flush()
                founders_created += 1
            else:
                founder = existing_founder
                founder.role = f_rec.role
                founder.linkedin_url = f_rec.linkedin_url
                founder.education = f_rec.education
                founder.experience = f_rec.experience
                founder.biography = f_rec.biography
                founder.email = effective_email
                founder.email_status = effective_email_status
                founder.source_url = f_rec.source_url
                founder.provenance_status = f_rec.provenance_status
                founder.field_provenance = field_prov
                founders_updated += 1

            # Refresh source citations cleanly
            db.execute(delete(FounderSource).where(FounderSource.founder_id == founder.id))
            source_entries = list(f_rec.sources)
            if not source_entries:
                source_entries = [
                    CuratedSourceRecord(
                        source_url=f_rec.source_url,
                        source_type="public_directory",
                        provenance_status=f_rec.provenance_status,
                        claim_supported=f"Founder role and background at {startup.name} (researched {s_rec.date_researched}).",
                    )
                ]
            for src in source_entries:
                db.add(
                    FounderSource(
                        founder_id=founder.id,
                        source_url=src.source_url or f_rec.source_url,
                        source_type=src.source_type,
                        provenance_status=src.provenance_status,
                        claim_supported=src.claim_supported,
                    )
                )
                sources_written += 1

    db.commit()
    return ImportSummary(
        startups_created=startups_created,
        startups_updated=startups_updated,
        founders_created=founders_created,
        founders_updated=founders_updated,
        sources_written=sources_written,
        demo_startups_removed=demo_removed,
    )
