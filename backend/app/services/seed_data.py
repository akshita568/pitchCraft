"""Idempotent illustrative demo dataset seeder for LaunchReach tests and fallback."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.founder import Founder, FounderSource
from app.models.startup import Startup


DEMO_SEED_DATA = [
    {
        "startup": {
            "name": "VartaFlow Systems (Demo)",
            "website": "https://vartaflow.example",
            "industry": "Fintech Infrastructure",
            "headquarters": "Bengaluru",
            "description": (
                "Illustrative demo startup building automated GST invoice reconciliation, "
                "Python/FastAPI ledger APIs, PostgreSQL audit pipelines, and React finance dashboards."
            ),
            "stage": "Seed",
            "source_url": "https://vartaflow.example/about",
            "date_researched": "2026-12-05",
            "provenance_status": "unverified",
            "is_demo": True,
        },
        "founder": {
            "full_name": "Rohan Deshmukh (Demo)",
            "role": "Co-founder & CTO",
            "linkedin_url": None,
            "education": ["B.Tech Computer Science, NITK Surathkal (Illustrative)"],
            "experience": [
                "Lead Backend Architect at Deccan Ledger Tech (Illustrative) — Python, FastAPI, PostgreSQL",
                "Payments Infrastructure Engineer at IndusPay Labs (Illustrative)",
            ],
            "biography": (
                "Fictional illustrative founder focused on resilient Python, FastAPI, PostgreSQL, "
                "and React developer tooling for Indian B2B fintech infrastructure."
            ),
            "email": "rohan.deshmukh@vartaflow.example",
            "email_status": "illustrative_demo",
            "source_url": "https://vartaflow.example/team",
            "provenance_status": "unverified",
            "field_provenance": {"email": "unverified", "education": "unverified"},
            "is_demo": True,
        },
        "source_claim": "Illustrative demo startup & founder profile seeded for LaunchReach MVP testing.",
    },
    {
        "startup": {
            "name": "Pravaah DevTools (Demo)",
            "website": "https://pravaah.example",
            "industry": "Developer Tools",
            "headquarters": "Bengaluru",
            "description": (
                "Illustrative demo startup providing per-PR PostgreSQL database branching, "
                "Dockerized preview environments, and TypeScript/React developer consoles."
            ),
            "stage": "Pre-Seed",
            "source_url": "https://pravaah.example/about",
            "date_researched": "2026-12-05",
            "provenance_status": "unverified",
            "is_demo": True,
        },
        "founder": {
            "full_name": "Ananya Iyer (Demo)",
            "role": "Founder & CEO",
            "linkedin_url": None,
            "education": ["B.E. Information Science, RV College of Engineering (Illustrative)"],
            "experience": [
                "Staff Infrastructure Engineer at CloudMesh India (Illustrative) — Docker, Go, PostgreSQL, TypeScript",
            ],
            "biography": (
                "Fictional illustrative founder building fast CI/CD preview environments, "
                "Postgres observability, and developer ergonomics in Bengaluru."
            ),
            "email": "ananya.iyer@pravaah.example",
            "email_status": "illustrative_demo",
            "source_url": "https://pravaah.example/team",
            "provenance_status": "unverified",
            "field_provenance": {"email": "unverified", "education": "unverified"},
            "is_demo": True,
        },
        "source_claim": "Illustrative demo developer-tools startup & founder profile.",
    },
    {
        "startup": {
            "name": "NidaanCare AI (Demo)",
            "website": "https://nidaancare.example",
            "industry": "HealthTech",
            "headquarters": "Hyderabad",
            "description": (
                "Illustrative demo startup building vernacular clinical intake summarization using "
                "Python, Sentence Transformers, semantic retrieval, and PostgreSQL EMR connectors."
            ),
            "stage": "Seed",
            "source_url": "https://nidaancare.example/about",
            "date_researched": "2026-12-05",
            "provenance_status": "unverified",
            "is_demo": True,
        },
        "founder": {
            "full_name": "Dr. Karthik Subramanian (Demo)",
            "role": "Co-founder & Head of AI",
            "linkedin_url": None,
            "education": ["M.Tech AI, IIIT Hyderabad (Illustrative)", "MBBS (Illustrative)"],
            "experience": [
                "Clinical NLP Lead at Deccan Health Systems (Illustrative) — Python, Sentence Transformers, React",
            ],
            "biography": (
                "Fictional illustrative founder applying semantic retrieval and structured document "
                "extraction to outpatient workflows across Tier-2 Indian clinics."
            ),
            "email": "karthik@nidaancare.example",
            "email_status": "illustrative_demo",
            "source_url": "https://nidaancare.example/team",
            "provenance_status": "unverified",
            "field_provenance": {"email": "unverified", "education": "unverified"},
            "is_demo": True,
        },
        "source_claim": "Illustrative demo HealthTech startup & founder profile.",
    },
    {
        "startup": {
            "name": "HaritGrid Telemetry (Demo)",
            "website": "https://haritgrid.example",
            "industry": "ClimateTech",
            "headquarters": "Pune",
            "description": (
                "Illustrative demo startup offering EV fleet battery diagnostics, "
                "event-driven Python/FastAPI telemetry ingestion, and Kafka stream analytics."
            ),
            "stage": "Series A",
            "source_url": "https://haritgrid.example/about",
            "date_researched": "2026-12-05",
            "provenance_status": "unverified",
            "is_demo": True,
        },
        "founder": {
            "full_name": "Neha Joshi (Demo)",
            "role": "Co-founder & VP Engineering",
            "linkedin_url": None,
            "education": ["B.E. Electronics, College of Engineering Pune (Illustrative)"],
            "experience": [
                "Principal Telemetry Engineer at Sahyadri Mobility (Illustrative) — Python, FastAPI, Kafka",
            ],
            "biography": (
                "Fictional illustrative founder scaling real-time IoT ingestion pipelines and "
                "battery health forecasting for Indian commercial EV fleets."
            ),
            "email": "neha@haritgrid.example",
            "email_status": "illustrative_demo",
            "source_url": "https://haritgrid.example/team",
            "provenance_status": "unverified",
            "field_provenance": {"email": "unverified", "education": "unverified"},
            "is_demo": True,
        },
        "source_claim": "Illustrative demo ClimateTech startup & founder profile.",
    },
    {
        "startup": {
            "name": "SetuFreight Ops (Demo)",
            "website": "https://setufreight.example",
            "industry": "Logistics & Supply Chain",
            "headquarters": "Mumbai",
            "description": (
                "Illustrative demo startup digitizing customs clearance documents, port telemetry, "
                "and cold-chain visibility with TypeScript, Python, and PostgreSQL."
            ),
            "stage": "Series A",
            "source_url": "https://setufreight.example/about",
            "date_researched": "2026-12-05",
            "provenance_status": "unverified",
            "is_demo": True,
        },
        "founder": {
            "full_name": "Siddharth Kulkarni (Demo)",
            "role": "Co-founder & COO",
            "linkedin_url": None,
            "education": ["MBA, IIM Mumbai (Illustrative)"],
            "experience": [
                "Operations Strategy at Konkan Maritime Logistics (Illustrative)",
            ],
            "biography": (
                "Fictional illustrative founder streamlining export trade document workflows "
                "and supply chain automation in Mumbai and Chennai."
            ),
            "email": "siddharth@setufreight.example",
            "email_status": "illustrative_demo",
            "source_url": "https://setufreight.example/team",
            "provenance_status": "unverified",
            "field_provenance": {"email": "unverified", "education": "unverified"},
            "is_demo": True,
        },
        "source_claim": "Illustrative demo logistics startup & founder profile.",
    },
    {
        "startup": {
            "name": "Koshika Analytics (Demo)",
            "website": "https://koshika.example",
            "industry": "B2B SaaS",
            "headquarters": "Delhi NCR",
            "description": (
                "Illustrative demo startup unifying payment settlements, marketplace fees, "
                "and SaaS cohort intelligence using Python, DuckDB, React, and TypeScript."
            ),
            "stage": "Pre-Seed",
            "source_url": "https://koshika.example/about",
            "date_researched": "2026-12-05",
            "provenance_status": "unverified",
            "is_demo": True,
        },
        "founder": {
            "full_name": "Meera Kapoor (Demo)",
            "role": "Founder",
            "linkedin_url": None,
            "education": ["B.Tech, Delhi Technological University (Illustrative)"],
            "experience": [
                "Product Analytics Lead at Yamuna Commerce (Illustrative) — Python, TypeScript, React",
            ],
            "biography": (
                "Fictional illustrative founder helping Indian SaaS and D2C teams automate "
                "settlement reconciliation and unit-economics analytics."
            ),
            "email": "meera@koshika.example",
            "email_status": "illustrative_demo",
            "source_url": "https://koshika.example/team",
            "provenance_status": "unverified",
            "field_provenance": {"email": "unverified", "education": "unverified"},
            "is_demo": True,
        },
        "source_claim": "Illustrative demo B2B SaaS startup & founder profile.",
    },
]


def seed_demo_data(db: Session) -> int:
    """Populate illustrative demo startups and founders only if database has no startups.

    Returns the number of startups created.
    """
    existing = db.scalar(select(Startup.id).limit(1))
    if existing is not None:
        return 0

    created = 0
    for item in DEMO_SEED_DATA:
        startup = Startup(**item["startup"])
        db.add(startup)
        db.flush()

        founder = Founder(startup_id=startup.id, **item["founder"])
        db.add(founder)
        db.flush()

        source = FounderSource(
            founder_id=founder.id,
            source_url=item["founder"]["source_url"],
            source_type="demo_seed",
            provenance_status="unverified",
            claim_supported=item["source_claim"],
        )
        db.add(source)
        created += 1

    db.commit()
    return created
