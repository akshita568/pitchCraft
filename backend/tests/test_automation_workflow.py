"""Comprehensive tests for background outreach automation, settings, follow-up assistance, and safe bulk workspace."""

from __future__ import annotations

from datetime import datetime, timezone
from urllib.parse import parse_qs, urlparse

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from app.config import Settings, get_settings
from app.database import build_engine, get_db, init_db
from app.main import create_app
from app.models.automation import AutomationJob
from app.models.email_draft import EmailDraft
from app.models.founder import Founder
from app.models.founder_contact import FounderContact
from app.models.profile import Profile
from app.models.startup import Startup
from app.services import email_providers, email_verifier, founder_discovery, matching_service
from app.services.automation_runner import get_automation_runner


def _setup_automation_env(tmp_path):
    db_file = tmp_path / "automation_test.db"
    settings = Settings(
        app_env="test",
        database_url=f"sqlite:///{db_file.as_posix()}",
        seed_demo_data=False,
        google_client_id="test-google-client-id.apps.googleusercontent.com",
        google_client_secret="test-google-client-secret",
        google_oauth_redirect_uri="http://127.0.0.1:8000/api/email-accounts/gmail/callback",
        oauth_frontend_redirect_url="http://127.0.0.1:5173/settings",
        oauth_token_encryption_key="automation-test-key-32-bytes-secret",
        real_send_min_interval_seconds=0,
        discovery_rate_limit_seconds=0.0,
    )
    engine = build_engine(settings.database_url)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
    init_db(engine)

    with TestingSessionLocal() as db:
        profile = Profile(
            full_name="Kabir Sharma",
            email="kabir@example.com",
            programming_languages=["Python", "TypeScript"],
            frameworks=["FastAPI", "React"],
            tools=["PostgreSQL"],
            skills=["Backend APIs", "Developer Tooling"],
            interests=["Developer Tools", "FinTech"],
            career_goals="Join an early-stage Developer Tools or FinTech team in Bengaluru.",
            education=[{"institution": "IIT Madras", "degree": "B.Tech CS"}],
            projects=[{"name": "APIProbe", "description": "FastAPI automated load and contract tester."}],
        )
        s1 = Startup(
            name="DevPulse India",
            website="https://devpulse.example.in",
            industry="Developer Tools",
            headquarters="Bengaluru, India",
            description="Developer observability and FastAPI telemetry suite.",
            stage="Seed",
            source_url="https://devpulse.example.in/about",
            date_researched="2026-12-01",
            provenance_status="publicly_listed",
            is_demo=False,
        )
        s2 = Startup(
            name="PayMesh Systems",
            website="https://paymesh.example.in",
            industry="FinTech",
            headquarters="Mumbai, India",
            description="API ledger infrastructure for startups.",
            stage="Pre-Seed",
            source_url="https://paymesh.example.in/about",
            date_researched="2026-12-01",
            provenance_status="publicly_listed",
            is_demo=False,
        )
        db.add_all([profile, s1, s2])
        db.flush()

        f1 = Founder(
            startup_id=s1.id,
            full_name="Vikram Rao",
            role="Co-Founder & CTO",
            biography="Built backend telemetry pipelines in Python and FastAPI.",
            education=[],
            experience=["Built developer infrastructure"],
            email=None,
            email_status="missing",
            source_url="https://devpulse.example.in/team",
            provenance_status="publicly_listed",
            is_demo=False,
        )
        f2 = Founder(
            startup_id=s2.id,
            full_name="Neha Joshi",
            role="Founder & CEO",
            biography="Focused on FinTech ledgers and TypeScript developer SDKs.",
            education=[],
            experience=[],
            email=None,
            email_status="missing",
            source_url="https://paymesh.example.in/team",
            provenance_status="publicly_listed",
            is_demo=False,
        )
        db.add_all([f1, f2])
        db.commit()
        ids = {"profile_id": profile.id, "f1_id": f1.id, "f2_id": f2.id}

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app = create_app()
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = lambda: settings
    client = TestClient(app)
    return client, TestingSessionLocal, engine, settings, ids


def test_automation_settings_background_job_transparency_and_retry(tmp_path, monkeypatch):
    """Test automation settings, non-blocking 202 job queue, partial failure isolation, transparency, and retry."""
    client, SessionLocal, engine, _settings, ids = _setup_automation_env(tmp_path)
    monkeypatch.setattr(matching_service, "_load_sentence_transformer", lambda _name: None)
    monkeypatch.setattr(
        founder_discovery,
        "check_robots_txt_allowed",
        lambda url, user_agent="": (True, "Allowed"),
    )
    monkeypatch.setattr(
        email_verifier,
        "resolve_mx_records",
        lambda domain, timeout_seconds=3.0: (True, ["mx.devpulse.example.in"], "Resolved MX"),
    )

    fail_state = {"fail_second": True}

    class _MockDiscoveryClient:
        def __init__(self, *a, **kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def get(self, url, **kwargs):
            if "paymesh.example.in" in url and fail_state["fail_second"]:
                raise RuntimeError("Simulated upstream scraper exception")

            class _Resp:
                status_code = 200
                headers = {"content-type": "text/html"}

                def __init__(self, u, html):
                    self.url = u
                    self.text = html

            if "devpulse.example.in" in url:
                return _Resp(
                    "https://devpulse.example.in/team",
                    "<html><body>Vikram Rao <a href='mailto:vikram@devpulse.example.in'>Email</a></body></html>",
                )
            # PayMesh website lists NO email -> should NOT be fabricated!
            return _Resp("https://paymesh.example.in/team", "<html><body>Neha Joshi - CEO</body></html>")

        def post(self, url, **kwargs):
            raise httpx.ConnectError("Ollama mocked offline")

    monkeypatch.setattr(founder_discovery.httpx, "Client", _MockDiscoveryClient)

    try:
        # 1. Update automation settings
        put_resp = client.put(
            "/api/automation/settings",
            json={
                "profile_id": ids["profile_id"],
                "discovery_enabled": True,
                "preferred_industries": ["Developer Tools", "FinTech"],
                "preferred_locations": [],
                "startup_stages": [],
                "keywords": ["FastAPI", "Python"],
                "min_match_score": 10.0,
                "max_founders_per_job": 5,
                "contact_enrichment_enabled": True,
                "auto_draft_enabled": True,
                "auto_followup_suggestions_enabled": True,
                "suggested_followup_days": 5,
            },
        )
        assert put_resp.status_code == 200
        assert put_resp.json()["min_match_score"] == 10.0
        assert put_resp.json()["suggested_followup_days"] == 5

        # 2. Enqueue job -> immediate non-blocking 202 response
        start_resp = client.post("/api/automation/jobs", json={"profile_id": ids["profile_id"]})
        assert start_resp.status_code == 202
        job_id = start_resp.json()["id"]
        assert start_resp.json()["status"] in {"queued", "running", "completed", "completed_with_errors"}

        # Await worker deterministically via runner Future
        get_automation_runner().wait_for_job(job_id, timeout=15.0)

        job_resp = client.get(f"/api/automation/jobs/{job_id}")
        assert job_resp.status_code == 200
        job = job_resp.json()
        assert job["status"] == "completed_with_errors", job
        assert job["failed_tasks_count"] == 1, job["failed_tasks"]
        assert job["progress_percent"] == 100
        assert job["founders_discovered"] == 2
        assert job["founders_matched"] == 2
        # Only DevPulse had a real public email; PayMesh must NOT invent neha@paymesh.example.in!
        assert job["contacts_found"] == 1
        assert job["drafts_generated"] == 2

        with SessionLocal() as db:
            neha_contacts = list(
                db.scalars(select(FounderContact).where(FounderContact.founder_id == ids["f2_id"])).all()
            )
            assert neha_contacts == []
            drafts = list(db.scalars(select(EmailDraft)).all())
            # All auto-generated drafts MUST stay in 'needs_review' and NEVER auto-send
            assert len(drafts) == 2
            assert all(d.status == "needs_review" for d in drafts)
            assert all(d.approved_at is None for d in drafts)

        # Verify transparency report explains everything searched, found, and requiring verification/approval
        log = job["transparency_log"]
        assert "Developer Tools" in log["searched"]["industries"]
        assert len(log["manual_verification_required"]) >= 1
        assert "no emails were sent automatically" in log["approval_required"].lower()

        # 3. Retry job -> must NOT duplicate existing contacts or existing active drafts
        fail_state["fail_second"] = False
        retry_resp = client.post(f"/api/automation/jobs/{job_id}/retry")
        assert retry_resp.status_code == 202
        get_automation_runner().wait_for_job(job_id, timeout=15.0)
        retried = client.get(f"/api/automation/jobs/{job_id}").json()
        assert retried["status"] == "completed"
        assert retried["drafts_generated"] == 0  # Zero duplicate drafts!
        with SessionLocal() as db:
            total_drafts = db.scalar(select(func.count(EmailDraft.id)))
            assert total_drafts == 2
    finally:
        engine.dispose()


def test_bulk_organization_and_followup_assistance_lifecycle(tmp_path, monkeypatch):
    """Test bulk triage blocking bulk approval/send, and full post-send follow-up lifecycle."""
    client, SessionLocal, engine, _settings, ids = _setup_automation_env(tmp_path)
    monkeypatch.setattr(matching_service, "_load_sentence_transformer", lambda _name: None)

    try:
        # Seed a verified contact for Vikram & create two drafts
        with SessionLocal() as db:
            db.add(
                FounderContact(
                    founder_id=ids["f1_id"],
                    startup_id=db.get(Founder, ids["f1_id"]).startup_id,
                    email="vikram@devpulse.example.in",
                    source_url="https://devpulse.example.in/team",
                    source_type="official_website",
                    verification_method="provider_verification",
                    verification_timestamp=datetime.now(timezone.utc),
                    confidence_level=96.0,
                    verification_status="provider_verified",
                    is_primary=True,
                )
            )
            d1 = EmailDraft(
                profile_id=ids["profile_id"],
                founder_id=ids["f1_id"],
                subject="Python & FastAPI telemetry feedback for DevPulse",
                body="Hi Vikram, saw DevPulse's FastAPI telemetry suite and wanted to reach out about engineering internships.",
                tone="Concise Founder Note",
                status="draft",
            )
            d2 = EmailDraft(
                profile_id=ids["profile_id"],
                founder_id=ids["f2_id"],
                subject="FinTech TypeScript SDK feedback for PayMesh",
                body="Hi Neha, saw PayMesh's ledger SDKs and would value connecting.",
                tone="Concise Founder Note",
                status="draft",
            )
            db.add_all([d1, d2])
            db.commit()
            d1_id, d2_id = d1.id, d2.id

        # 1. Bulk organize: allow needs_review / follow_up_due / archived, STRICTLY block approved/submitted
        bad_bulk = client.post(
            "/api/outreach/bulk-status",
            json={"draft_ids": [d1_id, d2_id], "email_status": "approved"},
        )
        assert bad_bulk.status_code == 403

        ok_bulk = client.post(
            "/api/outreach/bulk-status",
            json={"draft_ids": [d1_id, d2_id], "email_status": "needs_review"},
        )
        assert ok_bulk.status_code == 200
        assert ok_bulk.json()["updated_count"] == 2

        # Cannot generate follow-up BEFORE initial email is submitted
        early_fu = client.post(f"/api/emails/{d1_id}/followup/generate")
        assert early_fu.status_code == 400

        # 2. Mock Gmail OAuth connect + send d1 cleanly
        class _FakeResp:
            def __init__(self, status_code: int, data: dict):
                self.status_code = status_code
                self._data = data
                self.text = ""

            def json(self):
                return self._data

        class _MockOAuthClient:
            def __init__(self, *a, **kw):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def post(self, url, **kwargs):
                if "oauth2.googleapis.com/token" in url:
                    return _FakeResp(
                        200,
                        {
                            "access_token": "tok-123",
                            "refresh_token": "ref-123",
                            "expires_in": 3600,
                            "scope": "openid https://www.googleapis.com/auth/userinfo.email https://www.googleapis.com/auth/gmail.send",
                        },
                    )
                if "gmail.googleapis.com/gmail/v1/users/me/messages/send" in url:
                    return _FakeResp(200, {"id": f"gmail-auto-{len(sent_counter)}"})
                return _FakeResp(404, {})

            def get(self, url, **kwargs):
                return _FakeResp(200, {"email": "kabir.sender@example.com", "name": "Kabir Sharma"})

        sent_counter = []
        monkeypatch.setattr(email_providers.httpx, "Client", _MockOAuthClient)
        start_auth = client.post("/api/email-accounts/gmail/connect-url").json()["authorization_url"]
        state = parse_qs(urlparse(start_auth).query)["state"][0]
        assert client.post("/api/email-accounts/gmail/callback", json={"code": "ok", "state": state}).status_code == 200

        # Configure suggested follow-up days = 6
        client.put(
            "/api/automation/settings",
            json={
                "profile_id": ids["profile_id"],
                "auto_followup_suggestions_enabled": True,
                "suggested_followup_days": 6,
            },
        )

        # Approve & send d1 individually
        assert client.post(f"/api/emails/{d1_id}/approve", json={"confirm_approve": True}).status_code == 200
        sent_counter.append(1)
        send_d1 = client.post(f"/api/emails/{d1_id}/send", json={"confirm_send": True})
        assert send_d1.status_code == 200

        d1_after = client.get(f"/api/emails/{d1_id}").json()
        assert d1_after["followup_status"] == "suggested"
        assert d1_after["suggested_followup_at"] is not None

        # 3. Generate follow-up draft -> created as 'needs_review', NEVER auto-sent!
        fu_resp = client.post(f"/api/emails/{d1_id}/followup/generate")
        assert fu_resp.status_code == 201
        fu = fu_resp.json()
        assert fu["is_followup"] is True
        assert fu["parent_draft_id"] == d1_id
        assert fu["status"] == "needs_review"
        assert fu["approved_at"] is None

        # Repeated follow-up generation prevented (409)
        dup_fu = client.post(f"/api/emails/{d1_id}/followup/generate")
        assert dup_fu.status_code == 409

        # Cannot generate a nested follow-up from a follow-up draft (400)
        nested_fu = client.post(f"/api/emails/{fu['id']}/followup/generate")
        assert nested_fu.status_code == 400

        # Approve & send follow-up -> marks parent followup_status = 'sent'
        assert client.post(f"/api/emails/{fu['id']}/approve", json={"confirm_approve": True}).status_code == 200
        sent_counter.append(2)
        send_fu = client.post(f"/api/emails/{fu['id']}/send", json={"confirm_send": True})
        assert send_fu.status_code == 200
        assert client.get(f"/api/emails/{d1_id}").json()["followup_status"] == "sent"

        # Test canceling a suggested follow-up permanently blocks future generation
        with SessionLocal() as db:
            d3 = EmailDraft(
                profile_id=ids["profile_id"],
                founder_id=ids["f1_id"],
                subject="Cancelable pitch test",
                body="Hi Vikram, checking on APIProbe alignment.",
                tone="Concise Founder Note",
                status="submitted",
                followup_status="suggested",
            )
            db.add(d3)
            db.commit()
            d3_id = d3.id

        cancel_resp = client.post(f"/api/emails/{d3_id}/followup/cancel")
        assert cancel_resp.status_code == 200
        assert cancel_resp.json()["followup_status"] == "canceled"
        after_cancel_gen = client.post(f"/api/emails/{d3_id}/followup/generate")
        assert after_cancel_gen.status_code == 409
    finally:
        engine.dispose()
