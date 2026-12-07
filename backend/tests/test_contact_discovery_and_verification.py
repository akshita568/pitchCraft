"""Comprehensive tests for founder contact discovery, enrichment reliability, provenance, and email verification."""

from __future__ import annotations

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from app.config import Settings
from app.database import build_engine, init_db
from app.models.founder import Founder
from app.models.founder_contact import ContactVerificationRecord, FounderContact
from app.models.startup import Startup
from app.services import contact_enrichment, email_verifier, founder_discovery
from app.services.contact_enrichment import (
    ContactEnrichmentService,
    CustomEnrichmentProvider,
    EnrichedContactCandidate,
    HunterEnrichmentProvider,
    OfficialWebsiteContactProvider,
    upsert_verified_contact,
)
from app.services.email_verifier import (
    VERIFICATION_INVALID,
    VERIFICATION_MX_CHECKED,
    VERIFICATION_PROVIDER_VERIFIED,
    VERIFICATION_PUBLICLY_LISTED,
    VERIFICATION_SYNTAX_CHECKED,
    VERIFICATION_UNVERIFIED,
    verify_contact_email,
)


def _create_session_and_seed(tmp_path):
    db_file = tmp_path / "contacts_test.db"
    engine = build_engine(f"sqlite:///{db_file.as_posix()}")
    init_db(engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
    db = SessionLocal()
    startup = Startup(
        name="Kovai Labs",
        website="https://kovailabs.in",
        industry="Developer Tools",
        headquarters="Bengaluru, India",
        description="Automated code quality tooling.",
        stage="Seed",
        source_url="https://kovailabs.in/about",
        date_researched="2026-12-01",
        provenance_status="publicly_listed",
        is_demo=False,
    )
    db.add(startup)
    db.flush()
    founder = Founder(
        startup_id=startup.id,
        full_name="Ananya Iyer",
        role="Co-Founder & CEO",
        linkedin_url="https://www.linkedin.com/in/ananya-iyer-example",
        biography="Built distributed systems before founding Kovai Labs.",
        email=None,
        email_status="missing",
        source_url="https://kovailabs.in/team",
        provenance_status="publicly_listed",
        is_demo=False,
    )
    db.add(founder)
    db.commit()
    db.refresh(founder)
    db.refresh(startup)
    return engine, db, startup, founder


def test_verification_statuses_and_mx_never_claims_provider_verified(tmp_path, monkeypatch):
    """Test syntax_checked, mx_checked, provider_verified, publicly_listed, unverified, and invalid."""
    cfg_no_key = Settings(app_env="test", hunter_api_key="")

    # 1. Invalid syntax
    invalid_syntax = verify_contact_email("not-an-email", settings=cfg_no_key)
    assert invalid_syntax.verification_status == VERIFICATION_INVALID
    assert invalid_syntax.confidence_level == 0.0

    # 2. Valid syntax + active MX ONLY -> MUST be mx_checked, NEVER provider_verified
    monkeypatch.setattr(
        email_verifier,
        "resolve_mx_records",
        lambda domain, timeout_seconds=3.0: (True, ["aspmx.l.google.com"], "Resolved 1 MX record."),
    )
    mx_only = verify_contact_email(
        "ananya@kovailabs.in",
        is_publicly_listed_official=False,
        settings=cfg_no_key,
    )
    assert mx_only.verification_status == VERIFICATION_MX_CHECKED
    assert mx_only.verification_status != VERIFICATION_PROVIDER_VERIFIED
    assert "not that this specific mailbox exists" in mx_only.details.lower()
    assert mx_only.mx_hosts == ["aspmx.l.google.com"]

    # 3. Valid syntax + DNS unreachable -> degrades honestly to syntax_checked
    monkeypatch.setattr(
        email_verifier,
        "resolve_mx_records",
        lambda domain, timeout_seconds=3.0: (None, [], "DNS MX lookup timed out."),
    )
    syntax_only = verify_contact_email(
        "ananya@kovailabs.in",
        is_publicly_listed_official=False,
        settings=cfg_no_key,
    )
    assert syntax_only.verification_status == VERIFICATION_SYNTAX_CHECKED

    # 4. Official website source keeps publicly_listed even with MX checked (without claiming provider verification)
    monkeypatch.setattr(
        email_verifier,
        "resolve_mx_records",
        lambda domain, timeout_seconds=3.0: (True, ["mx.zoho.com"], "Resolved 1 MX record."),
    )
    official = verify_contact_email(
        "ananya@kovailabs.in",
        is_publicly_listed_official=True,
        settings=cfg_no_key,
    )
    assert official.verification_status == VERIFICATION_PUBLICLY_LISTED

    # 5. Authoritative missing MX / NXDOMAIN -> invalid
    monkeypatch.setattr(
        email_verifier,
        "resolve_mx_records",
        lambda domain, timeout_seconds=3.0: (False, [], "No MX records published."),
    )
    bad_mx = verify_contact_email("ananya@dead-domain.invalidtest", settings=cfg_no_key)
    assert bad_mx.verification_status == VERIFICATION_INVALID

    # 6. Provider verification valid vs inconclusive (unverified)
    monkeypatch.setattr(
        email_verifier,
        "resolve_mx_records",
        lambda domain, timeout_seconds=3.0: (True, ["mx.kovailabs.in"], "Resolved 1 MX record."),
    )
    cfg_with_key = Settings(app_env="test", hunter_api_key="test-key-redacted")

    class _ValidHunterResp:
        status_code = 200

        @staticmethod
        def json():
            return {"data": {"status": "valid", "score": 94}}

    monkeypatch.setattr(
        email_verifier.httpx,
        "Client",
        lambda *a, **kw: type(
            "_C",
            (),
            {
                "__enter__": lambda self: self,
                "__exit__": lambda self, *exc: False,
                "get": lambda self, *a, **kw: _ValidHunterResp(),
            },
        )(),
    )
    prov_ok = verify_contact_email("ananya@kovailabs.in", settings=cfg_with_key)
    assert prov_ok.verification_status == VERIFICATION_PROVIDER_VERIFIED
    assert prov_ok.confidence_level == 94.0

    # Inconclusive provider ("accept_all") on a non-public source without assuming validity
    class _AcceptAllResp:
        status_code = 200

        @staticmethod
        def json():
            return {"data": {"status": "accept_all", "score": 45}}

    monkeypatch.setattr(
        email_verifier.httpx,
        "Client",
        lambda *a, **kw: type(
            "_C",
            (),
            {
                "__enter__": lambda self: self,
                "__exit__": lambda self, *exc: False,
                "get": lambda self, *a, **kw: _AcceptAllResp(),
            },
        )(),
    )
    inconclusive = verify_contact_email(
        "ananya@kovailabs.in",
        check_mx=False,
        is_publicly_listed_official=False,
        settings=cfg_with_key,
    )
    assert inconclusive.verification_status in {VERIFICATION_SYNTAX_CHECKED, VERIFICATION_UNVERIFIED}


def test_discovery_respects_robots_blocks_linkedin_and_prevents_duplicates(tmp_path, monkeypatch):
    """Test public website extraction, LinkedIn block, robots.txt block, and duplicate prevention."""
    engine, db, startup, founder = _create_session_and_seed(tmp_path)
    try:
        # LinkedIn must always be blocked from scraping
        assert founder_discovery.is_prohibited_scraping_host("https://www.linkedin.com/in/ananya") is True
        assert founder_discovery.is_prohibited_scraping_host("https://kovailabs.in/team") is False

        urls = founder_discovery.build_official_candidate_urls(
            "https://kovailabs.in",
            "https://www.linkedin.com/in/ananya",
        )
        assert all("linkedin.com" not in u for u in urls)

        # Simulate allowed robots.txt and clean HTML mailto extraction
        monkeypatch.setattr(
            founder_discovery,
            "check_robots_txt_allowed",
            lambda url, user_agent="": (True, "Allowed by robots.txt"),
        )
        monkeypatch.setattr(
            email_verifier,
            "resolve_mx_records",
            lambda domain, timeout_seconds=3.0: (True, ["mx.kovailabs.in"], "Resolved 1 MX record."),
        )

        class _FakeResp:
            status_code = 200
            headers = {"content-type": "text/html"}
            url = "https://kovailabs.in/team"
            text = (
                "<html><body><h1>Leadership</h1>"
                "<p>Ananya Iyer (CEO) - <a href='mailto:ANANYA@kovailabs.in'>Email Ananya</a></p>"
                "</body></html>"
            )

        monkeypatch.setattr(
            founder_discovery.httpx,
            "Client",
            lambda *a, **kw: type(
                "_C",
                (),
                {
                    "__enter__": lambda self: self,
                    "__exit__": lambda self, *exc: False,
                    "get": lambda self, *a, **kw: _FakeResp(),
                },
            )(),
        )

        cfg = Settings(app_env="test", hunter_api_key="", discovery_rate_limit_seconds=0.0)
        svc = ContactEnrichmentService()

        first = svc.discover_for_founder(db, founder=founder, settings=cfg)
        assert first["discovered_count"] == 1
        assert first["newly_created_count"] == 1
        assert len(first["contacts"]) == 1
        c = first["contacts"][0]
        assert c.email == "ananya@kovailabs.in"
        assert c.founder_id == founder.id
        assert c.startup_id == startup.id
        assert c.source_url == "https://kovailabs.in/team"
        assert c.source_type == "official_website"
        assert c.date_discovered is not None
        assert c.verification_timestamp is not None
        assert c.verification_status == VERIFICATION_PUBLICLY_LISTED

        # Second discovery run MUST NOT create duplicate FounderContact row (uppercase vs lowercase)
        second = svc.discover_for_founder(db, founder=founder, settings=cfg)
        assert second["newly_created_count"] == 0
        contact_count = db.scalar(
            select(func.count(FounderContact.id)).where(FounderContact.founder_id == founder.id)
        )
        assert contact_count == 1
        # Two verification audit records should exist (one per run)
        verif_count = db.scalar(
            select(func.count(ContactVerificationRecord.id)).where(
                ContactVerificationRecord.contact_id == c.id
            )
        )
        assert verif_count == 2

        # robots.txt disallow skips fetching cleanly without returning fabricated emails
        monkeypatch.setattr(
            founder_discovery,
            "check_robots_txt_allowed",
            lambda url, user_agent="": (False, "Disallowed by robots.txt"),
        )
        page_blocked = founder_discovery.discover_public_website_contacts(
            founder_name=founder.full_name,
            website_url="https://kovailabs.in",
            settings=cfg,
        )
        assert page_blocked.candidates == []
        assert any("Disallowed by robots.txt" in w for w in page_blocked.warnings)
    finally:
        db.close()
        engine.dispose()


def test_missing_credentials_and_api_failures_never_crash_or_fabricate(tmp_path, monkeypatch):
    """Verify missing Hunter/custom keys, timeouts, 429 rate limits, and unverified guesses."""
    engine, db, startup, founder = _create_session_and_seed(tmp_path)
    try:
        hunter = HunterEnrichmentProvider()
        custom = CustomEnrichmentProvider()

        # 1. Missing credentials
        cfg_missing = Settings(app_env="test", hunter_api_key="", enrichment_api_url="")
        res_h = hunter.discover(founder=founder, startup=startup, settings=cfg_missing)
        res_c = custom.discover(founder=founder, startup=startup, settings=cfg_missing)
        assert res_h.status == "skipped_missing_credentials"
        assert res_h.candidates == []
        assert res_c.status == "skipped_missing_credentials"

        cfg_key = Settings(
            app_env="test",
            hunter_api_key="dummy-key",
            enrichment_api_url="https://enrichment.example.invalid/lookup",
        )

        # 2. HTTP 429 rate limit
        class _RateLimitResp:
            status_code = 429

        monkeypatch.setattr(
            contact_enrichment.httpx,
            "Client",
            lambda *a, **kw: type(
                "_C",
                (),
                {
                    "__enter__": lambda self: self,
                    "__exit__": lambda self, *exc: False,
                    "get": lambda self, *a, **kw: _RateLimitResp(),
                },
            )(),
        )
        res_429 = hunter.discover(founder=founder, startup=startup, settings=cfg_key)
        assert res_429.status == "rate_limited"
        assert res_429.candidates == []

        # 3. Network timeout
        def _raise_timeout(*a, **kw):
            raise httpx.TimeoutException("timed out")

        monkeypatch.setattr(
            contact_enrichment.httpx,
            "Client",
            lambda *a, **kw: type(
                "_C",
                (),
                {
                    "__enter__": lambda self: self,
                    "__exit__": lambda self, *exc: False,
                    "get": _raise_timeout,
                },
            )(),
        )
        res_to = hunter.discover(founder=founder, startup=startup, settings=cfg_key)
        assert res_to.status == "timeout"
        assert res_to.candidates == []

        # 4. Malformed JSON response
        class _BadJsonResp:
            status_code = 200

            @staticmethod
            def json():
                raise ValueError("invalid json")

        monkeypatch.setattr(
            contact_enrichment.httpx,
            "Client",
            lambda *a, **kw: type(
                "_C",
                (),
                {
                    "__enter__": lambda self: self,
                    "__exit__": lambda self, *exc: False,
                    "get": lambda self, *a, **kw: _BadJsonResp(),
                },
            )(),
        )
        res_bad = custom.discover(founder=founder, startup=startup, settings=cfg_key)
        assert res_bad.status == "error"
        assert res_bad.candidates == []

        # 5. Unverified naming-pattern guess from Hunter (no source URL, not valid) MUST be discarded
        class _PatternGuessResp:
            status_code = 200

            @staticmethod
            def json():
                return {
                    "data": {
                        "email": "ananya@kovailabs.in",
                        "score": 40,
                        "sources": [],
                        "verification": {"status": "unknown"},
                    }
                }

        monkeypatch.setattr(
            contact_enrichment.httpx,
            "Client",
            lambda *a, **kw: type(
                "_C",
                (),
                {
                    "__enter__": lambda self: self,
                    "__exit__": lambda self, *exc: False,
                    "get": lambda self, *a, **kw: _PatternGuessResp(),
                },
            )(),
        )
        res_guess = hunter.discover(founder=founder, startup=startup, settings=cfg_key)
        assert res_guess.status == "no_results"
        assert res_guess.candidates == []
    finally:
        db.close()
        engine.dispose()


def test_api_endpoints_discovery_verification_and_startup_search(client, monkeypatch):
    """End-to-end API route tests for /api/founders/{id}/discover-contacts, verify, and startup search."""
    # 1. Modular startup discovery query endpoint
    s_resp = client.get("/api/startups/discover/search", params={"q": "Developer"})
    assert s_resp.status_code == 200

    founders_resp = client.get("/api/founders")
    assert founders_resp.status_code == 200
    founders = founders_resp.json()
    assert len(founders) > 0
    founder_id = founders[0]["id"]

    # Initially contacts list endpoint responds cleanly
    c_init = client.get(f"/api/founders/{founder_id}/contacts")
    assert c_init.status_code == 200

    # Mock official website discovery cleanly for deterministic API test
    monkeypatch.setattr(
        founder_discovery,
        "check_robots_txt_allowed",
        lambda url, user_agent="": (True, "Allowed"),
    )
    monkeypatch.setattr(
        email_verifier,
        "resolve_mx_records",
        lambda domain, timeout_seconds=3.0: (True, ["mx1.example-mail.in"], "Resolved 1 MX record."),
    )

    founder_name = founders[0]["full_name"]
    first_tok = founder_name.split()[0].lower()

    class _WebsiteOkResp:
        status_code = 200
        headers = {"content-type": "text/html"}
        url = "https://official-startup.example.in/contact"
        text = (
            f"<html><body><p>Contact {founder_name}: "
            f"<a href='mailto:{first_tok}@official-startup.example.in'>mail</a></p></body></html>"
        )

    monkeypatch.setattr(
        founder_discovery.httpx,
        "Client",
        lambda *a, **kw: type(
            "_C",
            (),
            {
                "__enter__": lambda self: self,
                "__exit__": lambda self, *exc: False,
                "get": lambda self, *a, **kw: _WebsiteOkResp(),
            },
        )(),
    )

    disc_resp = client.post(f"/api/founders/{founder_id}/discover-contacts", json={})
    assert disc_resp.status_code == 200
    payload = disc_resp.json()
    assert payload["founder_id"] == founder_id
    assert payload["discovered_count"] == 1
    assert len(payload["contacts"]) == 1
    contact = payload["contacts"][0]
    assert contact["email"] == f"{first_tok}@official-startup.example.in"
    assert contact["source_url"] == "https://official-startup.example.in/contact"
    assert contact["source_type"] == "official_website"
    assert contact["verification_status"] == VERIFICATION_PUBLICLY_LISTED
    assert len(contact["verifications"]) >= 1

    # Provider outcomes report missing optional credentials cleanly without failing request
    assert any(p["status"] == "skipped_missing_credentials" for p in payload["provider_outcomes"])

    # Retry verification endpoint creates an additional VerificationRecord audit row
    contact_id = contact["id"]
    verify_resp = client.post(f"/api/founders/{founder_id}/contacts/{contact_id}/verify", json={})
    assert verify_resp.status_code == 200
    verified_payload = verify_resp.json()
    assert len(verified_payload["verifications"]) == len(contact["verifications"]) + 1

    # Founder detail includes discovered contacts & provenance cleanly
    detail_resp = client.get(f"/api/founders/{founder_id}")
    assert detail_resp.status_code == 200
    detail = detail_resp.json()
    assert len(detail["contacts"]) == 1
    assert detail["contacts"][0]["email"] == contact["email"]
