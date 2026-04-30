from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from shared.kafka.outbox import start_outbox_sweeper_thread
from .routers import connections, messages

app = FastAPI(
    title="LinkedIn Distributed System - Messaging and Connection Service",
    description="Microservice responsible for managing user connections, connection requests, and threaded messaging.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(connections.router)
app.include_router(messages.router)


@app.on_event("startup")
def startup_event():
    start_outbox_sweeper_thread()


@app.get("/health")
def health_check():
    return {"status": "ok", "service": "message_connection"}
