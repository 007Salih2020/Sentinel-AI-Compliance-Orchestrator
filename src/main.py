"""FastAPI entrypoint."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api.routes.assessment import router as assessment_router
from src.config import get_settings
from src.utils.logging import configure_logging


configure_logging()
settings = get_settings()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    logger.info("Starting %s", settings.app_name)
    yield


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description=(
        "AI-assisted compliance orchestration for Microsoft Sentinel evidence, "
        "deterministic scoring, and auditor-ready narratives."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(assessment_router)


@app.get("/health")
async def health() -> dict[str, str | bool]:
    return {
        "status": "ok",
        "mock_mode": settings.mock_mode,
        "service": settings.app_name,
    }


@app.get("/")
async def root() -> dict[str, str]:
    return {
        "message": "SACO API is running",
        "docs": "/docs",
        "latest_assessment": "/api/v1/latest",
    }
