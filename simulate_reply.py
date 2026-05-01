import uuid
from datetime import datetime, timezone
from pymongo import MongoClient

# Config
MONGO_HOST = "localhost"
MONGO_PORT = 27017
MONGO_DB = "linkedin_distributed_systems"

# User IDs from previous research
USER_ID = "562c5310-85ce-48f6-8c9b-bab88b6e5b76"
MILLER_ID = "7d4ffad0-9b9f-4e39-9d83-b6454f30822d"

client = MongoClient(host=MONGO_HOST, port=MONGO_PORT)
db = client[MONGO_DB]

# 1. Find or create thread
thread = db.threads.find_one({"participant_ids": {"$all": [USER_ID, MILLER_ID]}})
if not thread:
    thread_id = str(uuid.uuid4())
    db.threads.insert_one(
        {
            "thread_id": thread_id,
            "participant_ids": [USER_ID, MILLER_ID],
            "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
            "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
        }
    )
    print(f"Created thread: {thread_id}")
else:
    thread_id = thread["thread_id"]
    print(f"Found thread: {thread_id}")

# 2. Insert a reply from Miller to User
db.messages.insert_one(
    {
        "message_id": str(uuid.uuid4()),
        "thread_id": thread_id,
        "sender_id": MILLER_ID,
        "receiver_id": USER_ID,
        "text": "Hey John! Great to hear from you. The new messaging UI looks amazing!",
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
    }
)

print(f"Inserted reply from {MILLER_ID} to {USER_ID}")
client.close()
