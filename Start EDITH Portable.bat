@echo off
setlocal
cd /d "%~dp0"
title EDITH Portable Launcher

set "PYTHON_EXE="
if exist ".edith-runtime\Scripts\python.exe" set "PYTHON_EXE=%CD%\.edith-runtime\Scripts\python.exe"

if not defined PYTHON_EXE (
    where py >nul 2>nul
    if not errorlevel 1 (
        py -3.11 --version >nul 2>nul
        if not errorlevel 1 (
            py -3.11 -m venv ".edith-runtime"
            if errorlevel 1 goto setup_failed
            set "PYTHON_EXE=%CD%\.edith-runtime\Scripts\python.exe"
        )
    )
)

if not defined PYTHON_EXE (
    where python >nul 2>nul
    if not errorlevel 1 (
        python --version 2>&1 | findstr /b /c:"Python 3.11." >nul
        if not errorlevel 1 (
            python -m venv ".edith-runtime"
            if errorlevel 1 goto setup_failed
            set "PYTHON_EXE=%CD%\.edith-runtime\Scripts\python.exe"
        )
    )
)

if not defined PYTHON_EXE (
    echo EDITH needs Python 3.11 on this Windows computer.
    echo Install Python 3.11, then run this file again. Setup needs internet once.
    start "" "https://www.python.org/downloads/release/python-3119/"
    pause
    exit /b 1
)

"%PYTHON_EXE%" -c "import fastapi, uvicorn, pypdf" >nul 2>nul
if errorlevel 1 (
    echo First-time setup: downloading EDITH's Python packages into this folder.
    echo Keep the USB connected and this window open. Internet is required once.
    "%PYTHON_EXE%" -m pip install --upgrade pip
    if errorlevel 1 goto setup_failed
    "%PYTHON_EXE%" -m pip install -r requirements.txt
    if errorlevel 1 goto setup_failed
)

echo Starting EDITH. Keep this window open while using it.
"%PYTHON_EXE%" run.py
if errorlevel 1 echo EDITH stopped with an error. Check the message above.
echo.
echo Press any key to close this window.
pause >nul
exit /b 0

:setup_failed
echo.
echo Setup did not finish. Check your internet connection and available USB space.
echo If this computer has no Python 3.11, install it and try again.
pause
exit /b 1
