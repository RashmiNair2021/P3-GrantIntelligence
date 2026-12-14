# P3 – AI-Powered Funding Discovery and Application Readiness Platform

> **Speak Your Idea. Discover Your Funding.**

A founder opens P3 on a phone, describes the startup idea by voice or text in their own language, and gets a
ranked list of government funding calls. Each call comes with a deterministic eligibility verdict, an
application-readiness checklist, citations to the official documents (with page numbers) and official
application links.

Built for startup founders, innovators, researchers, university incubation centres and E-Cells across India.

---

## Contents
1. [Features](#features) · 2. [Architecture](#architecture) · 3. [Database schema](#database-schema) ·
4. [Quick start](#quick-start) · 5. [Windows / VS Code setup](#windows--vs-code-setup) · 6. [Ollama & optional AI models](#ollama--optional-ai-models) ·
7. [Environment variables](#environment-variables) · 8. [Database configuration](#database-configuration) ·
9. [Running the scrapers](#running-the-scrapers) · 10. [Testing](#testing) · 11. [Cloud deployment (no Docker)](#cloud-deployment-no-docker) ·
12. [Screenshots](#screenshots) · 13. [Troubleshooting](#troubleshooting) · 14. [Limitations](#known-limitations) · 15. [Costs](#estimated-monthly-cost)

---

## Features

| Area | What is implemented |
|---|---|
| **Voice-first input** | Custom Streamlit microphone component with Start/Stop, live waveform, timer, permission guidance. Live transcription via the browser Web Speech API (12 Indian languages, BCP-47 `xx-IN`), plus server-side **Faster-Whisper** when installed, with an optional **AI4Bharat IndicConformer** fallback at low confidence. Audio upload, language selector, auto-detect, editable transcription. Recordings deleted after processing unless the user consents. |
| **Multilingual** | Script-based language detection (Hindi vs Marathi disambiguation, code-mixed detection). Translation via **IndicTrans2** → Ollama → built-in native-script concept glossary (fallback). Results can be read aloud with browser text-to-speech in the user's language. |
| **Scraping** | Dedicated **DST**, **ANRF**, **DBT** scrapers plus a generic scraper for BIRAC, Startup India, MeitY, MSME, AIM, TDB, MSInS, iDEX and state portals (add from Admin). Honours robots.txt, uses per-host rate limits, retries with back-off, timeouts and ETag/Last-Modified caching. Never bypasses login or CAPTCHA pages. Optional Playwright for permitted dynamic pages. |
| **Document intelligence** | PyMuPDF text with page numbers, searchable-vs-scanned detection, OCR (OpenCV denoise/deskew/binarise + Tesseract, PaddleOCR optional), pdfplumber tables, heading/section detection, SHA-256 hashing, document version history. |
| **Extraction** | Deterministic page-referenced extraction of the full `FundingSchema` (37 fields) + optional Ollama/Qwen2.5 JSON extraction with Pydantic validation. Numbers, dates and TRL values are **kept only if found in the source text**. Scraped text is sanitised against prompt injection. |
| **Matching** | Hybrid retrieval: BM25 + embeddings (BGE-M3/multilingual MiniLM, or TF-IDF word+char with taxonomy expansion on free hosting) + reciprocal-rank fusion + metadata filters + optional cross-encoder reranking. A 40-domain taxonomy links concepts, so a poultry-disease idea also matches Agritech, Veterinary Tech, Precision Agriculture and similar calls. |
| **Eligibility engine** | Deterministic rules for 14 criteria → GREEN / YELLOW / ORANGE / RED / GREY. Academic-only research grants are never labelled as direct startup funding. The LLM only *explains* the result and cannot override a failed mandatory condition. |
| **Ranking** | Explainable 0–100 relevance score with configurable weights (`config/ranking_weights.json`). Unknown inputs score neutral and lower the reported evidence coverage. Separate Relevance, Eligibility, Readiness and Information-Confidence indicators. Ordered by eligibility → relevance → readiness → urgency. |
| **Active-call verification** | IST deadlines; opening dates, withdrawals, corrigenda/extensions and rolling calls handled. Results are split into Verified Active, Upcoming, Recurring, Recently Closed (≤60 days) and Requires Verification. |
| **Pages** | Home · Understanding Your Idea · Funding Dashboard · Opportunity Details · Eligibility Analysis · Compare (≤5) · AI Assistant (RAG with page citations, voice) · My Tracker (8 stages, checklists, notes, reminders) · Admin. |
| **Automation** | APScheduler (06:00 & 18:00 IST, configurable) in-process or as a dedicated worker, plus a GitHub Actions backup. Change detection (deadline extended, eligibility updated, link revised, corrigendum, withdrawn). In-app, email, Telegram and WhatsApp-API notifications with consent, unsubscribe and duplicate prevention. 30/15/7/3/1-day reminders. |
| **Exports** | Recommendation report (PDF), comparison (PDF), eligibility analysis (PDF), readiness checklist (PDF), matches (Excel), funding database (CSV), deadline calendar (ICS with alarms). Each includes generation date, startup summary, findings, official sources and last-verified date. |
| **Security & privacy** | Guest access, bcrypt accounts with explicit consent, HMAC-signed API tokens, admin role checks, rate limiting, upload type/size limits, user-controlled deletion, audit log, secrets kept in env only. Startup descriptions and recordings are never used for training. |

## Architecture

```mermaid
flowchart LR
  subgraph Client["Browser (phone / laptop)"]
    MIC[Mic component\nWebAudio + Web Speech API]
    UI[Streamlit UI\n9 pages, light/dark]
  end
  subgraph Server["P3 server (Python)"]
    ST[app.py Streamlit] --> INT
    API[FastAPI api/main.py] --> INT
    subgraph INT[Intelligence]
      LANG[language_detection\ntranslation IndicTrans2] --> IDEA[idea_analyser]
      IDEA --> RET[hybrid_retriever\nBM25 + embeddings + RRF + rerank]
      RET --> ELIG[eligibility_engine\ndeterministic rules]
      ELIG --> RANK[ranking_engine\nreadiness_engine]
      RANK --> EXPL[explanation_engine\nRAG + citations]
    end
    ASR[Faster-Whisper / IndicConformer] --> LANG
    LLM[(Ollama Qwen2.5)] -.optional.-> IDEA & EXPL & EXT
    SCH[APScheduler worker] --> SCR
    SCR[scrapers DST/ANRF/DBT/generic\nrobots, rate limit, cache] --> PDF[pdf/ocr/table extractors]
    PDF --> EXT[llm_extractor\nrule-based + LLM + validation]
    EXT --> PROC[dedup · change detection · deadlines]
    PROC --> DB[(PostgreSQL + pgvector\nSQLite in dev)]
    DB --> RET
    PROC --> NOTIF[notifications\nemail/Telegram/WhatsApp]
  end
  MIC --> ST
  UI <--> ST
  SCR -->|HTTPS| GOV[(dst.gov.in · anrf.gov.in · dbtindia.gov.in …)]
  GHA[GitHub Actions\nscheduled_scraping.yml] -.backup.-> SCR
```

## Database schema

18 tables (SQLAlchemy models in `database/models.py`, Alembic migration in `database/migrations/versions/`):

```mermaid
erDiagram
  users ||--o{ startup_profiles : owns
  funding_agencies ||--o{ funding_opportunities : publishes
  funding_opportunities ||--o{ funding_documents : has
  funding_documents ||--o{ document_versions : versions
  funding_opportunities ||--o{ eligibility_rules : defines
  funding_opportunities ||--o{ change_history : logs
  funding_opportunities ||--o{ embeddings : indexed
  startup_profiles ||--o{ eligibility_results : evaluated
  startup_profiles ||--o{ recommendations : receives
  funding_opportunities ||--o{ saved_opportunities : saved
  funding_opportunities ||--o{ application_tracker : tracked
  funding_opportunities ||--o{ notifications : about
```
Other tables: `research_domains`, `scraper_logs`, `user_preferences`, `audit_logs`.
`funding_opportunities.fingerprint` = SHA-256(agency + normalised title + call year), so annual editions are never merged.
`is_demo` separates demonstration rows from live data.

## Quick start

```bash
git clone https://github.com/<your-account>/P3-GrantIntelligence.git
cd P3-GrantIntelligence
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                  # set P3_SECRET_KEY and P3_ADMIN_PASSWORD
alembic upgrade head
python -m scrapers.scraper_manager --source DST ANRF DBT   # fill the database with live calls
streamlit run app.py                                  # http://localhost:8501
uvicorn api.main:app --port 8000                      # optional REST API, docs at /docs
```

To see the interface before scraping, set `P3_DEMO_MODE=true`. This seeds **fictional** demonstration calls through the
real extraction pipeline. They are prefixed `[DEMO]`, stored with `is_demo=true` and shown under a striped
"DEMONSTRATION DATA" banner, and they are hidden whenever demo mode is off.

## Windows / VS Code setup
1. Install **Python 3.11+** from python.org (tick "Add to PATH") and **Git**.
2. Install **Tesseract OCR** (UB Mannheim build) and add `C:\Program Files\Tesseract-OCR` to PATH. Include the Hindi and other Indic language data if you need Indic OCR.
3. Open the folder in **VS Code**, install the *Python* extension, then press `Ctrl+Shift+P` → *Python: Create Environment* → venv → `requirements.txt`.
4. Copy `.env.example` to `.env` and edit it.
5. Run `scripts\start_local.bat` (starts the API and UI), or use the VS Code terminal: `streamlit run app.py`.
6. Debugging: add a launch configuration with `"module": "streamlit", "args": ["run", "app.py"]`.

## Ollama & optional AI models
P3 runs fully on CPU **without** any model downloads. Each heavy component switches on automatically when installed:

| Component | Install | Used for |
|---|---|---|
| Ollama + Qwen2.5:3B | `scripts/setup_ollama.sh` (Linux) or the installer from ollama.com, then `ollama pull qwen2.5:3b` | richer extraction, explanations, RAG answers, fallback translation |
| Larger models | set `P3_OLLAMA_MODEL=qwen2.5:7b-instruct` (or similar) | better quality on GPU servers |
| Faster-Whisper | `pip install -r requirements-ai.txt`, `P3_WHISPER_MODEL=small` | server-side speech recognition for uploads and recordings |
| IndicTrans2 | included in `requirements-ai.txt` | high-quality Indic ↔ English translation |
| BGE-M3 / reranker | `P3_USE_NEURAL_EMBEDDINGS=true`, `P3_USE_RERANKER=true` | multilingual semantic retrieval |

Check status at `GET /health` (`llm`, `server_asr`).

## Environment variables
All settings use the `P3_` prefix. See `.env.example`. Key ones: `P3_DATABASE_URL`, `P3_SECRET_KEY`, `P3_ADMIN_EMAIL`/`P3_ADMIN_PASSWORD`
(the admin account is created only when a password is set), `P3_ENVIRONMENT=production` (starts the scheduler), `P3_DEMO_MODE`,
`P3_OLLAMA_URL`/`P3_OLLAMA_MODEL`, `P3_WHISPER_MODEL`, `P3_SMTP_*`, `P3_TELEGRAM_BOT_TOKEN`, `P3_WHATSAPP_API_*`, `P3_DOCUMENTS_DIR`.
On Streamlit Community Cloud, put these in *App → Settings → Secrets* as `P3_…` keys. **Never commit `.env`.**

## Database configuration
* Development: SQLite file at `data/p3.db` (default).
* Production: PostgreSQL, e.g. `P3_DATABASE_URL=postgresql+psycopg://user:pass@host:5432/p3?sslmode=require`.
  Run `alembic upgrade head` on deploy. For pgvector: `CREATE EXTENSION vector;` then `database/vector_store.PgVectorStore` is available.
* Persistence: the database must be a managed PostgreSQL service (for example Neon, Supabase or Render Postgres) so that data survives redeploys.
  Extracted document text is stored in the database (`funding_documents.pages`), so RAG and citations keep working even where the PDF files themselves are on ephemeral disk.
  For original-PDF downloads, mount a persistent disk at `P3_DOCUMENTS_DIR`.

## Running the scrapers
```bash
python -m scripts.verify_sources                      # 1. check URLs, robots.txt and listing pages (run first!)
python -m scrapers.scraper_manager --source DST ANRF DBT   # 2. scrape, extract, dedup, store
python -m scheduler.scheduler                         # 3. dedicated worker: 06:00 & 18:00 IST
```
Admins can also run scrapers, refresh sources, reprocess documents, approve or reject records, add portals, change
the schedule and view logs and change history from the **Admin** page.

## Testing
```bash
pip install -r requirements-dev.txt
python -m pytest -q
```
56 tests cover deadline parsing and active-call rules, extensions/corrigenda, withdrawn and rolling calls,
deduplication (including keeping annual editions separate), change detection, value validation against the source,
prompt-injection sanitising, all eligibility states, academic-only categorisation, ranking coverage, the 8 required
startup ideas, multilingual queries (English, Hindi, Marathi, Malayalam, Tamil), code-mixed detection, scrapers
(robots, CAPTCHA/login refusal, DST/ANRF/DBT parsers), digital PDFs, OCR on a scanned PDF, the API including auth and
RBAC, all exports, and reminder de-duplication. See `docs/TESTING_REPORT.md`.

## Cloud deployment (no Docker)

The browser microphone needs **HTTPS**, and every option below provides it automatically.

### Option A – Free MVP: Streamlit Community Cloud + free PostgreSQL
1. Push this repository to GitHub (`git init && git add . && git commit -m "P3" && git branch -M main && git remote add origin https://github.com/<you>/P3-GrantIntelligence.git && git push -u origin main`).
2. Create a free PostgreSQL database (Neon or Supabase) and copy its connection string.
3. Go to share.streamlit.io → *New app* → choose the repo, branch `main`, file `app.py`.
4. In *Advanced settings → Secrets*, add:
   ```toml
   P3_DATABASE_URL = "postgresql+psycopg://…"
   P3_SECRET_KEY = "long-random-string"
   P3_ADMIN_EMAIL = "you@institute.edu"
   P3_ADMIN_PASSWORD = "strong-password"
   P3_ENVIRONMENT = "production"
   ```
   `packages.txt` installs Tesseract automatically.
5. Deploy. You get an `https://<name>.streamlit.app` URL that works on phones, tablets and laptops.
6. In GitHub → *Settings → Secrets → Actions*, add `P3_DATABASE_URL` and `P3_SECRET_KEY` so `scheduled_scraping.yml` keeps the data fresh even while the free app sleeps.
7. Sign in as admin and press **Run Scraper** once.

*Limits:* free apps sleep when idle (first visit wakes them in ~30 s), and there are no server-side Whisper, Ollama or IndicTrans2 models (RAM is too small). Voice still works through the browser speech service, and matching uses the TF-IDF + taxonomy engine.

### Option B – Render (native Python runtime, `render.yaml`)
Render dashboard → *New → Blueprint* → select the repo. This creates the web service, a PostgreSQL database and a persistent disk for PDFs.
Set `P3_ADMIN_EMAIL`/`P3_ADMIN_PASSWORD` when prompted. Add the FastAPI service if needed with `uvicorn api.main:app --host 0.0.0.0 --port $PORT`.

### Option C – Full AI stack on a cloud VM (systemd, no Docker)
For server-side Whisper, IndicTrans2 and Ollama, use a VM with ≥ 4 vCPU / 16 GB RAM (GPU optional):
```bash
sudo apt install -y python3.11-venv tesseract-ocr tesseract-ocr-hin nginx certbot python3-certbot-nginx
git clone … && cd P3-GrantIntelligence && python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-ai.txt && bash scripts/setup_ollama.sh
```
Create systemd units for `streamlit run app.py --server.port 8501`, `uvicorn api.main:app --port 8000` and
`python -m scheduler.scheduler`. Put nginx in front (proxy `/` → 8501 with WebSocket upgrade headers, `/api/` → 8000),
then run `sudo certbot --nginx -d your.domain` for HTTPS.

> GitHub Pages cannot host the Python backend, so it is not used.

## Screenshots
Captured from the running app with **demonstration data** (`docs/screenshots/`):

| | |
|---|---|
| Home ![](docs/screenshots/01_home.png) | Understanding your idea ![](docs/screenshots/02_understanding.png) |
| Funding dashboard ![](docs/screenshots/03_dashboard.png) | Opportunity details ![](docs/screenshots/04_details.png) |
| Eligibility analysis ![](docs/screenshots/05_eligibility.png) | Compare ![](docs/screenshots/06_compare.png) |
| AI assistant ![](docs/screenshots/07_assistant.png) | My tracker ![](docs/screenshots/08_tracker.png) |
| Admin ![](docs/screenshots/09_admin.png) | Dark mode ![](docs/screenshots/10_home_dark.png) |
| Mobile (390 px) ![](docs/screenshots/01_home_mobile.png) | |

## Troubleshooting
| Symptom | Fix |
|---|---|
| Mic button does nothing | The site must be served over HTTPS (or localhost). Allow the microphone in the browser's site settings. Firefox has no Web Speech API: use upload or typing, or enable server Whisper. |
| "Server speech recognition is not installed" | Expected on free hosting. Install `requirements-ai.txt` on a VM. |
| Empty dashboard / "database is empty" | Run the scrapers (Admin → Run Scraper) or set `P3_DEMO_MODE=true` to preview. |
| Scraper finds 0 calls | Portal layouts change. Run `python -m scripts.verify_sources`, then update `listing_urls` in `config/websites.json`. Check the Admin → Logs tab for robots or 403 messages. |
| OCR failures | Install Tesseract plus language packs (`tesseract-ocr-hin`, etc.) and confirm `tesseract --version` works. |
| Non-English idea poorly understood | Install IndicTrans2 or run Ollama. Otherwise the glossary fallback covers only key concepts, so review the editable profile. |
| `psycopg` errors | Use the `postgresql+psycopg://` URL scheme and `sslmode=require` for hosted Postgres. |

## Known limitations
* **Live data has not been fetched yet.** The DST, ANRF and DBT portals were unreachable from the build environment, so the
  scrapers were tested against saved HTML/PDF fixtures. The listing URLs in `config/websites.json` are candidates marked
  `verification_status: pending`. Run `scripts/verify_sources.py` from a networked machine, adjust them, and run the scrapers
  before going live.
* Government portals change layout often, so dedicated parsers need periodic maintenance. Low-confidence records go to Admin → Review.
* Without server models, multilingual understanding relies on the browser's speech service and a key-concept glossary
  for Hindi, Marathi, Malayalam and Tamil. Full 12-language translation needs IndicTrans2 or Ollama.
* UI labels are translated for the main prompts only. Other text is in English unless a translation backend is installed.
* Rule-based extraction can miss criteria written in unusual phrasing, so always confirm with the official guidelines. P3 shows confidence and evidence coverage for this reason.

## Estimated monthly cost
Indicative only. **Check current provider pricing before activating anything paid.**

| Setup | What you get | Indicative cost |
|---|---|---|
| Streamlit Community Cloud + free Neon/Supabase Postgres + GitHub Actions | Full app, browser voice, TF-IDF matching, scheduled scraping | ₹0 |
| Render starter web service + basic Postgres + 2 GB disk | Always-on, persistent PDFs | roughly US$15–25 |
| CPU VM 4 vCPU/16 GB (Whisper small, IndicTrans2, Qwen2.5:3B) | Full on-server AI | roughly US$40–90 |
| GPU VM (T4/L4 class) | Fast Whisper large-v3, 7B+ LLMs | roughly US$250–600 (or pay per hour) |

## License
MIT. Funding information belongs to the respective government agencies, so always rely on the official guidelines.
