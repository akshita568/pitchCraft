"""Tests for profile CRUD, PyMuPDF resume onboarding, and validation."""

import pymupdf
from fastapi.testclient import TestClient


def _build_rich_resume_pdf() -> bytes:
    """Create a realistic sample student/engineer PDF resume in memory using PyMuPDF."""
    doc = pymupdf.open()
    page = doc.new_page()
    text = """Priya Nair
priya.nair@example.com | +91 9876543210 | Bengaluru, India

Career Objective
Looking to join an early-stage Indian B2B fintech or developer-tools startup as a backend engineer.

Education
National Institute of Technology Karnataka, B.Tech Computer Science, 2023

Technical Skills
Languages: Python, TypeScript, SQL
Frameworks: FastAPI, React, Tailwind CSS
Tools: PostgreSQL, Docker, Git, PyMuPDF

Work Experience
FinStack Labs - Software Engineer (2023 - Present): Built high-throughput GST reconciliation APIs.

Internships
Kaveri Payments - Backend Engineering Intern (Summer 2022): Built automated test harnesses.

Projects
InvoiceSync - Automated GST invoice reconciliation using Python, FastAPI, PostgreSQL, and PyMuPDF.

Extracurricular Activities
- Google Developer Student Club Technical Lead
- Smart India Hackathon Finalist

Interests
B2B Fintech Infrastructure, Developer Tools, Applied AI Workflows
"""
    page.insert_text((45, 45), text)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def _build_scanned_image_only_pdf() -> bytes:
    """Create a PDF with a blank/image-only page containing zero selectable text."""
    doc = pymupdf.open()
    page = doc.new_page()
    # Draw a vector rectangle (simulates non-text content / scanned page)
    page.draw_rect(pymupdf.Rect(50, 50, 200, 200), color=(0, 0, 0))
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def test_profile_crud_lifecycle_and_latest(client: TestClient) -> None:
    assert client.get("/api/profiles/latest").status_code == 404

    create_resp = client.post(
        "/api/profiles",
        json={
            "full_name": "Arjun Verma",
            "email": "arjun@example.com",
            "phone": "+91 9811122233",
            "university": "IIT Madras",
            "degree": "B.Tech",
            "graduation_year": "2024",
            "education": [{"institution": "IIT Madras", "degree": "B.Tech"}],
            "programming_languages": ["Python", "TypeScript"],
            "frameworks": ["FastAPI", "React"],
            "tools": ["PostgreSQL", "Docker"],
            "skills": ["System Design"],
            "experience": [{"company": "Acme", "role": "SWE"}],
            "internships": [{"company": "Beta", "role": "Backend Intern"}],
            "projects": [{"name": "LedgerAPI", "description": "GST reconciliation"}],
            "extracurriculars": ["Robotics Club Coordinator"],
            "interests": ["Fintech", "Developer Tools"],
            "career_goals": "Join a seed-stage Indian fintech startup.",
        },
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    profile_id = created["id"]
    assert created["full_name"] == "Arjun Verma"
    assert created["email"] == "arjun@example.com"
    assert created["university"] == "IIT Madras"
    assert "Python" in created["skills"]
    assert "System Design" in created["skills"]

    latest_resp = client.get("/api/profiles/latest")
    assert latest_resp.status_code == 200
    assert latest_resp.json()["id"] == profile_id

    update_resp = client.put(
        f"/api/profiles/{profile_id}",
        json={"tools": ["PostgreSQL", "Docker", "Kubernetes"], "career_goals": "Updated goal"},
    )
    assert update_resp.status_code == 200
    assert "Kubernetes" in update_resp.json()["skills"]
    assert update_resp.json()["career_goals"] == "Updated goal"

    assert client.get("/api/profiles/999999").status_code == 404


def test_upload_resume_preview_then_save_onboarding_flow(client: TestClient) -> None:
    pdf_bytes = _build_rich_resume_pdf()
    # Preview extraction without auto-saving first (matching onboarding review flow)
    resp = client.post(
        "/api/profiles/upload-resume",
        data={"auto_save": "false"},
        files={"file": ("../../priya_resume.pdf", pdf_bytes, "application/pdf")},
    )
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["profile"] is None
    assert payload["page_count"] == 1
    assert payload["extracted_char_count"] > 100

    ext = payload["extracted"]
    assert ext["resume_filename"] == "priya_resume.pdf"  # sanitized path traversal
    assert ext["full_name"] == "Priya Nair"
    assert ext["email"] == "priya.nair@example.com"
    assert "9876543210" in ext["phone"]
    assert "National Institute of Technology Karnataka" in ext["university"]
    assert "B.Tech" in ext["degree"]
    assert ext["graduation_year"] == "2023"
    assert "Python" in ext["programming_languages"]
    assert "FastAPI" in ext["frameworks"]
    assert "PyMuPDF" in ext["tools"]
    assert len(ext["experience"]) >= 1
    assert len(ext["internships"]) >= 1
    assert len(ext["projects"]) >= 1
    assert len(ext["extracurriculars"]) >= 2
    assert "B2B Fintech Infrastructure" in ext["interests"]
    assert "fintech" in ext["career_goals"].lower()
    assert "Priya Nair" in ext["resume_text"]

    # Ensure unrequested nonexistent skills were never invented
    assert "Rust" not in ext["skills"]
    assert "Kubernetes" not in ext["skills"]


def test_upload_resume_flags_missing_fields_and_rejects_scanned_pdf(client: TestClient) -> None:
    scanned = _build_scanned_image_only_pdf()
    scanned_resp = client.post(
        "/api/profiles/upload-resume",
        files={"file": ("scanned_resume.pdf", scanned, "application/pdf")},
    )
    assert scanned_resp.status_code == 422
    assert "scanned or image-only" in scanned_resp.json()["detail"].lower()

    non_pdf = client.post(
        "/api/profiles/upload-resume",
        files={"file": ("notes.txt", b"not a pdf", "text/plain")},
    )
    assert non_pdf.status_code == 400

    bad_header = client.post(
        "/api/profiles/upload-resume",
        files={"file": ("fake.pdf", b"not real pdf bytes", "application/pdf")},
    )
    assert bad_header.status_code == 400

    # Minimal text PDF missing university/degree/year should flag them cleanly instead of guessing
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 50), "Summary\nLooking to build backend web services in India.")
    minimal_bytes = doc.tobytes()
    doc.close()

    minimal_resp = client.post(
        "/api/profiles/upload-resume",
        data={"auto_save": "false"},
        files={"file": ("minimal.pdf", minimal_bytes, "application/pdf")},
    )
    assert minimal_resp.status_code == 200
    flagged = minimal_resp.json()["flagged_fields"]
    assert "university" in flagged
    assert "graduation_year" in flagged
    assert minimal_resp.json()["extracted"]["university"] == ""


def test_upload_resume_auto_save_with_empty_optional_lists_succeeds(client: TestClient) -> None:
    """Regression: auto_save=True must handle empty parsed experience/internships/extracurriculars without 500."""
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text(
        (45, 45),
        """Meera Iyer
meera.iyer@example.com | +91 9820011223 | Pune, India

Summary
Computer Science undergraduate focused on backend engineering with Python and FastAPI.

Education
IIT Bombay, B.Tech Computer Science, 2025

Skills
Python, FastAPI, SQL, Docker

Projects
QuickLedger - Automated GST invoice verification tool using Python and FastAPI.
""",
    )
    pdf_bytes = doc.tobytes()
    doc.close()

    resp = client.post(
        "/api/profiles/upload-resume",
        data={"auto_save": "true"},
        files={"file": ("meera_resume.pdf", pdf_bytes, "application/pdf")},
    )
    assert resp.status_code == 200
    payload = resp.json()
    saved = payload["profile"]
    assert saved is not None
    assert saved["full_name"] == "Meera Iyer"
    assert saved["experience"] == []
    assert saved["internships"] == []
    assert saved["extracurriculars"] == []
    assert "Python" in saved["skills"]


def test_upload_resume_rejects_password_protected_and_handles_alternate_layouts(client: TestClient) -> None:
    """Verify encrypted PDF rejection and robust extraction for varied resume layouts."""
    # Password-protected / encrypted PDF must fail cleanly with HTTP 400
    enc_doc = pymupdf.open()
    enc_page = enc_doc.new_page()
    enc_page.insert_text((50, 50), "Confidential Resume Content")
    enc_bytes = enc_doc.tobytes(
        encryption=pymupdf.PDF_ENCRYPT_AES_256,
        user_pw="secret123",
        owner_pw="owner123",
    )
    enc_doc.close()

    enc_resp = client.post(
        "/api/profiles/upload-resume",
        data={"auto_save": "false"},
        files={"file": ("locked_resume.pdf", enc_bytes, "application/pdf")},
    )
    assert enc_resp.status_code == 400
    assert "password-protected" in enc_resp.json()["detail"].lower()

    # Alternate layout: RESUME header, pipe-delimited top bar, TECHNICAL PROJECTS bullets, CERTIFICATIONS boundary
    alt_doc = pymupdf.open()
    alt_page = alt_doc.new_page()
    alt_page.insert_text(
        (45, 45),
        """RESUME
Rohan Kapoor | rohan.kapoor@example.com | +91 9911223344
Bengaluru, India

PROFESSIONAL SUMMARY
Final-year engineering student focused on distributed backend systems and Python developer tooling.

EDUCATIONAL QUALIFICATIONS
BITS Pilani, B.Tech Computer Science, 2026

CERTIFICATIONS
AWS Certified Cloud Practitioner

PROGRAMMING LANGUAGES
Python, Go, SQL

TECHNICAL PROJECTS
PulseQueue - High-throughput task queue
- Built async worker pipelines using Python and Docker.
""",
    )
    alt_bytes = alt_doc.tobytes()
    alt_doc.close()

    alt_resp = client.post(
        "/api/profiles/upload-resume",
        data={"auto_save": "true"},
        files={"file": ("rohan_alt.pdf", alt_bytes, "application/pdf")},
    )
    assert alt_resp.status_code == 200
    ext = alt_resp.json()["extracted"]
    assert ext["full_name"] == "Rohan Kapoor"
    assert ext["email"] == "rohan.kapoor@example.com"
    assert "BITS Pilani" in ext["university"]
    assert ext["graduation_year"] == "2026"
    # Certifications must not bleed into education entries
    assert all("AWS Certified" not in e.get("institution", "") for e in ext["education"])
    assert "Python" in ext["skills"]
    assert "Go" in ext["skills"]
    assert len(ext["projects"]) == 1
    assert ext["projects"][0]["name"] == "PulseQueue"
    assert "Docker" in ext["projects"][0]["tech_stack"]


def test_legacy_null_profile_lists_repeated_uploads_and_routes(client: TestClient) -> None:
    """Verify legacy NULL/'null' list healing, repeated email upload idempotency, and registered status/automation routes."""
    from pathlib import Path
    from sqlalchemy import create_engine, select, text
    from sqlalchemy.orm import sessionmaker
    from app.database import init_db
    from app.models.profile import Profile
    from app.models.user import User

    # 1. Simulate uploading twice with the same email (differing casing) -> must reuse single User record
    doc1 = pymupdf.open()
    doc1.new_page().insert_text(
        (45, 45),
        "Neha Menon\nNeha.Menon@example.com\nEducation\nIIT Delhi B.Tech 2025\nSkills\nPython, FastAPI\n",
    )
    pdf1 = doc1.tobytes()
    doc1.close()

    r1 = client.post(
        "/api/profiles/upload-resume",
        data={"auto_save": "true"},
        files={"file": ("neha_v1.pdf", pdf1, "application/pdf")},
    )
    assert r1.status_code == 200
    p1 = r1.json()["profile"]
    assert p1["internships"] == []
    assert p1["interests"] == []

    doc2 = pymupdf.open()
    doc2.new_page().insert_text(
        (45, 45),
        "Neha Menon\nneha.menon@example.com\nEducation\nIIT Delhi B.Tech 2025\nSkills\nPython, React\n",
    )
    pdf2 = doc2.tobytes()
    doc2.close()

    r2 = client.post(
        "/api/profiles/upload-resume",
        data={"auto_save": "true"},
        files={"file": ("neha_v2.pdf", pdf2, "application/pdf")},
    )
    assert r2.status_code == 200
    p2 = r2.json()["profile"]
    assert p2["user_id"] == p1["user_id"]
    assert p2["id"] != p1["id"]

    # Previous profile must still exist intact; invalid subsequent upload must not touch latest profile
    bad_upload = client.post(
        "/api/profiles/upload-resume",
        data={"auto_save": "true"},
        files={"file": ("broken.pdf", b"%PDF-1.7\nbad", "application/pdf")},
    )
    assert bad_upload.status_code == 400
    latest = client.get("/api/profiles/latest")
    assert latest.status_code == 200
    assert latest.json()["id"] == p2["id"]

    # 2. Updating a profile with explicit null list fields must coerce cleanly to [] (never store NULL/'null')
    put_nulls = client.put(
        f"/api/profiles/{p2['id']}",
        json={"internships": None, "interests": None, "projects": None},
    )
    assert put_nulls.status_code == 200
    assert put_nulls.json()["internships"] == []
    assert put_nulls.json()["interests"] == []
    assert client.get("/api/profiles/latest").status_code == 200

    # 3. Legacy SQLite file with raw 'null' / NULL JSON list columns must repair via init_db() without data loss
    import tempfile

    with tempfile.TemporaryDirectory() as tmpdir:
        legacy_db = Path(tmpdir) / "legacy.db"
        eng = create_engine(f"sqlite:///{legacy_db.as_posix()}", connect_args={"check_same_thread": False})
        init_db(eng)
        Session = sessionmaker(bind=eng, autoflush=False, autocommit=False)
        with Session() as s:
            u = User(name="Legacy Candidate", email="legacy@example.com")
            s.add(u)
            s.flush()
            prof = Profile(user_id=u.id, full_name="Legacy Candidate", email="legacy@example.com")
            s.add(prof)
            s.commit()
            prof_id = prof.id

        # Inject SQLite JSON 'null' matching observed production anomaly
        with eng.begin() as conn:
            conn.execute(text("UPDATE profiles SET internships = 'null', interests = 'null' WHERE id = :pid"), {"pid": prof_id})

        init_db(eng)
        with Session() as s:
            repaired = s.get(Profile, prof_id)
            assert repaired is not None
            assert repaired.full_name == "Legacy Candidate"
            assert repaired.internships == []
            assert repaired.interests == []
        eng.dispose()

    # 4. Registered email-accounts and automation endpoints must return 200 (not 404) without fake connected status
    acct_resp = client.get("/api/email-accounts/status")
    assert acct_resp.status_code == 200
    assert acct_resp.json()["active_account"] is None

    auto_cfg_resp = client.get("/api/automation/settings")
    assert auto_cfg_resp.status_code == 200
    assert "discovery_enabled" in auto_cfg_resp.json()

    auto_jobs_resp = client.get("/api/automation/jobs")
    assert auto_jobs_resp.status_code == 200
    assert isinstance(auto_jobs_resp.json(), list)
