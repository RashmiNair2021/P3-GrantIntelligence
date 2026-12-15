# P3 | Voice-enabled intelligent grant discovery

## First launch on Windows

1. Extract the full ZIP to a writable folder such as C:\P3. Keep your installed Python 3.14. Add 64-bit Python 3.12 alongside it with the Python launcher. Check with `py -3.12 --version` in PowerShell.
2. Leave Ollama running with your existing qwen2.5:3b. For scanned documents install Tesseract with English and Hindi language packs, add its folder to PATH and reopen the terminal. Digital PDFs work without OCR.
3. Double-click **Start-P3.bat**. The launcher creates a separate .venv, installs the voice and web dependencies, generates private admin credentials in .env on the first run and opens http://127.0.0.1:8501. If needed, open that address manually. Keep the console open. Stop with Ctrl+C.
4. Allow a few minutes for live collection. Use Refresh collection status at the bottom of Home. Searches use SQLite and do not run a new scrape. A red or failed source means coverage is incomplete. Look in Admin for errors. Do not upload .env or data to GitHub.
5. Click the microphone, allow access, speak, stop and correct the transcript. The first local transcription downloads the Whisper tiny model. Use the language picker for mixed speech. Browser speech may send audio to the browser vendor. Upload audio for local Whisper processing. Installed device voices determine playback. Some languages including Odia may require typed input or an additional model.
6. Try “We have a computer vision prototype for poultry disease detection in Maharashtra and need ₹20 lakh for field testing.” Select Find My Funding, review the optional fields and click Find Matching Grants. If you are applying through a company, select the correct entity type. A related research fellowship does not establish startup eligibility. Open the original call and review every condition before applying.
7. For a second test try “Our university research team is developing an implantable cardiac assist device and needs research support.” Results change with official calls. No sample grants are loaded. Review the Analytics page for the actual coverage.

## Operation

The launcher enables collection at startup if overdue, then at 06:00 and 18:00 IST, reminders at 08:00 and SQLite backups at 02:10. Seven daily copies share the same disk. Keep an independent off-device backup. The local scheduler stops when the app closes. Configure SMTP in .env for email and save calls for reminders. Missing evidence remains a reason to check the source. Date conflicts and stale verification go to review. A source can change between refreshes.

For modest RAM keep the default BM25 and TF-IDF taxonomy search. For neural retrieval install sentence-transformers and a compatible CPU version of torch in the virtual environment. Set P3_USE_NEURAL_EMBEDDINGS=true and P3_EMBEDDING_MODEL=sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 in .env. Enable P3_USE_RERANKER only with enough free RAM. Models can stay resident. The optional AI dependency file has additional platform-specific dependencies.

## Independent server

On an always-on machine with Docker Compose, run from the extracted folder with a private .env generated once using Python or constructed from .env.example. Replace every placeholder secret and keep the SQLite default unless using managed PostgreSQL.

```sh
python -m scripts.first_run
docker compose up -d --build
docker compose exec ollama ollama pull qwen2.5:3b
docker compose logs -f web
```

If .env exists skip the first command. The web port listens only on the server loopback interface. Point a domain at the server and configure an HTTPS reverse proxy such as Caddy with WebSockets to 127.0.0.1:8501. Keep Ollama private. Before public use, restrict admin access, review applicant data handling, test the production model and notifications and configure off-host backups. A hosted server, storage and possibly domain registration can incur ongoing charges. No paid infrastructure was ordered.

For a hosted browser-only pilot, select RashmiNair2021/P3-GrantIntelligence, branch voice-live-20261215, app.py, Python 3.12 in Streamlit Community Cloud. Set P3_ENVIRONMENT="production", P3_LLM_ENABLED=false and unique P3_SECRET_KEY, P3_ADMIN_EMAIL and P3_ADMIN_PASSWORD in app secrets. Use a persistent P3_DATABASE_URL for durable data. The lightweight install lacks server speech recognition and Ollama, and scheduled work stops if hosting sleeps. Do not use a localhost Ollama URL to reach your laptop from the cloud.

See README.md for architecture and database relationships. See docs/TESTING_REPORT.md for the tested scope.
