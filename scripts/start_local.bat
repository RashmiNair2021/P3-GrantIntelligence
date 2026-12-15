@echo off
setlocal
cd /d "%~dp0\.."
if not exist .venv\Scripts\python.exe (
  py -3.12 -m venv .venv || goto :fail
)
call .venv\Scripts\activate.bat
python -m pip install -r requirements-voice.txt || goto :fail
if not exist .env python -m scripts.first_run || goto :fail
set P3_SCHEDULE=1
set P3_DEMO_MODE=false
python -m streamlit run app.py --server.address 127.0.0.1 --server.headless false
pause
exit /b
:fail
echo Setup failed. Install Python 3.12 x64 with the Python launcher and check internet access.
pause
exit /b 1
