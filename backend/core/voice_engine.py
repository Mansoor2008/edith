"""
EDITH - Voice Engine
Speech to Text (Whisper) + Text to Speech (Edge TTS / pyttsx3)
"""
import asyncio
import io
import os
import tempfile
from typing import Optional
from rich import print as rprint

from backend.core.config import settings


class VoiceEngine:
    def __init__(self):
        self.whisper_model = None
        self._load_whisper()
        rprint(f"[bold cyan]🎤 Voice Engine: STT={settings.stt_engine.upper()}, TTS={settings.tts_engine.upper()}[/bold cyan]")

    def _load_whisper(self):
        """Load Whisper model for speech-to-text"""
        try:
            from faster_whisper import WhisperModel
            self.whisper_model = WhisperModel(
                settings.whisper_model,
                device="cpu",
                compute_type="int8"
            )
            rprint(f"[green]✅ Whisper model '{settings.whisper_model}' loaded[/green]")
        except Exception as e:
            rprint(f"[yellow]⚠️  Whisper not available: {e}[/yellow]")

    async def speech_to_text(self, audio_data: bytes, audio_suffix: str = ".wav") -> str:
        """Convert speech audio bytes to text"""
        if not self.whisper_model:
            return ""
        try:
            if audio_suffix not in {".wav", ".webm", ".ogg", ".m4a", ".mp4"}:
                audio_suffix = ".wav"
            with tempfile.NamedTemporaryFile(suffix=audio_suffix, delete=False) as f:
                f.write(audio_data)
                tmp_path = f.name

            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(
                None,
                lambda: self._transcribe(tmp_path)
            )
            os.unlink(tmp_path)
            return result
        except Exception as e:
            rprint(f"[red]STT Error: {e}[/red]")
            return ""

    def _transcribe(self, audio_path: str) -> str:
        """Transcribe audio file using Whisper"""
        segments, _ = self.whisper_model.transcribe(audio_path, beam_size=5)
        return " ".join([seg.text for seg in segments]).strip()

    async def text_to_speech(self, text: str) -> bytes:
        """Convert text to speech audio bytes"""
        if settings.tts_engine == "edge":
            audio_data = await self._tts_edge(text)
            if audio_data:
                return audio_data
            rprint("[yellow]Online TTS unavailable; trying offline Windows voice[/yellow]")
        return await self._tts_pyttsx3(text)

    async def speak_on_device(self, text: str) -> bool:
        """Speak a short local prompt through Windows SAPI, without browser autoplay."""
        if os.name != "nt":
            return False

        def speak() -> None:
            import pyttsx3

            engine = pyttsx3.init("sapi5")
            engine.setProperty("rate", 175)
            engine.setProperty("volume", 0.9)
            for voice in engine.getProperty("voices"):
                if "david" in voice.name.lower() or "male" in voice.name.lower():
                    engine.setProperty("voice", voice.id)
                    break
            engine.say(text)
            engine.runAndWait()
            engine.stop()

        try:
            await asyncio.get_running_loop().run_in_executor(None, speak)
            return True
        except Exception as exc:
            rprint(f"[yellow]Windows voice prompt failed: {exc}[/yellow]")
            return False

    async def _tts_edge(self, text: str) -> bytes:
        """Use Microsoft Edge TTS (free, high quality)"""
        try:
            import edge_tts
            communicate = edge_tts.Communicate(text, settings.tts_voice)
            audio_data = b""
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    audio_data += chunk["data"]
            return audio_data
        except Exception as e:
            rprint(f"[red]Edge TTS Error: {e}[/red]")
            return b""

    async def _tts_pyttsx3(self, text: str) -> bytes:
        """Use pyttsx3 offline TTS as fallback"""
        try:
            import pyttsx3

            def synthesize() -> bytes:
                engine = pyttsx3.init()
                engine.setProperty("rate", 175)
                engine.setProperty("volume", 0.9)
                for voice in engine.getProperty("voices"):
                    if "male" in voice.name.lower() or "david" in voice.name.lower():
                        engine.setProperty("voice", voice.id)
                        break
                with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
                    tmp_path = f.name
                try:
                    engine.save_to_file(text, tmp_path)
                    engine.runAndWait()
                    with open(tmp_path, "rb") as audio_file:
                        return audio_file.read()
                finally:
                    if os.path.exists(tmp_path):
                        os.unlink(tmp_path)

            return await asyncio.get_event_loop().run_in_executor(None, synthesize)
        except Exception as e:
            rprint(f"[red]pyttsx3 TTS Error: {e}[/red]")
            return b""

    async def speak_streaming(self, text: str):
        """Stream TTS directly to speakers (for desktop use)"""
        try:
            import edge_tts
            import pygame

            communicate = edge_tts.Communicate(text, settings.tts_voice)
            audio_data = b""
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    audio_data += chunk["data"]

            # Play via pygame
            pygame.mixer.init()
            sound = pygame.mixer.Sound(io.BytesIO(audio_data))
            sound.play()
            while pygame.mixer.get_busy():
                await asyncio.sleep(0.1)
        except Exception as e:
            rprint(f"[red]Speak error: {e}[/red]")
