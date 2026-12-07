"""Tests for hybrid semantic+weighted matching, determinism, cold email generation, and SMTP."""

import socketserver
import threading
from fastapi.testclient import TestClient

from app.config import Settings
from app.services import matching_service


class _MinimalSmtpHandler(socketserver.StreamRequestHandler):
    """Minimal RFC 5321 SMTP server for verifying real smtplib delivery."""

    received_messages: list[bytes] = []

    def handle(self) -> None:
        self.wfile.write(b"220 localhost ESMTP Ready\r\n")
        self.wfile.flush()
        while True:
            line = self.rfile.readline()
            if not line:
                break
            cmd = line.decode("utf-8", errors="ignore").strip().upper()
            if cmd.startswith("EHLO") or cmd.startswith("HELO"):
                self.wfile.write(b"250-localhost\r\n250 OK\r\n")
            elif cmd.startswith("MAIL FROM:") or cmd.startswith("RCPT TO:"):
                self.wfile.write(b"250 OK\r\n")
            elif cmd == "DATA":
                self.wfile.write(b"354 End data with <CR><LF>.<CR><LF>\r\n")
                self.wfile.flush()
                chunks = []
                while True:
                    data_line = self.rfile.readline()
                    if not data_line or data_line in (b".\r\n", b".\n"):
                        break
                    chunks.append(data_line)
                self.received_messages.append(b"".join(chunks))
                self.wfile.write(b"250 Queued\r\n")
            elif cmd == "QUIT":
                self.wfile.write(b"221 Bye\r\n")
                self.wfile.flush()
                break
            else:
                self.wfile.write(b"250 OK\r\n")
            self.wfile.flush()


def _create_profile(client: TestClient, payload: dict) -> int:
    resp = client.post("/api/profiles", json=payload)
    assert resp.status_code == 201
    return resp.json()["id"]


def test_hybrid_matching_weights_determinism_and_multiple_profiles(
    client: TestClient, monkeypatch
) -> None:
    monkeypatch.setattr(matching_service, "_load_sentence_transformer", lambda _name: None)

    # Profile A: Fintech + FastAPI + NITK Surathkal
    profile_a_id = _create_profile(
        client,
        {
            "full_name": "Aarav Mehta",
            "university": "NITK Surathkal",
            "degree": "B.Tech Computer Science",
            "education": [{"institution": "NITK Surathkal", "degree": "B.Tech Computer Science"}],
            "programming_languages": ["Python", "TypeScript"],
            "frameworks": ["FastAPI", "React"],
            "tools": ["PostgreSQL"],
            "experience": [{"company": "IndusPay Labs", "role": "Backend Engineer"}],
            "projects": [
                {
                    "name": "DocuTrace",
                    "description": "Automated GST invoice reconciliation using FastAPI and PostgreSQL.",
                }
            ],
            "interests": ["Fintech Infrastructure", "B2B Fintech"],
            "career_goals": "Build seed-stage fintech reconciliation infrastructure in Bengaluru.",
        },
    )

    # Profile B: HealthTech + Sentence Transformers + IIIT Hyderabad
    profile_b_id = _create_profile(
        client,
        {
            "full_name": "Sneha Reddy",
            "university": "IIIT Hyderabad",
            "degree": "M.Tech AI",
            "education": [{"institution": "IIIT Hyderabad", "degree": "M.Tech AI"}],
            "programming_languages": ["Python"],
            "frameworks": ["Sentence Transformers", "React"],
            "tools": ["PostgreSQL"],
            "experience": [{"company": "HealthNLP Labs", "role": "ML Engineer"}],
            "projects": [
                {
                    "name": "MediExtract",
                    "description": "Clinical summarization and semantic retrieval for outpatient EMRs.",
                }
            ],
            "interests": ["HealthTech", "Clinical NLP", "Applied AI"],
            "career_goals": "Build clinical NLP workflows at a seed-stage Indian healthtech startup.",
        },
    )

    # Profile C: Sparse / missing profile fields
    profile_c_id = _create_profile(client, {"full_name": "Minimal User"})

    # Run matching twice for Profile A -> must be deterministic with zero duplicates
    run1 = client.post("/api/matching/generate", json={"profile_id": profile_a_id}).json()
    run2 = client.post("/api/matching/generate", json={"profile_id": profile_a_id}).json()
    assert len(run1) == 6
    assert len(run2) == 6
    assert [(m["founder_id"], m["overall_score"]) for m in run1] == [
        (m["founder_id"], m["overall_score"]) for m in run2
    ]

    # Check exact weight math and 2-4 reasons
    for m in run1:
        expected = round(
            0.30 * m["skills_score"]
            + 0.25 * m["industry_score"]
            + 0.15 * m["education_score"]
            + 0.15 * m["interests_score"]
            + 0.15 * m["career_fit_score"],
            1,
        )
        assert abs(m["overall_score"] - expected) <= 0.2
        assert m["match_category"] in {"Strong", "Good", "Moderate"}
        assert 2 <= len(m["match_reasons"]) <= 4

    assert "Rohan Deshmukh" in run1[0]["founder"]["full_name"]

    # Profile B should rank Dr. Karthik Subramanian (NidaanCare AI / IIIT Hyderabad) highest
    run_b = client.post("/api/matching/generate", json={"profile_id": profile_b_id}).json()
    assert "Karthik Subramanian" in run_b[0]["founder"]["full_name"]

    # Profile C (sparse) must stay low and never invent shared university/employer claims
    run_c = client.post("/api/matching/generate", json={"profile_id": profile_c_id}).json()
    assert all(m["overall_score"] == 0.0 for m in run_c)
    assert all(m["match_category"] == "Moderate" for m in run_c)
    assert all(
        "alma mater" not in " ".join(m["match_reasons"]).lower()
        and "shared background at" not in " ".join(m["match_reasons"]).lower()
        for m in run_c
    )

    # Recalculation after Profile A switches focus to ClimateTech / Kafka / IoT
    client.put(
        f"/api/profiles/{profile_a_id}",
        json={
            "programming_languages": ["Python"],
            "frameworks": ["FastAPI"],
            "tools": ["Kafka"],
            "projects": [{"name": "GridStream", "description": "EV battery IoT telemetry pipeline"}],
            "interests": ["ClimateTech", "EV Telemetry"],
            "career_goals": "Join a ClimateTech EV startup in Pune.",
        },
    )
    recalc = client.post("/api/matching/generate", json={"profile_id": profile_a_id}).json()
    assert "Neha Joshi" in recalc[0]["founder"]["full_name"]

    # Filtering on /api/matching/results
    pune_only = client.get(
        "/api/matching/results",
        params={"profile_id": profile_a_id, "location": "Pune"},
    ).json()
    assert len(pune_only) == 1
    assert pune_only[0]["founder"]["startup"]["headquarters"] == "Pune"


def test_email_generate_edit_outreach_and_allowlist_smtp(
    client: TestClient,
    test_settings: Settings,
    monkeypatch,
) -> None:
    monkeypatch.setattr(matching_service, "_load_sentence_transformer", lambda _name: None)

    profile_id = _create_profile(
        client,
        {
            "full_name": "Aarav Mehta",
            "university": "NITK Surathkal",
            "degree": "B.Tech Computer Science",
            "skills": ["Python", "FastAPI", "PostgreSQL", "React", "TypeScript"],
            "projects": [
                {
                    "name": "DocuTrace",
                    "description": "Automated GST invoice reconciliation using FastAPI and PostgreSQL.",
                }
            ],
            "interests": ["Fintech Infrastructure", "B2B Fintech"],
            "career_goals": "Build financial reconciliation infrastructure at an early-stage Bengaluru startup.",
        },
    )
    founders = client.get("/api/founders").json()
    founder_id = founders[0]["id"]

    gen_resp = client.post(
        "/api/emails/generate",
        json={
            "profile_id": profile_id,
            "founder_id": founder_id,
            "tone": "Project Hook",
            "prefer_ollama": True,
        },
    )
    assert gen_resp.status_code == 201
    draft = gen_resp.json()
    draft_id = draft["id"]
    assert draft["generation_method"] == "template_fallback"
    assert draft["status"] == "draft"
    assert len(draft["commonalities_used"]) >= 1

    assert len(client.get("/api/emails", params={"profile_id": profile_id}).json()) == 1
    assert client.get(f"/api/emails/{draft_id}").status_code == 200

    forge_resp = client.put(f"/api/emails/{draft_id}", json={"status": "test_sent"})
    assert forge_resp.status_code == 400

    edit_resp = client.put(
        f"/api/emails/{draft_id}",
        json={"subject": "Updated subject line", "status": "ready_for_review"},
    )
    assert edit_resp.status_code == 200
    assert edit_resp.json()["status"] == "ready_for_review"

    assert (
        client.post(
            "/api/outreach/events",
            json={"draft_id": draft_id, "event_type": "test_email_sent"},
        ).status_code
        == 400
    )
    note_resp = client.post(
        "/api/outreach/events",
        json={"draft_id": draft_id, "event_type": "follow_up_planned", "notes": "Ping Friday"},
    )
    assert note_resp.status_code == 201

    # Founder address and recipient override must be strictly rejected
    blocked_send = client.post(
        f"/api/emails/{draft_id}/send-test",
        json={"recipient_email": "rohan.deshmukh@vartaflow.example"},
    )
    assert blocked_send.status_code == 403

    # Safe simulated mode when SMTP is unconfigured (never claims actual delivery)
    simulated_send = client.post(f"/api/emails/{draft_id}/send-test", json={})
    assert simulated_send.status_code == 200
    sim_payload = simulated_send.json()
    assert sim_payload["status"] == "simulated"
    assert sim_payload["delivery_mode"] == "simulated"
    assert sim_payload["recipient_email"] == "verified.user@example.com"
    assert "no real email was delivered" in sim_payload["message"].lower()
    assert client.get(f"/api/emails/{draft_id}").json()["status"] == "ready_for_review"

    _MinimalSmtpHandler.received_messages.clear()
    with socketserver.TCPServer(("127.0.0.1", 0), _MinimalSmtpHandler) as smtp_server:
        port = smtp_server.server_address[1]
        thread = threading.Thread(target=smtp_server.serve_forever, daemon=True)
        thread.start()
        try:
            test_settings.test_recipient_email = "verified.user@example.com"
            test_settings.smtp_host = "127.0.0.1"
            test_settings.smtp_port = port
            test_settings.smtp_use_tls = False
            test_settings.smtp_from_email = "noreply@launchreach.example"

            # Passing no override sends strictly to TEST_RECIPIENT_EMAIL
            ok_send = client.post(f"/api/emails/{draft_id}/send-test", json={})
            assert ok_send.status_code == 200
            send_payload = ok_send.json()
            assert send_payload["status"] == "sent"
            assert send_payload["delivery_mode"] == "smtp"
            assert send_payload["recipient_email"] == "verified.user@example.com"
            assert "127.0.0.1" in send_payload["smtp_result"]
            assert len(_MinimalSmtpHandler.received_messages) == 1
        finally:
            smtp_server.shutdown()

    draft_after = client.get(f"/api/emails/{draft_id}").json()
    assert draft_after["status"] == "test_sent"
    assert draft_after["test_sent_at"] is not None
    events = client.get("/api/outreach", params={"draft_id": draft_id}).json()
    event_types = {ev["event_type"] for ev in events}
    assert {
        "draft_created",
        "draft_edited",
        "follow_up_planned",
        "test_email_blocked",
        "test_email_simulated",
        "test_email_sent",
    } <= event_types


def test_email_grounding_word_count_and_hallucination_guards(
    client: TestClient,
    monkeypatch,
) -> None:
    monkeypatch.setattr(matching_service, "_load_sentence_transformer", lambda _name: None)

    # Profile with NO projects and NO shared school with founder
    profile_id = _create_profile(
        client,
        {
            "full_name": "Kabir Sharma",
            "university": "Pune University",
            "degree": "B.E.",
            "skills": ["Python", "SQL"],
            "projects": [],
            "interests": ["Developer Tools"],
            "career_goals": "Looking for backend engineering conversations in Bengaluru.",
        },
    )

    # Pick a founder with empty education/experience (Pravaah DevTools / Ananya Iyer or similar)
    founders = client.get("/api/founders", params={"q": "HaritGrid"}).json()
    founder_id = founders[0]["id"]

    # 1. Initial generate (201) + regenerate across all tones (200) must stay 80-130 words with zero banned phrases
    first_resp = client.post(
        "/api/emails/generate",
        json={
            "profile_id": profile_id,
            "founder_id": founder_id,
            "tone": "Concise Founder Note",
            "prefer_ollama": False,
        },
    )
    assert first_resp.status_code == 201
    draft_id = first_resp.json()["id"]

    tone_payloads = [first_resp.json()]
    for tone in ("Project Hook", "Product Feedback"):
        regen_resp = client.post(
            f"/api/emails/{draft_id}/regenerate",
            json={"tone": tone, "prefer_ollama": False},
        )
        assert regen_resp.status_code == 200
        tone_payloads.append(regen_resp.json())

    for payload in tone_payloads:
        body_lower = payload["body"].lower()
        assert 80 <= payload["word_count"] <= 130, f"Word count {payload['word_count']} out of 80-130 range"
        assert "hope this email finds you well" not in body_lower
        assert "hiring" not in body_lower
        assert "fellow" not in body_lower and "alum" not in body_lower
        assert "Why this email is personalised" in payload["personalisation_explanation"]
        assert len(payload["facts_referenced"]) >= 2

    # 2. Mock Ollama returning hallucinated banned phrase -> must be rejected & fall back
    class _HallucinatedResponse:
        status_code = 200

        def json(self):
            import json as _json

            hallucinated_body = (
                "Hi Neha, I hope this email finds you well. Since you are hiring at HaritGrid, "
                "I wanted to reach out as a fellow Stanford alum who knows your team well. "
                "With my ten years of quantum computing leadership and blockchain patents, I can "
                "revolutionize your product roadmap immediately. Let us catch up again next week "
                "to discuss your open role and compensation package. Looking forward to hearing back soon. "
                "Best regards, Kabir Sharma"
            )
            return {
                "response": _json.dumps(
                    {
                        "subject": "Hallucinated subject",
                        "body": hallucinated_body,
                        "personalisation_explanation": "Fake",
                        "facts_referenced": ["Fake"],
                    }
                )
            }

    class _FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, *args, **kwargs):
            return _HallucinatedResponse()

    monkeypatch.setattr("app.services.email_generator.httpx.Client", _FakeClient)

    regen_fallback = client.post(
        f"/api/emails/{draft_id}/regenerate",
        json={"tone": "Product Feedback", "prefer_ollama": True},
    )
    assert regen_fallback.status_code == 200
    fb_payload = regen_fallback.json()
    assert fb_payload["generation_method"] == "template_fallback"
    assert "hope this email finds you well" not in fb_payload["body"].lower()
    assert "stanford" not in fb_payload["body"].lower()
    assert 80 <= fb_payload["word_count"] <= 130

    # 3. Mock Ollama returning clean grounded 92-word JSON -> must use ollama
    class _ValidOllamaResponse:
        status_code = 200

        def json(self):
            import json as _json

            clean_body = (
                "Hi Neha,\n\n"
                "I came across HaritGrid Telemetry in Pune and appreciated your focus on commercial EV "
                "battery diagnostics and stream analytics. Your engineering background in Python and FastAPI "
                "telemetry pipelines stood out while I have been researching climate technology startups across India.\n\n"
                "I am completing my B.E. at Pune University with hands-on experience in Python and SQL, and "
                "I am focused on backend engineering conversations in Bengaluru and Pune.\n\n"
                "Could you spare 15 minutes for a brief conversation about your engineering roadmap or "
                "potential internship opportunities? Thank you for your time.\n\n"
                "Best regards,\nKabir Sharma"
            )
            return {
                "response": _json.dumps(
                    {
                        "subject": "HaritGrid telemetry & Pune engineering note",
                        "body": clean_body,
                        "personalisation_explanation": "References Pune University, Python/SQL skills, and HaritGrid's Pune EV telemetry focus.",
                        "facts_referenced": ["HaritGrid Telemetry (Pune)", "Python, SQL"],
                    }
                )
            }

    class _ValidFakeClient(_FakeClient):
        def post(self, *args, **kwargs):
            return _ValidOllamaResponse()

    monkeypatch.setattr("app.services.email_generator.httpx.Client", _ValidFakeClient)
    regen_ollama = client.post(
        f"/api/emails/{draft_id}/regenerate",
        json={"tone": "Concise Founder Note", "prefer_ollama": True},
    )
    assert regen_ollama.status_code == 200
    ol_payload = regen_ollama.json()
    assert ol_payload["generation_method"] == "ollama"
    assert 80 <= ol_payload["word_count"] <= 130
    assert "Pune University" in ol_payload["personalisation_explanation"]


def test_strict_test_recipient_safety_blocks_founders_and_overrides(
    client: TestClient,
    test_settings: Settings,
    monkeypatch,
) -> None:
    """Prove real founder addresses and request overrides are always rejected in backend."""
    import pytest
    from app.services.email_sender import RecipientNotAllowedError, send_verified_test_email

    monkeypatch.setattr(matching_service, "_load_sentence_transformer", lambda _name: None)

    test_settings.test_recipient_email = "only-tester@myinbox.test"

    # Unit-level check: direct calls with a real founder address must raise RecipientNotAllowedError
    for founder_email in ("rohan.deshmukh@vartaflow.example", "karan@composio.dev", "ceo@razorpay.com"):
        with pytest.raises(RecipientNotAllowedError):
            send_verified_test_email(
                recipient_email=founder_email,
                subject="Hello",
                body="Body text",
                settings=test_settings,
            )

    profile_id = _create_profile(client, {"full_name": "Safety Tester", "skills": ["Python"]})
    founders = client.get("/api/founders").json()
    founder_with_email = next((f for f in founders if f.get("email")), founders[0])
    real_founder_email = founder_with_email.get("email") or "founder@startup.in"

    draft_id = client.post(
        "/api/emails/generate",
        json={"profile_id": profile_id, "founder_id": founder_with_email["id"], "prefer_ollama": False},
    ).json()["id"]

    # 1. Real founder email passed in request body must be rejected (403)
    resp_founder = client.post(
        f"/api/emails/{draft_id}/send-test",
        json={"recipient_email": real_founder_email},
    )
    assert resp_founder.status_code == 403

    # 2. Arbitrary request-body override (even another non-founder email) must be rejected (403)
    resp_override = client.post(
        f"/api/emails/{draft_id}/send-test",
        json={"recipient_email": "someone.else@example.com"},
    )
    assert resp_override.status_code == 403

    # 3. Unknown override keys (extra="forbid") rejected cleanly (422)
    resp_extra = client.post(
        f"/api/emails/{draft_id}/send-test",
        json={"to": real_founder_email},
    )
    assert resp_extra.status_code == 422

    # 4. If TEST_RECIPIENT_EMAIL is unset, even {} is rejected (403)
    test_settings.test_recipient_email = ""
    test_settings.verified_test_emails = ""
    resp_unset = client.post(f"/api/emails/{draft_id}/send-test", json={})
    assert resp_unset.status_code == 403

    # 5. Simulated send never counts as delivered in dashboard stats
    test_settings.test_recipient_email = "only-tester@myinbox.test"
    sim_resp = client.post(f"/api/emails/{draft_id}/send-test", json={})
    assert sim_resp.status_code == 200
    assert sim_resp.json()["delivery_mode"] == "simulated"
    assert sim_resp.json()["recipient_email"] == "only-tester@myinbox.test"

    stats = client.get("/api/dashboard/stats").json()
    assert stats["test_emails_sent_count"] == 0
    assert stats["simulated_tests_count"] == 1


def test_outreach_records_timeline_statuses_and_dashboard_stats(
    client: TestClient,
    monkeypatch,
) -> None:
    """Verify full outreach table, manual statuses, disabled 'sent', notes, filters, and timeline."""
    monkeypatch.setattr(matching_service, "_load_sentence_transformer", lambda _name: None)

    profile_id = _create_profile(client, {"full_name": "Outreach User", "skills": ["Python", "SQL"]})
    founders = client.get("/api/founders").json()
    draft_1 = client.post(
        "/api/emails/generate",
        json={"profile_id": profile_id, "founder_id": founders[0]["id"], "prefer_ollama": False},
    ).json()["id"]
    draft_2 = client.post(
        "/api/emails/generate",
        json={"profile_id": profile_id, "founder_id": founders[1]["id"], "prefer_ollama": False},
    ).json()["id"]

    # Reserved 'sent' status must be strictly disabled
    disabled_sent = client.patch(
        f"/api/outreach/records/{draft_1}",
        json={"email_status": "sent"},
    )
    assert disabled_sent.status_code == 403

    # Manual statuses & follow-up notes
    upd_1 = client.patch(
        f"/api/outreach/records/{draft_1}",
        json={"email_status": "replied"},
    )
    assert upd_1.status_code == 200
    assert upd_1.json()["email_status"] == "replied"

    note_res = client.post(
        f"/api/outreach/records/{draft_1}/notes",
        json={"note": "Followed up manually after reviewing product demo."},
    )
    assert note_res.status_code == 201
    assert note_res.json()["notes"] == "Followed up manually after reviewing product demo."
    timeline_types = {ev["event_type"] for ev in note_res.json()["timeline"]}
    assert {"draft_created", "status_changed", "follow_up_note_added"} <= timeline_types

    # Update second draft to meeting_scheduled then archive
    assert (
        client.patch(
            f"/api/outreach/records/{draft_2}",
            json={"email_status": "meeting_scheduled"},
        ).json()["email_status"]
        == "meeting_scheduled"
    )
    stats_mid = client.get("/api/dashboard/stats").json()
    assert stats_mid["replied_count"] == 1
    assert stats_mid["meetings_scheduled_count"] == 1
    assert stats_mid["drafts_count"] == 2

    arch_res = client.patch(
        f"/api/outreach/records/{draft_2}",
        json={"email_status": "archived"},
    )
    assert arch_res.status_code == 200
    assert arch_res.json()["email_status"] == "archived"

    # Filtering & search on /api/outreach/records
    replied_rows = client.get("/api/outreach/records", params={"status": "replied"}).json()
    assert len(replied_rows) == 1
    assert replied_rows[0]["draft_id"] == draft_1

    search_rows = client.get(
        "/api/outreach/records",
        params={"q": founders[0]["full_name"].split()[0]},
    ).json()
    assert any(row["draft_id"] == draft_1 for row in search_rows)


