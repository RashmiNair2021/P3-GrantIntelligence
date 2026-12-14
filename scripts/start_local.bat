@echo off
REM Start P3 locally on Windows: web UI on :8501 and API on :8000
cd /d %~dp0\..
if not exist .venv python -m venv .venv
call .venv\Scripts\activate
pip install -r requirements.txt
if not exist .env copy .env.example .env
alembic upgrade head
start "P3 API" cmd /k uvicorn api.main:app --port 8000
streamlit run app.py
