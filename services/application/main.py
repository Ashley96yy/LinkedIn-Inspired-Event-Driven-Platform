"""
Application Service — FastAPI application entry point.

Run with:
    uvicorn services.application.main:app --host 0.0.0.0 --port 8003 --reload
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.cors import CORSMiddleware

from services.application.routes import router
from shared.kafka.outbox import start_outbox_sweeper_thread

app = FastAPI(
    title="Application Service",
    description="Job application submission, status updates, and recruiter/member application views",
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

@app.on_event("startup")
def startup_event():
    start_outbox_sweeper_thread()

@app.get("/health")
def health_check():
    return {"status": "ok", "service": "application"}
