"""Complete end-to-end backend integration test against real curated data & real sample PDF."""

from collections.abc import Generator
from email import policy
from email.parser import BytesParser
from pathlib import Path
import socketserver
import threading

import pymupdf
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.config import Settings, get_settings
from app.database import Base, build_engine, get_db, init_db
from app.main import CURATED_DATASET_PATH, create_app
from app.services.importer import import_curated_dataset, load_curated_dataset


class _E2ESmtpHandler(socketserver.StreamRequestHandler):
    """Minimal SMTP TCP server recording actual RCPT TO and DATA payloads."""

    captured_recipients: list[str] = []
    captured_bodies: list[bytes] = []

    def handle(self) -> None:
        self.wfile.write(b"220 localhost ESMTP LaunchReach\r\n")
        self.wfile.flush()
        while True:
            line = self.rfile.readline()
            if not line:
                break
            decoded = line.decode("utf-8", errors="ignore").strip()
            upper = decoded.upper()
            if upper.startswith("EHLO") or upper.startswith("HELO"):
                self.wfile.write(b"250-localhost\r\n250 OK\r\n")
            elif upper.startswith("MAIL FROM:"):
                self.wfile.write(b"250 OK\r\n")
            elif upper.startswith("RCPT TO:"):
                self.captured_recipients.append(decoded)
                self.wfile.write(b"250 OK\r\n")
            elif upper == "DATA":
                self.wfile.write(b"354 Start mail input\r\n")
                self.wfile.flush()
                chunks: list[bytes] = []
                while True:
                    data_line = self.rfile.readline()
                    if not data_line or data_line in (b".\r\n", b".\n"):
                        break
                    chunks.append(data_line)
                self.captured_bodies.append(b"".join(chunks))
                self.wfile.write(b"250 Queued\r\n")
            elif upper == "QUIT":
                self.wfile.write(b"221 Bye\r\n")
                self.wfile.flush()
                break
            else:
                self.wfile.write(b"250 OK\r\n")
            self.wfile.flush()


def _build_real_sample_resume_pdf() -> bytes:
    """Create a real multi-section candidate PDF resume using PyMuPDF."""
    doc = pymupdf.open()
    page = doc.new_page()
    lines = [
        "Ananya Verma",
        "ananya.verma@iitd.example | +91 9876543210 | Bengaluru",
        "",
        "EDUCATION",
        "Indian Institute of Technology Delhi (IIT Delhi)",
        "B.Tech in Computer Science and Engineering (2022 - 2026)",
        "",
        "SKILLS",
        "Programming Languages: Python, TypeScript, SQL",
        "Frameworks: FastAPI, React, Next.js",
        "Tools: Docker, PostgreSQL, Git, Redis",
        "",
        "INTERNSHIPS & EXPERIENCE",
        "Backend Engineering Intern | CloudStack Labs | Bengaluru | May 2025 - Jul 2025",
        "Built low-latency voice webhook pipelines and FastAPI microservices for AI agents.",
        "",
        "PROJECTS",
        "VoiceBridge Agent Router — Built streaming FastAPI orchestration and tool calling for conversational voice AI agents.",
        "QueryLens — Semantic vector search over developer docs using TypeScript and React.",
        "",
        "INTERESTS",
        "Voice AI infrastructure, Developer Tools, AI & Machine Learning, Distributed Systems",
        "",
        "CAREER GOALS",
        "Join an early-stage AI infrastructure or developer tools startup in Bengaluru as a founding backend engineer.",
    ]
    page.insert_text((50, 50), "\n".join(lines), fontsize=10)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def test_complete_end_to_end_user_journey_with_real_curated_data(tmp_path: Path) -> None:
    """Exercise all 16 user-journey steps with zero mocks on real curated startup data."""
    db_file = tmp_path / "e2e_journey.db"
    settings = Settings(
        app_env="test",
        database_url=f"sqlite:///{db_file.as_posix()}",
        seed_demo_data=False,
        test_recipient_email="student-test@launchreach.local",
        ollama_base_url="http://127.0.0.1:19999",
        smtp_host="",
        smtp_from_email="",
    )

    engine = build_engine(settings.database_url)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
    init_db(engine)

    # Step 1 & 7 dataset setup: import REAL curated Indian startups dataset
    dataset = load_curated_dataset(CURATED_DATASET_PATH)
    assert len(dataset.startups) >= 25
    with TestingSessionLocal() as db:
        import_curated_dataset(db, dataset, replace_demo=True)

    def override_get_db() -> Generator:
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    def override_get_settings() -> Settings:
        return settings

    app = create_app()
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = override_get_settings

    try:
        with TestClient(app) as client:
            # 2 & 3. Upload a real sample PDF resume -> PyMuPDF extracts text & structured fields
            pdf_bytes = _build_real_sample_resume_pdf()
            upload_resp = client.post(
                "/api/profiles/upload-resume",
                data={"auto_save": "false"},
                files={"file": ("ananya_verma_resume.pdf", pdf_bytes, "application/pdf")},
            )
            assert upload_resp.status_code == 200
            extracted = upload_resp.json()["extracted"]
            assert extracted["full_name"] == "Ananya Verma"
            assert "Python" in extracted["programming_languages"] or "Python" in extracted["skills"]
            assert extracted["resume_text"]

            # 4 & 5. Review, edit, and save profile to SQLite
            profile_payload = {
                "full_name": extracted["full_name"],
                "email": extracted.get("email") or "ananya.verma@iitd.example",
                "phone": extracted.get("phone") or "",
                "university": extracted.get("university") or "IIT Delhi",
                "degree": extracted.get("degree") or "B.Tech Computer Science",
                "graduation_year": extracted.get("graduation_year") or "2026",
                "education": extracted.get("education") or [],
                "skills": list(dict.fromkeys([*extracted.get("skills", []), "Python", "FastAPI", "TypeScript"])),
                "programming_languages": ["Python", "TypeScript", "SQL"],
                "frameworks": ["FastAPI", "React"],
                "tools": ["Docker", "PostgreSQL"],
                "experience": extracted.get("experience") or [],
                "internships": extracted.get("internships") or [],
                "projects": extracted.get("projects")
                or [
                    {
                        "name": "VoiceBridge Agent Router",
                        "description": "Streaming FastAPI orchestration for conversational voice AI agents.",
                        "tech_stack": ["Python", "FastAPI", "Docker"],
                    }
                ],
                "extracurriculars": extracted.get("extracurriculars") or [],
                "interests": ["AI & Machine Learning", "Voice AI Infrastructure", "Developer Tools"],
                "career_goals": "Join an AI infrastructure or developer tools startup in Bengaluru.",
                "flagged_fields": [],
                "resume_filename": "ananya_verma_resume.pdf",
                "resume_text": extracted["resume_text"],
            }
            save_profile_resp = client.post("/api/profiles", json=profile_payload)
            assert save_profile_resp.status_code == 201
            profile_id = save_profile_resp.json()["id"]

            # 6 & 7. Open Discover Founders -> retrieve real curated startups and sourced founders
            startups = client.get("/api/startups").json()
            founders = client.get("/api/founders").json()
            assert len(startups) >= 25
            assert len(founders) >= 40
            assert all(s["is_demo"] is False for s in startups)

            # Locate real sourced founders from Bolna (Maitreya Wagh has IIT Delhi; Prateek Sachan has missing education & email)
            bolna_founder = next(
                (f for f in founders if f["full_name"] == "Maitreya Wagh"),
                founders[0],
            )
            missing_field_founder = next(
                (f for f in founders if f["email"] is None and len(f["education"]) == 0),
                bolna_founder,
            )

            # 8 & 9. Run real hybrid + Sentence Transformer matching and inspect explanations
            match_resp = client.post("/api/matching/generate", json={"profile_id": profile_id})
            assert match_resp.status_code == 200
            ranked = match_resp.json()
            assert len(ranked) == len(founders)
            scores = [m["overall_score"] for m in ranked]
            assert scores == sorted(scores, reverse=True)
            assert all(2 <= len(m["match_reasons"]) <= 4 for m in ranked)

            # 10. Open individual founder profile (including verifying missing fields stay explicit/null cleanly)
            founder_detail = client.get(
                f"/api/founders/{missing_field_founder['id']}",
                params={"profile_id": profile_id},
            )
            assert founder_detail.status_code == 200
            assert founder_detail.json()["email"] is None

            chosen_detail = client.get(
                f"/api/founders/{bolna_founder['id']}",
                params={"profile_id": profile_id},
            ).json()
            assert chosen_detail["match"]["overall_score"] > 0
            assert chosen_detail["startup"]["source_url"]

            # 11. Generate personalised email
            gen_resp = client.post(
                "/api/emails/generate",
                json={
                    "profile_id": profile_id,
                    "founder_id": bolna_founder["id"],
                    "tone": "Project Hook",
                    "prefer_ollama": True,
                },
            )
            assert gen_resp.status_code == 201
            draft = gen_resp.json()
            draft_id = draft["id"]
            assert 80 <= draft["word_count"] <= 130
            assert draft["personalisation_explanation"]
            assert len(draft["facts_referenced"]) >= 2

            # Duplicate draft prevention + edit preservation
            edited_subject = f"{draft['subject']} [Reviewed by Ananya]"
            edited_body = (
                f"{draft['body']}\n\nLooking forward to connecting on your Bengaluru architecture."
            )
            edit_resp = client.put(
                f"/api/emails/{draft_id}",
                json={
                    "subject": edited_subject,
                    "body": edited_body,
                    "status": "ready_for_review",
                },
            )
            assert edit_resp.status_code == 200
            assert edit_resp.json()["subject"] == edited_subject
            assert edit_resp.json()["status"] == "ready_for_review"

            # Re-triggering /generate for same (profile_id, founder_id) returns existing draft and preserves edits
            dup_resp = client.post(
                "/api/emails/generate",
                json={
                    "profile_id": profile_id,
                    "founder_id": bolna_founder["id"],
                    "tone": "Concise Founder Note",
                },
            )
            assert dup_resp.status_code == 200
            assert dup_resp.json()["id"] == draft_id
            assert dup_resp.json()["subject"] == edited_subject
            assert len(client.get("/api/emails", params={"profile_id": profile_id}).json()) == 1

            # Verify recipient override (e.g., trying a founder address) is rejected cleanly
            blocked_override = client.post(
                f"/api/emails/{draft_id}/send-test",
                json={"recipient_email": "prateek@bolna.ai"},
            )
            assert blocked_override.status_code == 403

            # 14 & 15. Test-send strictly to TEST_RECIPIENT_EMAIL over real local SMTP TCP server
            _E2ESmtpHandler.captured_recipients.clear()
            _E2ESmtpHandler.captured_bodies.clear()
            with socketserver.TCPServer(("127.0.0.1", 0), _E2ESmtpHandler) as smtp_server:
                port = smtp_server.server_address[1]
                thread = threading.Thread(target=smtp_server.serve_forever, daemon=True)
                thread.start()
                try:
                    settings.smtp_host = "127.0.0.1"
                    settings.smtp_port = port
                    settings.smtp_use_tls = False
                    settings.smtp_from_email = "ananya.verma@launchreach.local"

                    send_resp = client.post(f"/api/emails/{draft_id}/send-test", json={})
                    assert send_resp.status_code == 200
                    send_data = send_resp.json()
                    assert send_data["status"] == "sent"
                    assert send_data["delivery_mode"] == "smtp"
                    assert send_data["recipient_email"] == "student-test@launchreach.local"
                    assert "student-test@launchreach.local" in _E2ESmtpHandler.captured_recipients[0].lower()
                    parsed_msg = BytesParser(policy=policy.default).parsebytes(_E2ESmtpHandler.captured_bodies[0])
                    assert edited_subject in str(parsed_msg["Subject"])
                    assert "Looking forward to connecting on your Bengaluru architecture." in parsed_msg.get_content()
                finally:
                    smtp_server.shutdown()

            # 16. Outreach Tracker reflects the updated record + chronological timeline + DB dashboard metrics
            records = client.get("/api/outreach/records").json()
            assert len(records) == 1
            record = records[0]
            assert record["founder_name"] == bolna_founder["full_name"]
            assert record["company_name"] == bolna_founder["startup"]["name"]
            assert record["email_subject"] == edited_subject
            assert record["email_status"] == "test_sent"
            assert record["date_test_sent"] is not None
            timeline_types = {ev["event_type"] for ev in record["timeline"]}
            assert {"draft_created", "draft_edited", "test_email_blocked", "test_email_sent"} <= timeline_types

            # Follow-up note & manual status update + accurate DB dashboard stats
            client.post(
                f"/api/outreach/records/{draft_id}/notes",
                json={"note": "Verified formatting in test inbox."},
            )
            client.patch(
                f"/api/outreach/records/{draft_id}",
                json={"email_status": "replied"},
            )
            stats = client.get("/api/dashboard/stats").json()
            assert stats["profiles_count"] == 1
            assert stats["startups_count"] >= 25
            assert stats["founders_count"] >= 40
            assert stats["matches_count"] == len(founders)
            assert stats["drafts_count"] == 1
            assert stats["test_emails_sent_count"] == 1
            assert stats["replied_count"] == 1
            assert stats["demo_records_present"] is False

            # Destructive DELETE persists in SQLite
            del_resp = client.delete(f"/api/emails/{draft_id}")
            assert del_resp.status_code == 204
            assert client.get("/api/outreach/records").json() == []
            assert client.get("/api/dashboard/stats").json()["drafts_count"] == 0
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
