"""Profile management and PyMuPDF PDF resume upload routes."""

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import get_db
from app.models.profile import Profile
from app.models.user import User
from app.schemas.profile import (
    ExtractedProfilePreview,
    ProfileCreate,
    ProfileOut,
    ProfileUpdate,
    ResumeUploadResponse,
)
from app.services.resume_parser import ResumeParseError, ScannedPdfError, parse_resume_pdf
from app.utils.validation import normalize_string_list

router = APIRouter(prefix="/api/profiles", tags=["profiles"])


def _merged_skills(
    skills: list[str],
    languages: list[str],
    frameworks: list[str],
    tools: list[str],
) -> list[str]:
    return normalize_string_list(languages + frameworks + tools + skills)


PROFILE_LIST_FIELDS = (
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
)
PROFILE_STRING_FIELDS = (
    "full_name",
    "email",
    "phone",
    "university",
    "degree",
    "graduation_year",
    "career_goals",
)


def _normalize_profile_orm(profile: Profile) -> Profile:
    """Normalize nullable legacy list or string attributes on Profile ORM rows to safe defaults."""
    for field_name in PROFILE_LIST_FIELDS:
        if getattr(profile, field_name) is None:
            setattr(profile, field_name, [])
    for field_name in PROFILE_STRING_FIELDS:
        if getattr(profile, field_name) is None:
            setattr(profile, field_name, "")
    return profile


@router.get("/latest", response_model=ProfileOut)
def get_latest_profile(db: Session = Depends(get_db)) -> Profile:
    """Return the most recently updated saved profile, or 404 if none exists."""
    profile = db.scalar(select(Profile).order_by(Profile.updated_at.desc(), Profile.id.desc()).limit(1))
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No saved profile found yet.",
        )
    return _normalize_profile_orm(profile)


@router.post("", response_model=ProfileOut, status_code=status.HTTP_201_CREATED)
def create_profile(payload: ProfileCreate, db: Session = Depends(get_db)) -> Profile:
    """Create a user profile in SQLite."""
    resolved_user_id = payload.user_id

    if resolved_user_id is not None:
        user = db.get(User, resolved_user_id)
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"User {resolved_user_id} not found.",
            )
    elif payload.user_name or payload.user_email or payload.full_name or payload.email:
        lookup_email = (payload.user_email or payload.email or "").strip().lower()
        existing_user = (
            db.scalar(select(User).where(func.lower(User.email) == lookup_email))
            if lookup_email
            else None
        )

        if existing_user is not None:
            resolved_user_id = existing_user.id
        else:
            user = User(
                name=(payload.user_name or payload.full_name or "Workspace User").strip(),
                email=lookup_email or None,
            )
            db.add(user)
            try:
                db.flush()
            except IntegrityError:
                db.rollback()
                retry_user = (
                    db.scalar(select(User).where(func.lower(User.email) == lookup_email))
                    if lookup_email
                    else None
                )
                if retry_user is None:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="A user with this email already exists.",
                    )
                resolved_user_id = retry_user.id
            else:
                resolved_user_id = user.id

    languages = normalize_string_list(payload.programming_languages)
    frameworks = normalize_string_list(payload.frameworks)
    tools = normalize_string_list(payload.tools)
    skills = _merged_skills(payload.skills, languages, frameworks, tools)

    profile = Profile(
        user_id=resolved_user_id,
        full_name=payload.full_name.strip(),
        email=payload.email.strip(),
        phone=payload.phone.strip(),
        university=payload.university.strip(),
        degree=payload.degree.strip(),
        graduation_year=payload.graduation_year.strip(),
        education=payload.education,
        skills=skills,
        programming_languages=languages,
        frameworks=frameworks,
        tools=tools,
        experience=payload.experience,
        internships=payload.internships,
        projects=payload.projects,
        extracurriculars=normalize_string_list(payload.extracurriculars),
        interests=normalize_string_list(payload.interests),
        career_goals=payload.career_goals.strip(),
        flagged_fields=normalize_string_list(payload.flagged_fields),
        resume_filename=payload.resume_filename,
        resume_text=payload.resume_text,
    )
    db.add(profile)
    db.commit()
    db.refresh(profile)
    return profile


@router.get("/{profile_id}", response_model=ProfileOut)
def get_profile(profile_id: int, db: Session = Depends(get_db)) -> Profile:
    """Retrieve a profile by ID."""
    profile = db.get(Profile, profile_id)
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Profile {profile_id} not found.",
        )
    return _normalize_profile_orm(profile)


@router.put("/{profile_id}", response_model=ProfileOut)
def update_profile(
    profile_id: int,
    payload: ProfileUpdate,
    db: Session = Depends(get_db),
) -> Profile:
    """Update an existing profile's structured background fields."""
    profile = db.get(Profile, profile_id)
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Profile {profile_id} not found.",
        )

    data = payload.model_dump(exclude_unset=True)
    for struct_list_field in ("education", "experience", "internships", "projects"):
        if struct_list_field in data and data[struct_list_field] is None:
            data[struct_list_field] = []

    for list_field in (
        "skills",
        "programming_languages",
        "frameworks",
        "tools",
        "extracurriculars",
        "interests",
        "flagged_fields",
    ):
        if list_field in data:
            data[list_field] = normalize_string_list(data[list_field] or [])

    for str_field in PROFILE_STRING_FIELDS:
        if str_field in data:
            data[str_field] = "" if data[str_field] is None else str(data[str_field]).strip()

    for key, value in data.items():
        setattr(profile, key, value)

    _normalize_profile_orm(profile)

    # Keep unified skills synchronized if categorized lists changed
    if any(k in data for k in ("skills", "programming_languages", "frameworks", "tools")):
        profile.skills = _merged_skills(
            profile.skills or [],
            profile.programming_languages or [],
            profile.frameworks or [],
            profile.tools or [],
        )

    try:
        db.commit()
        db.refresh(profile)
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not save profile changes due to a database error. Please retry.",
        ) from exc
    return _normalize_profile_orm(profile)


@router.post("/upload-resume", response_model=ResumeUploadResponse)
async def upload_resume(
    file: UploadFile = File(...),
    profile_id: int | None = Form(default=None),
    user_id: int | None = Form(default=None),
    auto_save: bool = Form(default=True),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ResumeUploadResponse:
    """Extract structured background from an uploaded PDF resume via PyMuPDF."""
    filename = file.filename or "resume.pdf"
    if not filename.lower().strip().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF (.pdf) resume files are supported.",
        )

    max_bytes = settings.max_resume_size_bytes
    chunks: list[bytes] = []
    total_bytes = 0
    while True:
        chunk = await file.read(65536)
        if not chunk:
            break
        total_bytes += len(chunk)
        if total_bytes > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Resume exceeds maximum size of {max_bytes // (1024 * 1024)} MB.",
            )
        chunks.append(chunk)

    content = b"".join(chunks)
    filename = file.filename or "resume.pdf"

    try:
        parsed = parse_resume_pdf(
            content,
            filename,
            max_bytes,
            settings=settings,
        )
    except ScannedPdfError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    except ResumeParseError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    extracted_preview = ExtractedProfilePreview(
        full_name=parsed.full_name,
        email=parsed.email,
        phone=parsed.phone,
        university=parsed.university,
        degree=parsed.degree,
        graduation_year=parsed.graduation_year,
        education=parsed.education,
        skills=parsed.skills,
        programming_languages=parsed.programming_languages,
        frameworks=parsed.frameworks,
        tools=parsed.tools,
        experience=parsed.experience,
        internships=parsed.internships,
        projects=parsed.projects,
        extracurriculars=parsed.extracurriculars,
        interests=parsed.interests,
        career_goals=parsed.career_goals,
        flagged_fields=parsed.flagged_fields,
        resume_filename=parsed.resume_filename,
        resume_text=parsed.resume_text,
    )

    saved_profile: ProfileOut | None = None
    if auto_save:
        try:
            if profile_id is not None:
                profile = db.get(Profile, profile_id)
                if profile is None:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail=f"Profile {profile_id} not found.",
                    )
                _normalize_profile_orm(profile)
            else:
                resolved_user_id = user_id
                if resolved_user_id is not None and db.get(User, resolved_user_id) is None:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail=f"User {resolved_user_id} not found.",
                    )
                if resolved_user_id is None:
                    normalized_email = (
                        parsed.email.strip().lower()
                        if parsed.email and parsed.email.strip()
                        else None
                    )
                    existing_user = (
                        db.scalar(select(User).where(func.lower(User.email) == normalized_email))
                        if normalized_email
                        else None
                    )
                    if existing_user is not None:
                        resolved_user_id = existing_user.id
                        if parsed.full_name and existing_user.name in ("", "Resume Candidate", "Workspace User"):
                            existing_user.name = parsed.full_name
                    else:
                        user = User(
                            name=parsed.full_name or "Resume Candidate",
                            email=normalized_email,
                        )
                        db.add(user)
                        try:
                            db.flush()
                            resolved_user_id = user.id
                        except IntegrityError:
                            db.rollback()
                            retry_user = (
                                db.scalar(select(User).where(func.lower(User.email) == normalized_email))
                                if normalized_email
                                else None
                            )
                            if retry_user is None:
                                raise
                            resolved_user_id = retry_user.id

                profile = Profile(
                    user_id=resolved_user_id,
                    full_name="",
                    email="",
                    phone="",
                    university="",
                    degree="",
                    graduation_year="",
                    education=[],
                    skills=[],
                    programming_languages=[],
                    frameworks=[],
                    tools=[],
                    experience=[],
                    internships=[],
                    projects=[],
                    extracurriculars=[],
                    interests=[],
                    career_goals="",
                    flagged_fields=[],
                )
                db.add(profile)

            profile.full_name = parsed.full_name or profile.full_name or ""
            profile.email = parsed.email or profile.email or ""
            profile.phone = parsed.phone or profile.phone or ""
            profile.university = parsed.university or profile.university or ""
            profile.degree = parsed.degree or profile.degree or ""
            profile.graduation_year = parsed.graduation_year or profile.graduation_year or ""
            profile.education = list(parsed.education) if parsed.education else list(profile.education or [])
            profile.skills = list(parsed.skills) if parsed.skills else list(profile.skills or [])
            profile.programming_languages = (
                list(parsed.programming_languages)
                if parsed.programming_languages
                else list(profile.programming_languages or [])
            )
            profile.frameworks = (
                list(parsed.frameworks) if parsed.frameworks else list(profile.frameworks or [])
            )
            profile.tools = list(parsed.tools) if parsed.tools else list(profile.tools or [])
            profile.experience = (
                list(parsed.experience) if parsed.experience else list(profile.experience or [])
            )
            profile.internships = (
                list(parsed.internships) if parsed.internships else list(profile.internships or [])
            )
            profile.projects = list(parsed.projects) if parsed.projects else list(profile.projects or [])
            profile.extracurriculars = (
                list(parsed.extracurriculars)
                if parsed.extracurriculars
                else list(profile.extracurriculars or [])
            )
            profile.interests = (
                list(parsed.interests) if parsed.interests else list(profile.interests or [])
            )
            profile.career_goals = parsed.career_goals or profile.career_goals or ""
            profile.flagged_fields = list(parsed.flagged_fields or [])
            profile.resume_filename = parsed.resume_filename
            profile.resume_text = parsed.resume_text

            db.commit()
            db.refresh(profile)
            _normalize_profile_orm(profile)
            saved_profile = ProfileOut.model_validate(profile)
        except HTTPException:
            db.rollback()
            raise
        except IntegrityError as exc:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A conflicting user or profile record prevented saving this upload.",
            ) from exc
        except SQLAlchemyError as exc:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Database error while saving uploaded resume profile. Please retry.",
            ) from exc

    return ResumeUploadResponse(
        profile=saved_profile,
        extracted=extracted_preview,
        extracted_char_count=len(parsed.resume_text),
        page_count=parsed.page_count,
        used_local_llm=parsed.used_local_llm,
        flagged_fields=parsed.flagged_fields,
        parser_notes=parsed.parser_notes,
    )
