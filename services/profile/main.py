"""
Profile Service — FastAPI application entry point.

Run with:
    uvicorn services.profile.main:app --host 0.0.0.0 --port 8001 --reload
"""

from fastapi import FastAPI

from services.profile.routes import router

app = FastAPI(
    title="Profile Service",
    description="Member profile CRUD, search, and dashboard for LinkedIn Distributed System",
    version="1.0.0",
)

app.include_router(router)


@app.get("/health")
def health_check():
    return {"status": "ok", "service": "profile"}
