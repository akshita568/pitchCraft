# PitchCraft Production Deployment Guide

This guide covers deploying **PitchCraft** for production using a **Vercel-hosted React frontend** paired with a **separately hosted persistent FastAPI backend** and a **managed PostgreSQL database**.

---

## 1. Recommended Deployment Architecture

PitchCraft uses **Option A: Vercel Frontend + Persistent FastAPI Backend + Managed PostgreSQL**.

### Why Option A Was Chosen Over Serverless Python (Option B)

| Factor | Option A: Vercel SPA + Separate FastAPI Host | Option B: Vercel SPA + Vercel Python Serverless |
| --- | --- | --- |
| ML & PDF dependencies | Fits comfortably inside a persistent Docker/ASGI container (`sentence-transformers`, `torch`, `scikit-learn`, `pymupdf`) and keeps `all-MiniLM-L6-v2` cached in memory via `@lru_cache`. | Exceeds Vercel's 250 MB unzipped serverless bundle ceiling and reloads embeddings on every cold start. |
| Background automation | `AutomationRunner` executes discovery, matching, enrichment, and draft creation asynchronously in a `ThreadPoolExecutor`. | Serverless runtimes freeze/terminate background threads once the HTTP `202` response returns. |
| Database pooling | SQLAlchemy `QueuePool` (`pool_pre_ping=True`, configurable `DB_POOL_SIZE` / `DB_MAX_OVERFLOW`) maintains warm PostgreSQL connections. | Requires external connection pooler / per-invocation `NullPool`. |
| Ephemeral disk & secrets | Reads `OAUTH_TOKEN_ENCRYPTION_KEY` strictly from environment variables in production (no disk key fallback). | Ephemeral filesystem cannot persist `.pitchcraft_secret.key` or SQLite files across invocations. |

---

## 2. Vercel Project Setup

1. Push this repository to GitHub (or connect your Git provider to Vercel).
2. In the Vercel dashboard, click **Add New → Project** and select this repository.
3. Configure **Root Directory** as `frontend` (important — the Vite app lives inside `frontend/`, not the repository root).
4. Set **Framework Preset** to `Vite`.
5. Keep build/output defaults (also codified in [`frontend/vercel.json`](frontend/vercel.json)):
   - **Build Command**: `npm run build`
   - **Output Directory**: `dist`
6. Add the required frontend environment variable (Section 6) before deploying.

[`frontend/vercel.json`](frontend/vercel.json) already includes:
- An SPA rewrite (`"/((?!assets/|.*\\..*).*)" -> "/index.html"`) so direct navigation and browser refreshes on routes like `/founders/14`, `/profile`, `/pitches`, `/outreach`, `/automation`, and `/settings` resolve cleanly.
- Cache headers for `/assets/*` and security headers (`X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`).

---

## 3. Frontend Build and Output Configuration

The frontend uses:
- Build scripts in [`frontend/package.json`](frontend/package.json):
  - `npm run typecheck` (`tsc --noEmit`)
  - `npm run build` (`tsc -b && vite build`)
- API client in [`frontend/src/api/client.ts`](frontend/src/api/client.ts), which reads `import.meta.env.VITE_API_BASE_URL` cleanly with zero hardcoded `localhost` URLs in production code.
- [`frontend/vite.config.ts`](frontend/vite.config.ts) only configures a local `/api` dev proxy (`http://127.0.0.1:8000`) used during `vite dev`, not in `vite build` bundles.
- Production safety check: if `VITE_API_BASE_URL` is missing or misconfigured so a request receives HTML (`<!doctype html>`) instead of JSON, `apiClient` raises an explicit error explaining that `VITE_API_BASE_URL` must point to the FastAPI backend.

---

## 4. Backend Deployment Instructions

Deploy `backend/` as a persistent Python web service on **Render**, **Railway**, **Fly.io**, or any Docker-capable host.

### Option A1: Render Blueprint (Recommended Quick Setup)

This repository includes [`render.yaml`](render.yaml) and [`backend/Dockerfile`](backend/Dockerfile):
1. In Render, click **New → Blueprint** and connect this repository.
2. Render creates:
   - Web service `pitchcraft-api` using [`backend/Dockerfile`](backend/Dockerfile)
   - Managed PostgreSQL database `pitchcraft-db`
3. Before first public traffic, fill in `CORS_ORIGINS` (your Vercel URL, e.g. `https://pitchcraft.vercel.app`) and optional email/enrichment variables in the Render dashboard.

The container entrypoint runs:
```sh
alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}
```

### Option A2: Manual Docker / Python Host Setup

If deploying manually without `render.yaml`:
- Root / Build Context: `backend/`
- Python version: `3.11+` (`3.12` used in [`backend/Dockerfile`](backend/Dockerfile))
- Install command: `pip install -r requirements.txt`
- Release / Pre-deploy command: `alembic upgrade head`
- Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- Health check path: `/api/health`

**Upload & File Storage Note:** Uploaded PDF resumes are read incrementally in memory up to `MAX_RESUME_SIZE_MB` (default 5 MB), parsed in memory via PyMuPDF, and persisted strictly as structured fields and extracted text in PostgreSQL—no temporary resume files are written to local container disk.

---

## 5. PostgreSQL Setup

1. Create a managed PostgreSQL instance (Render PostgreSQL, Neon, Supabase Postgres, or AWS RDS).
2. Copy the connection string into the backend `DATABASE_URL` environment variable.
   - [`backend/app/config.py`](backend/app/config.py) automatically converts `postgres://...` and `postgresql://...` URLs to `postgresql+psycopg://...` so SQLAlchemy 2 uses the `psycopg` (v3) driver cleanly.
   - Include `?sslmode=require` if your managed PostgreSQL provider requires TLS (standard for Neon, Supabase, and external Render Postgres connections).
3. Connection pooling is configured automatically for non-SQLite databases in [`backend/app/database.py`](backend/app/database.py):
   - `pool_pre_ping=True`
   - `DB_POOL_SIZE=5`
   - `DB_MAX_OVERFLOW=10`
   - `DB_POOL_RECYCLE=300`
4. Keep `SEED_DEMO_DATA=false` in production; PitchCraft still loads the verified curated startup/founder JSON (`backend/data/curated_indian_startups.json`) idempotently on startup without creating mock demo records.

---

## 6. Environment Variable Configuration

Never commit `.env`, API keys, OAuth secrets, SMTP passwords, or database credentials. Reference [`.env.example`](.env.example), [`backend/.env.example`](backend/.env.example), and [`frontend/.env.example`](frontend/.env.example).

### Vercel (Frontend) Environment Variables

| Variable | Required | Example / Description |
| --- | --- | --- |
| `VITE_API_BASE_URL` | Yes | Deployed FastAPI backend base URL with no trailing slash (e.g. `https://pitchcraft-api.onrender.com`). Set for Production and Preview environments. |

### Backend Host Environment Variables

| Variable | Required | Production Guidance |
| --- | --- | --- |
| `APP_ENV` | Yes | Set to `production`. Enforces strict production secret validation. |
| `APP_NAME` | No | Defaults to `PitchCraft API`. |
| `DATABASE_URL` | Yes | Managed PostgreSQL URL (`postgresql+psycopg://...`). |
| `DB_POOL_SIZE` | No | SQLAlchemy pool size (default `5`). |
| `DB_MAX_OVERFLOW` | No | SQLAlchemy pool overflow limit (default `10`). |
| `DB_POOL_RECYCLE` | No | Connection recycle interval in seconds (default `300`). |
| `CORS_ORIGINS` | Yes | Comma-separated Vercel frontend origins (e.g. `https://pitchcraft.vercel.app`). |
| `CORS_ORIGIN_REGEX` | No | Optional regex for Vercel preview URLs (e.g. `^https://pitchcraft-[a-z0-9-]+\.vercel\.app$`). |
| `SEED_DEMO_DATA` | No | Set to `false` in production. |
| `EMBEDDING_MODEL_NAME` | No | Default `all-MiniLM-L6-v2`. |
| `MAX_RESUME_SIZE_MB` | No | Default `5` (validates both client UX and streaming backend upload cap). |
| `OAUTH_TOKEN_ENCRYPTION_KEY` | Yes (`production`) | Random high-entropy secret (`>=32` chars) used to derive the Fernet key encrypting OAuth tokens and signing OAuth CSRF state. Required when `APP_ENV=production`. |
| `OLLAMA_BASE_URL` | No | Leave blank (`""`) in cloud deployments so email drafting immediately uses deterministic grounded templates and resume extraction skips local LLM timeouts. Set only if you host a remote Ollama server. |
| `OLLAMA_MODEL` | No | Default `llama3.2` (only used if `OLLAMA_BASE_URL` is reachable). |
| `TEST_RECIPIENT_EMAIL` | Optional | Single allowlisted inbox for safe test-preview sending. Required if testing `POST /api/emails/{id}/send-test` against real SMTP; otherwise previews run in clearly labeled simulation mode. |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_USE_TLS`, `SMTP_FROM_EMAIL` | Optional | Configure only for sending test previews to `TEST_RECIPIENT_EMAIL`. |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Optional | Set only when ready to enable real user-authorised Gmail OAuth 2.0 connecting & sending. |
| `GOOGLE_OAUTH_REDIRECT_URI` | If Gmail OAuth enabled | Must match Google Cloud Console authorized redirect URI: `https://<backend-domain>/api/email-accounts/gmail/callback`. |
| `OAUTH_FRONTEND_REDIRECT_URL` | If Gmail OAuth enabled | Vercel settings callback URL: `https://<vercel-domain>/settings`. |
| `REAL_SEND_RATE_LIMIT_PER_HOUR`, `REAL_SEND_MIN_INTERVAL_SECONDS`, `REAL_SEND_ALLOWED_VERIFICATION_STATUSES` | No | Safeguard defaults (`10`, `15`, `provider_verified,publicly_listed`). |
| `HUNTER_API_KEY`, `ENRICHMENT_API_KEY`, `ENRICHMENT_API_URL` | Optional | Optional external contact enrichment providers; omit to use official website & DNS MX verification only. |

---

## 7. CORS Setup

In the backend environment:
1. Set `CORS_ORIGINS` to your exact Vercel production URL (no trailing slash), plus custom domain if applicable:
   ```env
   CORS_ORIGINS=https://pitchcraft.vercel.app,https://app.yourdomain.com
   ```
2. If you want Vercel Git preview deployments to talk to your staging/production API cleanly, set a constrained `CORS_ORIGIN_REGEX`:
   ```env
   CORS_ORIGIN_REGEX=^https://pitchcraft-[a-z0-9-]+\.vercel\.app$
   ```
   Do **not** set wildcard `*` origins when `allow_credentials=True` is enabled.

---

## 8. Database Migration Instructions

### A. Fresh PostgreSQL Schema Setup (Alembic)

Alembic configuration lives in [`backend/alembic.ini`](backend/alembic.ini), [`backend/alembic/env.py`](backend/alembic/env.py), and [`backend/alembic/versions/0001_initial_schema_initial_schema.py`](backend/alembic/versions/0001_initial_schema_initial_schema.py).

From `backend/` with `DATABASE_URL` set to PostgreSQL:
```sh
alembic upgrade head
alembic current
```

[`backend/Dockerfile`](backend/Dockerfile) runs `alembic upgrade head` automatically at startup before launching Uvicorn.

### B. Safe Migration of Existing Local SQLite Data (Non-Destructive)

Do **not** delete, overwrite, or reset your local `backend/data/launchreach.db`. To copy existing founders, startups, profiles, drafts, and outreach records safely into an empty migrated PostgreSQL database:

1. Run schema migrations on PostgreSQL first:
   ```sh
   cd backend
   DATABASE_URL="postgresql+psycopg://USER:PASSWORD@HOST:5432/pitchcraft?sslmode=require" alembic upgrade head
   ```
2. Run the read-only copy utility (`backend/scripts/migrate_sqlite_to_postgres.py`):
   ```sh
   python scripts/migrate_sqlite_to_postgres.py \
     --sqlite-path data/launchreach.db \
     --postgres-url "postgresql+psycopg://USER:PASSWORD@HOST:5432/pitchcraft?sslmode=require"
   ```
   - Opens `data/launchreach.db` without modifying or deleting it.
   - Refuses to write if target PostgreSQL tables already contain rows (preventing accidental overwrites).
   - Repairs any legacy `NULL` list/string fields during copy.
   - Advances PostgreSQL `SERIAL` sequences via `setval(...)` so new inserts continue cleanly.
   - Keep `data/launchreach.db` backed up locally; local development continues working with SQLite whenever `DATABASE_URL` points to SQLite.

---

## 9. GitHub Integration and Automatic Deployment

1. **Vercel**: Connecting your GitHub repository in Vercel automatically builds and deploys `frontend/` on every push to `main` and creates preview deployments for pull requests.
2. **Render / Backend Host**: Connecting the same repository enables automatic Docker/web-service rebuilds on pushes affecting `backend/`, running `alembic upgrade head` before binding port `$PORT`.

---

## 10. How to Verify the Live Application

After both services are deployed:

1. **Backend health & DB check**:
   Open `https://<backend-domain>/api/health` and confirm:
   - HTTP `200 OK`
   - `"status": "ok"` and `"database_ok": true`
2. **Config readiness**:
   Open `https://<backend-domain>/api/config/status` and confirm `app_env` is `"production"`, secrets are omitted, and expected flags match your environment variables.
3. **Frontend & SPA routing**:
   - Visit `https://<vercel-domain>/` -> confirms clean load with zero console or CORS errors.
   - Navigate directly or refresh browser tabs at `/founders`, `/founders/1`, `/profile`, `/pitches`, `/outreach`, `/automation`, `/settings` -> confirms `200` SPA rewrites (no Vercel 404).
4. **Core user workflows**:
   - Upload a valid text-based PDF resume -> confirms HTTP `200` extraction and editable review at `/profile?review=1`.
   - Save profile -> confirms `/founders` displays startups/founders ranked with match scores and reasons.
   - Open a founder detail page, generate a pitch -> confirms draft opens in `/pitches` with deterministic or Ollama copy and outreach tracking in `/outreach`.

---

## 11. Common Deployment Errors and Fixes

| Symptom | Likely Cause | Fix |
| --- | --- | --- |
| Browser console reports `CORS policy: No 'Access-Control-Allow-Origin'` | `CORS_ORIGINS` on backend is missing the exact Vercel HTTPS origin or includes a trailing slash | Set `CORS_ORIGINS=https://your-app.vercel.app` (no trailing slash) and redeploy backend. |
| Frontend error: `"Backend API endpoint returned HTML instead of JSON"` | `VITE_API_BASE_URL` was not set on Vercel, so requests hit Vercel's SPA rewrite (`index.html`) | Add `VITE_API_BASE_URL=https://<backend-domain>` in Vercel Environment Variables and trigger a rebuild. |
| Backend fails on Gmail OAuth with `OAUTH_TOKEN_ENCRYPTION_KEY must be set in production` | `APP_ENV=production` without an encryption key | Generate a strong random key (`python -c "import secrets; print(secrets.token_urlsafe(48))"`) and set `OAUTH_TOKEN_ENCRYPTION_KEY`. |
| SQLAlchemy fails parsing `postgres://` | Managed Postgres provider injected legacy `postgres://` URL and older config wasn't normalized | Current `config.py` normalizes `postgres://` and `postgresql://` to `postgresql+psycopg://`; verify `psycopg[binary]` is installed. |
| First request / matching call times out on free container | Model weights downloading on boot or low memory instance | Build with `backend/Dockerfile` which pre-caches `all-MiniLM-L6-v2` into the Docker image, and use at least 1 GB RAM on the backend container. |
| `/api/config/status` shows Ollama unreachable | Expected when `OLLAMA_BASE_URL` is blank in cloud | Set `OLLAMA_BASE_URL=` (empty) so PitchCraft uses grounded deterministic templates cleanly. |
