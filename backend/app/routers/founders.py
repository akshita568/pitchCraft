"""Founder discovery, detailed profile, shortlist, and note routes."""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session, selectinload

from app.config import Settings, get_settings
from app.database import get_db
from app.models.founder import Founder, FounderNote, FounderShortlist
from app.models.founder_contact import FounderContact
from app.models.match import Match
from app.models.profile import Profile
from app.models.startup import Startup
from app.schemas.founder import (
    ContactDiscoveryResponse,
    FounderContactOut,
    FounderDetailOut,
    FounderNoteCreate,
    FounderNoteOut,
    FounderOut,
    MatchResultOut,
    ProviderOutcomeOut,
    ShortlistToggleResponse,
)
from app.services.contact_enrichment import ContactEnrichmentService
from app.services.matching_service import classify_match_category

router = APIRouter(prefix="/api/founders", tags=["founders"])


@router.get("", response_model=List[FounderOut])
def list_founders(
    q: Optional[str] = Query(default=None),
    industry: Optional[str] = Query(default=None),
    location: Optional[str] = Query(default=None),
    headquarters: Optional[str] = Query(default=None),
    stage: Optional[str] = Query(default=None),
    startup_id: Optional[int] = Query(default=None),
    provenance_status: Optional[str] = Query(default=None),
    email_status: Optional[str] = Query(default=None),
    is_demo: Optional[bool] = Query(default=None),
    db: Session = Depends(get_db),
) -> List[FounderOut]:
    """List startup founders with optional startup, industry, location, stage, provenance, and search filters."""
    stmt = (
        select(Founder)
        .join(Founder.startup)
        .options(
            selectinload(Founder.startup),
            selectinload(Founder.shortlist_entries),
        )
        .order_by(Founder.is_demo.asc(), Founder.full_name.asc())
    )

    effective_location = location or headquarters
    if startup_id is not None:
        stmt = stmt.where(Founder.startup_id == startup_id)
    if is_demo is not None:
        stmt = stmt.where(Founder.is_demo == is_demo)
    if industry:
        stmt = stmt.where(Startup.industry.ilike(f"%{industry.strip()}%"))
    if effective_location:
        stmt = stmt.where(Startup.headquarters.ilike(f"%{effective_location.strip()}%"))
    if stage:
        stmt = stmt.where(Startup.stage.ilike(stage.strip()))
    if provenance_status:
        stmt = stmt.where(Founder.provenance_status == provenance_status.strip())
    if email_status:
        stmt = stmt.where(Founder.email_status == email_status.strip())
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Founder.full_name.ilike(pattern),
                Founder.role.ilike(pattern),
                Founder.biography.ilike(pattern),
                Startup.name.ilike(pattern),
                Startup.industry.ilike(pattern),
            )
        )

    rows = list(db.scalars(stmt).all())
    result: List[FounderOut] = []
    for f in rows:
        out = FounderOut.model_validate(f)
        out.is_shortlisted = len(f.shortlist_entries) > 0
        result.append(out)
    return result


@router.get("/{founder_id}", response_model=FounderDetailOut)
def get_founder(
    founder_id: int,
    profile_id: Optional[int] = Query(default=None, gt=0),
    db: Session = Depends(get_db),
) -> FounderDetailOut:
    """Retrieve a complete founder profile with startup info, sources, shortlist, notes, and match analysis."""
    stmt = (
        select(Founder)
        .options(
            selectinload(Founder.startup),
            selectinload(Founder.sources),
            selectinload(Founder.notes),
            selectinload(Founder.shortlist_entries),
            selectinload(Founder.contacts).selectinload(FounderContact.verifications),
        )
        .where(Founder.id == founder_id)
    )
    founder = db.scalar(stmt)
    if founder is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Founder {founder_id} not found.",
        )

    target_profile_id = profile_id
    if target_profile_id is None:
        latest_profile = db.scalar(
            select(Profile).order_by(Profile.updated_at.desc(), Profile.id.desc()).limit(1)
        )
        target_profile_id = latest_profile.id if latest_profile else None

    match_out: Optional[MatchResultOut] = None
    if target_profile_id is not None:
        match_row = db.scalar(
            select(Match).where(
                Match.profile_id == target_profile_id,
                Match.founder_id == founder.id,
            )
        )
        if match_row is not None:
            match_out = MatchResultOut(
                id=match_row.id,
                profile_id=match_row.profile_id,
                founder_id=match_row.founder_id,
                overall_score=match_row.overall_score,
                match_category=classify_match_category(match_row.overall_score),
                skills_score=match_row.skills_score,
                industry_score=match_row.industry_score,
                education_score=match_row.education_score,
                interests_score=match_row.interests_score,
                career_fit_score=match_row.career_fit_score,
                match_reasons=list(match_row.match_reasons or []),
                scoring_method=match_row.scoring_method,
                created_at=match_row.created_at,
                founder=None,
            )

    sorted_notes = sorted(founder.notes, key=lambda n: (n.created_at, n.id), reverse=True)
    return FounderDetailOut(
        id=founder.id,
        startup_id=founder.startup_id,
        full_name=founder.full_name,
        role=founder.role,
        linkedin_url=founder.linkedin_url,
        education=list(founder.education or []),
        experience=list(founder.experience or []),
        achievements=list(founder.achievements or []),
        biography=founder.biography or "",
        email=founder.email,
        email_status=founder.email_status,
        source_url=founder.source_url,
        provenance_status=founder.provenance_status,
        field_provenance=dict(founder.field_provenance or {}),
        is_demo=founder.is_demo,
        startup=founder.startup,
        sources=list(founder.sources or []),
        is_shortlisted=len(founder.shortlist_entries) > 0,
        notes=[FounderNoteOut.model_validate(n) for n in sorted_notes],
        contacts=[FounderContactOut.model_validate(c) for c in (founder.contacts or [])],
        match=match_out,
    )


@router.post("/{founder_id}/shortlist", response_model=ShortlistToggleResponse)
def add_founder_to_shortlist(
    founder_id: int,
    profile_id: Optional[int] = Query(default=None, gt=0),
    db: Session = Depends(get_db),
) -> ShortlistToggleResponse:
    """Save a founder to the workspace shortlist (idempotent)."""
    founder = db.get(Founder, founder_id)
    if founder is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Founder {founder_id} not found.",
        )

    existing = db.scalar(
        select(FounderShortlist).where(FounderShortlist.founder_id == founder_id)
    )
    if existing is None:
        existing = FounderShortlist(founder_id=founder_id, profile_id=profile_id)
        db.add(existing)
        db.commit()
        db.refresh(existing)

    return ShortlistToggleResponse(
        founder_id=founder_id,
        is_shortlisted=True,
        shortlisted_at=existing.created_at,
    )


@router.delete("/{founder_id}/shortlist", response_model=ShortlistToggleResponse)
def remove_founder_from_shortlist(
    founder_id: int,
    db: Session = Depends(get_db),
) -> ShortlistToggleResponse:
    """Remove a founder from the workspace shortlist."""
    founder = db.get(Founder, founder_id)
    if founder is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Founder {founder_id} not found.",
        )

    db.execute(delete(FounderShortlist).where(FounderShortlist.founder_id == founder_id))
    db.commit()
    return ShortlistToggleResponse(
        founder_id=founder_id,
        is_shortlisted=False,
        shortlisted_at=None,
    )


@router.post(
    "/{founder_id}/notes",
    response_model=FounderNoteOut,
    status_code=status.HTTP_201_CREATED,
)
def add_founder_note(
    founder_id: int,
    payload: FounderNoteCreate,
    db: Session = Depends(get_db),
) -> FounderNote:
    """Persist a user research note attached to a founder."""
    founder = db.get(Founder, founder_id)
    if founder is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Founder {founder_id} not found.",
        )

    note = FounderNote(founder_id=founder_id, content=payload.content.strip())
    db.add(note)
    db.commit()
    db.refresh(note)
    return note


@router.delete("/{founder_id}/notes/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_founder_note(
    founder_id: int,
    note_id: int,
    db: Session = Depends(get_db),
) -> None:
    """Delete a persisted founder note."""
    note = db.scalar(
        select(FounderNote).where(
            FounderNote.id == note_id,
            FounderNote.founder_id == founder_id,
        )
    )
    if note is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Note {note_id} for founder {founder_id} not found.",
        )
    db.delete(note)
    db.commit()


def get_contact_enrichment_service() -> ContactEnrichmentService:
    """FastAPI dependency returning the modular contact enrichment service."""
    return ContactEnrichmentService()


@router.get("/{founder_id}/contacts", response_model=List[FounderContactOut])
def list_founder_contacts(
    founder_id: int,
    db: Session = Depends(get_db),
) -> List[FounderContactOut]:
    """Return all discovered contact records and verification history for a founder."""
    founder = db.get(Founder, founder_id)
    if founder is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Founder {founder_id} not found.",
        )

    rows = list(
        db.scalars(
            select(FounderContact)
            .options(selectinload(FounderContact.verifications))
            .where(FounderContact.founder_id == founder_id)
            .order_by(FounderContact.is_primary.desc(), FounderContact.confidence_level.desc())
        ).all()
    )
    return [FounderContactOut.model_validate(row) for row in rows]


@router.post("/{founder_id}/discover-contacts", response_model=ContactDiscoveryResponse)
def discover_founder_contacts(
    founder_id: int,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    service: ContactEnrichmentService = Depends(get_contact_enrichment_service),
) -> ContactDiscoveryResponse:
    """Discover publicly available contacts via permitted websites and optional providers."""
    founder = db.scalar(
        select(Founder)
        .options(selectinload(Founder.startup))
        .where(Founder.id == founder_id)
    )
    if founder is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Founder {founder_id} not found.",
        )

    result = service.discover_for_founder(db, founder=founder, settings=settings)
    contacts_with_history = list(
        db.scalars(
            select(FounderContact)
            .options(selectinload(FounderContact.verifications))
            .where(FounderContact.founder_id == founder_id)
            .order_by(FounderContact.is_primary.desc(), FounderContact.confidence_level.desc())
        ).all()
    )
    return ContactDiscoveryResponse(
        founder_id=result["founder_id"],
        startup_id=result["startup_id"],
        discovered_count=result["discovered_count"],
        newly_created_count=result["newly_created_count"],
        contacts=[FounderContactOut.model_validate(c) for c in contacts_with_history],
        provider_outcomes=[
            ProviderOutcomeOut(
                provider_id=p.provider_id,
                provider_name=p.provider_name,
                status=p.status,
                message=p.message,
            )
            for p in result["provider_outcomes"]
        ],
        message=result["message"],
    )


@router.post("/{founder_id}/contacts/{contact_id}/verify", response_model=FounderContactOut)
def verify_founder_contact(
    founder_id: int,
    contact_id: int,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    service: ContactEnrichmentService = Depends(get_contact_enrichment_service),
) -> FounderContactOut:
    """Re-run staged verification (syntax, MX records, optional provider) on a contact."""
    contact = db.scalar(
        select(FounderContact)
        .options(selectinload(FounderContact.verifications))
        .where(
            FounderContact.id == contact_id,
            FounderContact.founder_id == founder_id,
        )
    )
    if contact is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Contact {contact_id} for founder {founder_id} not found.",
        )

    service.reverify_contact(db, contact=contact, settings=settings)
    refreshed = db.scalar(
        select(FounderContact)
        .options(selectinload(FounderContact.verifications))
        .where(FounderContact.id == contact_id)
    )
    return FounderContactOut.model_validate(refreshed)
