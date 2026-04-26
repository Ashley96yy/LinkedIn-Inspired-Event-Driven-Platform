"""
Job Service — FastAPI application entry point.

Run with:
    uvicorn services.job.main:app --host 0.0.0.0 --port 8002 --reload

Endpoints:
    POST /recruiters/login          Recruiter authentication
    POST /jobs/create               Create a job posting (recruiter)
    POST /jobs/get                  Get job details
    POST /jobs/update               Update job fields (owning recruiter)
    POST /jobs/close                Close a job (owning recruiter)
    POST /jobs/search               Search / filter open jobs
    POST /jobs/byRecruiter          List a recruiter's jobs
    POST /jobs/save                 Save a job (member)
    POST /analytics/recruiter/dashboard  Recruiter dashboard graphs
    POST /analytics/jobs/top        Top jobs by applications
    POST /analytics/jobs/geo        City distribution for a job
    POST /analytics/jobs/saves      Saved-per-day for recruiter's jobs
"""

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from services.job.routes import router

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s — %(message)s"
)

app = FastAPI(
    title="Job Service",
    description=(
        "Job posting CRUD, search/filter, recruiter analytics dashboard, "
        "and Kafka event emission for the LinkedIn Distributed System."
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
    return {"status": "ok", "service": "job"}
