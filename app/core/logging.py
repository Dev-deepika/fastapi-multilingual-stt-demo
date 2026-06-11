"""
Structured logging.

DEMO TALKING POINT (Privacy)
----------------------------
We log *metadata only* - filename, size, content-type, locales, processing time,
status code. We deliberately NEVER log the raw audio bytes or the transcribed
clinical text. This aligns with HIPAA / India's DPDP Act safe-harbour guidance
for protected health information (PHI).
"""
import logging
import sys

from app.core.config import get_settings


def configure_logging() -> None:
    settings = get_settings()
    root = logging.getLogger()

    # Avoid duplicate handlers when uvicorn reloads.
    if root.handlers:
        return

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        logging.Formatter(
            fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%S%z",
        )
    )
    root.addHandler(handler)
    root.setLevel(settings.log_level.upper())


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
