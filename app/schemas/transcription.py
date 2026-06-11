"""Pydantic response/request schemas for the transcription API."""
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class TranscriptionPhrase(BaseModel):
    """A single recognized phrase within an audio file."""
    text: str
    locale: Optional[str] = Field(None, description="Detected/used locale, e.g. 'hi-IN'")
    confidence: Optional[float] = Field(None, ge=0.0, le=1.0)
    offset_ms: Optional[int] = None
    duration_ms: Optional[int] = None


class TranscriptionResponse(BaseModel):
    """Final response shape returned to the caller."""
    transcribed_text: str = Field(..., description="Full combined transcript")
    identified_language: Optional[str] = Field(
        None, description="Dominant locale detected by Azure STT"
    )
    average_confidence: Optional[float] = Field(None, ge=0.0, le=1.0)
    phrases: List[TranscriptionPhrase] = Field(default_factory=list)
    processing_time_seconds: float
    locales_requested: List[str]
    duration_ms: Optional[int] = None


class HealthResponse(BaseModel):
    status: str = "ok"
    app: str
    version: str
    timestamp: datetime


class HistoryItem(BaseModel):
    id: str
    filename: str
    identified_language: str
    snippet: str
    duration_ms: int
    created_at: datetime


class HistoryResponse(BaseModel):
    items: List[HistoryItem]
    note: str = "Mocked data. In production, persist to Cosmos DB / PostgreSQL."


class ErrorResponse(BaseModel):
    error: str
    detail: Optional[str] = None
