#!/usr/bin/env bash
# Start P3 locally (Linux/macOS): web UI on :8501 and API on :8000
set -e
cd "$(dirname "$0")/.."
[ -d .venv ] || python3 -m venv .venv
source .venv/bin/activate
pip install -q -r requirements.txt
[ -f .env ] || cp .env.example .env
alembic upgrade head
uvicorn api.main:app --port 8000 &
streamlit run app.py
