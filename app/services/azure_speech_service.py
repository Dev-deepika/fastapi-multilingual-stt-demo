"""
Azure Speech-to-Text service wrapper.

DEMO STORY
----------
Narayana Health's wards see Tamil, Hindi, Telugu, Malayalam and Kannada in the
same shift. A monolingual STT engine forces clinicians to pick a language *before*
recording - in practice they don't, and accuracy collapses.

This service hits Azure's *fast transcription* REST endpoint with a LIST of
locales. Azure's language-identification model picks the most probable locale
per utterance, which is the single biggest accuracy lever for our scenario.

COST OPTIMISATION (talking point)
---------------------------------
Azure STT is billed per audio-second, but candidate-locale count affects latency
and (for some SKUs) compute consumption. We expose `preferred_language` so that
when a department *knows* its language (e.g. a Tamil-only OPD in Chennai), we
send ONE locale -> faster + cheaper. Otherwise we fall back to the full Indian
locale set for maximum accuracy. This is the cost-vs-accuracy lever the
customer is asking for.
"""
from __future__ import annotations

import asyncio
import json
import time
from typing import List, Optional, Tuple

import httpx

from app.core.config import Settings
from app.core.logging import get_logger
from app.schemas.transcription import TranscriptionPhrase, TranscriptionResponse

try:
    # Optional: only needed when running without an API key.
    from azure.identity import DefaultAzureCredential
except Exception:  # pragma: no cover
    DefaultAzureCredential = None  # type: ignore

logger = get_logger(__name__)

# Scope for Azure Cognitive Services data-plane tokens.
_COGNITIVE_SCOPE = "https://cognitiveservices.azure.com/.default"
# Treat the .env.example placeholder as "unset".
_KEY_PLACEHOLDERS = {"", "replace-me-with-your-key", "changeme"}


class AzureSpeechError(Exception):
    """Raised when the Azure STT API ultimately fails (after retries)."""


class AzureSpeechService:
    def __init__(self, settings: Settings):
        self._settings = settings
        self._url = (
            f"{settings.azure_speech_endpoint.rstrip('/')}"
            f"/speechtotext/transcriptions:transcribe"
            f"?api-version={settings.azure_speech_api_version}"
        )
        # Lazily-created Entra-ID credential; reused across requests.
        self._credential = None

    # --------------------------------------------------------------- auth
    def _use_key_auth(self) -> bool:
        key = (self._settings.azure_speech_key or "").strip()
        return key.lower() not in _KEY_PLACEHOLDERS

    def _get_credential(self):
        if DefaultAzureCredential is None:
            raise AzureSpeechError(
                "azure-identity is not installed. Run: pip install azure-identity"
            )
        if self._credential is None:
            self._credential = DefaultAzureCredential(
                exclude_interactive_browser_credential=False
            )
        return self._credential

    def _auth_headers(self) -> dict:
        """Pick key-auth or Entra-ID Bearer based on what's configured."""
        if self._use_key_auth():
            return {"Ocp-Apim-Subscription-Key": self._settings.azure_speech_key}
        # Token path - works locally via `az login`, in Azure via managed identity.
        try:
            token = self._get_credential().get_token(_COGNITIVE_SCOPE)
        except Exception as exc:  # noqa: BLE001
            raise AzureSpeechError(
                "Failed to acquire Entra-ID token for Azure Speech. "
                "Run 'az login' (local dev) or assign a managed identity "
                f"with the 'Cognitive Services Speech User' role. Detail: {exc}"
            ) from exc
        return {"Authorization": f"Bearer {token.token}"}

    # ------------------------------------------------------------------ public
    async def transcribe(
        self,
        *,
        audio_bytes: bytes,
        filename: str,
        content_type: str,
        preferred_language: Optional[str] = None,
    ) -> TranscriptionResponse:
        """
        Send audio to Azure STT and return a normalised response.

        If `preferred_language` is provided we send ONLY that locale (cheaper /
        faster). Otherwise we send the full configured Indian-locales list,
        which is what gives multilingual wards their accuracy boost.
        """
        locales = self._select_locales(preferred_language)
        definition = {"locales": locales}

        started = time.perf_counter()
        payload, status_code = await self._post_with_retry(
            audio_bytes=audio_bytes,
            filename=filename,
            content_type=content_type,
            definition=definition,
        )
        elapsed = time.perf_counter() - started

        logger.info(
            "azure_stt_completed status=%s locales=%s elapsed=%.3fs",
            status_code,
            locales,
            elapsed,
        )
        return self._to_response(payload, locales, elapsed)

    # ----------------------------------------------------------------- helpers
    def _select_locales(self, preferred_language: Optional[str]) -> List[str]:
        if preferred_language:
            # Single-locale path == cost-optimised path.
            return [preferred_language]
        return list(self._settings.default_locales)

    async def _post_with_retry(
        self,
        *,
        audio_bytes: bytes,
        filename: str,
        content_type: str,
        definition: dict,
    ) -> Tuple[dict, int]:
        """POST to Azure STT with a single retry on transient failures."""
        headers = {"Accept": "application/json", **self._auth_headers()}
        # NOTE: do NOT set Content-Type manually - httpx builds the multipart
        # boundary for us when we pass `files=`.
        files = {
            "audio": (filename, audio_bytes, content_type or "audio/wav"),
            "definition": (None, json.dumps(definition), "application/json"),
        }

        attempts = self._settings.max_retries + 1
        last_exc: Optional[Exception] = None

        async with httpx.AsyncClient(timeout=self._settings.request_timeout_seconds) as client:
            for attempt in range(1, attempts + 1):
                try:
                    response = await client.post(self._url, headers=headers, files=files)
                    if response.status_code >= 500 or response.status_code == 429:
                        # transient -> retry
                        logger.warning(
                            "azure_stt_transient status=%s attempt=%s/%s",
                            response.status_code,
                            attempt,
                            attempts,
                        )
                        last_exc = AzureSpeechError(
                            f"Transient Azure error {response.status_code}: {response.text[:200]}"
                        )
                    else:
                        if response.status_code >= 400:
                            raise AzureSpeechError(
                                f"Azure STT returned {response.status_code}: {response.text[:500]}"
                            )
                        return response.json(), response.status_code
                except (httpx.TimeoutException, httpx.TransportError) as exc:
                    logger.warning(
                        "azure_stt_network_error attempt=%s/%s err=%s",
                        attempt,
                        attempts,
                        exc,
                    )
                    last_exc = exc

                if attempt < attempts:
                    await asyncio.sleep(0.5 * attempt)  # tiny backoff

        raise AzureSpeechError(
            f"Azure STT failed after {attempts} attempt(s): {last_exc}"
        )

    def _to_response(
        self, payload: dict, locales_requested: List[str], elapsed: float
    ) -> TranscriptionResponse:
        """Normalise Azure's response shape into our TranscriptionResponse."""
        # Azure fast-transcription response shape:
        # { "durationMilliseconds": 12345,
        #   "combinedPhrases": [ { "text": "..." } ],
        #   "phrases": [ { "text": "...", "locale": "hi-IN",
        #                  "confidence": 0.93, "offsetMilliseconds": 0,
        #                  "durationMilliseconds": 1200 }, ... ] }
        combined = payload.get("combinedPhrases") or []
        full_text = " ".join(p.get("text", "") for p in combined).strip()

        raw_phrases = payload.get("phrases") or []
        phrases = [
            TranscriptionPhrase(
                text=p.get("text", ""),
                locale=p.get("locale"),
                confidence=p.get("confidence"),
                offset_ms=p.get("offsetMilliseconds"),
                duration_ms=p.get("durationMilliseconds"),
            )
            for p in raw_phrases
        ]

        # Identified language = most common locale across phrases, weighted by duration.
        identified_language: Optional[str] = None
        if phrases:
            weights: dict[str, int] = {}
            for ph in phrases:
                if ph.locale:
                    weights[ph.locale] = weights.get(ph.locale, 0) + (ph.duration_ms or 1)
            if weights:
                identified_language = max(weights, key=weights.get)
        if not identified_language and len(locales_requested) == 1:
            identified_language = locales_requested[0]

        confidences = [p.confidence for p in phrases if p.confidence is not None]
        avg_conf = sum(confidences) / len(confidences) if confidences else None

        # Fallback: if combinedPhrases was empty, stitch phrase text.
        if not full_text and phrases:
            full_text = " ".join(p.text for p in phrases).strip()

        return TranscriptionResponse(
            transcribed_text=full_text,
            identified_language=identified_language,
            average_confidence=avg_conf,
            phrases=phrases,
            processing_time_seconds=round(elapsed, 3),
            locales_requested=locales_requested,
            duration_ms=payload.get("durationMilliseconds"),
        )
