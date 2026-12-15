# P3 verification | 15 December 2026

Python 3.12.16 on Linux CPU in an isolated virtual environment with shared system packages. Streamlit 1.68.0, PyAV 16.1.0. Tests used a separate temporary database and labelled test fixtures. Production starts with no fixture records.

| Check | Outcome |
| --- | --- |
| python -m pytest -q | 59 passed, 3 warnings including deprecated startup hooks |
| DST official CMS | 4 listings, 3 official PDFs downloaded and processed. One discrepant deadline was held for verification. |
| ANRF official programme feeds | 3 current listings. Partial coverage because two detail pages could not be used. No academic-only default applied. |
| DBT latest-announcement and homepage | HTTP 503 in this environment. Parser passed fixture testing only. |
| Retrieval | 7 records and 240 chunks indexed using the lightweight engine. No applicant entitlement inferred from this count. |
| Audio | English FLAC passed Faster-Whisper tiny on CPU with automatic English detection. PyAV 19 failed and was replaced with 16.1. |
| OCR | Tesseract recognised a rasterised test line. No OCR failure reported by the DST run. |
| Browser | Chromium desktop text entry, poultry project, profile confirmation and results with downloads. Analytics rendered at 390 px with document width 390 px. |
| Scheduler | Checked next IST job times and created an online SQLite backup. Full multiday delivery was not observed. |

Do not rely on current titles or counts after the test date. The extractor can misclassify a domain, funding sublimit, applicant class or deadline. Review official documents and verify applicant status independently. Rule checks cover structured fields, not every possible free-text exclusion. The ANRF feeds may omit rolling or separately advertised programmes. DBT needs a successful live run before coverage can be claimed.

Not verified here: native Windows launcher, Docker build or public cloud deployment, microphone permissions on physical devices, every language or code-switching pair, browser voice availability, Qwen/IndicTrans2, neural embeddings and reranker, real SMTP or messaging delivery. No production credentials or founder recordings are distributed.
