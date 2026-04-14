from fastapi import FastAPI
from .routers import connections, messages

app = FastAPI(
    title="LinkedIn Distributed System - Messaging and Connection Service",
    description="Microservice responsible for managing user connections, connection requests, and threaded messaging.",
    version="1.0.0",
)

app.include_router(connections.router)
app.include_router(messages.router)


@app.get("/health")
def health_check():
    return {"status": "ok", "service": "message_connection"}
