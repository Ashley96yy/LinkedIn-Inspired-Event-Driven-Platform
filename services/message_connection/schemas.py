from pydantic import BaseModel, Field, field_validator
from enum import Enum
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

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: str) -> str:
        allowed = {"accepted", "rejected", "withdrawn"}
        if v not in allowed:
            raise ValueError(f"status must be one of: {allowed}")
        return v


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
    text: str = Field(..., min_length=1)

    @field_validator("text")
    @classmethod
    def text_must_not_be_blank(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Message text cannot be empty or whitespace")
        return stripped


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
