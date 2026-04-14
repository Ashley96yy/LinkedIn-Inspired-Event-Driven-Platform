import os

# Force tests to use an isolated MySQL/MongoDB test database.
os.environ["MYSQL_DATABASE"] = os.getenv(
    "MYSQL_DATABASE_TEST", "linkedin_distributed_systems_test"
)
os.environ["MONGO_DB"] = os.getenv("MONGO_DB_TEST", "linkedin_distributed_systems_test")

# Root conftest.py — pytest uses this to anchor the project root in sys.path.
# Shared fixtures for all tests go here.
