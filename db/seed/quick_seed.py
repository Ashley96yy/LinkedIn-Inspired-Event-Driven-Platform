#!/usr/bin/env python3
"""
Quick synthetic seeder – no Kaggle CSVs required.
Populates MySQL and MongoDB with realistic fake data for local dev/demo.
Run from repo root:
  MYSQL_PORT=3307 python3 db/seed/quick_seed.py
"""

import json
import os
import random
import uuid
from datetime import datetime, timedelta, timezone

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

import mysql.connector
from pymongo import MongoClient
from faker import Faker

fake = Faker()
random.seed(42)

# ── Config ────────────────────────────────────────────────────────────────────
MYSQL_HOST = os.getenv("MYSQL_HOST", "127.0.0.1")
MYSQL_PORT = int(os.getenv("MYSQL_PORT", "3307"))
MYSQL_USER = os.getenv("MYSQL_USER", "root")
MYSQL_PASS = os.getenv("MYSQL_ROOT_PASSWORD", "root")
MYSQL_DB = os.getenv("MYSQL_DATABASE", "linkedin_distributed_systems")
MONGO_HOST = os.getenv("MONGO_HOST", "localhost")
MONGO_PORT = int(os.getenv("MONGO_PORT", "27017"))
MONGO_DB = os.getenv("MONGO_DATABASE", "linkedin_distributed_systems")

N_RECRUITERS = 50
N_JOBS = 200
N_MEMBERS = 300
N_APPS = 500
N_CONN_REQS = 400
N_THREADS = 100
N_MESSAGES = 500

SKILLS_POOL = [
    "Python",
    "Java",
    "React",
    "Node.js",
    "AWS",
    "Docker",
    "Kubernetes",
    "SQL",
    "MongoDB",
    "Redis",
    "Machine Learning",
    "Data Science",
    "TypeScript",
    "Go",
    "Rust",
    "C++",
    "DevOps",
    "CI/CD",
    "GraphQL",
    "REST APIs",
]
INDUSTRIES = [
    "Technology",
    "Finance",
    "Healthcare",
    "Retail",
    "Education",
    "Media",
    "Consulting",
]
WORK_MODES = ["remote", "hybrid", "onsite"]
EMP_TYPES = ["full_time", "part_time", "contract", "internship"]
APP_STATUSES = ["submitted", "reviewing", "interview", "offer", "rejected"]


def uid():
    return str(uuid.uuid4())


def rand_dt(days_back=180):
    return (
        datetime.now(timezone.utc)
        - timedelta(seconds=random.randint(0, days_back * 86400))
    ).strftime("%Y-%m-%d %H:%M:%S")


# ── MySQL ─────────────────────────────────────────────────────────────────────
print(f"Connecting to MySQL {MYSQL_HOST}:{MYSQL_PORT}/{MYSQL_DB} …")
conn = mysql.connector.connect(
    host=MYSQL_HOST,
    port=MYSQL_PORT,
    user=MYSQL_USER,
    password=MYSQL_PASS,
    database=MYSQL_DB,
)
cur = conn.cursor()

# ── Recruiters ────────────────────────────────────────────────────────────────
print(f"[1/5] Seeding {N_RECRUITERS} recruiters …")
recruiter_ids = []
for _ in range(N_RECRUITERS):
    rid = uid()
    recruiter_ids.append(rid)
    cur.execute(
        """
        INSERT IGNORE INTO recruiters
          (recruiter_id, first_name, last_name, email, password_hash,
           company_name, company_industry, company_size, company_website,
           phone, created_at)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
    """,
        (
            rid,
            fake.first_name(),
            fake.last_name(),
            fake.unique.email(),
            "$2b$12$FAKEHASH000000000000000000000000000000000000000000000000",
            fake.company(),
            random.choice(INDUSTRIES),
            random.choice(["1-10", "11-50", "51-200", "201-500", "500+"]),
            fake.url(),
            fake.phone_number()[:20],
            rand_dt(),
        ),
    )
conn.commit()
print(f"    ✓ {N_RECRUITERS} recruiters")

# ── Jobs ──────────────────────────────────────────────────────────────────────
print(f"[2/5] Seeding {N_JOBS} jobs …")
job_ids = []
job_titles = [
    "Software Engineer",
    "Senior Software Engineer",
    "Staff Engineer",
    "Data Scientist",
    "Product Manager",
    "DevOps Engineer",
    "ML Engineer",
    "Frontend Developer",
    "Backend Developer",
    "Full Stack Developer",
    "Engineering Manager",
    "QA Engineer",
    "Solutions Architect",
    "Security Engineer",
    "Data Analyst",
    "Cloud Engineer",
]
for _ in range(N_JOBS):
    jid = uid()
    job_ids.append(jid)
    skills = random.sample(SKILLS_POOL, random.randint(2, 5))
    sal_min = random.randint(80, 160) * 1000
    sal_max = sal_min + random.randint(20, 60) * 1000
    city = fake.city()
    state = fake.state_abbr()
    cur.execute(
        """
        INSERT IGNORE INTO jobs
          (job_id, recruiter_id, title, description, location, employment_type,
           work_mode, industry, skills_required, status,
           salary_min, salary_max, salary_currency,
           applicants_count, views_count, created_at)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
    """,
        (
            jid,
            random.choice(recruiter_ids),
            random.choice(job_titles),
            fake.paragraph(nb_sentences=5),
            f"{city}, {state}",
            random.choice(EMP_TYPES),
            random.choice(WORK_MODES),
            random.choice(INDUSTRIES),
            json.dumps(skills),
            random.choice(["open", "open", "open", "closed"]),
            sal_min,
            sal_max,
            "USD",
            random.randint(0, 80),
            random.randint(10, 500),
            rand_dt(),
        ),
    )
conn.commit()
print(f"    ✓ {N_JOBS} jobs")

# ── Members ───────────────────────────────────────────────────────────────────
print(f"[3/5] Seeding {N_MEMBERS} members …")
member_ids = []
for _ in range(N_MEMBERS):
    mid = uid()
    member_ids.append(mid)
    skills = random.sample(SKILLS_POOL, random.randint(3, 7))
    city = fake.city()
    state = fake.state_abbr()
    cur.execute(
        """
        INSERT IGNORE INTO members
          (member_id, first_name, last_name, email, password_hash,
           headline, about, location, skills, phone,
           profile_views, connections_count, created_at)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
    """,
        (
            mid,
            fake.first_name(),
            fake.last_name(),
            fake.unique.email(),
            "$2b$12$FAKEHASH000000000000000000000000000000000000000000000000",
            fake.job(),
            fake.paragraph(nb_sentences=3),
            f"{city}, {state}",
            json.dumps(skills),
            fake.phone_number()[:20],
            random.randint(0, 200),
            random.randint(0, 100),
            rand_dt(),
        ),
    )
conn.commit()
print(f"    ✓ {N_MEMBERS} members")

# ── Applications ──────────────────────────────────────────────────────────────
print(f"[4/5] Seeding {N_APPS} applications …")
used_pairs = set()
app_count = 0
attempts = 0
while app_count < N_APPS and attempts < N_APPS * 5:
    attempts += 1
    mid = random.choice(member_ids)
    jid = random.choice(job_ids)
    if (mid, jid) in used_pairs:
        continue
    used_pairs.add((mid, jid))
    cur.execute(
        """
        INSERT IGNORE INTO applications
          (application_id, job_id, member_id, status, idempotency_key,
           cover_letter, resume_text, created_at, updated_at)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
    """,
        (
            uid(),
            jid,
            mid,
            random.choice(APP_STATUSES),
            uid(),
            fake.paragraph(nb_sentences=2) if random.random() > 0.4 else None,
            fake.paragraph(nb_sentences=4),
            rand_dt(90),
            rand_dt(30),
        ),
    )
    app_count += 1
conn.commit()
print(f"    ✓ {app_count} applications")

# ── Connection requests + connections ─────────────────────────────────────────
print("[5/5] Seeding connection requests …")
used_conn_pairs = set()
req_count = 0
conn_count = 0
attempts = 0
while req_count < N_CONN_REQS and attempts < N_CONN_REQS * 5:
    attempts += 1
    a, b = random.sample(member_ids, 2)
    pair = tuple(sorted([a, b]))
    if pair in used_conn_pairs:
        continue
    used_conn_pairs.add(pair)
    rid = uid()
    status = random.choice(["pending", "pending", "accepted", "rejected"])
    cur.execute(
        """
        INSERT IGNORE INTO connection_requests
          (request_id, requester_id, receiver_id, status, message, created_at, updated_at)
        VALUES (%s,%s,%s,%s,%s,%s,%s)
    """,
        (
            rid,
            a,
            b,
            status,
            fake.sentence() if random.random() > 0.6 else None,
            rand_dt(),
            rand_dt(30),
        ),
    )
    if status == "accepted":
        cur.execute(
            """
            INSERT IGNORE INTO connections
              (connection_id, member_a_id, member_b_id, created_at)
            VALUES (%s,%s,%s,%s)
        """,
            (uid(), a, b, rand_dt()),
        )
        conn_count += 1
    req_count += 1
conn.commit()
print(f"    ✓ {req_count} requests / {conn_count} accepted connections")

cur.close()
conn.close()

# ── MongoDB ───────────────────────────────────────────────────────────────────
print(f"\nConnecting to MongoDB {MONGO_HOST}:{MONGO_PORT}/{MONGO_DB} …")
mongo = MongoClient(host=MONGO_HOST, port=MONGO_PORT)
db_mongo = mongo[MONGO_DB]

print(f"[6/6] Seeding {N_THREADS} threads / {N_MESSAGES} messages …")
thread_docs = []
message_docs = []
thread_map = {}

for _ in range(N_THREADS):
    tid = uid()
    participants = random.sample(member_ids, 2)
    thread_map[tid] = participants
    thread_docs.append(
        {
            "thread_id": tid,
            "participant_ids": participants,
            "created_at": rand_dt(),
            "updated_at": rand_dt(30),
        }
    )

for _ in range(N_MESSAGES):
    tid = random.choice(list(thread_map.keys()))
    participants = thread_map[tid]
    sender, receiver = participants[0], participants[1]
    if random.random() > 0.5:
        sender, receiver = receiver, sender
    message_docs.append(
        {
            "message_id": uid(),
            "thread_id": tid,
            "sender_id": sender,
            "receiver_id": receiver,
            "text": fake.sentence(nb_words=random.randint(5, 20)),
            "timestamp": rand_dt(60),
        }
    )

if thread_docs:
    db_mongo.threads.insert_many(thread_docs)
if message_docs:
    db_mongo.messages.insert_many(message_docs)
print(f"    ✓ {len(thread_docs)} threads / {len(message_docs)} messages")

mongo.close()

print("\n✅  Quick seed complete!")
print("   The app is ready at http://localhost:80")
print("\n⚠  Seeded users have FAKE password hashes — you cannot log in as them.")
print("   Use the Sign Up form to create a real account, then explore the app.\n")
