"""
Database access layer for the Job Service.
MySQL for job CRUD; MongoDB for analytics (views, saves from Kafka event log).
"""

import json
import logging
import os
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from mysql.connector import IntegrityError
from mysql.connector import pooling
from passlib.context import CryptContext
from pymongo import MongoClient

from shared.kafka.config import MONGO_DB, MONGO_URI, MYSQL_CONFIG
from shared.kafka.outbox import save_outbox_event

logger = logging.getLogger(__name__)

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
_pool = pooling.MySQLConnectionPool(
    pool_name="job_service_pool",
    pool_size=int(os.environ.get("MYSQL_POOL_SIZE", "20")),
    pool_reset_session=False,
    **MYSQL_CONFIG,
)

_mongo_client: Optional[MongoClient] = None


def _get_mongo_db():
    global _mongo_client
    if _mongo_client is None:
        _mongo_client = MongoClient(MONGO_URI)
    return _mongo_client[MONGO_DB]


def _get_conn():
    return _pool.get_connection()


def get_connection():
    return _get_conn()


def enqueue_outbox_event(
    aggregate_type: str,
    aggregate_id: str,
    event_type: str,
    payload: dict,
) -> None:
    conn = get_connection()
    try:
        cursor = conn.cursor()
        save_outbox_event(
            cursor=cursor,
            aggregate_type=aggregate_type,
            aggregate_id=aggregate_id,
            event_type=event_type,
            payload=payload,
        )
        conn.commit()
        cursor.close()
    finally:
        conn.close()


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def _row_to_dict(row: tuple, cursor) -> dict:
    columns = [desc[0] for desc in cursor.description]
    d = dict(zip(columns, row))
    if "skills_required" in d and isinstance(d["skills_required"], str):
        try:
            d["skills_required"] = json.loads(d["skills_required"])
        except (json.JSONDecodeError, TypeError):
            d["skills_required"] = []
    for col in ("posted_at", "created_at", "updated_at"):
        if col in d and d[col] is not None:
            d[col] = str(d[col])
    for col in ("salary_min", "salary_max"):
        if col in d and d[col] is not None:
            d[col] = float(d[col])
    return d


# ---------------------------------------------------------------------------
# Recruiter helpers
# ---------------------------------------------------------------------------


def get_recruiter_by_email(email: str) -> Optional[dict]:
    """
    Look up a recruiter by email address — used by the login endpoint.
    Returns a dict that includes password_hash so the caller can verify
    the credential. Returns None if no recruiter with that email exists.
    """
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT recruiter_id, email, password_hash, company_name, first_name, last_name, role "
            "FROM recruiters WHERE email = %s",
            (email,),
        )
        row = cursor.fetchone()
        if row is None:
            return None
        cols = [d[0] for d in cursor.description]
        return dict(zip(cols, row))
    finally:
        conn.close()


def get_recruiter(recruiter_id: str) -> Optional[dict]:
    """
    Fetch a single recruiter by primary key.
    Returns a dict with profile fields (no password_hash) or None if not found.
    """
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT recruiter_id, email, company_name, company_website, "
            "company_industry, company_size, first_name, last_name, phone, role "
            "FROM recruiters WHERE recruiter_id = %s",
            (recruiter_id,),
        )
        row = cursor.fetchone()
        if row is None:
            return None
        cols = [d[0] for d in cursor.description]
        return dict(zip(cols, row))
    finally:
        conn.close()


def create_recruiter(data: dict) -> dict:
    """
    Insert a new recruiter account into the `recruiters` table.

    Hashes the plaintext password before storing. Populates all optional
    company fields (website, industry, size) when provided. The `role`
    column is always set to 'recruiter'.

    Returns the newly created recruiter dict (via get_recruiter — no password_hash).
    Raises ValueError if the email is already registered (duplicate key).
    """
    recruiter_id = str(uuid.uuid4())
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO recruiters
            (recruiter_id, email, password_hash,
             first_name, last_name, phone,
             company_name, company_website,
             company_industry, company_size, role)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                recruiter_id,
                data["email"],
                pwd_context.hash(data["password"]),
                data["first_name"],
                data["last_name"],
                data.get("phone"),
                data["company_name"],
                data.get("company_website"),
                data.get("company_industry"),
                data.get("company_size"),
                "recruiter",
            ),
        )
        conn.commit()
    except IntegrityError as e:
        conn.rollback()
        raise ValueError(f"Email '{data['email']}' already exists") from e
    finally:
        conn.close()

    recruiter = get_recruiter(recruiter_id)
    if recruiter is not None:
        return recruiter

    # Defensive fallback: on transient pooled-connection read anomalies,
    # return the created recruiter shape from the request payload.
    return {
        "recruiter_id": recruiter_id,
        "email": data["email"],
        "company_name": data["company_name"],
        "company_website": data.get("company_website"),
        "company_industry": data.get("company_industry"),
        "company_size": data.get("company_size"),
        "first_name": data["first_name"],
        "last_name": data["last_name"],
        "phone": data.get("phone"),
        "role": "recruiter",
    }


# ---------------------------------------------------------------------------
# Job CRUD
# ---------------------------------------------------------------------------


def create_job(recruiter_id: str, data: dict) -> dict:
    """
    Insert a new job posting.
    Returns the created job dict.
    Raises ValueError if employment_type or work_mode is invalid.
    """
    job_id = str(uuid.uuid4())
    conn = get_connection()
    try:
        # Resolve company_id from recruiter record
        cursor = conn.cursor()
        cursor.execute(
            "SELECT company_id FROM recruiters WHERE recruiter_id = %s", (recruiter_id,)
        )
        row = cursor.fetchone()
        company_id = row[0] if row else None

        skills_json = (
            json.dumps(data.get("skills_required"))
            if data.get("skills_required")
            else None
        )

        cursor.execute(
            """
            INSERT INTO jobs (
                job_id, company_id, recruiter_id,
                title, description, seniority_level,
                employment_type, location, work_mode,
                industry, skills_required,
                salary_min, salary_max, salary_currency,
                status, posted_at
            ) VALUES (
                %s, %s, %s,
                %s, %s, %s,
                %s, %s, %s,
                %s, %s,
                %s, %s, %s,
                'open', NOW()
            )
            """,
            (
                job_id,
                company_id,
                recruiter_id,
                data["title"],
                data["description"],
                data.get("seniority_level"),
                data.get("employment_type", "full_time"),
                data["location"],
                data.get("work_mode"),
                data.get("industry"),
                skills_json,
                data.get("salary_min"),
                data.get("salary_max"),
                data.get("salary_currency", "USD"),
            ),
        )
        conn.commit()
    except IntegrityError as e:
        conn.rollback()
        raise ValueError(f"Failed to create job: {e}") from e
    finally:
        conn.close()

    return get_job(job_id)


def get_job(job_id: str) -> Optional[dict]:
    """
    Fetch a single job by primary key.
    Returns the full job dict (all columns) or None if not found.
    """
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM jobs WHERE job_id = %s", (job_id,))
        row = cursor.fetchone()
        return None if row is None else _row_to_dict(row, cursor)
    finally:
        conn.close()


def update_job(job_id: str, recruiter_id: str, updates: dict) -> Optional[dict]:
    """
    Update allowed fields on a job the recruiter owns.
    Returns updated job or None if not found / not owned.
    Raises ValueError on duplicate / integrity errors.
    """
    # Remove non-updatable keys
    updates.pop("job_id", None)
    updates.pop("recruiter_id", None)
    updates.pop("company_id", None)

    allowed_columns = {
        "title",
        "description",
        "seniority_level",
        "employment_type",
        "location",
        "work_mode",
        "industry",
        "skills_required",
        "salary_min",
        "salary_max",
        "salary_currency",
        "status",
    }
    fields = {
        k: v for k, v in updates.items() if v is not None and k in allowed_columns
    }
    if not fields:
        return get_job(job_id)

    if "skills_required" in fields:
        fields["skills_required"] = json.dumps(fields["skills_required"])

    set_clause = ", ".join(f"{k} = %s" for k in fields)
    values = list(fields.values()) + [job_id, recruiter_id]

    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            f"UPDATE jobs SET {set_clause} WHERE job_id = %s AND recruiter_id = %s",
            values,
        )
        if cursor.rowcount == 0:
            conn.rollback()
            return None
        conn.commit()
    except IntegrityError as e:
        conn.rollback()
        raise ValueError(str(e)) from e
    finally:
        conn.close()

    return get_job(job_id)


def close_job(job_id: str, recruiter_id: str) -> Optional[dict]:
    """
    Transition job status from open → closed.
    Returns updated job or None if not found / not owned.
    """
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE jobs SET status = 'closed' "
            "WHERE job_id = %s AND recruiter_id = %s AND status = 'open'",
            (job_id, recruiter_id),
        )
        if cursor.rowcount == 0:
            conn.rollback()
            return None
        conn.commit()
    finally:
        conn.close()

    return get_job(job_id)


def search_jobs(
    keyword: Optional[str] = None,
    location: Optional[str] = None,
    employment_type: Optional[str] = None,
    industry: Optional[str] = None,
    work_mode: Optional[str] = None,
    seniority_level: Optional[str] = None,
    salary_min: Optional[float] = None,
    salary_max: Optional[float] = None,
    limit: int = 20,
    offset: int = 0,
) -> List[dict]:
    conditions: List[str] = ["status = 'open'"]
    params: List[Any] = []

    if keyword:
        conditions.append("(title LIKE %s OR description LIKE %s OR industry LIKE %s)")
        kw = f"%{keyword}%"
        params.extend([kw, kw, kw])

    if location:
        conditions.append("location LIKE %s")
        params.append(f"%{location}%")

    if employment_type:
        conditions.append("employment_type = %s")
        params.append(employment_type)

    if industry:
        conditions.append("industry LIKE %s")
        params.append(f"%{industry}%")

    if work_mode:
        conditions.append("work_mode = %s")
        params.append(work_mode)

    if seniority_level:
        conditions.append("seniority_level = %s")
        params.append(seniority_level)

    if salary_min is not None:
        conditions.append("(salary_max IS NULL OR salary_max >= %s)")
        params.append(salary_min)

    if salary_max is not None:
        conditions.append("(salary_min IS NULL OR salary_min <= %s)")
        params.append(salary_max)

    where = "WHERE " + " AND ".join(conditions)
    params.extend([limit, offset])

    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            f"SELECT * FROM jobs {where} ORDER BY posted_at DESC LIMIT %s OFFSET %s",
            params,
        )
        rows = cursor.fetchall()
        return [_row_to_dict(r, cursor) for r in rows]
    finally:
        conn.close()


def get_jobs_by_recruiter(
    recruiter_id: str, limit: int = 20, offset: int = 0
) -> List[dict]:
    """
    Return all jobs (any status) posted by the given recruiter,
    sorted newest-first. Supports pagination via limit/offset.
    Uses a live COUNT from the applications table instead of the cached
    applicants_count column so the tile and job card always show the real number.
    """
    conn = get_connection()
    try:
        cursor = conn.cursor()
        # Fetch jobs first, then get live applicants counts in one query.
        cursor.execute(
            "SELECT * FROM jobs WHERE recruiter_id = %s "
            "ORDER BY posted_at DESC LIMIT %s OFFSET %s",
            (recruiter_id, limit, offset),
        )
        rows = cursor.fetchall()
        jobs = [_row_to_dict(r, cursor) for r in rows]

        if jobs:
            # Overwrite applicants_count with live COUNT from applications table
            # so the recruiter dashboard always shows the real number.
            job_ids = [j["job_id"] for j in jobs]
            placeholders = ", ".join(["%s"] * len(job_ids))
            cursor.execute(
                f"SELECT job_id, COUNT(*) AS cnt FROM applications "
                f"WHERE job_id IN ({placeholders}) GROUP BY job_id",
                job_ids,
            )
            counts = {r[0]: r[1] for r in cursor.fetchall()}
            for j in jobs:
                j["applicants_count"] = counts.get(j["job_id"], 0)

        return jobs
    finally:
        conn.close()


def increment_job_views(job_id: str) -> None:
    """Fire-and-forget view count bump. Silently ignores failures."""
    try:
        conn = get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE jobs SET views_count = views_count + 1 WHERE job_id = %s",
                (job_id,),
            )
            conn.commit()
        finally:
            conn.close()
    except Exception as e:
        logger.warning("increment_job_views failed for job_id=%s: %s", job_id, e)


def save_job_for_member(member_id: str, job_id: str) -> bool:
    """
    Atomically record a job save in MongoDB using upsert.
    Returns True if newly saved, False if already saved.
    """
    mongo_db = _get_mongo_db()

    result = mongo_db.saved_jobs.update_one(
        {"member_id": member_id, "job_id": job_id},
        {
            "$setOnInsert": {
                "member_id": member_id,
                "job_id": job_id,
                "saved_at": datetime.now(timezone.utc),
            }
        },
        upsert=True,
    )
    return result.upserted_id is not None


def get_saved_jobs_for_member(member_id: str) -> list:
    """
    Return all saved jobs for a member, most recent first.
    """
    mongo_db = _get_mongo_db()
    saved = list(
        mongo_db.saved_jobs.find({"member_id": member_id}, {"_id": 0}).sort(
            "saved_at", -1
        )
    )
    job_ids = [s["job_id"] for s in saved]
    if not job_ids:
        return []

    # Hydrate with real job data from MySQL
    conn = get_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        placeholders = ", ".join(["%s"] * len(job_ids))
        cursor.execute(
            f"SELECT * FROM jobs WHERE job_id IN ({placeholders})",
            tuple(job_ids),
        )
        jobs_by_id = {row["job_id"]: row for row in cursor.fetchall()}
    finally:
        conn.close()

    # Return in saved order (most recent first)
    return [jobs_by_id[jid] for jid in job_ids if jid in jobs_by_id]


def log_event(
    event_type: str,
    actor_id: str,
    entity: dict,
    payload: dict,
    trace_id: Optional[str] = None,
) -> None:
    """Insert a benchmark-compatible event document into MongoDB."""
    mongo_db = _get_mongo_db()
    mongo_db.events.insert_one(
        {
            "event_type": event_type,
            "actor": {"actor_id": actor_id},
            "entity": entity,
            "payload": payload,
            "trace_id": trace_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    )


# ---------------------------------------------------------------------------
# Analytics helpers
# ---------------------------------------------------------------------------


def _since(days: int) -> datetime:
    return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()


def get_top_jobs_by_applications(
    recruiter_id: str, limit: int = 10, window_days: int = 30
) -> List[Dict[str, Any]]:
    """Top N jobs owned by recruiter ranked by application count in window."""
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT j.job_id, j.title, COUNT(a.application_id) AS app_count
            FROM jobs j
            LEFT JOIN applications a
                ON j.job_id = a.job_id
                AND a.created_at >= %s
            WHERE j.recruiter_id = %s
            GROUP BY j.job_id, j.title
            ORDER BY app_count DESC
            LIMIT %s
            """,
            (_since(window_days), recruiter_id, limit),
        )
        return [
            {"job_id": r[0], "title": r[1], "applications": r[2]}
            for r in cursor.fetchall()
        ]
    finally:
        conn.close()


def get_low_traction_jobs(
    recruiter_id: str, limit: int = 5, window_days: int = 30
) -> List[Dict[str, Any]]:
    """Open jobs with the fewest applications (sorted ascending)."""
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT j.job_id, j.title, COUNT(a.application_id) AS app_count
            FROM jobs j
            LEFT JOIN applications a
                ON j.job_id = a.job_id
                AND a.created_at >= %s
            WHERE j.recruiter_id = %s
              AND j.status = 'open'
            GROUP BY j.job_id, j.title
            ORDER BY app_count ASC
            LIMIT %s
            """,
            (_since(window_days), recruiter_id, limit),
        )
        return [
            {"job_id": r[0], "title": r[1], "applications": r[2]}
            for r in cursor.fetchall()
        ]
    finally:
        conn.close()


def get_city_distribution(job_id: str, window_days: int = 30) -> List[Dict[str, Any]]:
    """
    City breakdown of applicants for a given job.
    members.location may be stored either as JSON
    {"city": "...", "state": "...", "country": "..."}
    or as plain text like "San Jose, CA".
    """
    query = """
        SELECT
            CASE
                WHEN JSON_VALID(m.location) THEN
                    COALESCE(
                        NULLIF(JSON_UNQUOTE(JSON_EXTRACT(m.location, '$.city')), ''),
                        'Unknown'
                    )
                WHEN m.location IS NULL OR TRIM(m.location) = '' THEN 'Unknown'
                WHEN INSTR(m.location, ',') > 0 THEN TRIM(SUBSTRING_INDEX(m.location, ',', 1))
                ELSE TRIM(m.location)
            END AS city,
            CASE
                WHEN JSON_VALID(m.location) THEN
                    COALESCE(
                        NULLIF(JSON_UNQUOTE(JSON_EXTRACT(m.location, '$.state')), ''),
                        ''
                    )
                WHEN m.location IS NULL OR TRIM(m.location) = '' THEN ''
                WHEN INSTR(m.location, ',') > 0 THEN TRIM(SUBSTRING_INDEX(m.location, ',', -1))
                ELSE ''
            END AS state,
            COUNT(*) AS applications
        FROM applications a
        JOIN members m ON a.member_id = m.member_id
        WHERE a.job_id = %s
          AND a.created_at >= %s
        GROUP BY city, state
        ORDER BY applications DESC
        LIMIT 50
    """
    params = (job_id, _since(window_days))
    last_error: Optional[Exception] = None
    for _ in range(2):
        conn = get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(query, params)
            rows = cursor.fetchall()
            return [{"city": r[0], "state": r[1], "applications": r[2]} for r in rows]
        except Exception as e:
            if "Table definition has changed" not in str(e):
                raise
            last_error = e
            logger.warning(
                "Retrying get_city_distribution after transient MySQL error: %s", e
            )
        finally:
            conn.close()
    if last_error:
        raise last_error
    return []


def get_funnel(job_id: str, window_days: int = 30) -> Dict[str, Any]:
    """
    Conversion funnel for a single job:
      views (job.viewed events in MongoDB)
        → saves (job.saved events in MongoDB)
          → applications (MySQL applications table)

    Returns raw counts + conversion percentages (None when denominator = 0).
    """
    mongo_db = _get_mongo_db()
    since = _since(window_days)

    views = mongo_db.events.count_documents(
        {
            "event_type": "job.viewed",
            "entity.entity_id": job_id,
            "timestamp": {"$gte": since},
        }
    )

    # Fallback: if MongoDB has no view events (e.g. Kafka pipeline is down),
    # use the all-time views_count from MySQL so the funnel is never misleadingly 0.
    if views == 0:
        try:
            _conn = get_connection()
            try:
                _cur = _conn.cursor()
                _cur.execute(
                    "SELECT views_count FROM jobs WHERE job_id = %s", (job_id,)
                )
                row = _cur.fetchone()
                if row and row[0]:
                    views = row[0]
            finally:
                _conn.close()
        except Exception:
            pass  # Non-fatal: keep views = 0 if MySQL also fails

    saves = mongo_db.events.count_documents(
        {
            "event_type": "job.saved",
            "entity.entity_id": job_id,
            "timestamp": {"$gte": since},
        }
    )

    applications = 0
    last_error: Optional[Exception] = None
    for _ in range(2):
        conn = get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT COUNT(*) FROM applications WHERE job_id = %s AND created_at >= %s",
                (job_id, since),
            )
            applications = cursor.fetchone()[0]
            last_error = None
            break
        except Exception as e:
            if "Table definition has changed" not in str(e):
                raise
            last_error = e
            logger.warning("Retrying get_funnel after transient MySQL error: %s", e)
        finally:
            conn.close()
    if last_error:
        raise last_error

    def _pct(num, denom):
        return round(num / denom * 100, 1) if denom else None

    return {
        "job_id": job_id,
        "window_days": window_days,
        "views": views,
        "saves": saves,
        "applications": applications,
        "view_to_save_pct": _pct(saves, views),
        "save_to_apply_pct": _pct(applications, saves),
        "view_to_apply_pct": _pct(applications, views),
    }


def get_clicks_per_job(
    recruiter_id: str, window_days: int = 30
) -> List[Dict[str, Any]]:
    """
    Clicks (job.viewed events) per job from MongoDB event log.
    Returns a list ordered by most-clicked.
    """
    # Get the recruiter's job IDs from MySQL first
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT job_id, title FROM jobs WHERE recruiter_id = %s",
            (recruiter_id,),
        )
        jobs_map = {r[0]: r[1] for r in cursor.fetchall()}
    finally:
        conn.close()

    if not jobs_map:
        return []

    mongo_db = _get_mongo_db()
    pipeline = [
        {
            "$match": {
                "event_type": "job.viewed",
                "entity.entity_id": {"$in": list(jobs_map.keys())},
                "timestamp": {"$gte": _since(window_days)},
            }
        },
        {"$group": {"_id": "$entity.entity_id", "clicks": {"$sum": 1}}},
        {"$sort": {"clicks": -1}},
    ]
    result = list(mongo_db.events.aggregate(pipeline))
    return [
        {
            "job_id": r["_id"],
            "title": jobs_map.get(r["_id"], "Unknown"),
            "clicks": r["clicks"],
        }
        for r in result
    ]


def get_saves_per_day(recruiter_id: str, window_days: int = 30) -> List[Dict[str, Any]]:
    """
    Saved-job events per day from MongoDB event log for the recruiter's jobs.
    """
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT job_id FROM jobs WHERE recruiter_id = %s", (recruiter_id,)
        )
        job_ids = [r[0] for r in cursor.fetchall()]
    finally:
        conn.close()

    if not job_ids:
        return []

    mongo_db = _get_mongo_db()
    pipeline = [
        {
            "$match": {
                "event_type": "job.saved",
                "entity.entity_id": {"$in": job_ids},
                "timestamp": {"$gte": _since(window_days)},
            }
        },
        {
            "$group": {
                "_id": {
                    "$dateToString": {
                        "format": "%Y-%m-%d",
                        "date": "$timestamp",
                    }
                },
                "saves": {"$sum": 1},
            }
        },
        {"$sort": {"_id": 1}},
    ]
    result = list(mongo_db.events.aggregate(pipeline))
    return [{"date": r["_id"], "saves": r["saves"]} for r in result]


def get_recruiter_dashboard(
    recruiter_id: str, window_days: int = 30
) -> Optional[Dict[str, Any]]:
    """Aggregate all dashboard metrics for a recruiter."""
    # Verify recruiter exists
    if get_recruiter(recruiter_id) is None:
        return None

    # Use first job for city distribution (most-applied job)
    top = get_top_jobs_by_applications(recruiter_id, limit=10, window_days=window_days)
    top_job_id = top[0]["job_id"] if top else None

    return {
        "recruiter_id": recruiter_id,
        "window_days": window_days,
        "top_jobs_by_applications": top,
        "low_traction_jobs": get_low_traction_jobs(
            recruiter_id, limit=5, window_days=window_days
        ),
        "city_distribution": (
            get_city_distribution(top_job_id, window_days) if top_job_id else []
        ),
        "clicks_per_job": get_clicks_per_job(recruiter_id, window_days),
        "saves_per_day": get_saves_per_day(recruiter_id, window_days),
    }


def get_top_jobs_by_views(
    limit: int = 10, window_days: int = 30
) -> List[Dict[str, Any]]:
    """Top N jobs by view count (job.viewed events in MongoDB)."""
    mongo_db = _get_mongo_db()
    pipeline = [
        {
            "$match": {
                "event_type": "job.viewed",
                "timestamp": {"$gte": _since(window_days)},
            }
        },
        {"$group": {"_id": "$entity.entity_id", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
        {"$limit": limit},
    ]
    results = list(mongo_db.events.aggregate(pipeline))
    if not results:
        return []

    job_ids = [r["_id"] for r in results]
    placeholders = ", ".join(["%s"] * len(job_ids))
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            f"SELECT job_id, title FROM jobs WHERE job_id IN ({placeholders})",
            job_ids,
        )
        job_map = {r[0]: r[1] for r in cursor.fetchall()}
    finally:
        conn.close()

    return [
        {
            "job_id": r["_id"],
            "title": job_map.get(r["_id"], "Unknown"),
            "count": r["count"],
        }
        for r in results
    ]


def get_top_jobs_by_saves(
    limit: int = 10, window_days: int = 30
) -> List[Dict[str, Any]]:
    """Top N jobs by save count (job.saved events in MongoDB)."""
    mongo_db = _get_mongo_db()
    pipeline = [
        {
            "$match": {
                "event_type": "job.saved",
                "timestamp": {"$gte": _since(window_days)},
            }
        },
        {"$group": {"_id": "$entity.entity_id", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
        {"$limit": limit},
    ]
    results = list(mongo_db.events.aggregate(pipeline))
    if not results:
        return []

    job_ids = [r["_id"] for r in results]
    placeholders = ", ".join(["%s"] * len(job_ids))
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            f"SELECT job_id, title FROM jobs WHERE job_id IN ({placeholders})",
            job_ids,
        )
        job_map = {r[0]: r[1] for r in cursor.fetchall()}
    finally:
        conn.close()

    return [
        {
            "job_id": r["_id"],
            "title": job_map.get(r["_id"], "Unknown"),
            "count": r["count"],
        }
        for r in results
    ]


def close_mongo_client() -> None:
    global _mongo_client
    if _mongo_client is not None:
        _mongo_client.close()
        _mongo_client = None
