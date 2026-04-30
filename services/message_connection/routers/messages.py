import uuid
import logging
from typing import List
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from pymongo.database import Database

from ..auth import get_current_member

from shared.kafka.producer import KafkaProducer
from shared.events.event_types import EventType, EntityType

from ..db import get_mongo_db
from ..schemas import MessageCreate, MessageResponse, ThreadResponse

router = APIRouter(prefix="/messages", tags=["Messages"])
logger = logging.getLogger(__name__)

_producer = None


def _get_producer():
    global _producer
    if _producer is None:
        _producer = KafkaProducer()
    return _producer


@router.post("/", response_model=MessageResponse)
def send_message(
    msg_data: MessageCreate,
    sender_id: str = Depends(get_current_member),
    mongo_db: Database = Depends(get_mongo_db),
):
    if sender_id == msg_data.receiver_id:
        raise HTTPException(
            status_code=400, detail="Cannot send a message to yourself."
        )

    # Find or create a thread
    participants = sorted([sender_id, msg_data.receiver_id])
    threads_coll = mongo_db["threads"]

    thread = threads_coll.find_one({"participant_ids": participants})
    if not thread:
        thread_id = str(uuid.uuid4())
        threads_coll.insert_one({"_id": thread_id, "participant_ids": participants})
    else:
        thread_id = thread["_id"]

    message_id = str(uuid.uuid4())
    now = datetime.utcnow()

    msg_doc = {
        "_id": message_id,
        "thread_id": thread_id,
        "sender_id": sender_id,
        "receiver_id": msg_data.receiver_id,
        "text": msg_data.text,
        "timestamp": now.isoformat() + "Z",
    }

    mongo_db["messages"].insert_one(msg_doc)
    # Update thread recency so the thread list can be sorted
    threads_coll.update_one(
        {"_id": thread_id},
        {"$set": {"last_message_at": now}},
    )

    try:
        _get_producer().produce_event(
            topic="message.sent",
            event_type=EventType.MESSAGE_SENT,
            actor_id=sender_id,
            entity_type=EntityType.MESSAGE,
            entity_id=message_id,
            payload={
                "thread_id": thread_id,
                "sender_id": sender_id,
                "receiver_id": msg_data.receiver_id,
                "message_length": len(msg_data.text),
            },
        )
    except Exception as e:
        logger.error(f"Failed to publish message sent event: {e}")

    return MessageResponse(
        message_id=message_id,
        thread_id=thread_id,
        sender_id=sender_id,
        receiver_id=msg_data.receiver_id,
        text=msg_data.text,
        timestamp=now,
    )


@router.get("/threads", response_model=List[ThreadResponse])
def get_member_threads(
    member_id: str = Depends(get_current_member),
    mongo_db: Database = Depends(get_mongo_db),
):
    threads_coll = mongo_db["threads"]
    threads = list(
        threads_coll.find({"participant_ids": member_id}).sort("last_message_at", -1)
    )
    return [
        ThreadResponse(thread_id=str(t["_id"]), participant_ids=t["participant_ids"])
        for t in threads
    ]


@router.get("/threads/{thread_id}", response_model=List[MessageResponse])
def get_thread_messages(
    thread_id: str,
    member_id: str = Depends(get_current_member),
    mongo_db: Database = Depends(get_mongo_db),
):
    # Verify the thread exists and the member is part of it
    thread = mongo_db["threads"].find_one({"_id": thread_id})
    if not thread:
        raise HTTPException(status_code=404, detail="Thread not found.")

    if member_id not in thread["participant_ids"]:
        raise HTTPException(
            status_code=403, detail="Not authorized to view this thread."
        )

    messages = mongo_db["messages"].find({"thread_id": thread_id}).sort("timestamp", -1)

    return [
        MessageResponse(
            message_id=str(m["_id"]),
            thread_id=m["thread_id"],
            sender_id=m["sender_id"],
            receiver_id=m["receiver_id"],
            text=m["text"],
            # parse MongoDB stored ISO-format back to Python datetime if necessary, or pass directly
            timestamp=(
                datetime.fromisoformat(m["timestamp"].replace("Z", "+00:00"))
                if isinstance(m["timestamp"], str)
                else m["timestamp"]
            ),
        )
        for m in messages
    ]
