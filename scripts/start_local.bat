@echo off
setlocal
cd /d "%~dp0\.."
if exist ".venv\Scripts\python.exe" goto run
call :find312
if defined P312 goto make
echo P3 needs 64-bit Python 3.12. Other Python versions can stay installed.
where winget >nul 2>&1 || goto manual
choice /C YN /M "Install Python 3.12 for your account using Windows Package Manager"
if errorlevel 2 exit /b 1
winget install --id Python.Python.3.12 --exact --source winget --scope user --architecture x64
call :find312
if not defined P312 goto manual
:make
"%P312%" -m venv .venv || goto fail
:run
set "PY=.venv\Scripts\python.exe"
"%PY%" -m pip install -r requirements-voice.txt || goto fail
if exist .env goto web
"%PY%" -m scripts.first_run || goto fail
:web
set P3_SCHEDULE=1
set P3_DEMO_MODE=false
"%PY%" -m streamlit run app.py --server.address 127.0.0.1 --server.headless false
pause
exit /b
:find312
set "P312="
for %%P in ("%LocalAppData%\Programs\Python\Python312\python.exe" "%ProgramFiles%\Python312\python.exe") do if exist "%%~P" set "P312=%%~P"
if defined P312 exit /b 0
for /f "delims=" %%P in ('py -3.12 -c "import sys; print(sys.executable)" 2^>nul') do if exist "%%P" set "P312=%%P"
exit /b 0
:manual
echo Install the Windows 64-bit installer from https://www.python.org/downloads/release/python-31210/
echo Then close this window and run Start-P3.bat again.
pause
exit /b 1
:fail
echo Setup failed. Check the error above and your internet connection.
pause
exit /b 1
