"""
Profile Service — FastAPI application entry point.

Run with:
    uvicorn services.profile.main:app --host 0.0.0.0 --port 8001 --reload
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from services.profile.routes import router
from shared.kafka.outbox import start_outbox_sweeper_thread

app = FastAPI(
    title="Profile Service",
    description="Member profile CRUD, search, and dashboard for LinkedIn Distributed System",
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
    return {"status": "ok", "service": "profile"}
