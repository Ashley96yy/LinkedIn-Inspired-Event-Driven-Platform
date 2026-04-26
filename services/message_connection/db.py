import mysql.connector
from mysql.connector import pooling
from pymongo import MongoClient

from shared.kafka.config import MYSQL_CONFIG, MONGO_URI, MONGO_DB


_pool = pooling.MySQLConnectionPool(
    pool_name="message_connection_service_pool",
    pool_size=30,
    pool_reset_session=True,
    **MYSQL_CONFIG,
)

_mongo_client = None


def get_mysql_conn():
    """FastAPI dependency for yielding a MySQL connection."""
    conn = _pool.get_connection()
    try:
        yield conn
    finally:
        if conn and conn.is_connected():
            conn.close()


def get_mongo_db():
    """FastAPI dependency for yielding a MongoDB database object."""
    global _mongo_client
    if _mongo_client is None:
        _mongo_client = MongoClient(MONGO_URI)
    yield _mongo_client[MONGO_DB]
