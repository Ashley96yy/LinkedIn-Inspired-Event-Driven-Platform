"""
LinkedIn Distributed System — Data Loader
Owner: Member 7 (Naveen)
Task 4 deliverable

Seeds ≥10,000 rows per major table using:
  - arshkon/linkedin-job-postings  → jobs + recruiters
  - snehaanbhawal/resume-dataset   → members (resume text)
  - Faker                          → synthetic fill for all remaining fields

Usage:
  python db/seed/data_loader.py

CSVs expected in: db/seed/data/
  - postings.csv
  - job_skills.csv
  - Resume.csv
"""

import os
import uuid
import json
import random
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import mysql.connector
from pymongo import MongoClient
from faker import Faker

# ── .env auto-loading ─────────────────────────────────────────────────────────
# Load the repo-root .env file into the process environment if present, so
# `python db/seed/data_loader.py` honors the same values Docker Compose reads.
# python-dotenv is an optional dependency — if it's missing we fall back to
# whatever is already in the shell environment.
try:
    from dotenv import load_dotenv

    _REPO_ROOT = Path(__file__).resolve().parents[2]
    load_dotenv(_REPO_ROOT / ".env")
except ImportError:
    pass


fake = Faker()
Faker.seed(42)
random.seed(42)


def _env(name, default=None, *, cast=str):
    """Read an env var with an optional type cast and default."""
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    return cast(raw)


# ── Connection config — every value is overridable via environment ───────────
# Names align with .env.example / docker-compose.yml. MYSQL_ROOT_PASSWORD
# takes precedence over MYSQL_PASSWORD so the loader honors the same
# variable Docker Compose does; MONGO_URI takes precedence over
# MONGO_HOST+MONGO_PORT so you can point at a remote replica set without
# having to decompose the URI.
MYSQL_CONFIG = {
    "host": _env("MYSQL_HOST", "127.0.0.1"),
    "port": _env("MYSQL_PORT", 3306, cast=int),
    "user": _env("MYSQL_USER", "root"),
    "password": _env("MYSQL_ROOT_PASSWORD", _env("MYSQL_PASSWORD", "root")),
    "database": _env("MYSQL_DATABASE", "linkedin_distributed_systems"),
}

MONGO_URI = _env(
    "MONGO_URI",
    f"mongodb://{_env('MONGO_HOST', 'localhost')}:{_env('MONGO_PORT', '27017')}",
)
MONGO_DB = _env("MONGO_DATABASE", _env("MONGO_DB", "linkedin_distributed_systems"))

DATA_DIR = _env("SEED_DATA_DIR", os.path.join(os.path.dirname(__file__), "data"))
BATCH_SIZE = _env("SEED_BATCH_SIZE", 500, cast=int)

# Static bcrypt hash of "password123"
PASSWORD_HASH = "$2b$12$EixZaYVK1fsbw1ZfbX3OXePaWxn96p36WQoeG6Lruj3vjPGga31lW"

SKILL_POOL = [
    "Python",
    "Java",
    "SQL",
    "JavaScript",
    "TypeScript",
    "React",
    "Node.js",
    "AWS",
    "Docker",
    "Kubernetes",
    "Kafka",
    "Redis",
    "MongoDB",
    "MySQL",
    "Machine Learning",
    "Data Analysis",
    "Pandas",
    "Spark",
    "Airflow",
    "FastAPI",
    "Django",
    "Flask",
    "REST APIs",
    "GraphQL",
    "Git",
    "TensorFlow",
    "PyTorch",
    "Scikit-learn",
    "Excel",
    "Tableau",
    "Power BI",
]

SENIORITY_MAP = {
    "entry level": "entry",
    "internship": "entry",
    "mid-senior level": "mid",
    "associate": "mid",
    "director": "director",
    "executive": "executive",
    "not applicable": "mid",
}

WORK_MODE_MAP = {
    "remote": "remote",
    "on-site": "onsite",
    "onsite": "onsite",
    "hybrid": "hybrid",
    "full-time": "onsite",
    "contract": "onsite",
    "part-time": "onsite",
    "temporary": "onsite",
    "internship": "onsite",
    "volunteer": "onsite",
    "other": "onsite",
}


# ── Helpers ────────────────────────────────────────────────────────────────────


def new_id():
    return str(uuid.uuid4())


def batch_insert(cursor, sql, rows):
    """Insert rows in batches of BATCH_SIZE."""
    for i in range(0, len(rows), BATCH_SIZE):
        cursor.executemany(sql, rows[i : i + BATCH_SIZE])
    return len(rows)


def random_past_ts(days=30):
    return datetime.utcnow() - timedelta(
        days=random.randint(0, days), hours=random.randint(0, 23)
    )


def rand_skills(n=None):
    n = n or random.randint(2, 7)
    return json.dumps(random.sample(SKILL_POOL, min(n, len(SKILL_POOL))))


def rand_experience():
    entries = []
    for _ in range(random.randint(1, 3)):
        entries.append(
            {
                "company": fake.company(),
                "title": fake.job(),
                "years": random.randint(1, 5),
            }
        )
    return json.dumps(entries)


def rand_education():
    degrees = [
        "BS Computer Science",
        "MS Data Analytics",
        "BS Information Technology",
        "MBA",
        "MS Software Engineering",
        "BS Electrical Engineering",
    ]
    return json.dumps(
        [{"school": fake.company() + " University", "degree": random.choice(degrees)}]
    )


def rand_location():
    return json.dumps(
        {"city": fake.city(), "state": fake.state_abbr(), "country": "USA"}
    )


# ── 1. RECRUITERS ──────────────────────────────────────────────────────────────


def load_recruiters(cursor, postings_df):
    print("\n[1/7] Seeding recruiters...")

    # Extract unique companies from jobs dataset
    companies = (
        postings_df[["company_id", "company_name"]]
        .dropna()
        .drop_duplicates("company_id")
    )
    recruiter_rows = []
    recruiter_id_by_company = {}

    for _, row in companies.iterrows():
        rid = new_id()
        cid = str(row["company_id"])
        recruiter_id_by_company[cid] = rid
        recruiter_rows.append(
            (
                rid,
                cid,
                fake.first_name(),
                fake.last_name(),
                fake.unique.email(),
                PASSWORD_HASH,
                fake.phone_number()[:30],
                str(row["company_name"])[:255],
                random.choice(
                    ["Technology", "Finance", "Healthcare", "Retail", "Education"]
                ),
                random.choice(
                    ["1-10", "11-50", "51-200", "201-500", "501-1000", "1000+"]
                ),
                "admin",
                None,
            )
        )

    # Pad to 10k
    while len(recruiter_rows) < 10000:
        rid = new_id()
        cid = str(random.choice(companies["company_id"].tolist()))
        recruiter_rows.append(
            (
                rid,
                cid,
                fake.first_name(),
                fake.last_name(),
                fake.unique.email(),
                PASSWORD_HASH,
                fake.phone_number()[:30],
                fake.company()[:255],
                random.choice(
                    ["Technology", "Finance", "Healthcare", "Retail", "Education"]
                ),
                random.choice(["1-10", "11-50", "51-200", "201-500", "1000+"]),
                "recruiter",
                None,
            )
        )

    sql = """INSERT IGNORE INTO recruiters
             (recruiter_id, company_id, first_name, last_name, email, password_hash,
              phone, company_name, company_industry, company_size, role, company_website)
             VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"""
    n = batch_insert(cursor, sql, recruiter_rows)
    print(f"  ✓ {n} recruiters inserted")
    return recruiter_id_by_company


# ── 2. JOBS ────────────────────────────────────────────────────────────────────


def load_jobs(cursor, postings_df, skills_df, recruiter_id_by_company):
    print("\n[2/7] Seeding jobs...")

    # Build skills lookup: job_id → [skill, skill, ...]
    if skills_df is not None:
        skills_lookup = skills_df.groupby("job_id")["skill_abr"].apply(list).to_dict()
    else:
        skills_lookup = {}

    sample = postings_df.sample(min(10000, len(postings_df)), random_state=42)
    job_id_map = {}  # original_id → uuid
    job_rows = []

    for _, row in sample.iterrows():
        jid = new_id()
        orig_id = str(row.get("job_id", ""))
        job_id_map[orig_id] = jid

        cid = str(row.get("company_id", "")) or None
        rid = recruiter_id_by_company.get(
            cid, random.choice(list(recruiter_id_by_company.values()))
        )

        raw_seniority = str(row.get("formatted_experience_level", "")).lower().strip()
        seniority = SENIORITY_MAP.get(raw_seniority, "mid")

        # work_type in this dataset actually holds employment types
        # (FULL_TIME, CONTRACT, …), not work modes. Real work-mode signal
        # lives in remote_allowed (1 = remote allowed, NaN = onsite only).
        remote = row.get("remote_allowed")
        if pd.notna(remote) and float(remote) == 1.0:
            work_mode = random.choice(["remote", "hybrid"])
        else:
            work_mode = "onsite"

        raw_skills = skills_lookup.get(orig_id, [])
        skills_json = json.dumps(raw_skills[:20]) if raw_skills else rand_skills()

        try:
            posted_at = pd.to_datetime(
                row.get("original_listed_time") or row.get("post_date")
            ).strftime("%Y-%m-%d %H:%M:%S")
        except Exception:
            posted_at = random_past_ts(90).strftime("%Y-%m-%d %H:%M:%S")

        job_rows.append(
            (
                jid,
                cid,
                rid,
                str(row.get("title", "Software Engineer"))[:255],
                str(row.get("description", fake.paragraph()))[:65535],
                seniority,
                str(
                    row.get("job_location")
                    or row.get("location")
                    or fake.city() + ", CA"
                )[:255],
                work_mode,
                str(row.get("industry", fake.bs()))[:100],
                skills_json,
                "full_time",
                "open",
                float(row["min_salary"]) if pd.notna(row.get("min_salary")) else None,
                float(row["max_salary"]) if pd.notna(row.get("max_salary")) else None,
                "USD",
                posted_at,
                random.randint(0, 500),
                random.randint(0, 100),
            )
        )

    sql = """INSERT IGNORE INTO jobs
             (job_id, company_id, recruiter_id, title, description, seniority_level,
              location, work_mode, industry, skills_required, employment_type, status,
              salary_min, salary_max, salary_currency, posted_at,
              views_count, applicants_count)
             VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"""
    n = batch_insert(cursor, sql, job_rows)
    print(f"  ✓ {n} jobs inserted")

    # Return list of open job UUIDs for applications
    return [r[0] for r in job_rows if r[11] == "open"]


# ── 3. MEMBERS ─────────────────────────────────────────────────────────────────


def load_members(cursor, mongo_db, resume_df):
    print("\n[3/7] Seeding members...")

    resume_texts_col = mongo_db["resume_texts"]
    member_rows = []
    mongo_resume_docs = []
    member_ids = []

    CATEGORY_MAP = {
        "HR": "HR Specialist",
        "Designer": "UX Designer",
        "Information-Technology": "IT Specialist",
        "Teacher": "Education Professional",
        "Advocate": "Legal Advocate",
        "Business-Development": "Business Developer",
        "Healthcare": "Healthcare Professional",
        "Fitness": "Fitness Trainer",
        "Agriculture": "Agriculture Specialist",
        "BPO": "BPO Analyst",
        "Sales": "Sales Executive",
        "Consultant": "Consultant",
        "Digital-Media": "Digital Media Specialist",
        "Automobile": "Automotive Engineer",
        "Chef": "Chef",
        "Finance": "Finance Analyst",
        "Apparel": "Fashion Designer",
        "Engineering": "Engineer",
        "Accountant": "Accountant",
        "Construction": "Construction Manager",
        "Public-Relations": "PR Specialist",
        "Banking": "Banking Professional",
        "Arts": "Creative Artist",
        "Aviation": "Aviation Professional",
    }

    # Real resumes — Kaggle Resume.csv uses capitalized column names:
    # 'Category' and 'Resume_str' (not 'category' / 'resume_str').
    for _, row in resume_df.iterrows():
        mid = new_id()
        member_ids.append(mid)
        headline = CATEGORY_MAP.get(str(row.get("Category", "")), "Professional")
        resume_text = str(row.get("Resume_str", ""))[:65535]

        member_rows.append(
            (
                mid,
                fake.unique.email(),
                PASSWORD_HASH,
                fake.first_name(),
                fake.last_name(),
                fake.phone_number()[:30],
                headline,
                rand_location(),
                fake.paragraph()[:500],
                rand_experience(),
                rand_education(),
                rand_skills(),
                None,
                resume_text,
                0,
                0,
            )
        )
        mongo_resume_docs.append(
            {
                "member_id": mid,
                "resume_text": resume_text,
                "source": "dataset",
                "created_at": datetime.utcnow(),
            }
        )

    # Synthetic pad to 10k
    while len(member_rows) < 10000:
        mid = new_id()
        member_ids.append(mid)
        resume_text = " ".join(fake.paragraphs(nb=5))
        member_rows.append(
            (
                mid,
                fake.unique.email(),
                PASSWORD_HASH,
                fake.first_name(),
                fake.last_name(),
                fake.phone_number()[:30],
                fake.job()[:255],
                rand_location(),
                fake.paragraph()[:500],
                rand_experience(),
                rand_education(),
                rand_skills(),
                None,
                resume_text,
                0,
                0,
            )
        )
        mongo_resume_docs.append(
            {
                "member_id": mid,
                "resume_text": resume_text,
                "source": "synthetic",
                "created_at": datetime.utcnow(),
            }
        )

    sql = """INSERT IGNORE INTO members
             (member_id, email, password_hash, first_name, last_name, phone, headline,
              location, about, experience, education, skills,
              profile_photo_url, resume_text, connections_count, profile_views)
             VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"""
    n = batch_insert(cursor, sql, member_rows)
    print(f"  ✓ {n} members inserted")

    # Mongo resume_texts
    if mongo_resume_docs:
        resume_texts_col.insert_many(mongo_resume_docs, ordered=False)
    print(f"  ✓ {len(mongo_resume_docs)} resume_texts inserted into MongoDB")

    return member_ids


# ── 4. APPLICATIONS ────────────────────────────────────────────────────────────


def load_applications(cursor, member_ids, open_job_ids):
    print("\n[4/7] Seeding applications...")

    STATUS_WEIGHTS = (
        ["submitted"] * 40
        + ["reviewing"] * 25
        + ["interview"] * 15
        + ["offer"] * 10
        + ["rejected"] * 10
    )

    seen = set()
    app_rows = []
    attempts = 0

    while len(app_rows) < 10000 and attempts < 100000:
        attempts += 1
        mid = random.choice(member_ids)
        jid = random.choice(open_job_ids)
        key = (jid, mid)
        if key in seen:
            continue
        seen.add(key)
        app_rows.append(
            (
                new_id(),
                jid,
                mid,
                random.choice(STATUS_WEIGHTS),
                f"s3://resumes/{mid}.pdf",
                None,
                fake.paragraph()[:500] if random.random() > 0.5 else None,
                json.dumps({}),
                str(uuid.uuid4()),
            )
        )

    sql = """INSERT IGNORE INTO applications
             (application_id, job_id, member_id, status, resume_ref, resume_text,
              cover_letter, answers, idempotency_key)
             VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)"""
    n = batch_insert(cursor, sql, app_rows)
    print(f"  ✓ {n} applications inserted")


# ── 5. CONNECTIONS ─────────────────────────────────────────────────────────────


def load_connections(cursor, member_ids):
    print("\n[5/7] Seeding connections...")

    seen = set()
    req_rows = []
    conn_rows = []

    while len(req_rows) < 5000:
        a = random.choice(member_ids)
        b = random.choice(member_ids)
        if a == b:
            continue
        key = tuple(sorted([a, b]))
        if key in seen:
            continue
        seen.add(key)

        rid = new_id()
        roll = random.random()
        if roll < 0.7:
            status = "accepted"
        elif roll < 0.9:
            status = "pending"
        else:
            status = "rejected"

        req_rows.append((rid, a, b, status, fake.sentence()[:200]))
        if status == "accepted":
            ma, mb = sorted([a, b])
            conn_rows.append((new_id(), ma, mb))

    sql_req = """INSERT IGNORE INTO connection_requests
                 (request_id, requester_id, receiver_id, status, message)
                 VALUES (%s,%s,%s,%s,%s)"""
    sql_conn = """INSERT IGNORE INTO connections
                  (connection_id, member_a_id, member_b_id)
                  VALUES (%s,%s,%s)"""
    batch_insert(cursor, sql_req, req_rows)
    batch_insert(cursor, sql_conn, conn_rows)
    print(
        f"  ✓ {len(req_rows)} connection_requests, {len(conn_rows)} connections inserted"
    )


# ── 6. MONGODB — messages + threads ───────────────────────────────────────────


def load_messages(mongo_db, member_ids):
    print("\n[6/7] Seeding messages + threads...")

    threads_col = mongo_db["threads"]
    messages_col = mongo_db["messages"]

    threads = []
    messages = []
    thread_ids = []

    for _ in range(2000):
        a, b = random.sample(member_ids, 2)
        tid = new_id()
        thread_ids.append((tid, a, b))
        threads.append(
            {
                "thread_id": tid,
                "participant_ids": [a, b],
                "created_at": random_past_ts(30),
            }
        )

    threads_col.insert_many(threads, ordered=False)

    for _ in range(10000):
        tid, a, b = random.choice(thread_ids)
        sender, receiver = (a, b) if random.random() > 0.5 else (b, a)
        messages.append(
            {
                "message_id": new_id(),
                "thread_id": tid,
                "sender_id": sender,
                "receiver_id": receiver,
                "message_text": fake.sentence(),
                "timestamp": random_past_ts(30),
            }
        )

    messages_col.insert_many(messages, ordered=False)
    print("  ✓ 2000 threads, 10000 messages inserted into MongoDB")


# ── 7. MONGODB — events ────────────────────────────────────────────────────────


def load_events(mongo_db, member_ids, open_job_ids):
    print("\n[7/7] Seeding events...")

    events_col = mongo_db["events"]
    EVENT_TYPES = [
        ("job.viewed", "job", "job"),
        ("job.saved", "job", "job"),
        ("application.submitted", "application", "application"),
        ("message.sent", "message", "message"),
        ("connection.requested", "connection", "connection"),
    ]

    events = []
    for _ in range(20000):
        et, entity_type, _ = random.choice(EVENT_TYPES)
        entity_id = random.choice(open_job_ids) if "job" in et else new_id()
        events.append(
            {
                "event_type": et,
                "trace_id": new_id(),
                "timestamp": random_past_ts(30),
                "actor_id": random.choice(member_ids),
                "entity": {
                    "entity_type": entity_type,
                    "entity_id": entity_id,
                },
                "payload": {"source": "web"},
                "idempotency_key": new_id(),
            }
        )

    events_col.insert_many(events, ordered=False)
    print("  ✓ 20000 events inserted into MongoDB")


# ── 8. MONGODB — ai_task_traces ────────────────────────────────────────────────


def load_ai_traces(mongo_db, member_ids):
    traces_col = mongo_db["ai_task_traces"]
    traces = []
    for _ in range(75):
        trace_id = new_id()
        traces.append(
            {
                "task_id": new_id(),
                "trace_id": trace_id,
                "status": random.choice(["completed", "awaiting_approval", "failed"]),
                "step_results": [
                    {"step": "resume_parser_completed", "progress": 30},
                    {"step": "matching_completed", "progress": 70},
                    {"step": "outreach_draft_generated", "progress": 100},
                ],
                "approvals": [],
                "created_at": random_past_ts(14),
            }
        )
    traces_col.insert_many(traces, ordered=False)
    print(f"  ✓ {len(traces)} ai_task_traces inserted into MongoDB")


# ── MAIN ───────────────────────────────────────────────────────────────────────


def main():
    print("=== LinkedIn Data Loader ===")

    # Load CSVs
    print("\nLoading CSVs...")
    postings_path = os.path.join(DATA_DIR, "postings.csv")
    skills_path = os.path.join(DATA_DIR, "job_skills.csv")
    resume_path = os.path.join(DATA_DIR, "Resume.csv")

    if not os.path.exists(postings_path):
        raise FileNotFoundError(f"Missing: {postings_path} — see db/seed/README.md")
    if not os.path.exists(resume_path):
        raise FileNotFoundError(f"Missing: {resume_path} — see db/seed/README.md")

    postings_df = pd.read_csv(postings_path, low_memory=False)
    skills_df = (
        pd.read_csv(skills_path, low_memory=False)
        if os.path.exists(skills_path)
        else None
    )
    resume_df = pd.read_csv(resume_path, low_memory=False)
    print(
        f"  postings: {len(postings_df)} rows | skills: {len(skills_df) if skills_df is not None else 0} rows | resumes: {len(resume_df)} rows"
    )

    # Connect
    print("\nConnecting to databases...")
    print(
        f"  MySQL:   {MYSQL_CONFIG['user']}@{MYSQL_CONFIG['host']}:"
        f"{MYSQL_CONFIG['port']}/{MYSQL_CONFIG['database']}"
    )
    print(f"  MongoDB: {MONGO_URI} → {MONGO_DB}")
    conn = mysql.connector.connect(**MYSQL_CONFIG)
    cur = conn.cursor()
    mongo = MongoClient(MONGO_URI)
    mongo_db = mongo[MONGO_DB]
    print("  ✓ MySQL and MongoDB connected")

    try:
        cur.execute("SET FOREIGN_KEY_CHECKS=0;")

        recruiter_map = load_recruiters(cur, postings_df)
        conn.commit()

        open_job_ids = load_jobs(cur, postings_df, skills_df, recruiter_map)
        conn.commit()

        member_ids = load_members(cur, mongo_db, resume_df)
        conn.commit()

        load_applications(cur, member_ids, open_job_ids)
        conn.commit()

        load_connections(cur, member_ids)
        conn.commit()

        load_messages(mongo_db, member_ids)
        load_events(mongo_db, member_ids, open_job_ids)
        load_ai_traces(mongo_db, member_ids)

        cur.execute("SET FOREIGN_KEY_CHECKS=1;")
        conn.commit()

        print("\n=== Done! Run verification queries from db/seed/README.md ===")

    except Exception as e:
        conn.rollback()
        print(f"\n✗ Error: {e}")
        raise
    finally:
        cur.close()
        conn.close()
        mongo.close()


if __name__ == "__main__":
    main()
