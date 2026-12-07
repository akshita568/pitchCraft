"""Background outreach automation queue & worker orchestrating discovery, matching, enrichment, and drafting."""

from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timezone
import threading
from typing import Any, Callable, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import Settings, get_settings
from app.models.automation import AutomationJob, AutomationSettings
from app.models.email_draft import EmailDraft
from app.models.founder import Founder
from app.models.founder_contact import FounderContact
from app.models.match import Match
from app.models.outreach import OutreachEvent
from app.models.profile import Profile
from app.models.startup import Startup
from app.services.contact_enrichment import ContactEnrichmentService
from app.services.email_generator import generate_personalized_email
from app.services.founder_discovery import search_indian_startups
from app.services.matching_service import compute_founder_match


def get_or_create_automation_settings(
    db: Session,
    *,
    profile_id: Optional[int] = None,
) -> AutomationSettings:
    """Load persisted AutomationSettings for a profile (or global default), creating defaults if missing."""
    row = None
    if profile_id is not None:
        row = db.scalar(
            select(AutomationSettings)
            .where(AutomationSettings.profile_id == profile_id)
            .order_by(AutomationSettings.updated_at.desc(), AutomationSettings.id.desc())
            .limit(1)
        )
    if row is None:
        row = db.scalar(
            select(AutomationSettings).order_by(AutomationSettings.id.desc()).limit(1)
        )
    if row is None:
        row = AutomationSettings(
            profile_id=profile_id,
            discovery_enabled=True,
            preferred_industries=[],
            preferred_locations=[],
            startup_stages=[],
            keywords=[],
            min_match_score=55.0,
            max_founders_per_job=10,
            contact_enrichment_enabled=True,
            auto_draft_enabled=True,
            auto_followup_suggestions_enabled=True,
            suggested_followup_days=4,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def _collect_profile_keywords(profile: Profile, user_keywords: List[str]) -> List[str]:
    seen: set[str] = set()
    collected: List[str] = []
    for raw in [
        *user_keywords,
        *(profile.interests or []),
        *(profile.programming_languages or []),
        *(profile.frameworks or []),
        *(profile.skills or []),
    ]:
        val = str(raw).strip()
        if val and val.lower() not in seen:
            seen.add(val.lower())
            collected.append(val)
    return collected


def _identify_missing_founder_fields(founder: Founder, contacts: List[FounderContact]) -> List[str]:
    missing: List[str] = []
    if not contacts and not founder.email:
        missing.append("public_email")
    elif contacts and all(
        c.verification_status not in {"provider_verified", "publicly_listed"} for c in contacts
    ):
        missing.append("verified_email")
    if not founder.linkedin_url:
        missing.append("linkedin_url")
    if not founder.education:
        missing.append("education")
    if not founder.experience:
        missing.append("experience")
    return missing


def _discover_candidate_startups(
    db: Session,
    *,
    industries: List[str],
    locations: List[str],
    stages: List[str],
    keywords: List[str],
) -> List[Startup]:
    """Search permitted curated & discovered Indian startups matching any requested filter criteria."""
    seen_ids: set[int] = set()
    collected: List[Startup] = []

    def _merge(rows: List[Startup]) -> None:
        for s in rows:
            if s.id not in seen_ids:
                seen_ids.add(s.id)
                collected.append(s)

    if not industries and not locations and not stages and not keywords:
        _merge(search_indian_startups(db))
        return collected

    ind_list = industries or [None]
    loc_list = locations or [None]
    stg_list = stages or [None]

    for ind in ind_list:
        for loc in loc_list:
            for stg in stg_list:
                _merge(search_indian_startups(db, industry=ind, location=loc, stage=stg))

    if not collected and keywords:
        for kw in keywords[:6]:
            _merge(search_indian_startups(db, q=kw))

    return collected


class AutomationRunner:
    """Thread-pool background job queue ensuring non-blocking API responses and retryability."""

    def __init__(self, max_workers: int = 2) -> None:
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="pitchcraft-job")
        self._lock = threading.Lock()
        self._futures: dict[int, Future] = {}

    def submit_job(
        self,
        *,
        job_id: int,
        session_factory: Callable[[], Session],
        settings: Settings,
        enrichment_service_factory: Optional[Callable[[], ContactEnrichmentService]] = None,
    ) -> None:
        future = self._executor.submit(
            self._run_job_safe,
            job_id,
            session_factory,
            settings,
            enrichment_service_factory or ContactEnrichmentService,
        )
        with self._lock:
            self._futures[job_id] = future

    def wait_for_job(self, job_id: int, timeout: float = 30.0) -> None:
        with self._lock:
            future = self._futures.get(job_id)
        if future is not None:
            future.result(timeout=timeout)

    def _run_job_safe(
        self,
        job_id: int,
        session_factory: Callable[[], Session],
        settings: Settings,
        enrichment_service_factory: Callable[[], ContactEnrichmentService],
    ) -> None:
        db = session_factory()
        try:
            self._execute_job(db, job_id, settings, enrichment_service_factory)
        except Exception as exc:
            job = db.get(AutomationJob, job_id)
            if job is not None:
                now = datetime.now(timezone.utc)
                job.status = "failed"
                job.current_step = "Failed"
                job.error_message = f"Unexpected job failure ({type(exc).__name__}): {exc}"
                job.completed_at = now
                job.updated_at = now
                db.commit()
        finally:
            db.close()

    def _execute_job(
        self,
        db: Session,
        job_id: int,
        settings: Settings,
        enrichment_service_factory: Callable[[], ContactEnrichmentService],
    ) -> None:
        job = db.get(AutomationJob, job_id)
        if job is None:
            return

        now = datetime.now(timezone.utc)
        job.status = "running"
        job.started_at = job.started_at or now
        job.progress_percent = 10
        job.current_step = "Discovering opportunities"
        job.error_message = None
        job.failed_tasks = []
        job.failed_tasks_count = 0
        db.commit()

        profile = db.get(Profile, job.profile_id)
        if profile is None:
            job.status = "failed"
            job.current_step = "Failed"
            job.error_message = f"Profile {job.profile_id} not found."
            job.completed_at = datetime.now(timezone.utc)
            db.commit()
            return

        cfg_row = get_or_create_automation_settings(db, profile_id=profile.id)
        criteria = dict(job.search_criteria or {})
        discovery_enabled = bool(criteria.get("discovery_enabled", cfg_row.discovery_enabled))
        enrichment_enabled = bool(
            criteria.get("contact_enrichment_enabled", cfg_row.contact_enrichment_enabled)
        )
        auto_draft_enabled = bool(criteria.get("auto_draft_enabled", cfg_row.auto_draft_enabled))
        industries = list(criteria.get("industries") or cfg_row.preferred_industries or [])
        locations = list(criteria.get("locations") or cfg_row.preferred_locations or [])
        stages = list(criteria.get("stages") or cfg_row.startup_stages or [])
        keywords = list(criteria.get("keywords") or cfg_row.keywords or [])
        min_score = float(criteria.get("min_match_score", cfg_row.min_match_score))
        max_founders = int(criteria.get("max_founders_per_job", cfg_row.max_founders_per_job))

        effective_keywords = _collect_profile_keywords(profile, keywords)

        # Stage 1: Opportunity Discovery
        discovered_founders: List[Founder] = []
        searched_sources: List[str] = ["Curated Indian startup directory"]
        if discovery_enabled:
            startups = _discover_candidate_startups(
                db,
                industries=industries,
                locations=locations,
                stages=stages,
                keywords=effective_keywords,
            )
            seen_f_ids: set[int] = set()
            for startup in startups:
                for f in startup.founders:
                    if f.id not in seen_f_ids:
                        seen_f_ids.add(f.id)
                        discovered_founders.append(f)
        else:
            # Even when new discovery is disabled, evaluate existing curated founders
            discovered_founders = list(
                db.scalars(
                    select(Founder).options(selectinload(Founder.startup))
                ).all()
            )

        job.founders_discovered = len(discovered_founders)
        job.progress_percent = 35
        job.current_step = "Matching founders"
        db.commit()

        # Stage 2: Automated Hybrid Matching & Missing Field Detection
        scored_candidates: List[tuple[Founder, float, List[str]]] = []
        founder_audit_items: List[Dict[str, Any]] = []
        for founder in discovered_founders:
            startup = founder.startup
            computed = compute_founder_match(
                profile=profile,
                founder=founder,
                startup=startup,
                embedding_model_name=settings.embedding_model_name,
            )
            existing_match = db.scalar(
                select(Match).where(
                    Match.profile_id == profile.id,
                    Match.founder_id == founder.id,
                )
            )
            if existing_match is None:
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
                existing_match.overall_score = computed.overall_score
                existing_match.skills_score = computed.skills_score
                existing_match.industry_score = computed.industry_score
                existing_match.education_score = computed.education_score
                existing_match.interests_score = computed.interests_score
                existing_match.career_fit_score = computed.career_fit_score
                existing_match.match_reasons = computed.match_reasons
                existing_match.scoring_method = computed.scoring_method

            if computed.overall_score >= min_score:
                scored_candidates.append((founder, computed.overall_score, computed.match_reasons))

        db.commit()
        scored_candidates.sort(key=lambda item: item[1], reverse=True)
        selected_candidates = scored_candidates[: max(1, max_founders)]

        job.founders_matched = len(selected_candidates)
        job.progress_percent = 60
        job.current_step = "Enriching contacts" if enrichment_enabled else "Preparing review queue"
        db.commit()

        # Stage 3: Permitted Contact Enrichment (without inventing missing addresses)
        enrichment_service = enrichment_service_factory()
        contacts_found_count = 0
        failed_tasks: List[Dict[str, Any]] = []
        manual_verification_required: List[Dict[str, Any]] = []

        if enrichment_enabled:
            searched_sources.append("Permitted official company pages & DNS MX records")
            if settings.hunter_configured:
                searched_sources.append("Hunter.io enrichment API")

        for founder, score, reasons in selected_candidates:
            existing_contacts = list(
                db.scalars(
                    select(FounderContact).where(FounderContact.founder_id == founder.id)
                ).all()
            )
            if enrichment_enabled and not existing_contacts:
                try:
                    res = enrichment_service.discover_for_founder(
                        db,
                        founder=founder,
                        settings=settings,
                    )
                    existing_contacts = list(res.get("contacts") or [])
                    contacts_found_count += len(
                        [c for c in existing_contacts if c.verification_status != "invalid"]
                    )
                except Exception as exc:
                    failed_tasks.append(
                        {
                            "founder_id": founder.id,
                            "founder_name": founder.full_name,
                            "stage": "contact_enrichment",
                            "error": f"{type(exc).__name__}: {exc}",
                        }
                    )
            else:
                contacts_found_count += len(
                    [c for c in existing_contacts if c.verification_status != "invalid"]
                )

            missing_fields = _identify_missing_founder_fields(founder, existing_contacts)
            if "public_email" in missing_fields or "verified_email" in missing_fields:
                manual_verification_required.append(
                    {
                        "founder_id": founder.id,
                        "founder_name": founder.full_name,
                        "startup_name": founder.startup.name if founder.startup else "",
                        "reason": (
                            "No publicly available email found"
                            if "public_email" in missing_fields
                            else "Discovered email is MX/syntax checked only and needs third-party or official-source verification"
                        ),
                    }
                )

            founder_audit_items.append(
                {
                    "founder_id": founder.id,
                    "founder_name": founder.full_name,
                    "startup_name": founder.startup.name if founder.startup else "",
                    "match_score": round(score, 1),
                    "match_reasons": reasons[:3],
                    "missing_fields": missing_fields,
                    "source_url": founder.source_url or (founder.startup.source_url if founder.startup else None),
                    "contacts_available": len(existing_contacts),
                }
            )

        job.contacts_found = contacts_found_count
        job.progress_percent = 80
        job.current_step = "Generating draft pitches" if auto_draft_enabled else "Finalizing report"
        db.commit()

        # Stage 4: Automatic Grounded Draft Generation (ALWAYS Needs Review, NEVER Auto-Sent)
        drafts_created_summary: List[Dict[str, Any]] = []
        if auto_draft_enabled:
            for founder, score, reasons in selected_candidates:
                existing_draft = db.scalar(
                    select(EmailDraft).where(
                        EmailDraft.profile_id == profile.id,
                        EmailDraft.founder_id == founder.id,
                        EmailDraft.status != "archived",
                    )
                )
                if existing_draft is not None:
                    continue

                try:
                    generated = generate_personalized_email(
                        profile=profile,
                        founder=founder,
                        startup=founder.startup,
                        match_reasons=reasons,
                        tone="Concise Founder Note",
                        settings=settings,
                        prefer_ollama=True,
                        match_score=score,
                    )
                    draft_ts = datetime.now(timezone.utc)
                    draft = EmailDraft(
                        profile_id=profile.id,
                        founder_id=founder.id,
                        subject=generated.subject,
                        body=generated.body,
                        tone="Concise Founder Note",
                        generation_method=generated.generation_method,
                        personalisation_explanation=generated.personalisation_explanation,
                        facts_referenced=generated.facts_referenced,
                        word_count=generated.word_count,
                        status="needs_review",
                        approved_at=None,
                        last_activity_at=draft_ts,
                    )
                    db.add(draft)
                    db.flush()
                    db.add(
                        OutreachEvent(
                            draft_id=draft.id,
                            event_type="automation_draft_created",
                            delivery_mode="automation",
                            notes=(
                                f"Generated by outreach assistant job #{job.id} via {generated.generation_method}. "
                                "Placed in 'Needs review' — individual user approval required before sending."
                            ),
                            event_timestamp=draft_ts,
                        )
                    )
                    db.commit()
                    drafts_created_summary.append(
                        {
                            "draft_id": draft.id,
                            "founder_id": founder.id,
                            "founder_name": founder.full_name,
                            "generation_method": generated.generation_method,
                            "status": "needs_review",
                        }
                    )
                except Exception as exc:
                    db.rollback()
                    failed_tasks.append(
                        {
                            "founder_id": founder.id,
                            "founder_name": founder.full_name,
                            "stage": "draft_generation",
                            "error": f"{type(exc).__name__}: {exc}",
                        }
                    )

        done_ts = datetime.now(timezone.utc)
        job.drafts_generated = len(drafts_created_summary)
        job.failed_tasks = failed_tasks
        job.failed_tasks_count = len(failed_tasks)
        job.progress_percent = 100
        job.status = "completed_with_errors" if failed_tasks else "completed"
        job.current_step = "Completed with task warnings" if failed_tasks else "Completed"
        job.completed_at = done_ts
        job.updated_at = done_ts
        job.transparency_log = {
            "searched": {
                "industries": industries or ["All available industries"],
                "locations": locations or ["All Indian hubs"],
                "stages": stages or ["All startup stages"],
                "keywords": effective_keywords[:10],
                "min_match_score": min_score,
                "sources_checked": searched_sources,
            },
            "found": {
                "founders_evaluated": len(discovered_founders),
                "founders_matched_threshold": len(selected_candidates),
                "contacts_found": contacts_found_count,
                "matched_founders": founder_audit_items,
            },
            "ai_generated": {
                "drafts_generated_count": len(drafts_created_summary),
                "drafts": drafts_created_summary,
                "note": "Drafts use verified profile & startup facts only; zero invented metrics or claims.",
            },
            "manual_verification_required": manual_verification_required,
            "approval_required": (
                "No emails were sent automatically. Every generated draft sits in 'Needs review' "
                "and requires your individual review, verification check, and explicit final send confirmation."
            ),
        }
        db.commit()


_DEFAULT_RUNNER = AutomationRunner(max_workers=2)


def get_automation_runner() -> AutomationRunner:
    """Return process-wide AutomationRunner instance (overridable in FastAPI tests)."""
    return _DEFAULT_RUNNER
