import uuid
from datetime import datetime, timezone
import mysql.connector

# Config
MYSQL_HOST = "127.0.0.1"
MYSQL_PORT = 3307
MYSQL_USER = "root"
MYSQL_PASS = "root"
MYSQL_DB = "linkedin_distributed_systems"

# User IDs
USER_ID = "562c5310-85ce-48f6-8c9b-bab88b6e5b76"
MILLER_ID = "7d4ffad0-9b9f-4e39-9d83-b6454f30822d"

conn = mysql.connector.connect(
    host=MYSQL_HOST,
    port=MYSQL_PORT,
    user=MYSQL_USER,
    password=MYSQL_PASS,
    database=MYSQL_DB,
)
cur = conn.cursor()

# 1. Check if connection exists
cur.execute(
    "SELECT connection_id FROM connections WHERE (member_a_id = %s AND member_b_id = %s) OR (member_a_id = %s AND member_b_id = %s)",
    (USER_ID, MILLER_ID, MILLER_ID, USER_ID),
)
row = cur.fetchone()

if not row:
    conn_id = str(uuid.uuid4())
    cur.execute(
        "INSERT INTO connections (connection_id, member_a_id, member_b_id, created_at) VALUES (%s, %s, %s, %s)",
        (
            conn_id,
            USER_ID,
            MILLER_ID,
            datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
        ),
    )
    conn.commit()
    print(f"Created connection: {conn_id}")
else:
    print(f"Connection already exists: {row[0]}")

cur.close()
conn.close()
