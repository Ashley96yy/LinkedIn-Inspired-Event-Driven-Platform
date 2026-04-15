# Redis Caching Strategy

**Owner:** Member 7 (Naveen) — Redis task deliverable

This document explains the caching layer design, which paths are
cached and why, the TTL strategy, and how cache invalidation ties
into the existing Kafka event infrastructure.

---

## 1. Architecture overview

```
┌────────────┐   cache hit    ┌───────┐
│  Service    │ ◄──────────── │ Redis │
│  (FastAPI)  │               └───────┘
│             │   cache miss         ▲
│  cache_aside│ ──► loader() ──►     │ cache_set
│             │   (MySQL/Mongo)      │
└────────────┘                       │
       │                             │
       │  write (create/update/delete)
       ▼                             │
┌────────────┐  event          ┌─────┴─────┐
│  Database   │ ──► Kafka ──► │  Consumer   │
│ (MySQL/Mongo)│              │ invalidates │
└────────────┘                │  cache key  │
                              └─────────────┘
```

All cache operations are **fail-open**: if Redis is unreachable, the
service falls back to the database transparently. A cache error is
never user-facing — it only results in higher DB load (as if the
cache didn't exist).

---

## 2. Shared library layout

```
shared/redis/
├── __init__.py    — package marker + import docstring
├── config.py      — REDIS_CONFIG from env vars + TTL table
├── client.py      — get_redis_client() — thread-safe connection pool
├── cache.py       — cache_get / cache_set / cache_delete /
│                    cache_invalidate_pattern / cache_aside
└── keys.py        — CacheKey class — centralized key schema
```

Services import from this package the same way they import from
`shared/kafka/`:

```python
from shared.redis.cache import cache_aside, cache_delete
from shared.redis.keys import CacheKey
from shared.redis.config import TTL
```

---

## 3. Hot paths and TTLs

"Hot path" = an endpoint that is read-heavy, latency-sensitive,
and where the underlying query is either expensive or repetitive.

| Hot path | Cache key | TTL | Why cache it |
|---|---|---|---|
| Get member profile | `profile:{member_id}` | 300 s | Called on every profile view. The underlying `SELECT * FROM members` is simple but very frequent. |
| Get job detail | `job:{job_id}` | 300 s | Called on every job view. Same rationale as profiles. |
| Get recruiter | `recruiter:{recruiter_id}` | 300 s | Fetched on every job detail page to show company info. |
| Job search results | `job_search:{param_hash}` | 60 s | Highest-volume read path. Same filter combos repeat heavily (e.g. "remote Python jobs"). Short TTL because new jobs should surface quickly. |
| Member search | `member_search:{param_hash}` | 60 s | Recruiter-facing candidate search. Similar pattern. |
| Member dashboard | `dashboard:member:{id}` | 120 s | Aggregates profile views from MongoDB + application breakdown from MySQL — cross-DB query, worth caching. |
| Recruiter dashboard | `dashboard:recruiter:{id}` | 120 s | Runs 5+ sub-queries (top jobs, low traction, city distribution, clicks, saves). Most expensive single endpoint. |
| Recruiter's job list | `recruiter_jobs:{id}` | 120 s | "My posted jobs" — queried on every recruiter dashboard load. |

### Search key hashing

Search endpoints have many optional filter params. Instead of
building long composite keys, we JSON-serialize the non-None params
(sorted by key), MD5-hash the result, and use the first 12 hex
characters as the cache key suffix. This keeps keys short while
being deterministic — same filters always produce the same key.

```python
CacheKey.job_search(keyword="python", location="NYC", limit=20)
# → "job_search:a1b2c3d4e5f6"
```

---

## 4. Cache-aside pattern

The primary read pattern is **cache-aside** (also called
read-through). `cache_aside()` encapsulates the full flow:

```python
def get_member(member_id: str):
    return cache_aside(
        key=CacheKey.profile(member_id),
        loader=lambda: db.get_member(member_id),  # only called on miss
        ttl=TTL["profile"],
    )
```

1. Check Redis for the key.
2. **Hit** → deserialize JSON, return immediately (no DB call).
3. **Miss** → call `loader()` (the actual DB query).
4. If the loader returns non-None, serialize to JSON and store in
   Redis with the configured TTL.
5. Return the result.

If Redis raises any error at step 1 or 4, we log a warning and
proceed with the loader — the request still succeeds, just slower.

---

## 5. Cache invalidation

Stale data is worse than no cache. The invalidation strategy has
two layers:

### 5a. Direct invalidation on writes

When a service performs a write (create/update/delete), it
invalidates the affected cache keys immediately:

| Write operation | Keys invalidated |
|---|---|
| `create_member` / `update_member` | `profile:{id}`, `dashboard:member:{id}`, `member_search:*` |
| `delete_member` | `profile:{id}`, `dashboard:member:{id}`, `member_search:*` |
| `create_job` / `update_job` / `close_job` | `job:{id}`, `recruiter_jobs:{recruiter_id}`, `job_search:*` |
| `submit_application` | `dashboard:member:{member_id}`, `dashboard:recruiter:{recruiter_id}` |
| `accept_connection` | `dashboard:member:{a}`, `dashboard:member:{b}` |

Pattern-based invalidation (`job_search:*`) uses `SCAN` + `DELETE`
in batches of 100 — it never blocks Redis the way `KEYS *` would.

### 5b. Kafka-driven invalidation (cross-service)

When Service A writes data that Service B has cached, the Kafka
event is the signal. The consumer in Service B listens for the
event and invalidates its local cache keys:

```
application.submitted  →  consumer invalidates dashboard:member:{id}
connection.accepted    →  consumer invalidates dashboard:member:{a}, dashboard:member:{b}
job.viewed             →  (no invalidation — view count is eventually consistent)
```

This ties the cache layer into the existing Kafka infrastructure
without coupling services to each other directly.

---

## 6. Configuration

Every Redis setting is overridable via environment variable (or
`.env` file if `python-dotenv` is installed). See
[.env.example](../.env.example) for the full list.

| Variable | Default | Purpose |
|---|---|---|
| `REDIS_HOST` | `127.0.0.1` | |
| `REDIS_PORT` | `6380` | Maps to container port 6379 via docker-compose |
| `REDIS_DB` | `0` | Redis database index |
| `REDIS_PASSWORD` | *(none)* | Set if your Redis instance requires auth |
| `REDIS_DEFAULT_TTL` | `300` | Fallback TTL when no per-entity TTL is specified |

---

## 7. Why we chose these defaults

- **5-minute entity TTLs** balance freshness against DB load. A
  profile that's stale by up to 5 minutes is acceptable in a
  LinkedIn-style product — the user who just edited their profile
  sees fresh data because the write handler invalidates the cache
  immediately. Other viewers see a slightly stale version that's
  harmless.
- **1-minute search TTLs** keep search results reasonably current
  while still absorbing the thundering-herd effect of popular
  filter combos.
- **2-minute dashboard TTLs** are a pragmatic choice for aggregation
  queries that touch multiple tables and MongoDB — the recruiter
  dashboard runs 5+ queries, so caching even for 2 minutes
  dramatically reduces load.
- **Fail-open everywhere** because the system must work without
  Redis (it's a performance optimization, not a correctness
  requirement). If Redis goes down, latency increases but no
  request fails.
