"""
EDITH - Main FastAPI Application
The brain server that powers everything
"""
import asyncio
import ipaddress
import io
import json
import re
import zipfile
import xml.etree.ElementTree as ET
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, StreamingResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from rich import print as rprint
import os

from backend.core.config import settings
from backend.core.ai_engine import AIEngine
from backend.core.voice_engine import VoiceEngine
from backend.core.memory import Memory
from backend.integrations.phone.controller import PhoneController
from backend.integrations.desktop import DesktopController
from backend.integrations.research import ResearchEngine
from backend.integrations.security import WindowsSecurityController


# ── Startup / Shutdown ──────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    rprint("""
[bold cyan]
+=======================================+
|     E.D.I.T.H - Online & Ready       |
|   Even Dead, I'm The Hero             |
+=======================================+
[/bold cyan]""")
    yield
    rprint("[yellow]EDITH shutting down...[/yellow]")


# ── App Setup ────────────────────────────────────────────────────────────────
app = FastAPI(
    title="EDITH - Personal AI Assistant",
    description="Your personal JARVIS",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static frontend files
frontend_path = os.path.join(os.path.dirname(__file__), "..", "frontend")
if os.path.exists(frontend_path):
    app.mount("/static", StaticFiles(directory=frontend_path), name="static")

# ── Shared Instances ─────────────────────────────────────────────────────────
ai_engine = AIEngine()
voice_engine = VoiceEngine()
memory = Memory()
phone = PhoneController()
desktop = DesktopController()
research = ResearchEngine()
security = WindowsSecurityController()


# ── Request Models ────────────────────────────────────────────────────────────
class ChatRequest(BaseModel):
    message: str
    stream: bool = True

class PhoneCommandRequest(BaseModel):
    command: str
    device_type: str = "auto"

class AndroidConnectRequest(BaseModel):
    ip: str
    port: int = 5555
    pairing_port: Optional[int] = None
    pairing_code: Optional[str] = None

class RememberRequest(BaseModel):
    key: str
    value: str


MAX_KNOWLEDGE_FILE_BYTES = 12 * 1024 * 1024
MAX_KNOWLEDGE_TEXT_CHARS = 180_000
LOCAL_EDITH_ORIGINS = {"http://localhost:8000", "http://127.0.0.1:8000"}


def is_local_edith_request(client_host: str, origin: str) -> bool:
    try:
        is_loopback = ipaddress.ip_address(client_host).is_loopback
    except ValueError:
        return False
    return is_loopback and origin in LOCAL_EDITH_ORIGINS


def extract_knowledge_text(filename: str, file_bytes: bytes) -> str:
    """Extract text from supported study/reference formats."""
    extension = os.path.splitext(filename.lower())[1]
    if extension in {".txt", ".md"}:
        try:
            return file_bytes.decode("utf-8-sig")
        except UnicodeDecodeError:
            return file_bytes.decode("cp1252", errors="replace")

    if extension == ".docx":
        try:
            with zipfile.ZipFile(io.BytesIO(file_bytes)) as archive:
                info = archive.getinfo("word/document.xml")
                if info.file_size > 20 * 1024 * 1024:
                    raise HTTPException(status_code=413, detail="That Word document expands too large to read safely.")
                root = ET.fromstring(archive.read(info))
            return "\n".join(node.text or "" for node in root.iter() if node.tag.endswith("}t"))
        except HTTPException:
            raise
        except (KeyError, zipfile.BadZipFile, ET.ParseError) as exc:
            raise HTTPException(status_code=400, detail="That .docx file could not be read.") from exc

    if extension == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError as exc:
            raise HTTPException(status_code=503, detail="PDF support is not installed yet. Restart EDITH and allow it to install PDF support, or upload a .docx, .txt, or .md file.") from exc
        try:
            reader = PdfReader(io.BytesIO(file_bytes))
            if len(reader.pages) > 150:
                raise HTTPException(status_code=413, detail="Please split PDFs longer than 150 pages before uploading.")
            return "\n\n".join(page.extract_text() or "" for page in reader.pages)
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=400, detail="That PDF could not be read. Password-protected PDFs are not supported.") from exc

    raise HTTPException(status_code=415, detail="Choose a .pdf, .docx, .txt, or .md file.")


# ── Routes ────────────────────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def root():
    """Serve the EDITH frontend"""
    index_path = os.path.join(frontend_path, "index.html")
    if os.path.exists(index_path):
        with open(index_path, encoding="utf-8") as f:
            return f.read()
    return HTMLResponse("<h1>EDITH Backend Running</h1><p>Frontend not found.</p>")


@app.get("/api/status")
async def status():
    """Get EDITH system status"""
    devices = await phone.detect_device()
    return {
        "status": "online",
        "ai_provider": ai_engine.provider,
        "user": settings.user_name,
        "voice_stt": settings.stt_engine,
        "voice_tts": settings.tts_engine,
        "devices": devices
    }


@app.get("/api/security/status")
async def security_status():
    """Report whether Windows Defender is available and real-time protection is enabled."""
    return await security.status()


@app.post("/api/security/quick-scan")
async def security_quick_scan(request: Request):
    """Ask the local Windows Defender installation to start a quick scan."""
    client_host = request.client.host if request.client else ""
    if not is_local_edith_request(client_host, request.headers.get("origin", "")):
        raise HTTPException(status_code=403, detail="Security scans can be started only from EDITH on this computer.")
    try:
        return await security.quick_scan()
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/api/security/file-scan")
async def security_file_scan(request: Request, file: UploadFile = File(...)):
    """Send one user-selected file to local Defender for an on-demand custom scan."""
    client_host = request.client.host if request.client else ""
    if not is_local_edith_request(client_host, request.headers.get("origin", "")):
        raise HTTPException(status_code=403, detail="Security scans can be started only from EDITH on this computer.")
    filename = os.path.basename((file.filename or "").replace("\\", "/"))[:255]
    if not filename:
        raise HTTPException(status_code=400, detail="Choose a file to scan.")
    from backend.integrations.security import MAX_SCAN_FILE_BYTES
    content = await file.read(MAX_SCAN_FILE_BYTES + 1)
    if len(content) > MAX_SCAN_FILE_BYTES:
        raise HTTPException(status_code=413, detail="Choose a file smaller than 50 MB to scan.")
    try:
        return await security.scan_uploaded_file(filename, content)
    except ValueError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/api/chat")
async def chat(request: ChatRequest):
    """Chat with EDITH (streaming)"""
    if request.stream:
        async def generate():
            async for chunk in ai_engine.chat(request.message, stream=True):
                yield f"data: {json.dumps({'content': chunk})}\n\n"
            yield "data: [DONE]\n\n"
        return StreamingResponse(generate(), media_type="text/event-stream")
    else:
        response = await ai_engine.quick_response(request.message)
        return {"response": response}


@app.websocket("/ws/chat")
async def websocket_chat(websocket: WebSocket):
    """WebSocket for real-time chat (used by frontend)"""
    await websocket.accept()
    rprint(f"[green]WebSocket connected[/green]")
    try:
        while True:
            data = await websocket.receive_json()
            message = data.get("message", "")

            if not message:
                continue

            if security.is_quick_scan_command(message):
                client_host = websocket.client.host if websocket.client else ""
                origin = websocket.headers.get("origin", "")
                if not is_local_edith_request(client_host, origin):
                    result = "Windows security scans are available only from EDITH running on this computer."
                else:
                    try:
                        scan = await security.quick_scan()
                        result = scan["message"]
                    except RuntimeError as exc:
                        result = str(exc)
                await websocket.send_json({"type": "text", "content": result, "done": True})
                continue

            # Desktop actions are restricted to EDITH's own local browser origin.
            # A LAN client or unrelated website must not be able to launch apps.
            if desktop.is_desktop_command(message):
                client_host = websocket.client.host if websocket.client else ""
                origin = websocket.headers.get("origin", "")
                if not is_local_edith_request(client_host, origin):
                    result = "Desktop controls are available only from EDITH running on this computer."
                else:
                    result = desktop.execute(message)
                await websocket.send_json({"type": "text", "content": result, "done": True})
                continue

            # Check if it's a phone command
            if any(kw in message.lower() for kw in ["unlock my phone", "lock my phone", "take screenshot", "battery level", "open app"]):
                result = await phone.execute_command(message)
                await websocket.send_json({"type": "text", "content": result, "done": True})
                continue

            # Retrieve sources for explicit searches and time-sensitive questions.
            search_match = re.match(
                r"^(?:please\s+)?(?:search(?:\s+the\s+web)?\s+for|look\s+up|find\s+(?:information|sources|results)(?:\s+about|\s+for)?|what(?:'s| is)\s+the\s+latest\s+(?:on|about))\s+(.+?)\s*[?!.]*$",
                message.strip(), re.IGNORECASE,
            )
            time_sensitive = re.search(r"\b(latest|today|current(?:ly)?|right now|this week|this month|202[5-9])\b", message, re.IGNORECASE)
            context = None
            if search_match or time_sensitive:
                query = search_match.group(1).strip() if search_match else message.strip()
                results = await research.search(query, max_results=5)
                if results:
                    source_blocks = []
                    for index, result in enumerate(results, 1):
                        source_blocks.append(
                            f"[{index}] {result.get('title', 'Untitled')}\n"
                            f"URL: {result.get('href', '')}\n"
                            f"Snippet: {result.get('body', '')}"
                        )
                    context = "Retrieved search results (snippets may be incomplete):\n\n" + "\n\n".join(source_blocks)
                    await websocket.send_json({"type": "search", "content": "Sources found:\n" + "\n".join(
                        f"[{i}] {item.get('title', 'Untitled')} — {item.get('href', '')}"
                        for i, item in enumerate(results, 1)
                    )})
                else:
                    await websocket.send_json({"type": "search", "content": "I couldn't retrieve web sources for this question, so my answer may be incomplete."})

            # Stream AI response
            full_response = ""
            async for chunk in ai_engine.chat(message, stream=True, context=context):
                full_response += chunk
                await websocket.send_json({"type": "text", "content": chunk, "done": False})

            await websocket.send_json({"type": "text", "content": "", "done": True})

    except WebSocketDisconnect:
        rprint("[yellow]WebSocket disconnected[/yellow]")
    except Exception as e:
        rprint(f"[red]WebSocket error: {e}[/red]")


@app.post("/api/desktop/wake-prompt")
async def desktop_wake_prompt(request: Request):
    """Speak EDITH's fixed clap acknowledgement through the local Windows voice."""
    client_host = request.client.host if request.client else ""
    if not is_local_edith_request(client_host, request.headers.get("origin", "")):
        raise HTTPException(status_code=403, detail="This local voice action is available only from EDITH on this computer.")
    if not await voice_engine.speak_on_device("How can I help you?"):
        raise HTTPException(status_code=503, detail="Windows speech output is unavailable.")
    return {"spoken": True}


@app.post("/api/voice/transcribe")
async def transcribe_audio(audio: UploadFile = File(...)):
    """Convert voice audio to text"""
    audio_data = await audio.read()
    audio_suffix = {
        "audio/webm": ".webm",
        "audio/ogg": ".ogg",
        "audio/mp4": ".m4a",
        "audio/wav": ".wav",
    }.get((audio.content_type or "").split(";")[0].lower(), ".wav")
    text = await voice_engine.speech_to_text(audio_data, audio_suffix)
    return {"text": text}


@app.post("/api/voice/speak")
async def speak_text(request: ChatRequest):
    """Convert text to speech audio"""
    audio_data = await voice_engine.text_to_speech(request.message)
    if not audio_data:
        raise HTTPException(status_code=503, detail="Configured speech service returned no audio")
    return StreamingResponse(
        iter([audio_data]),
        media_type="audio/wav" if audio_data.startswith(b"RIFF") else "audio/mpeg"
    )


@app.post("/api/voice/chat")
async def voice_chat(audio: UploadFile = File(...)):
    """Full voice pipeline: audio → text → AI → audio"""
    # 1. Transcribe
    audio_data = await audio.read()
    user_text = await voice_engine.speech_to_text(audio_data)
    if not user_text:
        return {"error": "Could not understand audio"}

    # 2. Get AI response
    ai_response = await ai_engine.quick_response(user_text)

    # 3. Convert to speech
    response_audio = await voice_engine.text_to_speech(ai_response)

    return {
        "user_text": user_text,
        "ai_response": ai_response,
        "audio_b64": response_audio.hex() if response_audio else None
    }


@app.post("/api/phone/command")
async def phone_command(request: PhoneCommandRequest):
    """Execute a phone command"""
    result = await phone.execute_command(request.command, request.device_type)
    return {"result": result}


@app.get("/api/phone/devices")
async def get_devices():
    """List all connected devices"""
    devices = await phone.detect_device()
    return {"devices": devices}


@app.post("/api/phone/connect/android")
async def connect_android(request: AndroidConnectRequest):
    """Connect to an Android phone using its ADB-over-Wi-Fi address."""
    result = await phone.android.connect_wifi(
        request.ip, request.port, request.pairing_port, request.pairing_code
    )
    devices = await phone.detect_device()
    connected = any(device == f"{request.ip.strip()}:{request.port}" for device in devices["android"])
    return {"result": result, "connected": connected, "devices": devices}


@app.post("/api/phone/screenshot")
async def take_screenshot(device_type: str = "auto"):
    """Take a screenshot from connected phone"""
    if device_type in ["android", "auto"]:
        data = await phone.android.take_screenshot()
    else:
        data = await phone.ios.take_screenshot()

    if data:
        return StreamingResponse(iter([data]), media_type="image/png")
    raise HTTPException(status_code=500, detail="Screenshot failed")


@app.post("/api/phone/unlock")
async def unlock_phone(device_type: str = "android"):
    """Unlock the connected phone"""
    result = await phone.execute_command("unlock screen", device_type)
    return {"result": result}


@app.get("/api/memory/history")
async def get_history(limit: int = 20):
    """Get conversation history"""
    return {"history": memory.get_recent_messages(limit)}


@app.post("/api/memory/remember")
async def remember_fact(request: RememberRequest):
    """Tell EDITH to remember something"""
    memory.save_user_fact(request.key, request.value)
    return {"status": "remembered", "key": request.key}


@app.get("/api/memory/facts")
async def get_facts():
    """Get all remembered user facts"""
    return {"facts": memory.get_all_user_facts()}


@app.get("/api/knowledge")
async def list_knowledge_documents():
    """List the files EDITH can use as reference material."""
    return {"documents": memory.list_knowledge_documents()}


@app.post("/api/knowledge/upload")
async def upload_knowledge_document(file: UploadFile = File(...)):
    """Extract and save a study/reference file for retrieval during chat."""
    filename = os.path.basename((file.filename or "").replace("\\", "/"))[:255]
    if not filename:
        raise HTTPException(status_code=400, detail="The uploaded file has no name.")
    file_bytes = await file.read(MAX_KNOWLEDGE_FILE_BYTES + 1)
    if len(file_bytes) > MAX_KNOWLEDGE_FILE_BYTES:
        raise HTTPException(status_code=413, detail="Files must be 12 MB or smaller.")
    content = extract_knowledge_text(filename, file_bytes).strip()
    if not content:
        raise HTTPException(status_code=422, detail="No readable text was found. Scanned/image-only PDFs need OCR before upload.")
    if len(content) > MAX_KNOWLEDGE_TEXT_CHARS:
        raise HTTPException(status_code=413, detail="This file contains too much text. Split it into smaller files and upload them separately.")
    if len(memory.list_knowledge_documents()) >= 100:
        raise HTTPException(status_code=409, detail="EDITH can keep up to 100 reference files. Remove one before adding another.")
    saved = memory.add_knowledge_document(filename, content)
    return {"status": "added", "document": saved, "message": "Saved as reference material. EDITH can use it when answering related questions."}


@app.delete("/api/knowledge/{document_id}")
async def delete_knowledge_document(document_id: int):
    """Remove an uploaded reference file from EDITH's knowledge base."""
    if not memory.delete_knowledge_document(document_id):
        raise HTTPException(status_code=404, detail="That reference file was not found.")
    return {"status": "deleted", "id": document_id}


@app.post("/api/research/search")
async def web_search(query: str):
    """Search the web"""
    results = await research.search(query)
    return {"results": results}


@app.get("/api/research/news")
async def get_news(topic: str = "technology"):
    """Get latest news on a topic"""
    results = await research.search_news(topic)
    return {"news": results}
