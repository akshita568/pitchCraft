"""Modular contact enrichment & persistence service with deduplication and provenance."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import List, Optional, Sequence

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.models.founder import Founder, FounderSource
from app.models.founder_contact import ContactVerificationRecord, FounderContact
from app.models.startup import Startup
from app.services.email_verifier import (
    VERIFICATION_INVALID,
    VERIFICATION_PROVIDER_VERIFIED,
    VERIFICATION_PUBLICLY_LISTED,
    verify_contact_email,
)
from app.services.founder_discovery import (
    discover_public_website_contacts,
    extract_domain_from_url,
)


@dataclass
class EnrichedContactCandidate:
    """Contact discovered by a pluggable enrichment provider prior to verification & storage."""

    email: str
    source_url: Optional[str]
    source_type: str
    confidence_level: float
    is_official_public: bool = False
    provider_status: Optional[str] = None
    notes: str = ""


@dataclass
class ProviderAttemptOutcome:
    """Transparent telemetry of an individual enrichment provider run."""

    provider_id: str
    provider_name: str
    status: str  # "ok" | "no_results" | "skipped_missing_credentials" | "rate_limited" | "timeout" | "error"
    message: str
    candidates: List[EnrichedContactCandidate] = field(default_factory=list)


class ContactEnrichmentProvider(ABC):
    """Protocol for modular third-party or public-source contact enrichment providers."""

    provider_id: str
    display_name: str

    @abstractmethod
    def discover(
        self,
        *,
        founder: Founder,
        startup: Startup,
        settings: Settings,
    ) -> ProviderAttemptOutcome:
        """Discover candidate emails for the founder without inventing addresses."""


class OfficialWebsiteContactProvider(ContactEnrichmentProvider):
    """Discovers publicly listed founder emails on official company websites & sources."""

    provider_id = "official_website"
    display_name = "Official Company Website"

    def discover(
        self,
        *,
        founder: Founder,
        startup: Startup,
        settings: Settings,
    ) -> ProviderAttemptOutcome:
        page_outcome = discover_public_website_contacts(
            founder_name=founder.full_name,
            website_url=startup.website,
            source_url=founder.source_url or startup.source_url,
            settings=settings,
        )
        candidates = [
            EnrichedContactCandidate(
                email=c.email,
                source_url=c.source_url,
                source_type="official_website",
                confidence_level=c.confidence_level,
                is_official_public=True,
                notes=c.context_note,
            )
            for c in page_outcome.candidates
        ]
        if candidates:
            return ProviderAttemptOutcome(
                provider_id=self.provider_id,
                provider_name=self.display_name,
                status="ok",
                message=f"Found {len(candidates)} publicly listed contact(s) across {len(page_outcome.pages_checked)} page(s).",
                candidates=candidates,
            )

        warning_text = " ".join(page_outcome.warnings) if page_outcome.warnings else ""
        msg = (
            f"Checked {len(page_outcome.pages_checked)} official page(s); no founder email is publicly listed."
            if page_outcome.pages_checked
            else (warning_text or "No accessible official contact pages found.")
        )
        return ProviderAttemptOutcome(
            provider_id=self.provider_id,
            provider_name=self.display_name,
            status="no_results",
            message=msg,
        )


class HunterEnrichmentProvider(ContactEnrichmentProvider):
    """Optional Hunter.io domain/founder discovery configured exclusively via HUNTER_API_KEY."""

    provider_id = "hunter_io"
    display_name = "Hunter.io"

    def discover(
        self,
        *,
        founder: Founder,
        startup: Startup,
        settings: Settings,
    ) -> ProviderAttemptOutcome:
        api_key = settings.hunter_api_key.strip()
        if not api_key:
            return ProviderAttemptOutcome(
                provider_id=self.provider_id,
                provider_name=self.display_name,
                status="skipped_missing_credentials",
                message="Hunter.io API key not configured (optional). Public source & DNS checks only.",
            )

        domain = extract_domain_from_url(startup.website)
        if not domain:
            return ProviderAttemptOutcome(
                provider_id=self.provider_id,
                provider_name=self.display_name,
                status="no_results",
                message="Startup has no official website domain for Hunter.io lookup.",
            )

        parts = [p for p in founder.full_name.strip().split() if p]
        first_name = parts[0] if parts else ""
        last_name = parts[-1] if len(parts) > 1 else ""
        url = f"{settings.hunter_base_url.rstrip('/')}/email-finder"

        try:
            with httpx.Client(timeout=settings.discovery_timeout_seconds) as client:
                resp = client.get(
                    url,
                    params={
                        "domain": domain,
                        "first_name": first_name,
                        "last_name": last_name,
                        "api_key": api_key,
                    },
                )

            if resp.status_code in {401, 403}:
                return ProviderAttemptOutcome(
                    provider_id=self.provider_id,
                    provider_name=self.display_name,
                    status="error",
                    message="Hunter.io rejected API credentials (HTTP 401/403). Check HUNTER_API_KEY.",
                )
            if resp.status_code == 429:
                return ProviderAttemptOutcome(
                    provider_id=self.provider_id,
                    provider_name=self.display_name,
                    status="rate_limited",
                    message="Hunter.io rate limit reached (HTTP 429). Please retry later.",
                )
            if resp.status_code >= 400:
                return ProviderAttemptOutcome(
                    provider_id=self.provider_id,
                    provider_name=self.display_name,
                    status="error",
                    message=f"Hunter.io returned HTTP {resp.status_code}.",
                )

            payload = resp.json()
            data = payload.get("data") if isinstance(payload, dict) else None
            if not isinstance(data, dict):
                return ProviderAttemptOutcome(
                    provider_id=self.provider_id,
                    provider_name=self.display_name,
                    status="error",
                    message="Hunter.io returned an invalid response payload.",
                )

            email = (data.get("email") or "").strip().lower()
            if not email:
                return ProviderAttemptOutcome(
                    provider_id=self.provider_id,
                    provider_name=self.display_name,
                    status="no_results",
                    message=f"Hunter.io returned no matching public email for {founder.full_name} at {domain}.",
                )

            # Strict honesty rule: only accept addresses with explicit source citations or provider verification
            sources = data.get("sources") if isinstance(data.get("sources"), list) else []
            first_source_uri = None
            if sources and isinstance(sources[0], dict):
                first_source_uri = sources[0].get("uri")
            verification = data.get("verification") if isinstance(data.get("verification"), dict) else {}
            verification_status = str(verification.get("status") or "").lower()
            score_raw = data.get("score")
            confidence = float(score_raw) if isinstance(score_raw, (int, float)) else 50.0

            if not first_source_uri and verification_status != "valid":
                return ProviderAttemptOutcome(
                    provider_id=self.provider_id,
                    provider_name=self.display_name,
                    status="no_results",
                    message="Hunter.io returned an unverified pattern guess with no public source; discarded per anti-fabrication rules.",
                )

            return ProviderAttemptOutcome(
                provider_id=self.provider_id,
                provider_name=self.display_name,
                status="ok",
                message=f"Hunter.io discovered contact for {founder.full_name}.",
                candidates=[
                    EnrichedContactCandidate(
                        email=email,
                        source_url=str(first_source_uri) if first_source_uri else startup.website,
                        source_type="hunter_io",
                        confidence_level=max(0.0, min(100.0, confidence)),
                        is_official_public=bool(first_source_uri),
                        provider_status=verification_status or None,
                        notes=f"Returned by Hunter.io email-finder (score {round(confidence)}/100).",
                    )
                ],
            )
        except httpx.TimeoutException:
            return ProviderAttemptOutcome(
                provider_id=self.provider_id,
                provider_name=self.display_name,
                status="timeout",
                message="Hunter.io request timed out.",
            )
        except httpx.RequestError as exc:
            return ProviderAttemptOutcome(
                provider_id=self.provider_id,
                provider_name=self.display_name,
                status="error",
                message=f"Network error contacting Hunter.io ({type(exc).__name__}).",
            )
        except (ValueError, KeyError, TypeError):
            return ProviderAttemptOutcome(
                provider_id=self.provider_id,
                provider_name=self.display_name,
                status="error",
                message="Hunter.io returned unreadable JSON.",
            )


class CustomEnrichmentProvider(ContactEnrichmentProvider):
    """Generic optional HTTPS contact enrichment provider via ENRICHMENT_API_URL."""

    provider_id = "custom_provider"
    display_name = "Configured Enrichment Provider"

    def discover(
        self,
        *,
        founder: Founder,
        startup: Startup,
        settings: Settings,
    ) -> ProviderAttemptOutcome:
        endpoint = settings.enrichment_api_url.strip()
        if not endpoint:
            return ProviderAttemptOutcome(
                provider_id=self.provider_id,
                provider_name=self.display_name,
                status="skipped_missing_credentials",
                message="Custom enrichment endpoint not configured (optional).",
            )

        headers = {"Accept": "application/json"}
        if settings.enrichment_api_key.strip():
            headers["Authorization"] = f"Bearer {settings.enrichment_api_key.strip()}"

        try:
            with httpx.Client(timeout=settings.discovery_timeout_seconds) as client:
                resp = client.get(
                    endpoint,
                    params={
                        "founder_name": founder.full_name,
                        "company_name": startup.name,
                        "domain": extract_domain_from_url(startup.website) or "",
                    },
                    headers=headers,
                )
            if resp.status_code == 429:
                return ProviderAttemptOutcome(
                    provider_id=self.provider_id,
                    provider_name=self.display_name,
                    status="rate_limited",
                    message="Custom enrichment provider rate limit reached (HTTP 429).",
                )
            if resp.status_code >= 400:
                return ProviderAttemptOutcome(
                    provider_id=self.provider_id,
                    provider_name=self.display_name,
                    status="error",
                    message=f"Custom enrichment provider returned HTTP {resp.status_code}.",
                )

            payload = resp.json()
            raw_items = payload.get("contacts") if isinstance(payload, dict) else []
            if not isinstance(raw_items, list) or not raw_items:
                return ProviderAttemptOutcome(
                    provider_id=self.provider_id,
                    provider_name=self.display_name,
                    status="no_results",
                    message="Custom enrichment provider returned no contacts.",
                )

            candidates: List[EnrichedContactCandidate] = []
            for item in raw_items:
                if not isinstance(item, dict):
                    continue
                email = str(item.get("email") or "").strip().lower()
                if not email:
                    continue
                candidates.append(
                    EnrichedContactCandidate(
                        email=email,
                        source_url=item.get("source_url") or startup.website,
                        source_type="custom_enrichment_provider",
                        confidence_level=float(item.get("confidence", 60.0)),
                        is_official_public=bool(item.get("source_url")),
                        notes=str(item.get("notes") or "Returned by configured enrichment provider."),
                    )
                )

            return ProviderAttemptOutcome(
                provider_id=self.provider_id,
                provider_name=self.display_name,
                status="ok" if candidates else "no_results",
                message=(
                    f"Custom provider returned {len(candidates)} candidate contact(s)."
                    if candidates
                    else "Custom provider returned no usable email addresses."
                ),
                candidates=candidates,
            )
        except httpx.TimeoutException:
            return ProviderAttemptOutcome(
                provider_id=self.provider_id,
                provider_name=self.display_name,
                status="timeout",
                message="Custom enrichment provider request timed out.",
            )
        except httpx.RequestError as exc:
            return ProviderAttemptOutcome(
                provider_id=self.provider_id,
                provider_name=self.display_name,
                status="error",
                message=f"Network error contacting custom enrichment provider ({type(exc).__name__}).",
            )
        except (ValueError, KeyError, TypeError):
            return ProviderAttemptOutcome(
                provider_id=self.provider_id,
                provider_name=self.display_name,
                status="error",
                message="Custom enrichment provider returned invalid JSON.",
            )


def _sync_founder_primary_contact(db: Session, founder: Founder) -> None:
    """Keep Founder.email / email_status aligned with the highest-confidence valid contact."""
    contacts = list(
        db.scalars(
            select(FounderContact)
            .where(FounderContact.founder_id == founder.id)
            .order_by(FounderContact.is_primary.desc(), FounderContact.confidence_level.desc(), FounderContact.id.asc())
        ).all()
    )
    if not contacts:
        return

    non_invalid = [c for c in contacts if c.verification_status != VERIFICATION_INVALID]
    if non_invalid:
        best = non_invalid[0]
        founder.email = best.email
        founder.email_status = best.verification_status
        provenance_value = (
            "verified"
            if best.verification_status == VERIFICATION_PROVIDER_VERIFIED
            else "publicly_listed"
        )
    else:
        founder.email = None
        founder.email_status = "missing"
        provenance_value = "invalid"

    if founder.field_provenance is None:
        founder.field_provenance = {}
    founder.field_provenance = {
        **founder.field_provenance,
        "email": provenance_value,
    }


def upsert_verified_contact(
    db: Session,
    *,
    founder: Founder,
    startup: Startup,
    candidate: EnrichedContactCandidate,
    settings: Optional[Settings] = None,
    check_mx: bool = True,
    check_provider: bool = True,
) -> tuple[FounderContact, bool]:
    """Verify and upsert a contact cleanly, enforcing duplicate prevention by (founder_id, email)."""
    normalized_email = candidate.email.strip().lower()
    outcome = verify_contact_email(
        normalized_email,
        source_type=candidate.source_type,
        is_publicly_listed_official=candidate.is_official_public,
        settings=settings,
        check_mx=check_mx,
        check_provider=check_provider,
        initial_confidence=candidate.confidence_level,
    )

    if candidate.provider_status == "valid" and outcome.verification_status != VERIFICATION_INVALID:
        outcome.verification_status = VERIFICATION_PROVIDER_VERIFIED
        outcome.verification_method = "provider_verification"
        outcome.confidence_level = max(outcome.confidence_level, candidate.confidence_level, 85.0)
        outcome.provider_name = outcome.provider_name or candidate.source_type

    existing = db.scalar(
        select(FounderContact).where(
            FounderContact.founder_id == founder.id,
            FounderContact.email == normalized_email,
        )
    )
    now = datetime.now(timezone.utc)
    created = existing is None

    if existing is None:
        contact = FounderContact(
            founder_id=founder.id,
            startup_id=startup.id,
            email=normalized_email,
            source_url=candidate.source_url,
            source_type=candidate.source_type,
            date_discovered=now,
            verification_method=outcome.verification_method,
            verification_timestamp=outcome.verified_at,
            confidence_level=outcome.confidence_level,
            verification_status=outcome.verification_status,
            verification_notes=outcome.details,
            is_primary=outcome.verification_status != VERIFICATION_INVALID,
        )
        db.add(contact)
        db.flush()
    else:
        contact = existing
        if candidate.source_url and not contact.source_url:
            contact.source_url = candidate.source_url
        contact.source_type = candidate.source_type or contact.source_type
        contact.verification_method = outcome.verification_method
        contact.verification_timestamp = outcome.verified_at
        contact.confidence_level = outcome.confidence_level
        contact.verification_status = outcome.verification_status
        contact.verification_notes = outcome.details
        contact.updated_at = now
        db.flush()

    audit_row = ContactVerificationRecord(
        contact_id=contact.id,
        verification_method=outcome.verification_method,
        verification_status=outcome.verification_status,
        confidence_level=outcome.confidence_level,
        details=outcome.details,
        mx_hosts=outcome.mx_hosts,
        provider_name=outcome.provider_name,
        verified_at=outcome.verified_at,
    )
    db.add(audit_row)

    if candidate.source_url:
        existing_src = db.scalar(
            select(FounderSource).where(
                FounderSource.founder_id == founder.id,
                FounderSource.source_url == candidate.source_url,
            )
        )
        if existing_src is None:
            db.add(
                FounderSource(
                    founder_id=founder.id,
                    source_url=candidate.source_url,
                    source_type=candidate.source_type,
                    provenance_status=(
                        "verified"
                        if outcome.verification_status == VERIFICATION_PROVIDER_VERIFIED
                        else VERIFICATION_PUBLICLY_LISTED
                    ),
                    claim_supported=f"Public contact reference for {founder.full_name}: {normalized_email}",
                    last_verified_at=now,
                )
            )

    _sync_founder_primary_contact(db, founder)
    return contact, created


class ContactEnrichmentService:
    """Extensible orchestrator across public-source & configurable enrichment providers."""

    def __init__(self, providers: Optional[Sequence[ContactEnrichmentProvider]] = None) -> None:
        self.providers: List[ContactEnrichmentProvider] = (
            list(providers)
            if providers is not None
            else [
                OfficialWebsiteContactProvider(),
                HunterEnrichmentProvider(),
                CustomEnrichmentProvider(),
            ]
        )

    def discover_for_founder(
        self,
        db: Session,
        *,
        founder: Founder,
        settings: Optional[Settings] = None,
        check_mx: bool = True,
        check_provider_verify: bool = True,
    ) -> dict:
        """Run all registered enrichment providers cleanly, verify results, and avoid duplicates."""
        cfg = settings or get_settings()
        startup = founder.startup
        if startup is None:
            startup = db.get(Startup, founder.startup_id)
        if startup is None:
            raise ValueError(f"Startup {founder.startup_id} not found for founder {founder.id}.")

        outcomes: List[ProviderAttemptOutcome] = []
        collected_by_email: dict[str, EnrichedContactCandidate] = {}

        for provider in self.providers:
            res = provider.discover(founder=founder, startup=startup, settings=cfg)
            outcomes.append(res)
            for cand in res.candidates:
                email_key = cand.email.strip().lower()
                if not email_key:
                    continue
                if email_key not in collected_by_email:
                    collected_by_email[email_key] = cand
                else:
                    # Merge higher confidence / source URL without creating duplicate candidates
                    prev = collected_by_email[email_key]
                    if cand.confidence_level > prev.confidence_level:
                        prev.confidence_level = cand.confidence_level
                    if cand.source_url and not prev.source_url:
                        prev.source_url = cand.source_url
                    if cand.is_official_public:
                        prev.is_official_public = True

        newly_created = 0
        persisted_contacts: List[FounderContact] = []
        for cand in collected_by_email.values():
            contact, created = upsert_verified_contact(
                db,
                founder=founder,
                startup=startup,
                candidate=cand,
                settings=cfg,
                check_mx=check_mx,
                check_provider=check_provider_verify,
            )
            if created:
                newly_created += 1
            persisted_contacts.append(contact)

        db.commit()

        existing_all = list(
            db.scalars(
                select(FounderContact)
                .where(FounderContact.founder_id == founder.id)
                .order_by(FounderContact.is_primary.desc(), FounderContact.confidence_level.desc())
            ).all()
        )

        if persisted_contacts:
            summary_msg = f"Verified and saved {len(persisted_contacts)} contact(s) ({newly_created} new)."
        elif existing_all:
            summary_msg = "Discovery finished with no additional public email addresses found."
        else:
            summary_msg = "No publicly available email found from accessible official sources or configured providers."

        return {
            "founder_id": founder.id,
            "startup_id": startup.id,
            "discovered_count": len(persisted_contacts),
            "newly_created_count": newly_created,
            "contacts": existing_all,
            "provider_outcomes": outcomes,
            "message": summary_msg,
        }

    def reverify_contact(
        self,
        db: Session,
        *,
        contact: FounderContact,
        settings: Optional[Settings] = None,
        check_mx: bool = True,
        check_provider: bool = True,
    ) -> FounderContact:
        """Re-run staged verification on an existing contact and append audit record."""
        cfg = settings or get_settings()
        is_official = contact.source_type in {"official_website", "public_announcement"}
        outcome = verify_contact_email(
            contact.email,
            source_type=contact.source_type,
            is_publicly_listed_official=is_official,
            settings=cfg,
            check_mx=check_mx,
            check_provider=check_provider,
            initial_confidence=contact.confidence_level,
        )

        contact.verification_method = outcome.verification_method
        contact.verification_timestamp = outcome.verified_at
        contact.confidence_level = outcome.confidence_level
        contact.verification_status = outcome.verification_status
        contact.verification_notes = outcome.details
        contact.is_primary = outcome.verification_status != VERIFICATION_INVALID
        contact.updated_at = datetime.now(timezone.utc)

        db.add(
            ContactVerificationRecord(
                contact_id=contact.id,
                verification_method=outcome.verification_method,
                verification_status=outcome.verification_status,
                confidence_level=outcome.confidence_level,
                details=outcome.details,
                mx_hosts=outcome.mx_hosts,
                provider_name=outcome.provider_name,
                verified_at=outcome.verified_at,
            )
        )

        founder = db.get(Founder, contact.founder_id)
        if founder is not None:
            _sync_founder_primary_contact(db, founder)

        db.commit()
        db.refresh(contact)
        return contact
