"""Indian startup directory, provenance filtering, and admin/demo ingestion routes."""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.models.founder import Founder, FounderSource
from app.models.startup import Startup
from app.schemas.startup import FounderBriefOut, StartupCreate, StartupOut
from app.services.founder_discovery import search_indian_startups
from app.utils.validation import check_robots_txt_allowed

router = APIRouter(prefix="/api/startups", tags=["startups"])


def _serialize_startup(startup: Startup) -> StartupOut:
    return StartupOut(
        id=startup.id,
        name=startup.name,
        website=startup.website,
        industry=startup.industry,
        headquarters=startup.headquarters,
        description=startup.description,
        stage=startup.stage,
        source_url=startup.source_url,
        date_researched=startup.date_researched,
        provenance_status=startup.provenance_status,
        is_demo=startup.is_demo,
        created_at=startup.created_at,
        founder_count=len(startup.founders),
        founders=[FounderBriefOut.model_validate(f) for f in startup.founders],
    )


@router.get("", response_model=List[StartupOut])
def list_startups(
    q: Optional[str] = Query(default=None, description="Search by company name, description, or founder name"),
    industry: Optional[str] = Query(default=None),
    location: Optional[str] = Query(default=None),
    headquarters: Optional[str] = Query(default=None),
    stage: Optional[str] = Query(default=None),
    provenance_status: Optional[str] = Query(default=None),
    is_demo: Optional[bool] = Query(default=None),
    db: Session = Depends(get_db),
) -> List[StartupOut]:
    """List curated Indian startups with search and provenance filtering."""
    stmt = (
        select(Startup)
        .options(selectinload(Startup.founders))
        .order_by(Startup.is_demo.asc(), Startup.name.asc())
    )

    effective_location = location or headquarters
    if industry:
        stmt = stmt.where(Startup.industry.ilike(f"%{industry.strip()}%"))
    if effective_location:
        stmt = stmt.where(Startup.headquarters.ilike(f"%{effective_location.strip()}%"))
    if stage:
        stmt = stmt.where(Startup.stage.ilike(stage.strip()))
    if provenance_status:
        stmt = stmt.where(Startup.provenance_status == provenance_status.strip())
    if is_demo is not None:
        stmt = stmt.where(Startup.is_demo == is_demo)
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        founder_match_ids = select(Founder.startup_id).where(Founder.full_name.ilike(pattern))
        stmt = stmt.where(
            or_(
                Startup.name.ilike(pattern),
                Startup.industry.ilike(pattern),
                Startup.headquarters.ilike(pattern),
                Startup.description.ilike(pattern),
                Startup.id.in_(founder_match_ids),
            )
        )

    startups = db.scalars(stmt).all()
    return [_serialize_startup(s) for s in startups]


@router.get("/discover/search", response_model=List[StartupOut])
def discover_indian_startups(
    q: Optional[str] = Query(default=None),
    industry: Optional[str] = Query(default=None),
    location: Optional[str] = Query(default=None),
    stage: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> List[StartupOut]:
    """Modular discovery endpoint for searching Indian startups by industry, location, stage, and keywords."""
    rows = search_indian_startups(
        db,
        q=q,
        industry=industry,
        location=location,
        stage=stage,
    )
    return [_serialize_startup(s) for s in rows]


@router.get("/{startup_id}", response_model=StartupOut)
def get_startup(startup_id: int, db: Session = Depends(get_db)) -> StartupOut:
    """Retrieve detailed startup record including linked founders and provenance."""
    stmt = (
        select(Startup)
        .options(selectinload(Startup.founders))
        .where(Startup.id == startup_id)
    )
    startup = db.scalar(stmt)
    if startup is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Startup {startup_id} not found.",
        )
    return _serialize_startup(startup)


@router.post("", response_model=StartupOut, status_code=status.HTTP_201_CREATED)
def create_startup(payload: StartupCreate, db: Session = Depends(get_db)) -> StartupOut:
    """Create a startup record (admin/demo ingestion) with provenance verification."""
    if not payload.is_demo and not payload.source_url:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Non-demo startup records must include a verifiable source_url.",
        )

    if payload.check_robots and payload.source_url:
        allowed, reason = check_robots_txt_allowed(payload.source_url)
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Source URL rejected by robots.txt policy: {reason}",
            )

    startup = Startup(
        name=payload.name.strip(),
        website=payload.website,
        industry=payload.industry.strip(),
        headquarters=payload.headquarters.strip(),
        description=payload.description.strip(),
        stage=payload.stage.strip(),
        source_url=payload.source_url,
        date_researched=payload.date_researched.strip(),
        provenance_status="unverified" if payload.is_demo else payload.provenance_status,
        is_demo=payload.is_demo,
    )
    db.add(startup)
    db.flush()

    for f_in in payload.founders:
        effective_email = f_in.email.strip() if f_in.email else None
        if payload.is_demo:
            effective_email_status = "illustrative_demo"
        elif not effective_email:
            effective_email_status = "missing"
        elif f_in.email_status == "verified":
            effective_email_status = "publicly_listed"
        else:
            effective_email_status = f_in.email_status

        founder = Founder(
            startup_id=startup.id,
            full_name=f_in.full_name.strip(),
            role=f_in.role.strip(),
            linkedin_url=f_in.linkedin_url,
            education=f_in.education,
            experience=f_in.experience,
            biography=f_in.biography.strip(),
            email=effective_email,
            email_status=effective_email_status,
            source_url=f_in.source_url or payload.source_url,
            provenance_status="unverified" if payload.is_demo else f_in.provenance_status,
            field_provenance=f_in.field_provenance,
            is_demo=payload.is_demo,
        )
        db.add(founder)
        db.flush()

        db.add(
            FounderSource(
                founder_id=founder.id,
                source_url=founder.source_url,
                source_type="demo_seed" if payload.is_demo else "public_directory",
                provenance_status=founder.provenance_status,
                claim_supported=f"Profile and role at {startup.name}.",
            )
        )

    db.commit()
    db.refresh(startup)
    return get_startup(startup.id, db)
