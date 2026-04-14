import os
import pathlib

import mysql.connector
import pytest
from pymongo import MongoClient

# Set test-specific database names before the app imports shared config.
TEST_MYSQL_DB = os.getenv("MYSQL_DATABASE_TEST", "linkedin_distributed_systems_test")
TEST_MONGO_DB = os.getenv("MONGO_DB_TEST", "linkedin_distributed_systems_test")

os.environ["MYSQL_DATABASE"] = TEST_MYSQL_DB
os.environ["MONGO_DB"] = TEST_MONGO_DB

MYSQL_HOST = os.getenv("MYSQL_HOST", "127.0.0.1")
MYSQL_PORT = int(os.getenv("MYSQL_PORT", "3306"))
MYSQL_USER = os.getenv("MYSQL_USER", "root")
MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "root")
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")

ROOT_MYSQL_CONFIG = {
    "host": MYSQL_HOST,
    "port": MYSQL_PORT,
    "user": MYSQL_USER,
    "password": MYSQL_PASSWORD,
    "autocommit": True,
}

ROOT_PATH = pathlib.Path(__file__).resolve().parents[3]
MYSQL_SCHEMA_DIR = ROOT_PATH / "db" / "mysql"


def _reset_mysql_test_db() -> None:
    with mysql.connector.connect(**ROOT_MYSQL_CONFIG) as conn:
        cursor = conn.cursor()
        cursor.execute(f"DROP DATABASE IF EXISTS `{TEST_MYSQL_DB}`")
        cursor.execute(
            f"CREATE DATABASE `{TEST_MYSQL_DB}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
        )

    db_cfg = {
        "host": MYSQL_HOST,
        "port": MYSQL_PORT,
        "user": MYSQL_USER,
        "password": MYSQL_PASSWORD,
        "database": TEST_MYSQL_DB,
    }
    with mysql.connector.connect(**db_cfg) as conn:
        cursor = conn.cursor()
        for sql_file in ["schema.sql", "alter_schema.sql", "indexes.sql"]:
            _execute_sql_file(cursor, MYSQL_SCHEMA_DIR / sql_file)
        conn.commit()


def _execute_sql_file(cursor, path: pathlib.Path) -> None:
    sql = path.read_text(encoding="utf-8")
    statements = [stmt.strip() for stmt in sql.split(";") if stmt.strip()]
    for stmt in statements:
        cursor.execute(stmt)
        if cursor.with_rows:
            cursor.fetchall()


def _reset_mongo_test_db() -> None:
    client = MongoClient(MONGO_URI)
    try:
        client.drop_database(TEST_MONGO_DB)
    finally:
        client.close()


@pytest.hookimpl(tryfirst=True)
def pytest_sessionstart(session):
    _reset_mysql_test_db()
    _reset_mongo_test_db()


@pytest.hookimpl(trylast=True)
def pytest_sessionfinish(session, exitstatus):
    _reset_mongo_test_db()
    try:
        with mysql.connector.connect(**ROOT_MYSQL_CONFIG) as conn:
            cursor = conn.cursor()
            cursor.execute(f"DROP DATABASE IF EXISTS `{TEST_MYSQL_DB}`")
    except Exception:
        pass
