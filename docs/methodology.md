# LaunchReach — Engineering & Product Methodology

---

## 1. Approach

When students and early-career engineers apply for internships or founding-engineer roles at Indian startups, job boards rarely work well for seed and Series A teams. Many of the best teams hire before posting formal listings, so thoughtful cold outreach directly to founders often works better. The catch is that most student cold emails fail for two predictable reasons: either they take hours of manual research across scattered company pages, or they get mass-generated with an LLM and sound obviously fake—opening with empty flattery, hallucinated achievements, or generic claims like *"I noticed your company is hiring."*

My target user for LaunchReach is a college student or early-career builder in India who has a PDF resume, real side projects, and a clear technical stack, and wants to reach relevant Indian startup founders without spamming anyone or fabricating commonalities.

Taking the brief from concept to a working MVP meant translating a single high-level goal—*"AI-powered cold-emailing and founder discovery for Indian startups"*—into an end-to-end, safety-constrained product workflow:

1. **Profile & Resume Onboarding (`/profile`)**: A user uploads a PDF resume (`<= 5 MB`, validated by file bytes as well as extension). PyMuPDF extracts raw text locally, deterministic regex/section parsers populate editable structured fields (education, skills, languages, frameworks, tools, work experience, internships, projects, extracurriculars, interests, and career goals), and uncertain fields are flagged rather than guessed. Users review and edit every field before saving to SQLite.
2. **Startup & Founder Directory (`/startups`, `/founders`)**: A curated SQLite-backed database of **30 Indian startups** and **59 founders** with source URLs, research dates, and explicit field-level provenance (`publicly_listed`, `verified`, `unverified`, `missing`).
3. **Explainable Hybrid Ranking (`/founders`, `/founders/:id`)**: When a profile is saved, the backend scores all 59 founders using a deterministic weighted rubric combined with local Sentence Transformer semantic similarity (`all-MiniLM-L6-v2`) and outputs 2–4 evidence-backed match reasons alongside transparent missing-field indicators.
4. **Grounded Email Generation & Review (`/drafts`)**: Clicking **Generate Email** (or **Open Existing Draft**—guarded so duplicate non-archived drafts are not created for the same founder) builds a short **80–130 word** email via a local Ollama model (`llama3.2`) with automatic deterministic template fallback (`template_fallback`). Anti-hallucination checks reject banned clichés or invented claims and attach a structured **"Why this email is personalised"** card listing the exact verified facts used.
5. **Safe Test-Only Dispatch & Outreach Tracking (`/outreach`, `/`)**: No real founder can ever receive an email from the MVP. Test sends are locked strictly server-side to a single environment-configured `TEST_RECIPIENT_EMAIL` (with request-body overrides returning `HTTP 403`). When SMTP credentials are not configured, a clearly labeled simulated test mode logs preview validation without claiming real delivery. Every draft creation, edit, simulation, SMTP send, manual status update, and follow-up note feeds into an audit timeline and live SQLite dashboard metrics.

Throughout design and implementation, I prioritised **truthfulness over polish**: missing founder emails remain explicitly `missing`, `Sent` is disabled in both backend and UI, and simulated tests are never counted as delivered emails.

---

## 2. Data sourcing

To avoid scraping websites against `robots.txt` or terms of service—and to guarantee zero fabricated companies, backgrounds, or contact details—I built a curated JSON dataset (`backend/data/curated_indian_startups.json`) imported into SQLite on startup and backed by `robots.txt` + URL validation helpers on manual additions.

### Sources Used
- **Y Combinator Company & Founder Directory** (`ycombinator.com/companies` / `ycombinator.com/founders`, 14 company/founder source citations across YC-backed Indian startups such as Bolna, Floworks, Composio, Maxim AI, Kombai, and OrangeHealth Labs).
- **Official Company Websites & About/Team Pages** (such as `sarvam.ai`, `qure.ai`, `truefoundry.com`, `getmaxim.ai`, `kombai.com`, `composio.dev`, `hasura.io`, `clueso.io`, `devrev.ai`, `atlan.com`, `rocketlane.com`, and others).
- **Public Accelerator / Startup Directory Profiles** (publicly listed product and founder summaries verified on `2026-12-05`).

### Selection Criteria & Dataset Breakdown
I focused on venture-backed or fast-moving technology startups with clear engineering/product teams headquartered in Indian startup hubs, where public founder biographies or company descriptions contained verifiable technical and domain context.

The live curated SQLite database contains **30 startups** and **59 founders**, broken down as follows:

- **By Industry (7 categories)**:
  - Developer Tools: 6 startups
  - B2B SaaS: 5 startups
  - Fintech: 5 startups
  - AI & Machine Learning: 4 startups
  - Healthcare Technology: 4 startups
  - Edtech: 3 startups
  - Cybersecurity: 3 startups
- **By Headquarters**:
  - Bengaluru: 19 startups
  - New Delhi: 3 startups
  - Mumbai: 2 startups
  - Gurugram: 2 startups
  - Hyderabad: 2 startups
  - Chennai: 1 startup
  - Pune: 1 startup

### Source-Verification Process
Every startup and founder record carries a `source_url`, `date_researched` (`2026-12-05`), `provenance_status`, and a `field_provenance` map (`education`, `experience`, `email`, `linkedin_url`) plus normalized entries in the `founder_sources` SQLite table. Wherever a field such as a founder's university, previous company, LinkedIn URL, or direct email was not openly stated in the public source, I left it empty (`[]` or `null`) and marked its provenance as `missing`. All **59 founders** in the initial curated dataset currently have `email_status: "missing"` rather than guessed corporate patterns, and the UI surfaces these gaps explicitly on every founder profile.

---

## 3. Email-finding method

*(Note: The LaunchReach MVP currently implements strict `TEST_RECIPIENT_EMAIL` dispatch and safe simulation without performing automated outbound founder email discovery. Below is both what is implemented today and the engineering methodology designed for sourcing and verifying founder emails ethically in a production version.)*

### Implemented Behaviour in the MVP
Today, founder `email` addresses are stored purely as optional verified metadata (`0 / 59` populated in the current curated dataset), and outbound email logic never reads `founder.email` as a destination. Every call to `POST /api/emails/{draft_id}/send-test` is restricted strictly in `backend/app/services/email_sender.py` to the backend environment variable `TEST_RECIPIENT_EMAIL`. Any attempt to pass a founder email or custom recipient in the JSON body is rejected with `HTTP 403 Forbidden`.

### Designed Ethical Email Discovery & Verification Pipeline
For a production release with permissioned outreach, finding and validating founder emails cleanly requires five sequential stages rather than pattern-guessing blindly:

1. **Public First-Party Discovery**: Check official company `/about`, `/team`, `/contact`, `/press` pages, personal founder websites, public conference talks, or verified GitHub commit/profile metadata. Only openly published addresses are stored without paid enrichment.
2. **Permitted B2B Email-Finder Tools**: Query reputable compliance-focused B2B lookup APIs (such as **Hunter.io Domain Search / Email Finder** or **Apollo.io**) using the founder's full name and verified company domain, strictly avoiding unauthorized LinkedIn scraping.
3. **Domain Validation**: Confirm that the target email domain matches the startup's canonical official website (filtering typos, parked domains, and free webmail lookalikes unless publicly confirmed by the founder).
4. **DNS / MX Record Verification**: Perform live DNS queries (`MX` lookup, falling back to `A`/`AAAA` per RFC 5321) to ensure the company domain actually hosts mail exchangers capable of receiving email. Domains without valid `MX` records are rejected immediately at zero API cost.
5. **Deliverability & Bounce Verification**: Run syntax, role-account (`info@`, `support@`), disposable-domain, catch-all domain detection, and SMTP verification checks via a dedicated verifier (**NeverBounce**, **ZeroBounce**, or **Hunter Email Verifier**) before any email enters a sendable queue. Catch-all (`accept-all`) company domains (very common on Google Workspace / Microsoft 365 startup setups) must be flagged as `risky / unverified` rather than marked safe, because an SMTP `RCPT TO` probe cannot distinguish valid mailboxes on catch-all servers.

### Estimated Cost per 1,000 Founders *(Estimates, Not Actual Expenditure)*
*Assumption: `1 USD = ₹93.00` (early December 2026 spot rate ~₹92.96–₹93.00 per USD, Wise / ExchangeRates). I spent ₹0 on third-party email APIs for this assignment.*

#### A. Software / API Cost per 1,000 Founders
A realistic three-tier software estimate combining discovery + verification (assuming ~70–85% match rate on finder lookups where unfound queries are free or retried across two sources):

- **Option 1 — Hunter.io Starter + NeverBounce Verification**:
  - **Hunter.io Starter** costs **$49/month** monthly (₹4,557/mo) or **$34/month billed annually** ($408/yr; ₹3,162/mo equivalent) and includes **2,000 monthly credits** (1 credit per email found, misses are free; Hunter.io pricing). Effectively ~$0.017–$0.0245 per found email -> **~$17.00 to $24.50 per 1,000 founders** (**~₹1,581 to ₹2,279**). One-off prepaid 1,000-credit packs on Hunter range ~$35–$70 depending on tier (**₹3,255–₹6,510**).
  - **NeverBounce Pay-As-You-Go verification** costs **$8.00 per 1,000 email verifications** (1–5k tier; drops to $5.00/1k at 10k volume; NeverBounce pricing) -> **~₹744 per 1,000 emails**. *(Alternatively, ZeroBounce pay-as-you-go starts at $39 for 2,000 credits, or ~$19.50 / ₹1,814 per 1,000 verifications; ZeroBounce pricing.)*
  - **Combined Software Cost (Hunter Starter pro-rata + NeverBounce)**: **~$25.00 to $32.50 per 1,000 founders (~₹2,325 to ₹3,023 per 1,000 founders)**, or **~₹3,999–₹7,254** if buying one-off prepaid credit packs without a monthly subscription.
- **Option 2 — Free / Low-Cost Student Bootstrap Path**:
  - Checking free DNS `MX` records via Python `dnspython` is **₹0**. Using free monthly finder tiers (Apollo Free: **75 credits/mo**; Hunter Free: **50 credits/mo**) handles tiny curated cohorts (~100 founders/month) at **₹0**, though it cannot process 1,000 founders at once without upgrading.

#### B. Manual Research Labour Cost (Separate from Software)
Software APIs cannot verify whether a founder recently left a company or inspect LinkedIn/YC provenance accurately.
- Manually researching a founder (confirming company website, role, public bio, education/source URL, and spot-checking bounce/catch-all confidence) takes roughly **3 to 5 minutes per founder**, i.e., **50 to 83 hours per 1,000 founders**.
- At typical Indian student/research-intern part-time rates (**₹200–₹400/hour**), manual verification labour equals **₹10,000 to ₹33,200 per 1,000 founders**—far exceeding the **~₹2,325–₹3,023** API software bill. Distinguishing software vs. human curation costs shows why hybrid automation (automated `MX` filtering + human review only on top-matched founders) is essential.

---

## 4. Matching and personalisation

Rather than passing a resume and 59 founder biographies into an LLM prompt and asking it to invent an arbitrary match percentage, I built a deterministic, explainable hybrid scoring engine in `backend/app/services/matching_service.py`.

### Hybrid Scoring Formula
Each founder is evaluated across five normalised `0–100` component dimensions combined with fixed domain weights:

$$\text{overall\_score} = 0.30 \cdot S_{\text{skills}} + 0.25 \cdot S_{\text{industry}} + 0.15 \cdot S_{\text{education}} + 0.15 \cdot S_{\text{interests}} + 0.15 \cdot S_{\text{career\_fit}}$$

- **`S_skills` (30% — Technical Skill Overlap)**: Combines normalised overlap of user skills, programming languages, frameworks, and tools against founder/startup technical context, an engineering stack alignment boost for software/AI startups, and semantic similarity (`cos_sim`).
- **`S_industry` (25% — Industry & Project Relevance)**: Evaluates overlap between the user's projects/experience descriptions and the startup's `industry` + `description`, boosted by Sentence Transformer embedding similarity.
- **`S_education` (15% — Education & Background)**: Matches explicit normalised institution names (stripping generic words like *"University"*, *"Institute"*, *"Technology"* via `GENERIC_INSTITUTION_WORDS` so two unrelated schools never trigger false "shared alma mater" claims!) plus domain/employer background overlap.
- **`S_interests` (15% — Shared Interests & Experiences)**: Compares user interests, extracurriculars, and bio keywords against founder biography + company domain focus, blended with semantic similarity.
- **`S_career_fit` (15% — Career Goals & Role Fit)**: Measures alignment between the user's stated `career_goals`, target Indian city preferences (e.g., Bengaluru, Pune, Mumbai), and the startup's headquarters/stage/founder role.

Scores classify deterministically into **Strong** (`>= 70.0`), **Good** (`>= 50.0`), or **Moderate** (`< 50.0`).

### Semantic Similarity Role
The engine loads **`sentence-transformers/all-MiniLM-L6-v2`** once via `@lru_cache` (preferring local cache first, with an automatic deterministic TF-IDF `TfidfVectorizer` cosine similarity fallback if weights or offline environment restrict loading). Crucially, semantic similarity acts as a bounded supporting signal *inside* the skill, industry, interest, and career dimensions rather than overriding structured evidence—so a user with an empty profile still scores `0.0` rather than getting noisy non-zero similarity scores.

### Match Explanations & Evidence-Grounded Email Generation
For every founder, `matching_service.py` generates **2–4 concrete match reasons** referencing only verified overlapping tokens, institutions, projects, or cities present in the database.

Cold email generation in `backend/app/services/email_generator.py` receives four explicit inputs: (1) saved user profile, (2) founder profile + startup record, (3) calculated match score & reasons, and (4) chosen tone (`Concise Founder Note`, `Project Hook`, or `Product Feedback`).
- When a local **Ollama** server is reachable (`OLLAMA_BASE_URL`, default model `llama3.2`), it prompts for strict JSON (`subject`, `body`, `personalisation_explanation`, `facts_referenced`) and validates the response with `passes_email_grounding_checks`: word count bounds, zero banned AI phrases (`"hope this email finds you well"`, `"delve"`, `"game-changer"`, `"revolutionize"`, `"synergy"`), zero fabricated `"I know they are hiring"` claims, and zero false `"fellow alumni"` claims when founder education doesn't share the user's university.
- If Ollama is unreachable or fails any grounding check, the service falls back seamlessly to a deterministic template builder (`template_fallback`) calibrated strictly between **80 and 130 words**. Every draft stores `personalisation_explanation`, `facts_referenced`, `word_count`, and `generation_method` in SQLite so the `/drafts` editor can show the user *why* every sentence was written.

---

## 5. Tools and AI used

I draw a strict boundary between **AI tools used to accelerate development** and **models running inside the finished LaunchReach product**:

### Inside the Product (Runtime Stack)
1. **PyMuPDF (`pymupdf >= 1.24.10`)**: Deterministic local PDF text extraction and page validation (detecting scanned image-only PDFs gracefully without paid OCR APIs).
2. **`sentence-transformers/all-MiniLM-L6-v2` (`sentence-transformers >= 3.1.1`)**: Local 384-dimensional dense sentence embeddings for hybrid matching (paired with `scikit-learn` TF-IDF fallback).
3. **Ollama (`llama3.2` configurable via `OLLAMA_MODEL`)**: Optional local open-source LLM called over HTTP (`127.0.0.1:11434`, `trust_env=False` to bypass Windows proxy interception) for draft generation, paired with deterministic rule-checked templates (`template_fallback`) when offline or unverified.
4. **Python `smtplib`**: Standard-library SMTP dispatch strictly gated to `TEST_RECIPIENT_EMAIL`, plus clearly labeled simulated mode when SMTP is unconfigured.

*Zero paid third-party AI APIs (no OpenAI, Anthropic, or Gemini runtime API keys) are required to run LaunchReach.*

### Tools Used During Engineering & Verification
- **Antigravity AI Coding Assistant (Google DeepMind)** & built-in browser verification subagent: Used interactively during implementation for architectural scaffolding, TypeScript/FastAPI debugging, automated test generation, and Playwright-driven UI verification across pages.
- **Git / VS Code / Python `pytest` / Vite (`tsc --noEmit`)**: Used for versioned iteration, type safety, and automated end-to-end verification (19 passing backend tests including real PyMuPDF upload + real `all-MiniLM-L6-v2` matching + local RFC 5321 SMTP server dispatch).

---

## 6. Tech stack and architecture

### Layer-by-Layer Stack
- **Frontend**: React 18, TypeScript 5.6, Vite 6, Tailwind CSS 3.4, React Router 6, Lucide React icons. Managed cleanly via a centralized `AppContext` + typed `apiClient` fetching real `/api/*` endpoints with loading skeletons, error banners, empty states, and confirmation modals (`ConfirmDialog`).
- **Backend API**: Python 3.13, FastAPI 0.115+, Pydantic v2 / `pydantic-settings`, Uvicorn, `httpx`.
- **Database**: SQLite (`backend/data/launchreach.db`) via SQLAlchemy 2.0 ORM with foreign-key enforcement (`PRAGMA foreign_keys=ON`) and automatic non-destructive column migrations (`_ensure_sqlite_migrations`) across 9 core tables (`users`, `profiles`, `startups`, `founders`, `founder_sources`, `shortlists`, `founder_notes`, `matches`, `email_drafts`, `outreach_events`).
- **Resume Parser**: `resume_parser.py` using PyMuPDF + regex section extraction + field-level uncertainty flagging.
- **Matching Engine**: `matching_service.py` combining weighted feature rubrics and local `all-MiniLM-L6-v2` cosine similarity.
- **Email Generator & Safe Sender**: `email_generator.py` (Ollama + anti-hallucination guardrail + deterministic 80–130 word template fallback) and `email_sender.py` (strict `TEST_RECIPIENT_EMAIL` lock + simulated fallback).
- **Local Development / Deployment**: Vite dev server (`127.0.0.1:5173`, proxying `/api` calls cleanly or targeting `VITE_API_BASE_URL`) paired with Uvicorn (`127.0.0.1:8000`) and file-backed SQLite, ready for containerized deployment (frontend static bundle on Vercel/Cloudflare Pages, FastAPI container on Render/Railway, PostgreSQL via SQLAlchemy `DATABASE_URL` swap).

```mermaid
flowchart TB
    User["User Browser (React + Vite + Tailwind)"] -->|"/api/profiles/upload-resume"| API["FastAPI Backend (Uvicorn)"]
    User -->|"/api/startups, /api/founders, /api/matching"| API
    User -->|"/api/emails/*, /api/outreach/*, /api/dashboard/stats"| API

    subgraph CoreServices["Backend Services"]
        API --> Parser["Resume Parser (PyMuPDF + Regex)"]
        API --> Matcher["Hybrid Matcher (Weighted Rubric + all-MiniLM-L6-v2)"]
        API --> Generator["Email Generator (Grounding Guardrails)"]
        API --> Sender["Safe Test Sender (TEST_RECIPIENT_EMAIL Lock)"]
    end

    Generator -->|"Local HTTP"| Ollama["Local Ollama (llama3.2) - Optional"]
    Generator -->|"Offline / Guardrail Fallback"| Templates["Deterministic Template Engine (80-130 words)"]

    CoreServices --> DB[("SQLite DB (SQLAlchemy ORM)")]
    Sender -->|"If SMTP configured & target == TEST_RECIPIENT_EMAIL"| SMTP["SMTP Relay -> Single Test Inbox"]
    Sender -->|"If SMTP unconfigured"| Sim["Simulated Test Mode (Not Delivered)"]
    Sender -->|"Any founder email / body override"| Block["HTTP 403 Rejected + Logged"]
```

---

## 7. Costs

All figures below separate **actual development expenditure (`₹0`)** from **estimated cloud & third-party costs** if hosted and scaled publicly.
*Currency assumption: `1 USD = ₹93.00` (early December 2026 spot rate; Wise / ExchangeRates).*

### Actual Cost Spent Building & Running Locally
- **Development Compute & Software**: **₹0** (runs locally on developer laptop using open-source Python, Node.js, SQLite, PyMuPDF, Hugging Face `all-MiniLM-L6-v2` cached weights, and optional local Ollama).
- **Email Discovery / Verification APIs**: **₹0** (curated directly from public YC & company websites without automated paid API calls).
- **Email Infrastructure**: **₹0** (tested using safe simulation mode and a local Python RFC 5321 TCP test server).

### Hosting & Infrastructure Breakdown (Free Tier vs. Paid Scale)

| Component | Free / Hobby Tier (MVP / Demo) | Expected Paid Usage at Scale (~1,000 active users / ~10k–50k emails/mo) | Reference Source |
| :--- | :--- | :--- | :--- |
| **Frontend Hosting (Vercel)** | **₹0/mo** ($0 Hobby tier; 100+ GB/1 TB bandwidth, global CDN, non-commercial) | **₹1,860/mo** ($20/mo Pro per deploying seat incl. $20 usage credit) | Vercel Pricing |
| **Backend Compute (Render / Railway)** | **₹0/mo** ($0 Render Hobby web service — spins down after 15 min idle; Railway trial $5 once / $1/mo) | **₹2,976 to ₹3,720/mo** ($25/mo Render Pro Workspace + $7/mo basic always-on 512 MB compute = $32/mo; or Railway Pro $20/mo + ~$15–$20 RAM/vCPU for ML embeddings = ~$35–$40/mo) | Render Pricing, Railway Pricing |
| **Managed PostgreSQL (Supabase / Render Postgres)** | **₹0/mo** (Supabase Free: 500 MB DB, pauses after 7 days idle) | **₹558 to ₹2,325/mo** ($6/mo Render PostgreSQL starter; or $25/mo Supabase Pro w/ 8 GB DB & 100k MAUs) | Supabase Pricing, Render Pricing |
| **AI Model Inference (Embeddings + Draft LLM)** | **₹0/mo** (`all-MiniLM-L6-v2` + `template_fallback` or local Ollama on user machine) | **₹3,720 to ₹9,300/mo** ($40–$100/mo GPU/CPU cloud VM for ~4 GB RAM running quantized 3B–8B open weights via Ollama, *or* pay-per-token API inference if switching from local Ollama) | Server compute / self-hosted estimate |
| **Transactional / Test Email Infrastructure (Resend / AWS SES)** | **₹0/mo** (Resend Free: 3,000 emails/mo, capped at 100/day; AWS SES à la carte $0.10/1k = ~₹9.30/1k) | **₹9.30 to ₹1,860/mo** (AWS SES $0.10–$0.16 per 1,000 emails = **₹9.30–₹14.88 per 1k**; or Resend Pro $20/mo = **₹1,860/mo** for 50k emails) | Resend Pricing, AWS SES Pricing |
| **Email Finding & Verification (at 1,000 new founders/mo)** | **₹0/mo** (Hunter Free 50 credits + Apollo Free 75 credits + free DNS/MX lookups) | **~₹2,325 to ₹3,023 / 1,000 founders** ($17–$24.50 Hunter Starter pro-rata + $8 NeverBounce 1,000 verifications) | Hunter.io Pricing, NeverBounce Pricing |

**Estimated Monthly Production Total (1,000-user scale, excl. human research labour)**: **~₹11,450 to ₹22,090 / month** (~$123–$238/mo), depending on whether embeddings/LLM run on a dedicated GPU/high-RAM worker or lighter template + API setup. Notice that switching from Render Hobby/Free SQLite to always-on cloud instances with ~4 GB RAM is specifically driven by Sentence Transformers / LLM memory footprints rather than web traffic.

---

## 8. Limitations and trade-offs

Being honest about constraints was a deliberate part of the engineering scope:

1. **Small Curated Dataset (`30` Startups, `59` Founders)**: Curating and source-checking Indian startups manually yields high factual provenance, but 59 founders is tiny compared to thousands of active Indian startups. Filtering narrowly (e.g., *Cybersecurity in Pune*) naturally yields small or empty result sets.
2. **No Verified Founder Emails Populated Yet (`0 / 59`)**: Because public company sites and YC pages rarely publish direct founder email addresses, `email_status` is `missing` across all 59 initial founders. I chose to keep these blank instead of guessing `first@company.com`, which means real cold-email outreach cannot run directly from the database until permissioned enrichment is added.
3. **Model & Template Quality Trade-offs**: Local 3B open-source models via Ollama (like `llama3.2`) are private and free, but vary in instruction adherence on strict 80–130 word JSON formatting and sometimes introduce mild clichés—requiring strict guardrail validation (`passes_email_grounding_checks`) that drops back to deterministic templates (`template_fallback`) whenever rules are violated. Conversely, deterministic templates never hallucinate, but feel slightly more structured across multiple drafts.
4. **SMTP Verification vs. Real-World Catch-All Domains**: Standard SMTP handshakes (`RCPT TO` / NeverBounce / ZeroBounce) cannot reliably confirm individual user inboxes on catch-all (`accept-all`) Google Workspace or custom startup mail servers, so deliverability confidence has inherent false-positive risk without historical bounce telemetry.
5. **No Automated Reply Tracking, Read Receipts, or Meeting Detection**: Statuses like **Replied** and **Meeting scheduled** are strictly **manual user updates** in the Outreach Tracker. Tracking pixels hurt cold-email deliverability and violate privacy norms, and automated inbox/calendar OAuth sync (Gmail/Outlook IMAP webhooks) was intentionally excluded from this safe MVP.
6. **Single-User SQLite Architecture**: File-backed SQLite simplifies setup (`0` external DB installs) and guarantees atomic persistence on a student machine, but does not provide multi-tenant user authentication or high-concurrency writes without migrating `DATABASE_URL` to PostgreSQL.

---

## 9. Beyond the product (brownie points)

*(Proposed future roadmap: all capabilities listed in this section are future engineering proposals and are **not implemented** in the current MVP.)*

1. **Hiring-Intent Discovery**: Ingest official company `/careers` pages, YC Work at a Startup listings, GitHub engineering activity, and recent seed/Series A press announcements (with timestamps and source URLs) to flag startups actively expanding technical teams without fabricating "hiring" claims.
2. **Better Founder Matching**: Add GitHub repository / commit language analysis, open-source contribution matching, feedback loops from user shortlists/edits (learning which industries/stages a student actually prefers), and domain-specific embeddings trained on technical role descriptions.
3. **Follow-Up Intelligence**: Suggest context-aware 5-day or 10-day follow-up reminders tailored to prior draft angles (e.g., sharing an updated project demo link or relevant product feedback) while requiring explicit user approval before queuing any send.
4. **Permitted Contact Enrichment**: Integrate opt-in or licensed B2B finder + live DNS/MX + SMTP verification pipelines (Hunter.io / Apollo + NeverBounce) with automatic catch-all confidence scoring and automatic stale-email flagging.
5. **Deliverability Monitoring**: Automated SPF, DKIM, and DMARC health checks for the sender's own domain, per-domain daily send-rate throttling, warmup pacing recommendations, and automatic suppression on hard SMTP bounces (`550 5.1.1`).
6. **Outreach Analytics**: Privacy-respecting conversion metrics across tones (`Concise Founder Note` vs `Project Hook` vs `Product Feedback`), startup stages, and match score bands based on user-logged replies and interviews—without deceptive open-tracking pixels.
7. **Multi-User Support & Tenant Isolation**: Add OAuth2 / passwordless login, per-user PostgreSQL workspaces (`Row-Level Security`), per-user verified sender mailboxes (`Gmail OAuth` / `Microsoft Graph` / custom SMTP), and isolated draft/match storage.
8. **Privacy & Security Hardening**: Encrypt uploaded PDFs and OAuth/SMTP tokens at rest (AES-GCM / KMS), add automatic retention/deletion schedules for resume text (`GDPR` / India `DPDP Act` alignment), and audit every outbound send against explicit rate-limits and suppression lists.

---

## References (External Data & Pricing Sources)
- **Startup & Founder Public Sources**: Y Combinator Company Directory (`https://www.ycombinator.com/companies`) and official company websites cited inside `backend/data/curated_indian_startups.json` (`researched_at: 2026-12-05`).
- **Email Discovery & Verification Pricing**: Hunter.io Pricing (`https://hunter.io/pricing`), Apollo.io Pricing (`https://www.apollo.io/pricing`), NeverBounce Pricing (`https://www.neverbounce.com/pricing`), ZeroBounce Pricing (`https://www.zerobounce.net/email-validation-pricing`).
- **Cloud, DB & Email Infrastructure Pricing**: Vercel Pricing (`https://vercel.com/pricing`), Render Pricing (`https://render.com/pricing`), Railway Pricing (`https://railway.com/pricing`), Supabase Pricing (`https://supabase.com/pricing`), Resend Pricing (`https://resend.com/pricing`), AWS SES Pricing (`https://aws.amazon.com/ses/pricing/`).
- **Currency Exchange Reference**: Wise USD/INR rate (`~₹92.96–₹93.00 / USD`, early December 2026; `https://wise.com/us/currency-converter/usd-to-inr-rate`).
