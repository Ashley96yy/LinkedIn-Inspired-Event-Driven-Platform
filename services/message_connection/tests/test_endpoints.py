from fastapi.testclient import TestClient
from unittest.mock import patch, MagicMock

from services.message_connection.main import app
from services.message_connection.db import get_mysql_conn, get_mongo_db

client = TestClient(app)


# Helper mock classes to simulate db behavior
class MockCursor:
    def __init__(self, fetchone_result=None, fetchall_result=None):
        self._fetchone_result = fetchone_result
        self._fetchall_result = fetchall_result or []
        self.executed_queries = []

    def execute(self, query, params=None):
        self.executed_queries.append((query, params))

    def fetchone(self):
        return self._fetchone_result

    def fetchall(self):
        return self._fetchall_result

    def close(self):
        pass


class MockMySQLConnection:
    def __init__(self, cursor_instance=None):
        self._cursor = cursor_instance or MockCursor()
        self.committed = False
        self.rolled_back = False

    def cursor(self, dictionary=False):
        return self._cursor

    def start_transaction(self):
        pass

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True

    def is_connected(self):
        return True

    def close(self):
        pass


def test_health_check():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "message_connection"}


@patch("services.message_connection.routers.connections._get_producer")
def test_create_connection_request(mock_get_producer):
    mock_produce = mock_get_producer.return_value.produce_event
    mock_cursor = MockCursor(fetchone_result=None)  # No existing connection or request
    mock_conn = MockMySQLConnection(mock_cursor)

    app.dependency_overrides[get_mysql_conn] = lambda: mock_conn

    response = client.post(
        "/connections/requests",
        json={"receiver_id": "member-2", "message": "Hello!"},
        headers={"x-member-id": "member-1"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["requester_id"] == "member-1"
    assert data["receiver_id"] == "member-2"
    assert data["status"] == "pending"
    assert mock_produce.call_count == 1

    # Clean up override
    app.dependency_overrides.clear()


@patch("services.message_connection.routers.messages._get_producer")
def test_send_message(mock_get_producer):
    mock_produce = mock_get_producer.return_value.produce_event
    # Mocking Mongo DB collection
    mock_db = MagicMock()
    mock_threads = MagicMock()
    mock_messages = MagicMock()
    mock_db.__getitem__.side_effect = lambda x: (
        mock_threads if x == "threads" else mock_messages
    )

    # Thread doesn't exist initially
    mock_threads.find_one.return_value = None

    app.dependency_overrides[get_mongo_db] = lambda: mock_db

    response = client.post(
        "/messages/",
        json={"receiver_id": "member-2", "text": "Are you available?"},
        headers={"x-member-id": "member-1"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["sender_id"] == "member-1"
    assert data["text"] == "Are you available?"
    assert "thread_id" in data

    assert mock_threads.insert_one.call_count == 1
    assert mock_messages.insert_one.call_count == 1
    assert mock_produce.call_count == 1

    app.dependency_overrides.clear()
