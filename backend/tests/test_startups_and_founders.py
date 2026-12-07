"""Tests for startup directory, founder discovery, curated importer, provenance, and robots policy."""

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import init_db
from app.services.importer import import_curated_dataset, load_curated_dataset


def test_list_and_filter_startups_and_founders(client: TestClient) -> None:
    startups_resp = client.get("/api/startups", params={"location": "Bengaluru"})
    assert startups_resp.status_code == 200
    startups = startups_resp.json()
    assert len(startups) == 2
    assert all(s["is_demo"] is True for s in startups)
    assert all(s["founder_count"] == 1 for s in startups)

    startup_id = startups[0]["id"]
    detail_resp = client.get(f"/api/startups/{startup_id}")
    assert detail_resp.status_code == 200
    assert detail_resp.json()["id"] == startup_id

    # Search startups by founder name
    by_founder = client.get("/api/startups", params={"q": "Rohan Deshmukh"})
    assert by_founder.status_code == 200
    assert len(by_founder.json()) == 1

    founders_resp = client.get("/api/founders", params={"industry": "Fintech"})
    assert founders_resp.status_code == 200
    founders = founders_resp.json()
    assert len(founders) == 1
    assert founders[0]["email_status"] == "illustrative_demo"

    founder_detail = client.get(f"/api/founders/{founders[0]['id']}")
    assert founder_detail.status_code == 200
    detail_json = founder_detail.json()
    assert len(detail_json["sources"]) >= 1
    assert detail_json["sources"][0]["source_type"] == "demo_seed"
    assert detail_json["is_shortlisted"] is False
    assert detail_json["notes"] == []


def test_founder_shortlist_and_notes_persistence(client: TestClient) -> None:
    founders = client.get("/api/founders").json()
    founder_id = founders[0]["id"]

    # Add to shortlist
    add_sl = client.post(f"/api/founders/{founder_id}/shortlist")
    assert add_sl.status_code == 200
    assert add_sl.json()["is_shortlisted"] is True

    # Add note
    add_note = client.post(
        f"/api/founders/{founder_id}/notes",
        json={"content": "Strong technical overlap on FastAPI ledger systems."},
    )
    assert add_note.status_code == 201
    note_id = add_note.json()["id"]

    # Verify detail endpoint returns persisted shortlist & note
    detail = client.get(f"/api/founders/{founder_id}").json()
    assert detail["is_shortlisted"] is True
    assert len(detail["notes"]) == 1
    assert detail["notes"][0]["content"] == "Strong technical overlap on FastAPI ledger systems."

    # Delete note & remove shortlist
    assert client.delete(f"/api/founders/{founder_id}/notes/{note_id}").status_code == 204
    rem_sl = client.delete(f"/api/founders/{founder_id}/shortlist")
    assert rem_sl.status_code == 200
    assert rem_sl.json()["is_shortlisted"] is False


def test_curated_json_and_csv_import_and_provenance_guards(tmp_path: Path) -> None:
    db_path = tmp_path / "curated_test.db"
    engine = create_engine(f"sqlite:///{db_path.as_posix()}", connect_args={"check_same_thread": False})
    init_db(engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    real_json = Path(__file__).resolve().parent.parent / "data" / "curated_indian_startups.json"
    dataset = load_curated_dataset(real_json)
    assert len(dataset.startups) >= 25

    with Session() as db:
        summary1 = import_curated_dataset(db, dataset, replace_demo=True)
        assert summary1.startups_created == len(dataset.startups)
        assert summary1.founders_created >= 50

        # Idempotent re-import must update rather than duplicate
        summary2 = import_curated_dataset(db, dataset, replace_demo=False)
        assert summary2.startups_created == 0
        assert summary2.startups_updated == len(dataset.startups)

    # Also test CSV import and guard against marking unverified emails as verified
    csv_file = tmp_path / "sample.csv"
    csv_file.write_text(
        "startup_name,website,industry,location,description,stage,source_url,date_researched,founder_name,founder_role,founder_email,email_status\n"
        "Acme AI,https://acme.example,AI & Machine Learning,Bengaluru,Test AI platform for Indian devs,Seed,https://acme.example/about,2026-12-05,Asha Rao,CEO,contact@acme.example,verified\n"
        "NoEmail SaaS,https://noemail.example,B2B SaaS,Mumbai,Test SaaS startup without public email,Undisclosed,https://noemail.example,2026-12-05,Vikram Sen,Founder,,\n",
        encoding="utf-8",
    )
    csv_dataset = load_curated_dataset(csv_file)
    with Session() as db:
        import_curated_dataset(db, csv_dataset, replace_demo=False)
        from sqlalchemy import select
        from app.models.founder import Founder

        asha = db.scalar(select(Founder).where(Founder.full_name == "Asha Rao"))
        vikram = db.scalar(select(Founder).where(Founder.full_name == "Vikram Sen"))
        assert asha is not None and asha.email_status == "publicly_listed"  # coerced without evidence
        assert vikram is not None and vikram.email is None and vikram.email_status == "missing"

    engine.dispose()


def test_create_startup_validates_source_and_robots(client: TestClient, monkeypatch) -> None:
    missing_source = client.post(
        "/api/startups",
        json={
            "name": "Custom Startup",
            "industry": "SaaS",
            "headquarters": "Bengaluru",
            "description": "Custom SaaS description for testing.",
            "stage": "Seed",
            "is_demo": False,
        },
    )
    assert missing_source.status_code == 400

    monkeypatch.setattr(
        "app.routers.startups.check_robots_txt_allowed",
        lambda _url: (False, "Disallowed by robots.txt"),
    )
    blocked_robots = client.post(
        "/api/startups",
        json={
            "name": "Blocked Startup",
            "industry": "SaaS",
            "headquarters": "Mumbai",
            "description": "Testing robots compliance rejection.",
            "stage": "Seed",
            "source_url": "https://blocked.example/company",
            "is_demo": False,
            "check_robots": True,
        },
    )
    assert blocked_robots.status_code == 403

    allowed_resp = client.post(
        "/api/startups",
        json={
            "name": "Demo Added Startup",
            "industry": "ClimateTech",
            "headquarters": "Pune",
            "description": "Demo startup created via admin endpoint.",
            "stage": "Pre-Seed",
            "is_demo": True,
            "founders": [
                {
                    "full_name": "Kavita Rao (Demo)",
                    "role": "Founder",
                    "biography": "Building grid analytics.",
                }
            ],
        },
    )
    assert allowed_resp.status_code == 201
    assert allowed_resp.json()["founder_count"] == 1


def test_missing_startup_and_founder_return_404(client: TestClient) -> None:
    assert client.get("/api/startups/99999").status_code == 404
    assert client.get("/api/founders/99999").status_code == 404


def test_founder_stage_filter_null_safety_and_anchored_db_path(client: TestClient) -> None:
    from app.config import BACKEND_DIR, Settings
    from app.schemas.founder import FounderOut

    seed_founders = client.get("/api/founders", params={"stage": "Seed"}).json()
    assert len(seed_founders) >= 1
    assert all(f["startup"]["stage"].lower() == "seed" for f in seed_founders)

    # Serializer coerces NULL optional list/dict/text columns safely instead of raising ValidationError
    coerced = FounderOut.model_validate(
        {
            "id": 1,
            "startup_id": 1,
            "full_name": "Null Safe Founder",
            "role": "CEO",
            "education": None,
            "experience": None,
            "achievements": None,
            "biography": None,
            "field_provenance": None,
            "email_status": "missing",
            "provenance_status": "publicly_listed",
            "is_demo": False,
        }
    )
    assert coerced.education == []
    assert coerced.experience == []
    assert coerced.achievements == []
    assert coerced.biography == ""
    assert coerced.field_provenance == {}

    # Relative sqlite:///./ URLs must anchor to BACKEND_DIR regardless of process CWD
    cfg = Settings(database_url="sqlite:///./data/launchreach.db")
    assert cfg.database_url == f"sqlite:///{(BACKEND_DIR / 'data' / 'launchreach.db').as_posix()}"
