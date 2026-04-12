import mysql.connector
from pymongo import MongoClient

from shared.kafka.config import MYSQL_CONFIG, MONGO_URI, MONGO_DB


def get_mysql_conn():
    """FastAPI dependency for yielding a MySQL connection."""
    conn = mysql.connector.connect(**MYSQL_CONFIG)
    try:
        yield conn
    finally:
        if conn and conn.is_connected():
            conn.close()


def get_mongo_db():
    """FastAPI dependency for yielding a MongoDB database object."""
    client = MongoClient(MONGO_URI)
    try:
        yield client[MONGO_DB]
    finally:
        client.close()
