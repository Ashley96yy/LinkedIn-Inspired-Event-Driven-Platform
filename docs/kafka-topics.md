# Kafka Topics

All topics use the shared JSON envelope defined in `shared/events/envelope.schema.json`.

| Topic | Producer | Consumer(s) | Description |
|---|---|---|---|
| `job.viewed` | UI / Analytics client | Analytics Service | Fired when a member views a job detail page; used for click tracking and funnel analytics. |
| `job.saved` | UI / Job Service | Analytics Service | Fired when a member saves a job posting; used for saves-per-day dashboard metric. |
| `application.submitted` | Application Service | Analytics Service, Agent Service | Fired after a successful application DB write; triggers funnel tracking and AI shortlisting. |
| `application.status.updated` | Application Service | Analytics Service, Notification Gateway | Fired when a recruiter changes application status; drives member notifications and dashboard. |
| `message.sent` | Messaging Service | Analytics Service, Notification Gateway | Fired after a message is persisted; triggers real-time delivery notification to recipient. |
| `connection.requested` | Connection Service | Analytics Service | Fired when a member sends a connection request; tracked for network growth analytics. |
| `connection.accepted` | Connection Service | Analytics Service | Fired when a connection request is accepted; updates connection graph metrics. |
| `ai.requests` | Agent Service | Hiring Assistant Agent | Carries recruiter-initiated AI task requests to the Hiring Assistant supervisor agent. |
| `ai.results` | Hiring Assistant Agent / AI skills | Agent Service, Notification Gateway | Carries intermediate and final AI task outputs; triggers WebSocket push to recruiter UI. |

## Notes

- All topics start with **1 partition**. `application.submitted` and `ai.requests` are candidates for increased partition count under load (high write volume + fan-out consumers).
- Consumer groups should be named by service: e.g., `analytics-service`, `agent-service`, `notification-gateway`.
- `trace_id` must remain constant across all events in a single end-to-end workflow.
