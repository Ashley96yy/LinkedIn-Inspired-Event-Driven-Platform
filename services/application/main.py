"""
Application Service — FastAPI application entry point.

Run with:
    uvicorn services.application.main:app --host 0.0.0.0 --port 8003 --reload
"""

from fastapi import FastAPI

from services.application.routes import router

app = FastAPI(
    title="Application Service",
    description="Job application submission, status updates, and recruiter/member application views",
    version="1.0.0",
)

app.include_router(router)


@app.get("/health")
def health_check():
    return {"status": "ok", "service": "application"}
