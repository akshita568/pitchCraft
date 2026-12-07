# PitchCraft

PitchCraft is a full-stack web application that helps students and early-career builders discover relevant startup founders, understand why their background fits, organize outreach pitches, and manage follow-ups from a single workspace.

---

## 1. Project Overview

Cold outreach to startup founders is often unfocused: students send generic messages without knowing which startups align with their skills, why a founder might care, or whether an email address comes from a reliable source.

PitchCraft structures this workflow step by step:
1. **Upload a PDF resume** (or fill in profile details manually) and extract structured education, skills, experience, projects, and career goals.
2. **Review and edit** the extracted profile details, including any fields flagged as missing or uncertain.
3. **Discover startup founders** from a curated Indian startup dataset, ranked against the user's profile with transparent score breakdowns and explanations.
4. **Discover and inspect public contact information** with explicit source provenance and verification levels.
5. **Generate personalised email drafts**, edit and approve every message manually, optionally send safe test previews, or connect Gmail OAuth 2.0 where configured.
6. **Track outreach progress** manually across stages and timelines.

### Implemented vs. Incomplete Functionality

- **Implemented**: PDF resume parsing, profile CRUD, curated 30-startup / 59-founder directory, hybrid semantic + weighted matching, source/website contact discovery and DNS MX verification, grounded draft generation and editing, explicit review/approval workflow, single-recipient test-preview sandbox, encrypted Gmail OAuth 2.0 token storage and sending flow (when configured with Google OAuth credentials), outreach tracking timeline, and background discovery/drafting automation jobs.
- **Not Implemented / Manual**: Automatic email sending without user confirmation, automated open/reply/calendar tracking (replies and meetings are updated manually by the user), Outlook/Microsoft Graph OAuth connection (only Gmail OAuth provider implementation is present), and multi-user authentication/login accounts.

---

## 2. Features

- **PDF Resume Extraction & Editable Onboarding**: Parses text-based PDFs in memory using PyMuPDF, rejects unsupported, oversized, corrupted, password-protected, or image-only PDFs with clear error messages, flags missing fields for manual completion, and supports repeated uploads for existing users.
- **Curated Indian Startup & Founder Directory**: Search and filter 30 curated startups and 59 founders by keyword, industry, location, startup stage, match strength, or saved shortlist status, with research notes and source links.
- **Explainable Hybrid Matching**: Ranks founders using weighted overlap across technical skills, industry/project relevance, education/employer background, interests, and career goals, combining Sentence Transformers (`all-MiniLM-L6-v2`) with deterministic keyword/TF-IDF signals.
- **Contact Discovery & Honest Verification States**: Checks permitted official startup pages (`robots.txt`-aware) and optional external enrichment providers (`HUNTER_API_KEY`) alongside syntax and DNS MX verification, labeling contacts explicitly (`provider_verified`, `publicly_listed`, `mx_checked`, `syntax_checked`, `unverified`, or `invalid`).
- **Grounded Pitch Drafting & Review Workflow**: Drafts 80–130 word personalised cold emails using local Ollama (`llama3.2`) when reachable or deterministic grounded templates otherwise, with tone selection (`Concise Founder Note`, `Project Hook`, `Product Feedback`) and factual grounding checks.
- **Controlled Sending & Safe Sandbox**:
  - Test previews send only to a single backend-configured `TEST_RECIPIENT_EMAIL` (or run in simulation mode if SMTP is not configured).
  - Direct founder delivery requires an explicitly connected Gmail OAuth account, manual draft approval, explicit send confirmation, rate limits, and duplicate-send idempotency guards.
- **Outreach Tracking & Automation Assistant**: Track draft stages (`draft`, `needs_review`, `approved`, `submitted`, `failed`, `replied`, `meeting_scheduled`, `follow_up_due`, `archived`), log timeline events and notes, suggest and draft grounded follow-ups, and run background discovery/matching/enrichment/drafting jobs with a transparency log.

---

## 3. Technology Stack

### Frontend
- React 18 & TypeScript
- Vite 6
- Tailwind CSS 3
- React Router DOM 7
- Lucide React (icons)

### Backend
- Python 3.11+ (`>=3.11`)
- FastAPI & Uvicorn
- SQLAlchemy 2 (`>=2.0.35`)
- Alembic (`>=1.14.0`, database schema migrations)
- Pydantic v2 & Pydantic Settings
- `httpx` & `python-multipart`
- `cryptography` (Fernet encryption for stored OAuth tokens)

### Database
- SQLite (local development default: `backend/data/launchreach.db`)
- PostgreSQL via `psycopg` v3 (`psycopg[binary]`, production target)

### AI / Machine Learning
- PyMuPDF (`pymupdf`) for text-based PDF resume extraction
- Sentence Transformers (`all-MiniLM-L6-v2`) with `scikit-learn` / `numpy` TF-IDF fallback for founder matching
- Optional local Ollama (`llama3.2`) with deterministic template fallback for email generation

### Testing & Tooling
- `pytest` (backend API, security, matching, OAuth, and automation tests)
- `tsc` (`npm run typecheck`) and Vite production bundler (`npm run build`)

---

## 4. Project Structure

```text
.
├── .env.example                 # Consolidated production environment variable reference
├── DEPLOYMENT.md                # Vercel, FastAPI host, PostgreSQL, and Alembic guide
├── README.md
├── render.yaml                  # Render Web Service + PostgreSQL Blueprint
├── backend/
│   ├── alembic.ini              # Alembic migration config
│   ├── alembic/                 # Migration environment and 0001_initial_schema revision
│   ├── app/
│   │   ├── config.py            # Pydantic Settings (SQLite/PostgreSQL, CORS, SMTP, OAuth)
│   │   ├── database.py          # SQLAlchemy engine, pooling, SQLite pragmas & migrations
│   │   ├── main.py              # FastAPI app factory, CORS, exception handlers, lifespan
│   │   ├── models/              # SQLAlchemy ORM models (15 tables)
│   │   ├── routers/             # API endpoints (profiles, startups, founders, matching, emails, outreach, automation, email_accounts, dashboard)
│   │   ├── schemas/             # Pydantic request/response models
│   │   ├── services/            # Resume parser, matcher, email generator, contact enrichment, OAuth sender, automation runner
│   │   └── utils/               # Validation and robots.txt helpers
│   ├── data/
│   │   └── curated_indian_startups.json
│   ├── scripts/
│   │   ├── import_curated_data.py
│   │   └── migrate_sqlite_to_postgres.py
│   ├── tests/
│   ├── Dockerfile
│   ├── pyproject.toml
│   └── requirements.txt
└── frontend/
    ├── index.html
    ├── package.json
    ├── vercel.json              # Vercel SPA routing and headers
    ├── vite.config.ts
    └── src/
        ├── api/                 # API client and DTO mappers
        ├── components/          # Layout, UI primitives, and profile components
        ├── context/             # Shared workspace state and API synchronization
        ├── data/                # Empty/default UI state definitions
        ├── pages/               # Dashboard, Onboarding, Profile, Startups, Founders, Pitches, Outreach, Automation, Settings
        ├── types/               # TypeScript interfaces
        └── utils/               # Status formatting and UI helpers
```

---

## 5. Local Setup Instructions

### Prerequisites
- Python 3.11 or newer
- Node.js 20 or newer (includes `npm`)

### 1. Clone the Repository

```bash
git clone <your-repository-url>
cd proofr
```

### 2. Backend Setup

```bash
cd backend
python -m venv .venv
```

Activate the virtual environment:
- Windows PowerShell:
  ```powershell
  .\.venv\Scripts\Activate.ps1
  ```
- macOS / Linux:
  ```bash
  source .venv/bin/activate
  ```

Install dependencies:
```bash
pip install -r requirements.txt
```

Create your local environment file from the example:
- PowerShell: `Copy-Item .env.example .env`
- macOS / Linux: `cp .env.example .env`

Start the FastAPI server on port `8000`:
```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

The backend initializes `backend/data/launchreach.db` on startup and loads the curated dataset from `backend/data/curated_indian_startups.json`. Swagger API docs are available at `http://127.0.0.1:8000/docs`.

### 3. Frontend Setup

Open a second terminal in `frontend/`:
```bash
cd frontend
npm install
```

Start the Vite development server on port `5173`:
```bash
npm run dev
```

When `frontend/.env` is omitted (or `VITE_API_BASE_URL` is unset), Vite proxies `/api/*` requests automatically to `http://127.0.0.1:8000` (`frontend/vite.config.ts`). Open `http://localhost:5173` in your browser.

### 4. Running Tests and Checks

Backend tests (from `backend/`):
```bash
pytest -v
```

Frontend typecheck and build (from `frontend/`):
```bash
npm run typecheck
npm run build
```

---

## 6. Environment Variables

Configuration templates are provided in [`backend/.env.example`](backend/.env.example), [`frontend/.env.example`](frontend/.env.example), and [`.env.example`](.env.example).

### Backend (`backend/.env`)

| Variable | Purpose | Local Default / Notes |
| --- | --- | --- |
| `APP_ENV` | Runtime mode (`development`, `test`, `production`) | `development` |
| `DATABASE_URL` | SQLAlchemy database connection URL | `sqlite:///./data/launchreach.db` (or `postgresql+psycopg://...` in production) |
| `CORS_ORIGINS` | Allowed frontend origins (comma-separated) | `http://localhost:5173,http://127.0.0.1:5173` |
| `CORS_ORIGIN_REGEX` | Optional regex for preview deployment origins | Empty by default |
| `SEED_DEMO_DATA` | Controls fallback demo seeding when curated JSON is absent | `true` locally (`false` recommended in production) |
| `EMBEDDING_MODEL_NAME` | SentenceTransformer model for semantic matching | `all-MiniLM-L6-v2` |
| `MAX_RESUME_SIZE_MB` | Maximum accepted PDF upload size in MB | `5` |
| `OLLAMA_BASE_URL` | Local/remote Ollama URL for optional LLM parsing & email drafts | `http://localhost:11434` (leave blank to use deterministic templates only) |
| `OLLAMA_MODEL` | Ollama model name | `llama3.2` |
| `TEST_RECIPIENT_EMAIL` | Single allowlisted email address permitted to receive `/send-test` previews | Empty by default (runs in simulation mode until set) |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_USE_TLS`, `SMTP_FROM_EMAIL` | Optional SMTP credentials used strictly for `TEST_RECIPIENT_EMAIL` previews | Empty by default |
| `HUNTER_API_KEY`, `ENRICHMENT_API_KEY`, `ENRICHMENT_API_URL` | Optional contact enrichment providers | Empty by default (falls back to public website + DNS MX checks) |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_OAUTH_REDIRECT_URI`, `OAUTH_FRONTEND_REDIRECT_URL` | Optional Google OAuth 2.0 settings for user-authorised Gmail sending | Empty by default (Gmail OAuth disabled until configured) |
| `OAUTH_TOKEN_ENCRYPTION_KEY` | Secret used to derive the Fernet key encrypting stored OAuth tokens | Required when `APP_ENV=production` |

### Frontend (`frontend/.env`)

| Variable | Purpose | Local / Production Notes |
| --- | --- | --- |
| `VITE_API_BASE_URL` | Base URL of the FastAPI backend (without trailing slash) | Optional locally (Vite proxies `/api` to `127.0.0.1:8000`); required in production deployments such as Vercel |

---

## 7. Current Limitations

- **Curated Baseline Dataset**: The default dataset includes 30 Indian startups and 59 founders; broader coverage depends on running discovery or importing additional records.
- **Unverified or Missing Founder Emails**: Many founders in the curated dataset do not have publicly listed email addresses, and full provider verification requires optional third-party enrichment credentials (`HUNTER_API_KEY`).
- **Email Delivery Configuration**: Real email delivery is disabled unless Google OAuth 2.0 credentials are configured, the recipient address meets verification eligibility, and the user explicitly approves and confirms the send. Test previews are restricted to `TEST_RECIPIENT_EMAIL` and otherwise simulate delivery.
- **Manual Reply and Meeting Tracking**: PitchCraft records Mail API acceptance (`submitted`), but does not monitor inboxes for opens, bounces, replies, or scheduled meetings; those stages are updated manually in the outreach tracker.
- **Single-Workspace Setup & In-Memory Background Queue**: There is no user login/session authentication layer yet, and background automation jobs run inside an in-process `ThreadPoolExecutor`, meaning in-flight jobs do not resume automatically if the backend process restarts mid-run.
- **Optional Local LLM Dependency**: Ollama runs locally during development; cloud deployments without an Ollama server fall back to deterministic template-based pitch generation.

---

## 8. Deployment

PitchCraft is structured for split deployment (**Vercel** for the React/Vite frontend, a persistent ASGI host such as **Render**, **Railway**, or **Fly.io** for FastAPI, and **managed PostgreSQL** for persistence). The application is configured and documented for deployment in [DEPLOYMENT.md](./DEPLOYMENT.md), rather than pre-hosted live.

See [DEPLOYMENT.md](./DEPLOYMENT.md) for Vercel configuration (`frontend/vercel.json`), Docker/Render setup (`backend/Dockerfile`, `render.yaml`), environment variables, CORS setup, Alembic migrations, and safe SQLite-to-PostgreSQL data migration steps.
