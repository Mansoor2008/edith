EDITH FOR WINDOWS — PORTABLE QUICK START

1. Copy the entire edith folder to a USB drive. Keep all its subfolders together.
2. On each Windows computer, install Python 3.11 once if it is not already installed.
3. Connect the USB drive and double-click "EDITH for Windows.bat" (or "Start EDITH Portable.bat").
4. The first launch downloads Python packages into this folder and needs internet.
5. Keep the launcher window open. EDITH opens in your browser at http://127.0.0.1:8000.
6. To close EDITH, press Ctrl+C in the launcher window.

WHAT TRAVELS WITH THE FOLDER
- EDITH's saved facts and uploaded knowledge (edith_memory.db)
- Your EDITH settings (.env) — do not share this folder publicly; it may contain API keys
- Android platform-tools included in platform-tools/
- Python packages after the first setup, inside .edith-runtime/

WHAT STILL DEPENDS ON EACH COMPUTER
- Python 3.11 must be installed on each new computer.
- Local AI requires Ollama installed on that computer and the configured model downloaded there.
  Ollama models are large and are not included on the USB. Alternatively configure an AI API key;
  API use requires internet and sends prompts to that provider.
- Online speech voices and web research need internet. Browser microphone access and OS speech
  voices vary by computer. This setup does not guarantee fully offline voice recognition.
- Phone actions require your Android phone to be connected/paired to that computer and authorized
  for USB debugging. The USB drive itself cannot control a phone.
- Use a Windows computer. Speed depends on that computer and USB drive; avoid unplugging while EDITH
  is running or while uploads/settings are being saved.

Keep a backup of the folder. Do not unplug the USB while EDITH is open.

This is the Windows launchable project version, not a single standalone .exe. The app needs Python 3.11 and first-run internet for package setup.

