@echo off
setlocal
cd /d "%~dp0"
title Build EDITH for Windows

if not exist ".exe-build-env\Scripts\python.exe" (
    where py >nul 2>nul
    if not errorlevel 1 (
        py -3.12 -m venv --system-site-packages ".exe-build-env"
    ) else (
        echo Install Python 3.12 first, then run this builder again.
        start "" "https://www.python.org/downloads/release/python-31210/"
        pause
        exit /b 1
    )
    if errorlevel 1 goto build_failed
)

echo Installing the Windows build dependencies. Internet is required the first time.
".exe-build-env\Scripts\python.exe" -m pip install --timeout 600 --retries 8 -r requirements-exe.txt
if errorlevel 1 goto build_failed

".exe-build-env\Scripts\python.exe" -m PyInstaller --noconfirm --clean --onedir --name EDITH --contents-directory _internal --add-data "frontend;frontend" --add-data "platform-tools;platform-tools" --add-data ".env.example;." --collect-all fastapi --collect-all uvicorn --collect-all faster_whisper --collect-all ctranslate2 --collect-all av --collect-all tokenizers --collect-binaries onnxruntime --collect-all ollama --hidden-import google.generativeai --hidden-import google.ai.generativelanguage --hidden-import google.api_core --collect-all openai --collect-all edge_tts --collect-all pyttsx3 --collect-all duckduckgo_search --hidden-import multipart --hidden-import uvicorn.logging --hidden-import uvicorn.loops.auto --hidden-import uvicorn.protocols.http.auto --hidden-import uvicorn.lifespan.on run.py
if errorlevel 1 goto build_failed

copy /y ".env.example" "dist\EDITH\.env.example" >nul
copy /y "EDITH-Windows-EXE-README.txt" "dist\EDITH\README.txt" >nul
echo.
echo Build complete: dist\EDITH\EDITH.exe
 echo Keep the _internal folder beside EDITH.exe. See dist\EDITH\README.txt for setup.
pause
exit /b 0

:build_failed
echo.
echo The build stopped with an error. Read the message above and try again.
pause
exit /b 1




