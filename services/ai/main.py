"""
AI Service — FastAPI application entry point.

Run with:
    uvicorn services.ai.main:app --host 0.0.0.0 --port 8005 --reload
"""

# ── Load .env FIRST, before any imports that read env vars ───────────────────
from pathlib import Path

try:
    from dotenv import load_dotenv

    repo_root = Path(__file__).resolve().parent.parent.parent
    load_dotenv(repo_root / ".env")
except ImportError:
    pass

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from services.ai.routes import router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s — %(message)s",
)

app = FastAPI(
    title="AI Service",
    description=(
        "Agentic AI layer for the LinkedIn Distributed System. "
        "Provides Resume Parser + Job-Candidate Matcher skills, a multi-step "
        "Hiring Assistant workflow over Kafka, human-in-the-loop approval, "
        "and WebSocket progress streaming."
    ),
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)


@app.get("/health")
def health_check():
    return {"status": "ok", "service": "ai"}
