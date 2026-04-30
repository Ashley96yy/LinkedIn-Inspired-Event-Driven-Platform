# LinkedIn Distributed System

A production-grade, event-driven microservices platform built with FastAPI, MySQL, MongoDB, Redis, and Kafka.

## Architecture

```
                        ┌──────────────┐
                        │   Frontend   │  (React + Nginx)
                        └──────┬───────┘
                               │
                        ┌──────▼───────┐
                        │  API Gateway │  (Nginx, rate-limited)
                        └──────┬───────┘
          ┌────────────────────┼────────────────────┐
          ▼                    ▼                    ▼
   ┌─────────────┐    ┌──────────────┐    ┌──────────────┐
   │Profile Svc  │    │  Job Svc     │    │  AI Svc      │
   │ (FastAPI)   │    │ (FastAPI)    │    │ (FastAPI)    │
   └─────────────┘    └──────────────┘    └──────────────┘
          ▼                    ▼
   ┌─────────────┐    ┌──────────────┐
   │Application  │    │ Msg/Conn Svc │
   │    Svc      │    │  (FastAPI)   │
   └─────────────┘    └──────────────┘
           └──────────┬──────────────┘
                      ▼
               ┌─────────────┐       ┌───────┐       ┌────────┐
               │    Kafka    │──────▶│Workers│──────▶│  MySQL │
               └─────────────┘       └───────┘       │ MongoDB│
                      ▲                               │  Redis │
                      └───────────────────────────────┘
```

## Services

| Service | Port | Description |
|---|---|---|
| `profile_service` | 8001 | Member registration, auth, profile management |
| `job_service` | 8002 | Job CRUD, recruiter auth, analytics |
| `application_service` | 8003 | Job application submission & status |
| `message_connection_service` | 8004 | Messaging and connection requests |
| `ai_service` | 8005 | AI-powered candidate shortlisting |
| `gateway` | 80 | Nginx reverse proxy (API routing, rate limiting) |
| `frontend` | 3000 | React SPA served via Nginx |

## Quick Start

### Prerequisites
- Docker Desktop ≥ 24
- Docker Compose v2

### 1. Set environment variables
```bash
cp .env.example .env
# Edit .env and set:
#   SECRET_KEY=<your-random-secret>
#   MYSQL_ROOT_PASSWORD=<your-password>
```

### 2. Start the stack
```bash
docker compose up -d --build
```

### 3. Seed the database (first run only)
```bash
docker compose exec profile_service python -m db.seed.data_loader
```

### 4. Access the application
- **Frontend**: http://localhost
- **API Gateway**: http://localhost/api

## Development

### Run a specific service locally
```bash
# From repo root
uvicorn services.profile.main:app --reload --port 8001
```

### Run tests
```bash
pytest services/profile/tests/
pytest services/application/tests/
```

### Useful commands
```bash
# Tail all logs
docker compose logs -f

# Reset and reseed
docker compose down -v && docker compose up -d --build
```

## Environment Variables

| Variable | Required | Description |
|---|---|---|
| `SECRET_KEY` | ✅ | JWT signing key |
| `MYSQL_ROOT_PASSWORD` | ✅ | MySQL root password |
| `KAFKA_ENABLED` | Optional | Set `false` to disable Kafka (default: `true`) |
| `REDIS_HOST` | Optional | Redis hostname (default: `redis`) |
| `REDIS_PORT` | Optional | Redis port (default: `6379`) |

## Team

| Member | Service |
|---|---|
| Aswin | Message / Connection Service |
| Ashley | Application Service |
| Disha | Job Service / Analytics |
| Haritha | Frontend |
| Naveen | Infrastructure |
| Rahul | AI Service |
| Ruchika | AI Service |
