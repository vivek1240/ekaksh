"""FastAPI entrypoint for Ekaksh V4."""

from __future__ import annotations

import logging

import structlog
from fastapi import FastAPI

from v4.api.routes import router
from v4.config.settings import settings


def configure_logging() -> None:
    logging.basicConfig(level=getattr(logging, settings.log_level.upper(), logging.INFO))
    structlog.configure(
        processors=[
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.add_log_level,
            structlog.processors.JSONRenderer() if settings.log_json else structlog.dev.ConsoleRenderer(),
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
    )


configure_logging()
log = structlog.get_logger(__name__)

app = FastAPI(
    title="Ekaksh V4 API",
    version="4.0.0",
    description="AI-powered document verification and recommendation system",
)
app.include_router(router)


@app.get("/health")
async def health():
    return {"status": "ok", "service": "ekaksh-v4", "version": "4.0.0"}


@app.on_event("startup")
async def startup_event() -> None:
    port = settings.port
    log.info(
        "ekaksh_v4_started",
        host=settings.host,
        port=port,
        local_url=f"http://127.0.0.1:{port}",
        docs_url=f"http://127.0.0.1:{port}/docs",
    )
    print(f"\n  Local:   http://127.0.0.1:{port}  (or http://localhost:{port})")
    print(f"  Docs:    http://127.0.0.1:{port}/docs\n")

