# Validation • 14 December 2026

Run python -m unittest -v from this directory with the dependencies in README.md. Six tests passed in Python 3.12, covering applicant restrictions, time boundaries, all five exports, searchable and image-only PDF extraction, dated table parsing, and Streamlit form submission. The expiry and matching tests use a frozen clock and real archived ANRF excerpts. The two table parsers use synthetic historical markup only in tests.

The live ANRF regular feed returned three dated listings. The special feed yielded no current calls. AI for Science and Engineering and MAHA Renewable Energy both exclude direct startup funding per FAQ A61 and A51 respectively. Ramanujan Fellowship is individual. DST returned no parseable table and the DBT host was blocked in this environment. This is incomplete coverage.

An English test recording generated with FFmpeg flite was recognized by Whisper tiny. One phrase was mistranscribed. PyAV 19 failed with the installed Whisper library, so PyAV is pinned to 16.0.1. Multilingual MiniLM, FAISS and reranking ran against English and Hindi inputs. An energy-storage query ranked MAHA first. An AI query also returned a lower relevance energy result. Treat topical matches as leads only.

The hosted browser edition accepted a signed-out POST for AI and poultry and returned the live ANRF schedule with the direct funding restriction. The Streamlit health check returned OK. Docker Compose configuration validated. The standard Docker build hit a package registry certificate error in this environment. An offline build used downloaded wheels. The collector ran successfully for ANRF. Ollama generation, actual SMTP delivery, long-running schedules, mobile microphone permissions and non-English audio quality were not verified.
