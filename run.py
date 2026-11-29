"""
EDITH - Launcher Script
Run this to start your personal AI assistant
"""
import os
import sys
import webbrowser
import time
import threading
from pathlib import Path

# Force UTF-8 output on Windows
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

def check_env():
    """Create .env from example if it doesn't exist"""
    app_dir = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
    env_file = app_dir / ".env"
    example_file = app_dir / ".env.example"
    if not env_file.exists() and example_file.exists():
        import shutil
        shutil.copy(example_file, env_file)
        print("[OK] Created .env file from template")

def check_ollama():
    """Check if Ollama is running"""
    try:
        import httpx
        response = httpx.get("http://localhost:11434/api/tags", timeout=2)
        return response.status_code == 200
    except Exception:
        return False

def open_browser():
    """Open browser after a short delay"""
    time.sleep(2)
    webbrowser.open("http://localhost:8000")

def start_server():
    """Start the EDITH FastAPI server"""
    import uvicorn
    from backend.main import app
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=8000,
        reload=False,
        log_level="warning"
    )

def main():
    print("""
+=======================================+
|     E.D.I.T.H - Starting Up...       |
|   Even Dead, I'm The Hero             |
+=======================================+
    """)

    # In a packaged Windows build, keep settings beside the EXE and user
    # memory under LocalAppData instead of PyInstaller's temporary folder.
    if getattr(sys, "frozen", False):
        app_dir = Path(sys.executable).resolve().parent
        os.chdir(app_dir)
        data_dir = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "EDITH"
        data_dir.mkdir(parents=True, exist_ok=True)
        packaged_memory = app_dir / "edith_memory.db"
        installed_memory = data_dir / "edith_memory.db"
        if packaged_memory.is_file() and not installed_memory.exists():
            import shutil
            shutil.copy2(packaged_memory, installed_memory)
        os.environ.setdefault("EDITH_DATA_DIR", str(data_dir))

    # Setup environment
    check_env()

    # Check Ollama
    if not check_ollama():
        print("[WARN] Ollama not running!")
        print("  -> Install from: https://ollama.ai")
        print("  -> Then run: ollama pull llama3.2")
        print("  -> Then run: ollama serve")
        print("")
        print("  Continuing... (add API keys to .env to use Gemini/OpenAI instead)")

    print("[*] Starting EDITH server on http://localhost:8000")
    print("[*] Access from any device on your network!")
    print("[*] Press Ctrl+C to stop\n")

    # Open browser after short delay
    threading.Thread(target=open_browser, daemon=True).start()

    # Start server
    start_server()


if __name__ == "__main__":
    main()
