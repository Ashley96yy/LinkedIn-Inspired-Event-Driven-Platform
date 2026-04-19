# JMeter Benchmark — POST /jobs/get (B vs B+S)

Benchmark comparing the Job Service endpoint `POST /jobs/get` with Redis
cache **off** (Baseline, B) vs Redis cache **on** (Baseline + Storage, B+S).

## Setup

- Endpoint: `POST /jobs/get`  (Job Service, port `8002`)
- Payload: `{"job_id": "<uuid>"}` — IDs drawn from `benchmarks/job_ids.csv` (100 real job UUIDs, recycled)
- Test plan: [benchmarks/jobs-get.jmx](../benchmarks/jobs-get.jmx)
- Load profile: **50 threads**, **5s ramp-up**, **60s duration**
- Cache-aside implementation: Disha's PR (`feature/redis-changes-member3`) — `cache_aside` wrapper around `get_job`, TTL from `CacheKey.job()`
- Environment: Windows 11, Docker Compose for MySQL/Redis/Kafka, FastAPI via uvicorn on localhost

## Scenarios

| Scenario | Redis | How it was run |
|---|---|---|
| **B** (Baseline) | **OFF** — `docker compose stop redis` | Cache-aside fails open, every request hits MySQL |
| **B+S** (Baseline + Storage) | **ON** — `docker compose up -d redis` + `redis-cli FLUSHDB` | Cold cache at start; warms up within seconds |

## Results

| Metric | B (Redis OFF) | B+S (Redis ON) | Improvement |
|---|---:|---:|---:|
| Requests completed | 1,150 | 22,499 | **19.6×** |
| Throughput (req/s) | 18.4 | 373.5 | **20.3×** |
| Avg latency (ms) | 2,550 | 127 | **20.1× lower** |
| Min latency (ms) | 2,042 | 75 | — |
| Max latency (ms) | 3,233 | 794 | — |
| Error rate | 0% | 0% | — |
| APDEX | 0.000 | 0.999 | frustrating → excellent |

Full HTML reports: [benchmarks/report-b/index.html](../benchmarks/report-b/index.html), [benchmarks/report-bs/index.html](../benchmarks/report-bs/index.html)

## Takeaways

- Redis cache-aside on `/jobs/get` delivers a **~20× throughput gain** and drops average latency from ~2.5s to ~127ms under 50 concurrent clients.
- Under the Baseline, the service saturates on MySQL reads — every one of the 50 workers queues behind DB round-trips, pushing average latency above 2s.
- With Redis on, the hot-key set (100 job IDs) fits trivially in cache, so after a brief warm-up nearly all reads are served from memory.
- APDEX moves from `0.000` (every request outside the acceptable threshold) to `0.999` (essentially all requests satisfy the target) — a clean validation of the cache layer.

## Reproduce

```bash
# 1. Infra up (MySQL + Kafka + Zookeeper + Redis)
docker compose up -d mysql kafka zookeeper redis

# 2. Job Service
python -m uvicorn services.job.main:app --host 0.0.0.0 --port 8002

# 3. Seed job_ids.csv (100 UUIDs from the jobs table)
docker compose exec mysql mysql -N -s -uroot -proot linkedin_distributed_systems \
  -e 'SELECT job_id FROM jobs LIMIT 100;' > benchmarks/job_ids.csv

# 4. Baseline run (Redis OFF)
docker compose stop redis
cd benchmarks
jmeter -n -t jobs-get.jmx -l results-b.jtl -e -o report-b

# 5. B+S run (Redis ON, cold cache)
docker compose up -d redis
docker compose exec redis redis-cli FLUSHDB
jmeter -n -t jobs-get.jmx -l results-bs.jtl -e -o report-bs
```
