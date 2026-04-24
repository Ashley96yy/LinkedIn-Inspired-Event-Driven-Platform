# LinkedIn Distributed System — Deployment Guide

## Architecture

```
                    ┌─────────────────────────────────────────────┐
                    │          nginx Gateway :8000                  │
                    │  Routes traffic to backend service replicas   │
                    └──────┬──────┬──────┬──────┬──────┬──────────┘
                           │      │      │      │      │
              ┌────────────┘      │      │      │      └────────────┐
              │                   │      │      │                    │
     Profile (x2)        Job (x3) │  App (x3)  │  Messaging (x1)  AI (x1)
     :8001               :8002    │   :8003     │  :8004           :8005
                                  │             │
                        App Worker (x2)    AI Worker (x1)
                        (Kafka consumer)   (Kafka consumer)
```

## Prerequisites

- Docker Desktop running
- All infra containers running (mysql, mongodb, redis, kafka, zookeeper)

---

## Step 1: Start Infra (if not already running)

```bash
docker-compose up -d
```

Verify all infra is up:
```bash
docker-compose ps
```

Expected: mysql, mongodb, redis, kafka, zookeeper all `running`.

---

## Step 2: Build All Service Images

From the project root:

```bash
docker-compose -f docker-compose.services.yml build
```

This builds:
- gateway (nginx)
- profile_service
- job_service
- application_service
- messaging_service
- ai_service
- application_worker
- ai_worker

First build takes ~5 minutes (downloading Python base images + spaCy model).
Subsequent builds are cached and much faster.

---

## Step 3: Start All Services

```bash
docker-compose -f docker-compose.services.yml up -d
```

Check all containers are running:
```bash
docker-compose -f docker-compose.services.yml ps
```

Expected output:
```
NAME                                    STATUS
linkedin-gateway-1                      running
linkedin-profile_service-1              running
linkedin-profile_service-2              running
linkedin-job_service-1                  running
linkedin-job_service-2                  running
linkedin-job_service-3                  running
linkedin-application_service-1          running
linkedin-application_service-2          running
linkedin-application_service-3          running
linkedin-messaging_service-1            running
linkedin-ai_service-1                   running
linkedin-application_worker-1           running
linkedin-application_worker-2           running
linkedin-ai_worker-1                    running
```

---

## Step 4: Verify Gateway is Routing

```bash
curl http://localhost:8000/health
# Expected: gateway ok

curl -X POST http://localhost:8000/jobs/search \
  -H "Content-Type: application/json" \
  -d '{"keyword": "engineer", "limit": 5}'
# Expected: JSON array of job results

curl -X POST http://localhost:8000/members/login \
  -H "Content-Type: application/json" \
  -d '{"email": "testmember@test.com", "password": "testpass123"}'
# Expected: JWT token
```

---

## Step 5: Verify Load Balancing

Hit the same endpoint multiple times and check which container responds:

```bash
for i in {1..6}; do
  curl -s http://localhost:8000/health -o /dev/null -w "%{http_code}\n"
done
```

Check logs to see requests distributed across replicas:
```bash
docker-compose -f docker-compose.services.yml logs job_service | grep "GET\|POST" | tail -20
```

---

## Scaling (Adjust Replicas)

Scale up job service to 5 replicas for heavy benchmark:
```bash
docker-compose -f docker-compose.services.yml up -d --scale job_service=5
```

Scale back down:
```bash
docker-compose -f docker-compose.services.yml up -d --scale job_service=3
```

---

## Stopping Services

Stop only app services (keeps infra running):
```bash
docker-compose -f docker-compose.services.yml down
```

Stop everything including infra:
```bash
docker-compose down
docker-compose -f docker-compose.services.yml down
```

---

## Benchmark Scenarios (JMeter)

Point JMeter to `http://localhost:8000` for all scenarios.

### Scenario A: Job Search + Job Detail View
- `POST http://localhost:8000/jobs/search` with `{"keyword": "engineer"}`
- `POST http://localhost:8000/jobs/get` with `{"job_id": "<uuid>"}`

### Scenario B: Application Submit
- `POST http://localhost:8000/applications/submit` with full application body

### B vs B+S vs B+S+K vs B+S+K+O Comparison

| Config | How to Run | Description |
|--------|-----------|-------------|
| **B** | Single service, Redis disabled, Kafka async off | Baseline |
| **B+S** | Single service + Redis enabled | SQL caching |
| **B+S+K** | Single service + Redis + Kafka async | Add async writes |
| **B+S+K+O** | `--scale job_service=3 --scale application_service=3` | Full optimization |

---

## Service URLs (via Gateway)

All traffic goes through `localhost:8000`:

| Service | Gateway Path | Direct Port |
|---------|-------------|-------------|
| Profile | `/members/*`, `/analytics/member/*` | 8001 |
| Job | `/jobs/*`, `/recruiters/*`, `/analytics/jobs/*` | 8002 |
| Application | `/applications/*` | 8003 |
| Messaging | `/threads/*`, `/messages/*`, `/connections/*` | 8004 |
| AI | `/ai/*` | 8005 |
| Gateway health | `/health` | 8000 |

---

## Logs

View logs for a specific service:
```bash
docker-compose -f docker-compose.services.yml logs -f job_service
docker-compose -f docker-compose.services.yml logs -f gateway
docker-compose -f docker-compose.services.yml logs -f application_worker
```

---

## Troubleshooting

**Services can't connect to MySQL/Redis/Kafka:**
- Make sure infra is running: `docker-compose ps`
- Both compose files must use the same Docker network (`linkedin_net`)
- Check network: `docker network ls | grep linkedin`

**Gateway returns 502 Bad Gateway:**
- Service is not healthy yet (still starting up)
- Wait 30 seconds and retry
- Check service logs: `docker-compose -f docker-compose.services.yml logs <service_name>`

**Build fails (spaCy model download):**
- Needs internet access during build
- If behind proxy, set `HTTP_PROXY` env var before building

**Port 8000 already in use:**
- Stop any process on 8000: `lsof -ti:8000 | xargs kill -9`
- Or change gateway port in docker-compose.services.yml

---

## AWS Deployment Notes

This setup translates directly to AWS ECS:

- Each service Dockerfile → ECS Task Definition
- `deploy.replicas` → ECS Service `desiredCount`
- nginx gateway → AWS Application Load Balancer (ALB) with target groups per service
- Docker network → AWS VPC with private subnets
- Environment variables → AWS Secrets Manager / Parameter Store

See `deployment/aws/README.md` for ECS deployment steps.
