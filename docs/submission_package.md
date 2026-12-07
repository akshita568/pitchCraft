# LaunchReach — Final Assignment Submission Package

---

## Final Verification Checklist

| Verification Item | Status | Verification Evidence |
| :--- | :--- | :--- |
| **Frontend starts** | Verified (Local) | Vite dev server running (`http://127.0.0.1:5173`); `npm run typecheck` + `npm run build` exited `0`; `npm audit` reported `0 vulnerabilities`. |
| **Backend starts** | Verified (Local) | FastAPI Uvicorn server running (`http://127.0.0.1:8000`); `/health` & `/api/health` return `200 OK` (`database_ok: true`). |
| **Database initializes correctly** | Verified | SQLite (`launchreach.db`) creates all 10 tables, enforces `PRAGMA foreign_keys=ON`, runs `_ensure_sqlite_migrations`, and imports 30 startups / 59 founders cleanly. |
| **Resume upload works** | Verified (API + PyMuPDF) | Tested via `test_profiles_and_resume.py`, `test_e2e_journey.py`, and `test_security_and_audit.py` (magic-byte check, streamed size cap, scanned/corrupt rejection, path sanitization). *(Note: live Chromium `setInputFiles` paused on manual upload permission prompt.)* |
| **Profile editing works** | Verified (API + Browser) | Tested via `PUT /api/profiles/{id}` (`pytest`) and live `/profile` form hydration, editing, and persistence across reloads. |
| **Startup discovery works** | Verified (API + Browser) | `/api/startups` + `/startups` & `/startups/1` verified across 30 real curated Indian startups (`1280x800` + mobile). |
| **Founder discovery works** | Verified (API + Browser) | `/api/founders` + `/founders` verified across 59 sourced founders with filters, search, and empty states. |
| **Matching works** | Verified (API + Browser) | Real `all-MiniLM-L6-v2` + weighted (`0.30/0.25/0.15/0.15/0.15`) hybrid ranking verified in `test_matching_and_emails.py`, `test_e2e_journey.py`, and live `/founders`. |
| **Match explanations work** | Verified (API + Browser) | 2–4 grounded match reasons + dimension bars verified on `/founders` and `/founders/:id`. |
| **Founder profiles work** | Verified (API + Browser) | `/founders/1` verified missing-field transparency, source URLs, shortlisting, and notes with delete confirmation. |
| **Email generation works** | Verified (API + Browser) | 80–130 word grounded generation (Ollama + `template_fallback`), duplicate-draft prevention, personalisation explanation, and facts referenced verified. |
| **Email editing works** | Verified (API + Browser) | Subject/body/tone/status edits on `/drafts` (`PUT /api/emails/{id}`) + live word count + SQLite persistence verified across reload. |
| **Test-only sending works** | Verified (API + Browser) | Locked strictly server-side to `TEST_RECIPIENT_EMAIL`; rejects founder addresses & body overrides (`HTTP 403`); verified real local SMTP TCP server delivery (`test_e2e_journey.py`) and honest simulated mode (`delivery_mode="simulated"`). |
| **Outreach tracking works** | Verified (API + Browser) | Full 8-column table + Actions, manual statuses (`Sent` disabled), follow-up notes, search, status filter, archive confirmation dialog, and chronological timelines verified on `/outreach`. |
| **Mobile layout works** | Verified (Browser) | Checked `/`, `/founders`, `/drafts`, `/outreach` at `390x844` with zero page-level horizontal overflow and working slide-out drawer navigation. |
| **No credentials are committed** | Verified | Static security scan found 0 hardcoded credentials; `.gitignore` excludes `.env`, `backend/.env`, `frontend/.env`, and `backend/data/*.db*`. |
| **Source URLs are available** | Verified | Automated dataset integrity test confirms all **30 startups** and **59 founders** have valid `http(s)://` `source_url` links and `date_researched`. |
| **Documentation reflects actual implementation** | Verified | `README.md`, `docs/methodology.md`, and `docs/submission_note.md` align strictly with observed schemas, endpoints, counts, and test results. |
| **Hosted deployment live** | Pending (Manual) | Not yet deployed to Vercel/Render/Railway; running verified locally only. |
| **GitHub repository live** | Pending (Manual) | Local workspace currently has no `.git` repository or GitHub remote configured. |

---

## Submission Details (Ready to Copy)

- **A. Hosted application URL**: `Not yet deployed — verified locally at http://127.0.0.1:5173 (frontend) and http://127.0.0.1:8000 (backend). Requires manual deployment.`
- **B. GitHub repository URL**: `Not yet created/pushed — initialize Git and push to GitHub manually before submitting.`
- **C. Methodology document content**: Located in [docs/methodology.md](docs/methodology.md) (copy-ready Markdown for Google Docs with all 9 required sections, Mermaid diagram, verified counts, and referenced pricing sources).
- **D. Number of actual startups**: **30** curated Indian startups (Developer Tools: 6, B2B SaaS: 5, Fintech: 5, AI & Machine Learning: 4, Healthcare Technology: 4, Edtech: 3, Cybersecurity: 3).
- **E. Number of actual founders**: **59** sourced startup founders (all explicitly tracked with `email_status: "missing"` rather than fabricated addresses).
- **F. Email discovery and verification methodology**:
  - **MVP Safety Baseline**: Zero guessed/fabricated founder emails; outbound test sending locked server-side to `TEST_RECIPIENT_EMAIL` (`HTTP 403` on founder addresses or request-body overrides), with simulated logging when SMTP is unconfigured and `Sent` disabled.
  - **Designed Production Pipeline**: First-party public company/team page checks -> permitted B2B lookup APIs (Hunter.io / Apollo.io) -> canonical company domain validation -> DNS `MX` record lookup -> deliverability & catch-all risk verification (NeverBounce / ZeroBounce).
- **G. Estimated cost per 1,000 founders** *(Estimates at `1 USD = ₹93.00`, not actual expenditure — actual spend was `₹0`)*:
  - **Software / API Cost**: **~₹2,325 – ₹3,023 ($25.00 – $32.50)** using Hunter.io Starter pro-rata lookup (~₹1,581 – ₹2,279) + NeverBounce verification (~₹744); `₹0` for free DNS `MX` filtering and tiny free-tier cohorts.
  - **Manual Research Labour (Separate)**: **~₹10,000 – ₹33,200** (estimated 3–5 minutes/founder = 50–83 hours at ₹200–₹400/hr).
- **H. Short project description**:
  > LaunchReach is an AI-powered cold-emailing and founder discovery platform built for students and early-career engineers targeting Indian startups. It extracts structured backgrounds from PDF resumes using PyMuPDF, ranks 59 sourced founders across 30 curated Indian startups using explainable hybrid weighting and `all-MiniLM-L6-v2` semantic similarity, generates evidence-grounded 80–130 word emails via local Ollama with deterministic template fallbacks, and enforces strict test-only sending to a configured inbox alongside full outreach timeline tracking.
