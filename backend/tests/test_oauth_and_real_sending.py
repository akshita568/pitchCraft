"""Comprehensive tests for Gmail OAuth connection, token encryption/expiry, explicit approval, verified sending, rate limits, timeouts, and duplicate prevention."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient
import httpx
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.config import Settings, get_settings
from app.database import Base, build_engine, get_db, init_db
from app.main import create_app
from app.models.email_account import ConnectedEmailAccount
from app.models.email_draft import EmailDraft
from app.models.founder import Founder
from app.models.founder_contact import FounderContact
from app.models.profile import Profile
from app.models.startup import Startup
from app.services import email_providers
from app.services.token_crypto import decrypt_secret, encrypt_secret


def _build_oauth_test_env(
    tmp_path,
    *,
    rate_limit_per_hour: int = 10,
    min_interval_seconds: int = 0,
):
    db_file = tmp_path / "oauth_send_test.db"
    settings = Settings(
        app_env="test",
        database_url=f"sqlite:///{db_file.as_posix()}",
        seed_demo_data=False,
        google_client_id="test-google-client-id.apps.googleusercontent.com",
        google_client_secret="test-google-client-secret",
        google_oauth_redirect_uri="http://127.0.0.1:8000/api/email-accounts/gmail/callback",
        oauth_frontend_redirect_url="http://127.0.0.1:5173/settings",
        oauth_token_encryption_key="unit-test-encryption-secret-32-chars",
        real_send_rate_limit_per_hour=rate_limit_per_hour,
        real_send_min_interval_seconds=min_interval_seconds,
        verified_test_emails="safe-tester@example.com",
        test_recipient_email="safe-tester@example.com",
    )
    engine = build_engine(settings.database_url)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
    init_db(engine)

    with TestingSessionLocal() as db:
        profile = Profile(
            full_name="Meera Nair",
            email="meera@example.com",
            skills=["Python", "FastAPI", "React"],
            interests=["Developer Tools"],
            career_goals="Build backend tools at early-stage Indian startups.",
        )
        startup = Startup(
            name="TestForge Labs",
            website="https://testforge.example.com",
            industry="Developer Tools",
            headquarters="Bengaluru, India",
            description="Automated API testing platform.",
            stage="Seed",
            source_url="https://testforge.example.com/about",
            date_researched="2026-12-01",
            provenance_status="publicly_listed",
            is_demo=False,
        )
        db.add_all([profile, startup])
        db.flush()

        founder = Founder(
            startup_id=startup.id,
            full_name="Rohan Verma",
            role="Co-Founder & CTO",
            biography="Built distributed build systems.",
            email="rohan@testforge.example.com",
            email_status="provider_verified",
            source_url="https://testforge.example.com/team",
            provenance_status="publicly_listed",
            is_demo=False,
        )
        db.add(founder)
        db.flush()

        contact = FounderContact(
            founder_id=founder.id,
            startup_id=startup.id,
            email="rohan@testforge.example.com",
            source_url="https://testforge.example.com/team",
            source_type="official_website",
            verification_method="provider_verification",
            verification_timestamp=datetime.now(timezone.utc),
            confidence_level=95.0,
            verification_status="provider_verified",
            verification_notes="Synthetic test fixture confirmed valid.",
            is_primary=True,
        )
        draft = EmailDraft(
            profile_id=profile.id,
            founder_id=founder.id,
            subject="FastAPI testing feedback for TestForge Labs",
            body=(
                "Hi Rohan, I noticed TestForge Labs is building automated API testing tools. "
                "I recently built a FastAPI trace runner and would value 10 minutes to learn about your engineering team."
            ),
            tone="Concise Founder Note",
            generation_method="template_fallback",
            personalisation_explanation="Aligned on FastAPI & automated testing.",
            facts_referenced=["TestForge Labs", "Developer Tools"],
            word_count=34,
            status="draft",
        )
        db.add_all([contact, draft])
        db.commit()
        ids = {
            "profile_id": profile.id,
            "startup_id": startup.id,
            "founder_id": founder.id,
            "contact_id": contact.id,
            "draft_id": draft.id,
        }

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


def _connect_mock_gmail(client: TestClient, monkeypatch, access_tok="access-secret-123", refresh_tok="refresh-secret-456"):
    class _FakeResp:
        def __init__(self, status_code: int, data: dict):
            self.status_code = status_code
            self._data = data
            self.text = ""

        def json(self):
            return self._data

    class _FakeHttpClient:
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
                        "access_token": access_tok,
                        "refresh_token": refresh_tok,
                        "expires_in": 3600,
                        "scope": "openid https://www.googleapis.com/auth/userinfo.email https://www.googleapis.com/auth/gmail.send",
                    },
                )
            if "oauth2.googleapis.com/revoke" in url:
                return _FakeResp(200, {})
            return _FakeResp(404, {})

        def get(self, url, **kwargs):
            if "openidconnect.googleapis.com/v1/userinfo" in url:
                return _FakeResp(200, {"email": "meera.sender@example.com", "name": "Meera Nair"})
            return _FakeResp(404, {})

    monkeypatch.setattr(email_providers.httpx, "Client", _FakeHttpClient)

    start_resp = client.post("/api/email-accounts/gmail/connect-url")
    assert start_resp.status_code == 200
    auth_url = start_resp.json()["authorization_url"]
    parsed = urlparse(auth_url)
    qs = parse_qs(parsed.query)
    assert "https://www.googleapis.com/auth/gmail.send" in qs["scope"][0]
    assert "https://mail.google.com" not in qs["scope"][0]
    state = qs["state"][0]

    cb_resp = client.post(
        "/api/email-accounts/gmail/callback",
        json={"code": "mock-auth-code", "state": state},
    )
    assert cb_resp.status_code == 200
    return cb_resp.json()["id"]


def test_oauth_connection_encryption_and_revocation(tmp_path, monkeypatch):
    """OAuth flow encrypts tokens at rest, never leaks tokens to UI, rejects CSRF state, and revokes cleanly."""
    client, SessionLocal, engine, settings, _ids = _build_oauth_test_env(tmp_path)
    try:
        # Invalid CSRF state rejected
        bad_cb = client.post(
            "/api/email-accounts/gmail/callback",
            json={"code": "abc", "state": "forged.signature"},
        )
        assert bad_cb.status_code == 400

        account_id = _connect_mock_gmail(client, monkeypatch, access_tok="plain-tok-xyz", refresh_tok="plain-ref-999")

        # Status API hides encrypted/plain tokens completely
        status_resp = client.get("/api/email-accounts/status")
        assert status_resp.status_code == 200
        status_data = status_resp.json()
        assert status_data["google_oauth_configured"] is True
        assert status_data["active_account"]["email"] == "meera.sender@example.com"
        assert "encrypted_access_token" not in status_data["active_account"]
        assert "access_token" not in status_data["active_account"]
        assert "plain-tok-xyz" not in status_resp.text

        # Database stores ciphertext, decrypts strictly on server
        with SessionLocal() as db:
            acct = db.get(ConnectedEmailAccount, account_id)
            assert acct is not None
            assert acct.encrypted_access_token != "plain-tok-xyz"
            assert acct.encrypted_refresh_token != "plain-ref-999"
            assert decrypt_secret(acct.encrypted_access_token, settings) == "plain-tok-xyz"
            assert decrypt_secret(acct.encrypted_refresh_token, settings) == "plain-ref-999"

        # Disconnect revokes access & wipes stored tokens
        disc_resp = client.post(
            f"/api/email-accounts/{account_id}/disconnect",
            json={"revoke_remote": True},
        )
        assert disc_resp.status_code == 200
        assert disc_resp.json()["account"]["status"] == "revoked"
        with SessionLocal() as db:
            acct = db.get(ConnectedEmailAccount, account_id)
            assert acct.encrypted_access_token is None
            assert acct.encrypted_refresh_token is None
    finally:
        engine.dispose()


def test_sending_gates_approval_verification_and_unauthorized_attempts(tmp_path, monkeypatch):
    """Enforce OAuth account presence, verified recipient status, and explicit re-approval after edits."""
    client, SessionLocal, engine, _settings, ids = _build_oauth_test_env(tmp_path)
    draft_id = ids["draft_id"]
    contact_id = ids["contact_id"]
    try:
        # 1. Manual status override to 'sent' or 'submitted' blocked
        assert (
            client.patch(f"/api/outreach/records/{draft_id}", json={"email_status": "sent"}).status_code
            == 403
        )
        assert (
            client.patch(f"/api/outreach/records/{draft_id}", json={"email_status": "submitted"}).status_code
            == 400
        )

        # 2. Unapproved draft blocked even if confirm_send=True
        unapproved = client.post(f"/api/emails/{draft_id}/send", json={"confirm_send": True})
        assert unapproved.status_code == 400
        assert "approval" in unapproved.json()["detail"].lower()

        # 3. Approve explicitly, THEN edit body -> approval must reset to needs_review!
        appr = client.post(f"/api/emails/{draft_id}/approve", json={"confirm_approve": True})
        assert appr.status_code == 200
        assert appr.json()["status"] == "approved"

        edited = client.put(
            f"/api/emails/{draft_id}",
            json={"subject": "Updated subject requiring fresh approval"},
        )
        assert edited.status_code == 200
        assert edited.json()["status"] == "needs_review"
        assert edited.json()["approved_at"] is None

        # Re-approve cleanly
        assert client.post(f"/api/emails/{draft_id}/approve", json={"confirm_approve": True}).status_code == 200

        # 4. confirm_send=False rejected
        no_confirm = client.post(f"/api/emails/{draft_id}/send", json={"confirm_send": False})
        assert no_confirm.status_code == 400

        # 5. Unauthorized sending attempt with NO connected OAuth account -> 401
        no_acct = client.post(f"/api/emails/{draft_id}/send", json={"confirm_send": True})
        assert no_acct.status_code == 401

        # 6. Connect OAuth, then check MX-only/invalid/unverified contacts are strictly rejected!
        _connect_mock_gmail(client, monkeypatch)
        with SessionLocal() as db:
            c = db.get(FounderContact, contact_id)
            c.verification_status = "mx_checked"
            db.commit()

        mx_only_send = client.post(f"/api/emails/{draft_id}/send", json={"confirm_send": True})
        assert mx_only_send.status_code == 400
        assert "not eligible" in mx_only_send.json()["detail"].lower()

        # Client recipient override attempt rejected with 403
        with SessionLocal() as db:
            c = db.get(FounderContact, contact_id)
            c.verification_status = "provider_verified"
            db.commit()

        override = client.post(
            f"/api/emails/{draft_id}/send",
            json={"confirm_send": True, "recipient_email": "someone.else@example.com"},
        )
        assert override.status_code == 403
    finally:
        engine.dispose()


def test_successful_send_token_refresh_duplicate_block_and_test_isolation(tmp_path, monkeypatch):
    """Expired OAuth token refreshes silently, sends 1-to-1 email, prevents duplicate sends, and preserves test-send."""
    client, SessionLocal, engine, _settings, ids = _build_oauth_test_env(tmp_path)
    draft_id = ids["draft_id"]
    try:
        account_id = _connect_mock_gmail(client, monkeypatch)
        # Force token expiry in DB to exercise silent refresh_token path
        with SessionLocal() as db:
            acct = db.get(ConnectedEmailAccount, account_id)
            acct.token_expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
            db.commit()

        sent_calls = []

        class _FakeResp:
            def __init__(self, status_code: int, data: dict):
                self.status_code = status_code
                self._data = data
                self.text = ""

            def json(self):
                return self._data

        class _SendingHttpClient:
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
                        {"access_token": "refreshed-access-tok", "expires_in": 3600},
                    )
                if "gmail.googleapis.com/gmail/v1/users/me/messages/send" in url:
                    sent_calls.append(kwargs.get("headers", {}).get("Authorization"))
                    return _FakeResp(200, {"id": "gmail-msg-98765"})
                return _FakeResp(404, {})

        monkeypatch.setattr(email_providers.httpx, "Client", _SendingHttpClient)

        assert client.post(f"/api/emails/{draft_id}/approve", json={"confirm_approve": True}).status_code == 200
        send_resp = client.post(f"/api/emails/{draft_id}/send", json={"confirm_send": True})
        assert send_resp.status_code == 200
        payload = send_resp.json()
        assert payload["draft_status"] == "submitted"
        assert payload["provider"] == "gmail"
        assert payload["provider_message_id"] == "gmail-msg-98765"
        assert payload["sender_email"] == "meera.sender@example.com"
        assert payload["recipient_email"] == "rohan@testforge.example.com"
        assert sent_calls == ["Bearer refreshed-access-tok"]

        # Duplicate send attempt strictly blocked (HTTP 409)
        dup_resp = client.post(f"/api/emails/{draft_id}/send", json={"confirm_send": True})
        assert dup_resp.status_code == 409
        assert len(sent_calls) == 1

        # Existing test-send remains strictly isolated to TEST_RECIPIENT_EMAIL
        test_send = client.post(f"/api/emails/{draft_id}/send-test", json={})
        assert test_send.status_code == 200
        assert test_send.json()["recipient_email"] == "safe-tester@example.com"
    finally:
        engine.dispose()


def test_timeout_retry_and_expired_refresh_failure_handling(tmp_path, monkeypatch):
    """Verify ambiguous timeout stops blind duplicates, supports confirmed retry, and marks expired accounts."""
    client, SessionLocal, engine, _settings, ids = _build_oauth_test_env(tmp_path)
    draft_id = ids["draft_id"]
    try:
        account_id = _connect_mock_gmail(client, monkeypatch)
        assert client.post(f"/api/emails/{draft_id}/approve", json={"confirm_approve": True}).status_code == 200

        # 1. Timeout during Gmail API send -> HTTP 504 + status 'failed' with ambiguous warning
        class _TimeoutClient:
            def __init__(self, *a, **kw):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def post(self, url, **kwargs):
                raise httpx.TimeoutException("read timeout")

        monkeypatch.setattr(email_providers.httpx, "Client", _TimeoutClient)
        timeout_resp = client.post(f"/api/emails/{draft_id}/send", json={"confirm_send": True})
        assert timeout_resp.status_code == 504

        draft_after_to = client.get(f"/api/emails/{draft_id}").json()
        assert draft_after_to["status"] == "failed"
        assert "ambiguous" in draft_after_to["last_send_error"].lower()

        # Blind retry without confirm_ambiguous_retry=True rejected (409)
        blind_retry = client.post(f"/api/emails/{draft_id}/retry", json={"confirm_send": True})
        assert blind_retry.status_code == 409

        # 2. Failed refresh (revoked token -> 401 on gmail & 400 on refresh) marks account expired cleanly
        class _RevokedClient:
            def __init__(self, *a, **kw):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def post(self, url, **kwargs):
                class _R:
                    status_code = 401
                    text = "invalid_token"
                if "oauth2.googleapis.com/token" in url:
                    class _RefErr:
                        status_code = 400
                        text = "invalid_grant"
                    return _RefErr()
                return _R()

        monkeypatch.setattr(email_providers.httpx, "Client", _RevokedClient)
        revoked_retry = client.post(
            f"/api/emails/{draft_id}/retry",
            json={"confirm_send": True, "confirm_ambiguous_retry": True},
        )
        assert revoked_retry.status_code == 401
        with SessionLocal() as db:
            acct = db.get(ConnectedEmailAccount, account_id)
            assert acct.status == "expired"

        # 3. Reconnect and confirm retry succeeds!
        _connect_mock_gmail(client, monkeypatch, access_tok="fresh-ok-token")

        class _OkRetryClient:
            def __init__(self, *a, **kw):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def post(self, url, **kwargs):
                class _R:
                    status_code = 200
                    text = ""

                    @staticmethod
                    def json():
                        return {"id": "gmail-retry-ok-555"}

                return _R()

        monkeypatch.setattr(email_providers.httpx, "Client", _OkRetryClient)
        retry_ok = client.post(
            f"/api/emails/{draft_id}/retry",
            json={"confirm_send": True, "confirm_ambiguous_retry": True},
        )
        assert retry_ok.status_code == 200
        assert retry_ok.json()["draft_status"] == "submitted"
        assert retry_ok.json()["provider_message_id"] == "gmail-retry-ok-555"
    finally:
        engine.dispose()


def test_real_send_rate_limiting(tmp_path, monkeypatch):
    """Enforce configurable per-hour send cap server-side."""
    client, SessionLocal, engine, _settings, ids = _build_oauth_test_env(
        tmp_path, rate_limit_per_hour=1, min_interval_seconds=0
    )
    draft1_id = ids["draft_id"]
    try:
        _connect_mock_gmail(client, monkeypatch)

        # Create a second approved draft for the same founder
        with SessionLocal() as db:
            d2 = EmailDraft(
                profile_id=ids["profile_id"],
                founder_id=ids["founder_id"],
                subject="Second draft to test rate limiting",
                body="Hi Rohan, following up on automated testing pipelines for API backends.",
                tone="Concise Founder Note",
                status="approved",
                approved_at=datetime.now(timezone.utc),
            )
            db.add(d2)
            db.commit()
            db.refresh(d2)
            draft2_id = d2.id

        class _OkClient:
            def __init__(self, *a, **kw):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def post(self, url, **kwargs):
                class _R:
                    status_code = 200
                    text = ""

                    @staticmethod
                    def json():
                        return {"id": "gmail-msg-rate-1"}

                return _R()

        monkeypatch.setattr(email_providers.httpx, "Client", _OkClient)

        assert client.post(f"/api/emails/{draft1_id}/approve", json={"confirm_approve": True}).status_code == 200
        first_send = client.post(f"/api/emails/{draft1_id}/send", json={"confirm_send": True})
        assert first_send.status_code == 200

        # Second send within the same hour MUST hit 429 rate limit
        second_send = client.post(f"/api/emails/{draft2_id}/send", json={"confirm_send": True})
        assert second_send.status_code == 429
        assert "rate" in second_send.json()["detail"].lower() or "limit" in second_send.json()["detail"].lower()
    finally:
        engine.dispose()
