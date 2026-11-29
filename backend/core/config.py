"""
EDITH - Configuration Module
Loads all settings from .env file
"""
from pydantic_settings import BaseSettings
from pydantic import Field
from typing import Optional
import os


class Settings(BaseSettings):
    # AI Settings
    ai_provider: str = Field(default="ollama", env="AI_PROVIDER")
    ollama_model: str = Field(default="llama3.2", env="OLLAMA_MODEL")
    ollama_base_url: str = Field(default="http://localhost:11434", env="OLLAMA_BASE_URL")
    gemini_api_key: Optional[str] = Field(default=None, env="GEMINI_API_KEY")
    openai_api_key: Optional[str] = Field(default=None, env="OPENAI_API_KEY")

    # Voice Settings
    stt_engine: str = Field(default="whisper", env="STT_ENGINE")
    whisper_model: str = Field(default="base", env="WHISPER_MODEL")
    tts_engine: str = Field(default="edge", env="TTS_ENGINE")
    tts_voice: str = Field(default="en-US-GuyNeural", env="TTS_VOICE")

    # Server Settings
    host: str = Field(default="0.0.0.0", env="HOST")
    port: int = Field(default=8000, env="PORT")
    secret_key: str = Field(default="edith-secret-2024", env="SECRET_KEY")

    # Phone Control
    android_adb_host: Optional[str] = Field(default=None, env="ANDROID_ADB_HOST")
    android_adb_port: int = Field(default=5555, env="ANDROID_ADB_PORT")
    ios_udid: Optional[str] = Field(default=None, env="IOS_UDID")

    # Personal Info
    user_name: str = Field(default="Boss", env="USER_NAME")
    user_timezone: str = Field(default="Asia/Kolkata", env="USER_TIMEZONE")

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"


settings = Settings()
