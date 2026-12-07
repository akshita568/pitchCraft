"""Explainable semantic and weighted founder matching routes."""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import Settings, get_settings
from app.database import get_db
from app.models.founder import Founder
from app.models.match import Match
from app.models.profile import Profile
from app.models.startup import Startup
from app.schemas.founder import FounderOut, MatchGenerateRequest, MatchResultOut
from app.services.matching_service import classify_match_category, compute_batch_matches

router = APIRouter(prefix="/api/matching", tags=["matching"])


def _serialize_match(match_row: Match) -> MatchResultOut:
    return MatchResultOut(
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
        founder=FounderOut.model_validate(match_row.founder) if match_row.founder else None,
    )


@router.post("/generate", response_model=List[MatchResultOut])
def generate_matches(
    payload: MatchGenerateRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> List[MatchResultOut]:
    """Compute and persist deterministic hybrid founder matches for a user profile."""
    profile = db.get(Profile, payload.profile_id)
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Profile {payload.profile_id} not found.",
        )

    stmt = (
        select(Founder)
        .options(selectinload(Founder.startup))
        .order_by(Founder.id.asc())
    )
    if payload.founder_ids:
        stmt = stmt.where(Founder.id.in_(payload.founder_ids))
    founders = list(db.scalars(stmt).all())

    if not founders:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No founders available to match against.",
        )

    pairs = [(f, f.startup) for f in founders if f.startup is not None]
    batch_results = compute_batch_matches(
        profile=profile,
        founders_with_startups=pairs,
        embedding_model_name=settings.embedding_model_name,
    )

    existing_map = {
        m.founder_id: m
        for m in db.scalars(select(Match).where(Match.profile_id == profile.id)).all()
    }

    for founder, _startup, computed in batch_results:
        existing = existing_map.get(founder.id)
        if existing is None:
            db.add(
                Match(
                    profile_id=profile.id,
                    founder_id=founder.id,
                    overall_score=computed.overall_score,
                    skills_score=computed.skills_score,
                    industry_score=computed.industry_score,
                    education_score=computed.education_score,
                    interests_score=computed.interests_score,
                    career_fit_score=computed.career_fit_score,
                    match_reasons=computed.match_reasons,
                    scoring_method=computed.scoring_method,
                )
            )
        else:
            existing.overall_score = computed.overall_score
            existing.skills_score = computed.skills_score
            existing.industry_score = computed.industry_score
            existing.education_score = computed.education_score
            existing.interests_score = computed.interests_score
            existing.career_fit_score = computed.career_fit_score
            existing.match_reasons = computed.match_reasons
            existing.scoring_method = computed.scoring_method

    db.commit()
    return get_matching_results(profile_id=profile.id, min_score=None, industry=None, location=None, db=db)


@router.get("/results", response_model=List[MatchResultOut])
def get_matching_results(
    profile_id: Optional[int] = Query(default=None, gt=0),
    min_score: Optional[float] = Query(default=None, ge=0.0, le=100.0),
    industry: Optional[str] = Query(default=None),
    location: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> List[MatchResultOut]:
    """Return persisted ranked matches joined with founder and startup details."""
    target_profile_id = profile_id
    if target_profile_id is not None:
        if db.get(Profile, target_profile_id) is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Profile {target_profile_id} not found.",
            )
    else:
        latest_profile = db.scalar(select(Profile).order_by(Profile.updated_at.desc(), Profile.id.desc()).limit(1))
        if latest_profile is None:
            return []
        target_profile_id = latest_profile.id

    stmt = (
        select(Match)
        .join(Match.founder)
        .join(Founder.startup)
        .options(selectinload(Match.founder).selectinload(Founder.startup))
        .where(Match.profile_id == target_profile_id)
        .order_by(Match.overall_score.desc(), Match.founder_id.asc())
    )
    if min_score is not None:
        stmt = stmt.where(Match.overall_score >= min_score)
    if industry:
        stmt = stmt.where(Startup.industry.ilike(f"%{industry.strip()}%"))
    if location:
        stmt = stmt.where(Startup.headquarters.ilike(f"%{location.strip()}%"))

    rows = list(db.scalars(stmt).all())
    return [_serialize_match(row) for row in rows]
