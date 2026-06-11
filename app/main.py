"""
FastAPI entrypoint for the Narayana Health Multilingual STT Demo.

Run locally:
    uvicorn app.main:app --reload --port 8000

Swagger UI: http://localhost:8000/docs
"""
import time
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import health as health_routes
from app.api.routes import transcription as transcription_routes
from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger

configure_logging()
logger = get_logger(__name__)
settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "Multilingual Speech-to-Text demo for Indian healthcare workflows "
        "(Hindi, Tamil, Telugu, Malayalam, Kannada) powered by Azure AI Speech."
    ),
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)

# Permissive CORS for the demo. In production, restrict to the hospital portal origin(s).
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    """Log request method, path and elapsed time (metadata only - PHI safe)."""
    start = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = (time.perf_counter() - start) * 1000
    logger.info(
        "http_request method=%s path=%s status=%s elapsed_ms=%.1f",
        request.method,
        request.url.path,
        response.status_code,
        elapsed_ms,
    )
    return response


app.include_router(health_routes.router)
app.include_router(transcription_routes.router)


# ---- Static UI -------------------------------------------------------------
# Browser demo: lets the user upload OR record audio and see the transcript.
STATIC_DIR = Path(__file__).parent / "static"
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False, response_model=None)
async def root() -> FileResponse | dict:
    index = STATIC_DIR / "index.html"
    if index.exists():
        return FileResponse(index)
    return {
        "app": settings.app_name,
        "version": settings.app_version,
        "docs": "/docs",
        "health": "/health",
        "transcribe": "/api/v1/transcribe",
    }
