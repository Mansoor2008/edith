@echo off
setlocal
cd /d "%~dp0"

where py >nul 2>nul
if not errorlevel 1 (
    set "PYTHON=py"
) else (
    where python >nul 2>nul
    if not errorlevel 1 (
        set "PYTHON=python"
    ) else (
        echo Python is not installed or is not available on PATH.
        echo Install Python 3.11 or newer from https://www.python.org/downloads/windows/
        echo During setup, enable "Add python.exe to PATH", then run this file again.
        start "" "https://www.python.org/downloads/windows/"
        pause
        exit /b 1
    )
)

%PYTHON% -c "import fastapi, uvicorn" >nul 2>nul
if errorlevel 1 (
    echo EDITH's Python packages are not installed yet.
    choice /m "Install the packages listed in requirements.txt now? This needs an internet connection"
    if errorlevel 2 exit /b 1
    %PYTHON% -m pip install -r requirements.txt
    if errorlevel 1 (
        echo.
        echo Package installation failed. Read the error above, then ask for help with that message.
        pause
        exit /b 1
    )
)

%PYTHON% -c "import pypdf" >nul 2>nul
if errorlevel 1 (
    echo PDF reading support is not installed. EDITH can still accept Word and text files.
    choice /m "Install the small PDF support package now? This needs an internet connection"
    if errorlevel 2 (
        echo PDF uploads will stay unavailable until pypdf is installed.
    ) else (
        %PYTHON% -m pip install "pypdf>=5.0.0"
        if errorlevel 1 echo PDF support could not be installed. Word and text uploads will still work.
    )
)

echo Starting EDITH. Keep this window open while using the assistant.
%PYTHON% run.py
echo.
echo EDITH has stopped. Press any key to close this window.
pause >nul
