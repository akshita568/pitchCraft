"""Production-readiness security and curated data quality audit tests."""

import collections
import json
import pytest
from fastapi.testclient import TestClient

from app.database import _add_missing_columns, engine
from app.main import CURATED_DATASET_PATH


def test_curated_dataset_data_quality_and_provenance_integrity() -> None:
    """Verify curated dataset has 30 startups, 59 founders, zero duplicates, and honest provenance."""
    assert CURATED_DATASET_PATH.exists()
    data = json.loads(CURATED_DATASET_PATH.read_text(encoding="utf-8"))
    startups = data["startups"]

    assert len(startups) == 30

    startup_names = [s["name"].strip().lower() for s in startups]
    assert len(set(startup_names)) == 30

    websites = [(s.get("website") or "").strip().lower() for s in startups if s.get("website")]
    assert len(websites) == len(set(websites))

    all_founders: list[tuple[str, str]] = []
    for startup in startups:
        assert startup.get("source_url", "").startswith(("http://", "https://"))
        assert startup.get("date_researched")
        assert ".example" not in json.dumps(startup).lower()

        for founder in startup["founders"]:
            all_founders.append((founder["full_name"].strip().lower(), startup["name"].strip().lower()))
            assert founder.get("source_url", "").startswith(("http://", "https://"))

            email = founder.get("email")
            email_status = founder.get("email_status")
            if email is None:
                assert email_status == "missing"
            else:
                assert email_status in {"publicly_listed", "verified"}

            fp = founder.get("field_provenance", {})
            if not founder.get("education"):
                assert fp.get("education") in {None, "missing"}
            if not founder.get("experience"):
                assert fp.get("experience") in {None, "missing"}

    assert len(all_founders) == 59
    dup_pairs = [k for k, v in collections.Counter(all_founders).items() if v > 1]
    assert dup_pairs == []


def test_upload_size_limit_path_sanitization_and_signature_validation(client: TestClient) -> None:
    """Verify oversized uploads, fake PDFs, and path-traversal filenames are safely handled."""
    # Oversized upload (> 5 MB test_settings limit) must be rejected early cleanly
    oversized_bytes = b"%PDF-1.4\n" + (b"0" * (5 * 1024 * 1024 + 128))
    oversized_resp = client.post(
        "/api/profiles/upload-resume",
        files={"file": ("huge.pdf", oversized_bytes, "application/pdf")},
    )
    assert oversized_resp.status_code == 400
    assert "maximum size" in oversized_resp.json()["detail"].lower()

    # Fake PDF disguised with .pdf extension must be rejected without raw internal stack trace
    fake_resp = client.post(
        "/api/profiles/upload-resume",
        files={"file": ("not_a_pdf.pdf", b"<html><script>alert(1)</script></html>", "application/pdf")},
    )
    assert fake_resp.status_code == 400
    assert "valid pdf signature" in fake_resp.json()["detail"].lower()

    # Corrupt PDF header with %PDF prefix must not leak internal PyMuPDF exception text
    corrupt_resp = client.post(
        "/api/profiles/upload-resume",
        files={"file": ("corrupt.pdf", b"%PDF-1.7\nGARBAGE_BYTES", "application/pdf")},
    )
    assert corrupt_resp.status_code == 400
    assert corrupt_resp.json()["detail"] == "Uploaded file could not be read as a valid PDF document."

    # Valid tiny PDF with path-traversal filename sanitizes cleanly
    import pymupdf

    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text(
        (50, 50),
        "Priya Nair\npriya@iitb.example\nEDUCATION\nIIT Bombay B.Tech 2026\nSKILLS\nPython, SQL",
    )
    valid_pdf = doc.tobytes()
    doc.close()

    sanitized_resp = client.post(
        "/api/profiles/upload-resume",
        data={"auto_save": "false"},
        files={"file": ("../../etc/passwd/../my_resume.pdf", valid_pdf, "application/pdf")},
    )
    assert sanitized_resp.status_code == 200
    assert sanitized_resp.json()["extracted"]["resume_filename"] == "my_resume.pdf"


def test_sql_injection_and_identifier_whitelist_and_privacy_isolation(client: TestClient) -> None:
    """Verify parameterized queries block SQLi, identifier whitelist blocks unsafe SQL, and resume stays isolated."""
    # Create a profile with private resume_text
    secret_marker = "CONFIDENTIAL_RESUME_TOKEN_99123"
    create_resp = client.post(
        "/api/profiles",
        json={
            "full_name": "Audit Candidate",
            "skills": ["Python"],
            "resume_filename": "private.pdf",
            "resume_text": f"{secret_marker} private work history",
        },
    )
    assert create_resp.status_code == 201
    profile_id = create_resp.json()["id"]

    # Private resume_text must NEVER appear on public directory, founder, dashboard, or config endpoints
    for endpoint in (
        "/api/startups",
        "/api/founders",
        "/api/dashboard/stats",
        "/api/config/status",
    ):
        raw_text = client.get(endpoint).text
        assert secret_marker not in raw_text

    # Parameterized SQLi payloads in search filters must not execute SQL or break queries
    sqli_payload = "'; DROP TABLE founders; --"
    assert client.get("/api/startups", params={"q": sqli_payload}).status_code == 200
    assert client.get("/api/founders", params={"q": sqli_payload}).status_code == 200
    assert len(client.get("/api/founders").json()) > 0

    # Schema migration helper must reject non-allowlisted tables or unsafe column names
    with pytest.raises(ValueError):
        _add_missing_columns(engine, "users; DROP TABLE founders", {"x": "TEXT"})
    with pytest.raises(ValueError):
        _add_missing_columns(engine, "profiles", {"bad col!": "TEXT"})

    # Generate draft and verify no profile resume_text leaks into /api/emails or /api/outreach/records
    founder_id = client.get("/api/founders").json()[0]["id"]
    gen_resp = client.post(
        "/api/emails/generate",
        json={"profile_id": profile_id, "founder_id": founder_id, "prefer_ollama": False},
    )
    assert gen_resp.status_code == 201
    assert secret_marker not in client.get("/api/emails").text
    assert secret_marker not in client.get("/api/outreach/records").text
