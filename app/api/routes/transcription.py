"""
Transcription API routes.

Endpoints
---------
POST /api/v1/transcribe              - upload a .wav file, get a transcript
GET  /api/v1/transcriptions/history  - mocked history (Bonus)
"""
from __future__ import annotations

import os
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.schemas.transcription import (
    ErrorResponse,
    HistoryItem,
    HistoryResponse,
    TranscriptionResponse,
)
from app.services.azure_speech_service import AzureSpeechError, AzureSpeechService

logger = get_logger(__name__)
router = APIRouter(prefix="/api/v1", tags=["transcription"])


# --------------------------------------------------------------------- helpers
def _get_service(settings: Settings = Depends(get_settings)) -> AzureSpeechService:
    return AzureSpeechService(settings)


def _validate_upload(file: UploadFile, settings: Settings) -> None:
    # 1. extension OR content-type check.
    # Browser MediaRecorder uploads often arrive with filename="blob" (no ext),
    # so we accept either a known extension *or* an audio/* content-type.
    ext = os.path.splitext(file.filename or "")[1].lower()
    ct = (file.content_type or "").lower()
    ext_ok = ext in settings.allowed_extensions
    ct_ok = ct.startswith("audio/") or ct.startswith("video/webm")  # Chrome labels webm/opus audio as video/webm
    if not (ext_ok or ct_ok):
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=(
                f"Unsupported audio. ext='{ext}' content_type='{file.content_type}'. "
                f"Allowed extensions: {', '.join(settings.allowed_extensions)}"
            ),
        )


# ---------------------------------------------------------------------- routes
@router.post(
    "/transcribe",
    response_model=TranscriptionResponse,
    responses={
        415: {"model": ErrorResponse, "description": "Unsupported file type"},
        413: {"model": ErrorResponse, "description": "File too large"},
        502: {"model": ErrorResponse, "description": "Upstream Azure STT error"},
    },
    summary="Transcribe a clinical audio file (multilingual)",
)
async def transcribe(
    audio: UploadFile = File(..., description="A .wav clinical audio file"),
    preferred_language: Optional[str] = Form(
        None,
        description=(
            "Optional BCP-47 locale, e.g. 'ta-IN'. "
            "When provided, only this locale is sent to Azure (cheaper + faster). "
            "When omitted, the full Indian-locale set is sent for maximum "
            "multilingual accuracy."
        ),
        examples=["ta-IN"],
    ),
    settings: Settings = Depends(get_settings),
    service: AzureSpeechService = Depends(_get_service),
) -> TranscriptionResponse:
    """
    Upload a .wav file and receive a transcript with the detected language.

    DEMO TALKING POINTS
    -------------------
    * Multilingual accuracy: by default we ship 5 Indian locales to Azure's
      language-ID model. This is why a Tamil discharge summary, a Hindi
      nursing note and a Malayalam OPD recording all transcribe correctly
      from the *same* endpoint.
    * Cost lever: `preferred_language` lets a department pin a single locale
      when they know it - typically lower latency and lower compute.
    * Privacy: we log only metadata, never audio bytes or transcript text.
    """
    _validate_upload(audio, settings)

    # Read with a hard cap so we reject huge uploads before buffering them all.
    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    audio_bytes = await audio.read(max_bytes + 1)
    if len(audio_bytes) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds {settings.max_upload_size_mb} MB limit.",
        )
    if not audio_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Empty audio file.",
        )

    # Metadata-only logging (PHI safe).
    logger.info(
        "transcribe_request filename=%s size_bytes=%s content_type=%s preferred=%s",
        audio.filename,
        len(audio_bytes),
        audio.content_type,
        preferred_language or "<auto-multi>",
    )

    try:
        return await service.transcribe(
            audio_bytes=audio_bytes,
            filename=audio.filename or "audio.wav",
            content_type=audio.content_type or "audio/wav",
            preferred_language=preferred_language,
        )
    except AzureSpeechError as exc:
        logger.error("azure_stt_failed err=%s", exc)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Azure Speech-to-Text request failed: {exc}",
        ) from exc


# ------------------------------------------------------------------- bonus API
@router.get(
    "/transcriptions/history",
    response_model=HistoryResponse,
    summary="(Mocked) Recent transcription history",
)
async def history() -> HistoryResponse:
    """
    Mocked history endpoint.

    PRODUCTION NOTE
    ---------------
    In a real hospital deployment this would query Azure Cosmos DB or
    PostgreSQL (with row-level encryption + audit trail). For real-time
    voice-enabled workflows (e.g. live OPD note dictation), this can be
    upgraded to Azure Speech SDK's streaming API over WebSockets, with the
    same multilingual locale list.
    """
    now = datetime.now(timezone.utc)
    items = [
        HistoryItem(
            id=str(uuid.uuid4()),
            filename="ward3_discharge_001.wav",
            identified_language="ta-IN",
            snippet="நோயாளி நிலை சீரானது, நாளை வீட்டுக்கு அனுப்பலாம்.",
            duration_ms=18420,
            created_at=now - timedelta(minutes=5),
        ),
        HistoryItem(
            id=str(uuid.uuid4()),
            filename="opd_consult_hindi.wav",
            identified_language="hi-IN",
            snippet="मरीज को रक्तचाप की दवा जारी रखें।",
            duration_ms=9320,
            created_at=now - timedelta(minutes=22),
        ),
        HistoryItem(
            id=str(uuid.uuid4()),
            filename="cardio_followup_te.wav",
            identified_language="te-IN",
            snippet="రోగికి ECG మళ్లీ తీయాలి.",
            duration_ms=12110,
            created_at=now - timedelta(hours=1),
        ),
    ]
    return HistoryResponse(items=items)
