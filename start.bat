@echo off
setlocal
cd /d "%~dp0"
title Deadline Twin
rem Everything, including pip's temporary files, stays inside this folder.
set "TEMP=%~dp0.tmp"
set "TMP=%~dp0.tmp"
set "PIP_CACHE_DIR=%~dp0.tmp\pip"
set "PYTHONUTF8=1"
if not exist ".tmp" mkdir ".tmp"
if /i "%~d0"=="C:" echo NOTE: this folder is on C:. Move it to D: if C: is short of space.
if exist ".venv\ready.txt" goto run
echo First start: setting up. This needs internet once and takes a few minutes.
where py >nul 2>nul && (py -3 -m venv .venv) || (python -m venv .venv)
if not exist ".venv\Scripts\python.exe" goto nopython
".venv\Scripts\python.exe" -m pip install --no-cache-dir --only-binary=:all: -r requirements.txt
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m pip install --no-cache-dir --only-binary=:all: -r requirements-vision.txt
if errorlevel 1 echo Photo detection could not be installed. Everything else will work.
echo ready> ".venv\ready.txt"
:run
echo.
echo Deadline Twin opens at http://127.0.0.1:8000
echo Keep this window open while you use it. Close it to stop.
start "" /b cmd /c "timeout /t 4 /nobreak >nul & start http://127.0.0.1:8000"
".venv\Scripts\python.exe" -m uvicorn twin.api:app --app-dir backend --host 127.0.0.1 --port 8000
pause
exit /b
:nopython
echo Python was not found. Install Python 3.10 or newer from https://www.python.org/downloads/ and tick "Add python.exe to PATH".
pause
exit /b 1
:failed
echo Setup failed. Check the internet connection and free space on this drive, then run start.bat again.
pause
exit /b 1
