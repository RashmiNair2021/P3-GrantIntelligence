# P3 • Voice-enabled grant discovery

[Open the browser edition](https://p3-grant-intelligence.rashmi-nair826304.chatgpt.site)

The browser edition in index.mjs reads dated ANRF and BIRAC listings on search. It joins by title and opening timestamp against reviewed FAQ excerpts, and labels snapshot fallback. It uses browser dictation, optional in-browser Whisper audio transcription and optional multilingual MiniLM matching alongside topic rules. Model files are fetched from Hugging Face, with Transformers.js from jsDelivr. A blocked CDN, unsupported language, limited memory or a slow connection may prevent model startup. The browser performs matching locally. Live dictation may send audio to a browser vendor. Applicant questions are preliminary and cover selected rules. No email address or account is required. Bookmarks use local storage. Run node --test browser.test.mjs with Node 22 or later for the browser feed tests. The Streamlit edition below adds local transcription, ranked retrieval, evidence, exports and a separate collector. The two deployments are independent.

## Run Streamlit

Use Python 3.12 on Linux with curl, Tesseract, English OCR data and DejaVu Sans. From the project directory run

    python -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
    python collect.py
    streamlit run app.py

Run python worker.py as a separate persistent process for collection every 12 hours and an 08:00 IST daily backup and reminders. Run only one worker per database. Alternatively run docker compose up --build and open http://localhost:8501. Mount persistent volumes for data and model storage. Configure HTTPS at the hosting provider for microphone access. Do not expose an unauthenticated Streamlit instance to arbitrary uploads. Keep the worker and database private.

## Voice and AI

The first voice request downloads faster-whisper tiny unless WHISPER points to an existing model. A longer recording improves detection. Clear a previous microphone recording before switching to upload. Non-English audio has editable English translation. Whisper language quality varies and Odia support is not established. Listen uses the browser's installed voices. For a multilingual question use the spoken question and optional Ollama explanation. Keyboard input works without speech models.

For semantic retrieval install CPU PyTorch then pip install -r semantic.txt in the same environment. Turn on multilingual search in the sidebar or set SEMANTIC=1. This uses multilingual MiniLM embeddings, exact FAISS inner products, BM25Plus and an English MS MARCO cross-encoder. It requires two Hugging Face downloads. The default Docker image excludes this optional dependency group.

For local profile extraction, quotation grouping and explanations install Ollama and pull qwen2.5:3b, or use

    docker compose --profile ai up -d
    docker compose exec ollama ollama pull qwen2.5:3b

Set OLLAMA_URL and MODEL to override the local defaults. Generated explanations require review. The eligibility engine never takes instructions from the model. Audio is processed in the Python process. No raw pitch is persisted by the application. Browser edition speech may use an external browser service.

## Data and scoring

ANRF publishes dated programs through schemeinterval.js and SpecialCall.js. Undated programs are excluded. The DST and DBT adapters expect tables with two dates and a linked notice. They are not verified for current production layouts. Date-only records close conservatively at the start of the closing day. The collector reads linked listings and directly linked PDF notices with page numbers and OCR for sparse pages. It does not crawl all secondary attachments. Active records expire after 24 hours or at the earlier official closing time. Snapshot data is only used before the first collection. A source outage can leave an incomplete list.

Domain, technology, stage, amount, purpose, location and host readiness earn up to 30, 20, 15, 15, 10, 5 and 5 points. The score measures textual fit. Place, stage and purpose are text matches. Missing values earn zero. Rules flag direct startup exclusions, individual fellowships and missing institutional leads. Other conditions remain unverified. No positive award or eligibility prediction is made. Read the linked FAQ and application instructions before relying on a result.

## Alerts

Source health shows events. For opt-in email set SMTP_HOST, SMTP_FROM, SMTP_USER, SMTP_PASSWORD and SMTP_TO in the worker environment only. SMTP uses implicit TLS on 465. INTEREST is optional free text matched by domain. DAYS defaults to 30,15,7,3,1. Alerts are deduplicated for this single-recipient installation. No delivery occurs by default. Never commit passwords, application data or model files.

## Architecture

```mermaid
flowchart LR
    Portals --> Collector --> HTML
    Collector --> PDF --> OCR
    HTML --> SQLite
    OCR --> SQLite
    SQLite --> Scheduler --> Alerts
    Speech --> Whisper --> Profile
    Text --> Profile
    Profile --> Retrieval
    SQLite --> Retrieval
    Retrieval --> Rules --> Dashboard
    Dashboard --> Reports
    Dashboard --> Ollama
    Ollama --> SpeechSynthesis
```

See schema.sql for SQLite tables, snapshot.json for the record format and TESTING.md for validation. The snapshot contains official excerpts and may expire. Automated updates require running infrastructure.
