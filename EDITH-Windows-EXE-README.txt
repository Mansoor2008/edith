EDITH FOR WINDOWS

START
1. Extract the entire EDITH-Windows folder from the ZIP.
2. Double-click EDITH.exe. Keep its _internal folder beside the EXE.
3. The browser opens at http://localhost:8000. Leave the EDITH console window open.
4. Close the console window or press Ctrl+C to stop EDITH.

AI SETUP
EDITH starts as an app, but it still needs an AI provider:
- Local option: install Ollama, then download the model set in .env (default llama3.2).
- Cloud option: add your own provider API key to the .env file beside EDITH.exe. Keep it private.
The first Whisper voice model may download on first use. Web search and online speech require internet.

YOUR DATA
EDITH stores chat history, saved facts, and uploaded reference files in:
%LOCALAPPDATA%\EDITH\edith_memory.db
App settings go in the .env file beside EDITH.exe. Don't share .env; it can contain secret API keys.
To keep your data, back up both that database and your .env file. The EXE package does not include
those personal files by default.

PHONE SUPPORT
Android control requires USB or Wireless debugging, pairing/authorization, and the included ADB files.
Keep phone-debugging access enabled only when you need it. EDITH has limited, coded phone actions;
it does not have full access to the computer or phone.

WINDOWS SECURITY
EDITH can check Microsoft Defender status, request a quick scan, or request a custom scan of one
file you choose. Scans use the antivirus installed in Windows; EDITH does not install or replace an
antivirus. Check Windows Security > Protection history for scan findings. Windows controls whether
Defender uses its cloud protection or submits samples. If EDITH cannot access Defender, run the scan
from Windows Security.

Clap wake speaks its greeting through the local Windows voice. If browser speech recognition is unavailable, EDITH records your command for up to 9 seconds and transcribes it with the local Whisper model (the first model download may need internet). Browser voice replies and the optional Spidey wake word depend on browser speech support.

WINDOWS DESKTOP COMMANDS
From the EDITH page opened on this PC, you can say or type commands such as:
- Open Calculator / Notepad / File Explorer / Task Manager / Settings
- Open Downloads / Documents / Desktop
- Open a Start Menu app by its exact name
- Open a document by filename from Downloads, Documents, or Desktop
- Open youtube.com / Gmail / Google Drive, or say "browse for ..."
App and file opening is restricted to these supported targets; EDITH does not run arbitrary shell
commands or read every file on your computer. Desktop commands are disabled for browsers on other
devices on your network.

OFFLINE / PORTABILITY
This is a Windows onedir app. It includes its Python runtime and app libraries, but not the Ollama app,
Ollama model, or optional API keys. Local AI needs Ollama and its model installed on each PC. The
first Whisper model download, web search, Edge speech, and cloud AI need internet. Windows voice
services and microphone permissions vary by computer.

If Windows SmartScreen shows a warning, the EXE is unsigned. Only run a copy you built yourself or
received from a source you trust.


The Windows EXE package focuses on Android and does not bundle the optional iPhone integration.
