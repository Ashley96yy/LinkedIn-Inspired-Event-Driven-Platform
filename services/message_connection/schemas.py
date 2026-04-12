from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime

# --- Collections schemas ---


class ConnectionRequestCreate(BaseModel):
    receiver_id: str
    message: Optional[str] = None


class ConnectionRequestUpdate(BaseModel):
    status: str = Field(
        ..., description="Must be one of: accepted, rejected, withdrawn"
    )


class ConnectionRequestResponse(BaseModel):
    request_id: str
    requester_id: str
    receiver_id: str
    status: str
    message: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class ConnectionResponse(BaseModel):
    connection_id: str
    member_a_id: str
    member_b_id: str
    created_at: datetime
    updated_at: datetime


# --- Messaging schemas ---


class MessageCreate(BaseModel):
    receiver_id: str
    text: str


class MessageResponse(BaseModel):
    message_id: str
    thread_id: str
    sender_id: str
    receiver_id: str
    text: str
    timestamp: datetime


class ThreadResponse(BaseModel):
    thread_id: str
    participant_ids: List[str]
