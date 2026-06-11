"""
Application configuration.

DEMO TALKING POINT
------------------
All environment-specific values (API keys, endpoints, locale defaults, file-size
limits) are externalised through pydantic-settings + a .env file. In a hospital
roll-out this means the *same* container image can be promoted from dev -> UAT ->
prod by simply swapping environment variables (12-factor app), which is critical
for enterprise compliance (HIPAA / India DPDP Act).
"""
from functools import lru_cache
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # --- Azure Speech-to-Text ---------------------------------------------------
    azure_speech_key: str = Field(default="", description="Ocp-Apim-Subscription-Key")
    azure_speech_endpoint: str = Field(
        default="https://centralindia.api.cognitive.microsoft.com",
        description="Regional Azure Speech endpoint. Central India keeps data in-country.",
    )
    azure_speech_api_version: str = Field(default="2025-10-15")

    # --- Multilingual defaults --------------------------------------------------
    # These are the locales Narayana Health's patient base most commonly speaks.
    # DEMO TALKING POINT: sending *multiple* locales lets Azure auto-detect the
    # spoken language per utterance -> dramatically better accuracy than forcing
    # a single locale on a multilingual ward.
    default_locales: List[str] = Field(
        default_factory=lambda: ["ta-IN", "hi-IN", "te-IN", "ml-IN", "kn-IN"]
    )

    # --- Upload validation ------------------------------------------------------
    max_upload_size_mb: int = Field(default=25, description="Reject files larger than this")
    # Azure Fast Transcription accepts WAV, MP3, OGG, FLAC, WebM/Opus, AMR, etc.
    # We include WebM so browser MediaRecorder recordings work without re-encoding.
    allowed_extensions: List[str] = Field(
        default_factory=lambda: [".wav", ".mp3", ".m4a", ".ogg", ".flac", ".webm"]
    )

    # --- HTTP / retry behaviour -------------------------------------------------
    request_timeout_seconds: float = 60.0
    max_retries: int = 1  # spec: "retry once"

    # --- App metadata -----------------------------------------------------------
    app_name: str = "Narayana Health - Multilingual STT Demo"
    app_version: str = "1.0.0"
    log_level: str = "INFO"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    """Cached settings accessor (FastAPI dependency-friendly)."""
    return Settings()
