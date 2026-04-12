# Data Seeder

**Owner:** Member 1 (Rahul) — authored the loader
**Integrated + bug-fixed by:** Member 7 (Naveen) as part of Task 3/4

This directory contains `data_loader.py`, a one-shot script that
populates MySQL and MongoDB with ≥10,000 rows per major table using
real-world public datasets from Kaggle. It is used to exercise the
schema with realistic data before any service code is wired up.

---

## What it loads

| Target | Collection / Table | Rows seeded | Source |
|---|---|---|---|
| MySQL | `recruiters` | ~24k | `postings.csv` (unique `company_name`) |
| MySQL | `jobs` | 10k | `postings.csv` |
| MySQL | `members` | 10k | `Resume.csv` + Faker |
| MySQL | `applications` | 10k | generated (members × jobs) |
| MySQL | `connection_requests` | 5k | generated (members × members) |
| MySQL | `connections` | ~3.5k | accepted subset of requests |
| MongoDB | `threads` | 2k | generated |
| MongoDB | `messages` | 10k | generated (within threads) |
| MongoDB | `events` | 20k | generated (Kafka envelope shape) |
| MongoDB | `resume_texts` | 10k | `Resume.csv` |
| MongoDB | `ai_task_traces` | ~75 | generated |

All rows carry synthetic-but-plausible IDs, timestamps, and FK links
so the data satisfies every constraint in
[db/mysql/schema.sql](../mysql/schema.sql) and
[db/mysql/alter_schema.sql](../mysql/alter_schema.sql).

---

## Prerequisites

1. **Docker stack running.** From the repo root:
   ```bash
   docker compose up -d
   docker compose ps   # mysql + mongodb must be "healthy"
   ```

2. **Schema + alter applied.** `schema.sql` and `indexes.sql` run
   automatically on first container start (via the
   `/docker-entrypoint-initdb.d/` mounts in
   [docker-compose.yml](../../docker-compose.yml)). `alter_schema.sql`
   is **not** auto-mounted — run it manually once:
   ```bash
   docker exec -i mysql mysql -u root -proot linkedin_distributed_systems \
     < db/mysql/alter_schema.sql
   ```

3. **Python 3.10+ and dependencies:**
   ```bash
   pip install -r requirements.txt
   ```
   The loader needs `pandas`, `mysql-connector-python`, `pymongo`, `faker`,
   and `python-dotenv` — all pinned in [requirements.txt](../../requirements.txt).
   `python-dotenv` is technically optional (the script degrades gracefully
   without it), but installing it means the loader auto-reads `.env` the
   same way Docker Compose does.

4. **Kaggle CSVs downloaded into `db/seed/data/`** (gitignored —
   do not commit). From Kaggle:
   - [`arshkon/linkedin-job-postings`](https://www.kaggle.com/datasets/arshkon/linkedin-job-postings)
     → extract `postings.csv` and `job_skills.csv`
   - [`snehaanbhawal/resume-dataset`](https://www.kaggle.com/datasets/snehaanbhawal/resume-dataset)
     → extract `Resume.csv`

   Final layout:
   ```
   db/seed/data/
     ├── postings.csv     (~493 MB)
     ├── job_skills.csv   (~3 MB)
     └── Resume.csv       (~54 MB)
   ```

---

## Configuration

Every database connection parameter is read from the environment, so you
never need to edit [data_loader.py](data_loader.py) to point it at a
different host, port, database, or credential. The precedence is:

1. **Shell environment variables** (highest) — `MYSQL_HOST=... python db/seed/data_loader.py`
2. **Repo-root `.env` file** — auto-loaded via `python-dotenv` on startup
3. **Hardcoded defaults** in the script (lowest) — match the
   [docker-compose.yml](../../docker-compose.yml) local setup

Supported variables (all optional, all have sensible defaults):

| Variable | Default | Purpose |
|---|---|---|
| `MYSQL_HOST` | `127.0.0.1` | Host running MySQL. Use `mysql` if the seeder runs inside the compose network, `127.0.0.1` when running from the host machine. |
| `MYSQL_PORT` | `3306` | |
| `MYSQL_USER` | `root` | |
| `MYSQL_ROOT_PASSWORD` | `root` | Same variable Docker Compose reads. `MYSQL_PASSWORD` is also honored as a fallback for backwards compatibility. |
| `MYSQL_DATABASE` | `linkedin_distributed_systems` | |
| `MONGO_HOST` | `localhost` | |
| `MONGO_PORT` | `27017` | |
| `MONGO_DATABASE` | `linkedin_distributed_systems` | `MONGO_DB` is also honored as a fallback. |
| `MONGO_URI` | *(derived from `MONGO_HOST` + `MONGO_PORT`)* | Set this directly to override host/port composition — useful for auth, replica sets, or remote clusters. |
| `SEED_DATA_DIR` | `db/seed/data` | Where to look for the Kaggle CSVs. |
| `SEED_BATCH_SIZE` | `500` | Rows per `executemany` batch. |

**Typical local workflow** — just copy the example and run:

```bash
cp .env.example .env    # edit if you need non-default ports
python db/seed/data_loader.py
```

When the loader starts it prints the resolved config so you can verify
what it's actually connecting to (password is not logged):

```
Connecting to databases...
  MySQL:   root@127.0.0.1:3306/linkedin_distributed_systems
  MongoDB: mongodb://localhost:27017 → linkedin_distributed_systems
```

---

## Running the loader

From the repo root:

```bash
python db/seed/data_loader.py
```

The script is idempotent on a clean DB but **not** on a dirty one —
if you have already seeded and want to re-run, wipe the volumes first:

```bash
docker compose down -v
docker compose up -d
# wait for healthchecks to go green
docker exec -i mysql mysql -u root -proot linkedin_distributed_systems \
  < db/mysql/alter_schema.sql
python db/seed/data_loader.py
```

Each step prints its row count. A successful run looks like:

```
[1/7] recruiters   ... ✓ 24472 rows
[2/7] jobs         ... ✓ 10000 rows
[3/7] members      ... ✓ 10000 rows
[4/7] applications ... ✓ 10000 rows
[5/7] connections  ... ✓ 5000 requests / 3516 accepted
[6/7] mongo chat   ... ✓ 2000 threads / 10000 messages
[7/7] mongo events ... ✓ 20000 events / 10000 resume_texts / 75 traces
```

---

## Verification queries

After running the loader, sanity-check with:

```bash
# MySQL row counts
docker exec -i mysql mysql -u root -proot linkedin_distributed_systems -e "
  SELECT 'members' t, COUNT(*) n FROM members UNION
  SELECT 'recruiters', COUNT(*) FROM recruiters UNION
  SELECT 'jobs', COUNT(*) FROM jobs UNION
  SELECT 'applications', COUNT(*) FROM applications UNION
  SELECT 'connection_requests', COUNT(*) FROM connection_requests UNION
  SELECT 'connections', COUNT(*) FROM connections;"

# Critical: applications.status must use the new enum values
docker exec -i mysql mysql -u root -proot linkedin_distributed_systems -e "
  SELECT status, COUNT(*) FROM applications GROUP BY status;"

# Critical: jobs.work_mode must have 3 distinct values, not 100% onsite
docker exec -i mysql mysql -u root -proot linkedin_distributed_systems -e "
  SELECT work_mode, COUNT(*) FROM jobs GROUP BY work_mode;"

# MongoDB collection sizes
docker exec -i mongodb mongosh linkedin_ds --quiet --eval "
  ['events','messages','threads','resume_texts','ai_task_traces']
    .forEach(c => print(c, db[c].countDocuments()))"
```

---

## Bugs fixed vs the original `dist.zip`

The loader + alter bundle Rahul shipped in `dist.zip` had four issues
that were fixed before landing on this branch. Keeping a record here
so future regressions are easy to spot:

1. **MariaDB syntax in `alter_schema.sql`.** `ADD COLUMN IF NOT EXISTS`
   is MariaDB-only; MySQL 8 rejects it. Stripped `IF NOT EXISTS` from
   all `ADD COLUMN` / `CREATE INDEX` statements. Script is now a
   one-shot — re-run requires `docker compose down -v`.

2. **`work_mode` always resolved to `onsite`.** The loader was reading
   `postings.csv::work_type`, but that column actually holds
   employment types (`FULL_TIME`, `CONTRACT`, …), not work modes.
   Combined with an underscore-vs-hyphen mismatch in the lookup map,
   100 % of jobs ended up `onsite`. Fixed by deriving `work_mode` from
   the `remote_allowed` column instead (`1` → `remote`/`hybrid` split,
   else `onsite`).

3. **`Resume.csv` column names.** Pandas' `row.get()` is
   case-sensitive. Loader used `row.get("category")` /
   `row.get("resume_str")`, but the real columns are `Category` /
   `Resume_str`. Every member was getting the default headline
   `"Professional"` and an empty `resume_text`. Fixed.

4. **Missing `applications.idempotency_key` column.** Loader inserts
   into `applications(idempotency_key, …)`, but neither `schema.sql`
   nor the original `alter_schema.sql` defined the column. Added
   `idempotency_key VARCHAR(255) NULL` + `UNIQUE KEY
   uq_applications_idempotency_key` to the applications ALTER.
