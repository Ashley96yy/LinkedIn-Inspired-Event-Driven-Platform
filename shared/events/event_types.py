# shared/events/event_types.py
# Single source of truth for all Kafka event_type and entity_type strings.
# Import these constants in every service — never hardcode the strings directly.
#
# Usage:
#   from shared.events.event_types import EventType, EntityType
#   producer.publish(topic="application.submitted", event_type=EventType.APPLICATION_SUBMITTED, ...)


class EventType:
    # Job events
    JOB_VIEWED = "job.viewed"
    JOB_SAVED = "job.saved"

    # Application events
    APPLICATION_SUBMITTED = "application.submitted"
    APPLICATION_STATUS_UPDATED = "application.status.updated"

    # Messaging events
    MESSAGE_SENT = "message.sent"

    # Profile events
    PROFILE_CREATED = "profile.created"
    PROFILE_UPDATED = "profile.updated"
    PROFILE_DELETED = "profile.deleted"
    PROFILE_VIEWED = "profile.viewed"

    # Connection events
    CONNECTION_REQUESTED = "connection.requested"
    CONNECTION_ACCEPTED = "connection.accepted"

    # AI events
    AI_REQUESTED = "ai.requested"
    AI_COMPLETED = "ai.completed"

    # Convenience: all valid values as a set (useful for validation)
    ALL = {
        JOB_VIEWED,
        JOB_SAVED,
        PROFILE_CREATED,
        PROFILE_UPDATED,
        PROFILE_DELETED,
        PROFILE_VIEWED,
        APPLICATION_SUBMITTED,
        APPLICATION_STATUS_UPDATED,
        MESSAGE_SENT,
        CONNECTION_REQUESTED,
        CONNECTION_ACCEPTED,
        AI_REQUESTED,
        AI_COMPLETED,
    }


class EntityType:
    JOB = "job"
    MEMBER = "member"
    APPLICATION = "application"
    MESSAGE = "message"
    THREAD = "thread"
    CONNECTION = "connection"
    AI_TASK = "ai_task"

    ALL = {JOB, MEMBER, APPLICATION, MESSAGE, THREAD, CONNECTION, AI_TASK}


# Kafka topic names — map from event_type to topic for producer convenience
TOPIC_FOR_EVENT = {
    EventType.JOB_VIEWED: "job.viewed",
    EventType.JOB_SAVED: "job.saved",
    EventType.PROFILE_CREATED: "profile.created",
    EventType.PROFILE_UPDATED: "profile.updated",
    EventType.PROFILE_DELETED: "profile.deleted",
    EventType.PROFILE_VIEWED: "profile.viewed",
    EventType.APPLICATION_SUBMITTED: "application.submitted",
    EventType.APPLICATION_STATUS_UPDATED: "application.status.updated",
    EventType.MESSAGE_SENT: "message.sent",
    EventType.CONNECTION_REQUESTED: "connection.requested",
    EventType.CONNECTION_ACCEPTED: "connection.accepted",
    EventType.AI_REQUESTED: "ai.requests",
    EventType.AI_COMPLETED: "ai.results",
}
