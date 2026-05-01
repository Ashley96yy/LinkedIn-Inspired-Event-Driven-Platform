import uuid
import logging
from typing import List
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from mysql.connector.connection import MySQLConnection

from ..auth import get_current_member

from shared.kafka.producer import KafkaProducer
from shared.events.event_types import EventType, EntityType
from shared.kafka.outbox import save_outbox_event

from ..db import get_mysql_conn
from ..schemas import (
    ConnectionRequestCreate,
    ConnectionRequestUpdate,
    ConnectionRequestResponse,
    ConnectionResponse,
)

router = APIRouter(prefix="/connections", tags=["Connections"])
logger = logging.getLogger(__name__)

_producer = None


def _get_producer():
    global _producer
    if _producer is None:
        _producer = KafkaProducer()
    return _producer


@router.post("/requests", response_model=ConnectionRequestResponse)
def create_connection_request(
    request_data: ConnectionRequestCreate,
    requester_id: str = Depends(get_current_member),
    mysql_conn: MySQLConnection = Depends(get_mysql_conn),
):
    if requester_id == request_data.receiver_id:
        raise HTTPException(
            status_code=400, detail="Cannot send connection request to yourself."
        )

    cursor = mysql_conn.cursor(dictionary=True)
    try:
        mysql_conn.start_transaction()
    except Exception as e:
        logger.warning(f"Transaction already in progress in create: {e}")

    # Check if a connection already exists
    member_a = min(requester_id, request_data.receiver_id)
    member_b = max(requester_id, request_data.receiver_id)
    cursor.execute(
        """
        SELECT connection_id FROM connections
        WHERE member_a_id = %s AND member_b_id = %s
    """,
        (member_a, member_b),
    )
    if cursor.fetchone():
        cursor.close()
        raise HTTPException(status_code=400, detail="Connection already exists.")

    # Check if a pending request already exists
    cursor.execute(
        """
        SELECT request_id FROM connection_requests 
        WHERE requester_id = %s AND receiver_id = %s AND status = 'pending'
    """,
        (requester_id, request_data.receiver_id),
    )
    if cursor.fetchone():
        cursor.close()
        raise HTTPException(status_code=400, detail="A pending request already exists.")

    request_id = str(uuid.uuid4())
    now = datetime.utcnow()

    try:

        # Check if there is already a pending request from receiver to requester
        cursor.execute(
            """
            SELECT request_id FROM connection_requests 
            WHERE requester_id = %s AND receiver_id = %s AND status = 'pending'
        """,
            (request_data.receiver_id, requester_id),
        )
        existing_reverse_req = cursor.fetchone()

        if existing_reverse_req:
            # Auto-accept the existing request
            reverse_req_id = existing_reverse_req["request_id"]
            logger.info(
                f"Auto-accepting mutual request {reverse_req_id} from {request_data.receiver_id} to {requester_id}"
            )

            cursor.execute(
                "UPDATE connection_requests SET status = 'accepted', updated_at = %s WHERE request_id = %s",
                (now, reverse_req_id),
            )

            member_a = min(requester_id, request_data.receiver_id)
            member_b = max(requester_id, request_data.receiver_id)
            connection_id = str(uuid.uuid4())
            cursor.execute(
                """
                INSERT INTO connections 
                (connection_id, member_a_id, member_b_id, created_at, updated_at) 
                VALUES (%s, %s, %s, %s, %s)
            """,
                (connection_id, member_a, member_b, now, now),
            )

            save_outbox_event(
                cursor=cursor,
                aggregate_type=EntityType.CONNECTION,
                aggregate_id=reverse_req_id,
                event_type=EventType.CONNECTION_ACCEPTED,
                payload={
                    "requester_id": request_data.receiver_id,
                    "receiver_id": requester_id,
                    "accepted_at": now.isoformat() + "Z",
                },
            )

            mysql_conn.commit()
            return ConnectionRequestResponse(
                request_id=reverse_req_id,
                requester_id=request_data.receiver_id,
                receiver_id=requester_id,
                status="accepted",
                message=request_data.message,
                created_at=now,
                updated_at=now,
            )

        # Normal request creation
        cursor.execute(
            """
            INSERT INTO connection_requests 
            (request_id, requester_id, receiver_id, status, message, created_at, updated_at) 
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
            (
                request_id,
                requester_id,
                request_data.receiver_id,
                "pending",
                request_data.message,
                now,
                now,
            ),
        )

        save_outbox_event(
            cursor=cursor,
            aggregate_type=EntityType.CONNECTION,
            aggregate_id=request_id,
            event_type=EventType.CONNECTION_REQUESTED,
            payload={
                "requester_id": requester_id,
                "receiver_id": request_data.receiver_id,
                "note": request_data.message,
            },
        )

        mysql_conn.commit()
    except Exception as e:
        mysql_conn.rollback()
        logger.error(f"Error inserting connection request: {e}")
        raise HTTPException(
            status_code=500, detail="Failed to create connection request."
        )
    finally:
        cursor.close()

    return ConnectionRequestResponse(
        request_id=request_id,
        requester_id=requester_id,
        receiver_id=request_data.receiver_id,
        status="pending",
        message=request_data.message,
        created_at=now,
        updated_at=now,
    )


@router.put("/requests/{request_id}", response_model=ConnectionRequestResponse)
def update_connection_request(
    request_id: str,
    update_data: ConnectionRequestUpdate,
    member_id: str = Depends(get_current_member),
    mysql_conn: MySQLConnection = Depends(get_mysql_conn),
):
    if update_data.status not in ["accepted", "rejected", "withdrawn"]:
        raise HTTPException(status_code=400, detail="Invalid status.")

    try:
        mysql_conn.start_transaction()
    except Exception as e:
        # If transaction already started, we continue
        logger.warning(f"Transaction already in progress: {e}")

    cursor = mysql_conn.cursor(dictionary=True)
    cursor.execute(
        """
        SELECT * FROM connection_requests WHERE request_id = %s FOR UPDATE
    """,
        (request_id,),
    )
    req = cursor.fetchone()

    if not req:
        cursor.close()
        mysql_conn.rollback()
        raise HTTPException(status_code=404, detail="Connection request not found.")

    if req["status"] != "pending":
        cursor.close()
        mysql_conn.rollback()
        raise HTTPException(
            status_code=400, detail=f"Request is already {req['status']}."
        )

    # Authorization checks
    if (
        update_data.status in ["accepted", "rejected"]
        and req["receiver_id"] != member_id
    ):
        cursor.close()
        raise HTTPException(
            status_code=403, detail="Not authorized to accept/reject this request."
        )
    if update_data.status == "withdrawn" and req["requester_id"] != member_id:
        cursor.close()
        raise HTTPException(
            status_code=403, detail="Not authorized to withdraw this request."
        )

    now = datetime.utcnow()

    try:
        cursor.execute(
            "UPDATE connection_requests SET status = %s, updated_at = %s WHERE request_id = %s",
            (update_data.status, now, request_id),
        )

        connection_id = None
        if update_data.status == "accepted":
            member_a = min(req["requester_id"], req["receiver_id"])
            member_b = max(req["requester_id"], req["receiver_id"])
            connection_id = str(uuid.uuid4())
            cursor.execute(
                """
                INSERT INTO connections 
                (connection_id, member_a_id, member_b_id, created_at, updated_at) 
                VALUES (%s, %s, %s, %s, %s)
            """,
                (connection_id, member_a, member_b, now, now),
            )

            save_outbox_event(
                cursor=cursor,
                aggregate_type=EntityType.CONNECTION,
                aggregate_id=request_id,
                event_type=EventType.CONNECTION_ACCEPTED,
                payload={
                    "requester_id": req["requester_id"],
                    "receiver_id": req["receiver_id"],
                    "accepted_at": now.isoformat() + "Z",
                },
            )

        mysql_conn.commit()
    except Exception as e:
        mysql_conn.rollback()
        logger.error(f"Error updating connection request: {e}")
        raise HTTPException(
            status_code=500, detail="Failed to update connection request."
        )
    finally:
        cursor.close()

    req["status"] = update_data.status
    req["updated_at"] = now
    return ConnectionRequestResponse(**req)


@router.get("/requests", response_model=List[ConnectionRequestResponse])
def list_connection_requests(
    member_id: str = Depends(get_current_member),
    mysql_conn: MySQLConnection = Depends(get_mysql_conn),
):
    cursor = mysql_conn.cursor(dictionary=True)
    cursor.execute(
        """
        SELECT * FROM connection_requests 
        WHERE (requester_id = %s OR receiver_id = %s) AND status = 'pending'
    """,
        (member_id, member_id),
    )
    requests = cursor.fetchall()
    cursor.close()
    return [ConnectionRequestResponse(**r) for r in requests]


@router.get("/", response_model=List[ConnectionResponse])
def list_connections(
    member_id: str = Depends(get_current_member),
    mysql_conn: MySQLConnection = Depends(get_mysql_conn),
):
    cursor = mysql_conn.cursor(dictionary=True)
    cursor.execute(
        """
        SELECT * FROM connections 
        WHERE member_a_id = %s OR member_b_id = %s
    """,
        (member_id, member_id),
    )
    connections = cursor.fetchall()
    cursor.close()
    return [ConnectionResponse(**c) for c in connections]


# Compatibility alias — some clients call /connections/list instead of /connections/
@router.get("/list", response_model=List[ConnectionResponse])
def list_connections_compat(
    member_id: str = Depends(get_current_member),
    mysql_conn: MySQLConnection = Depends(get_mysql_conn),
):
    return list_connections(member_id=member_id, mysql_conn=mysql_conn)
