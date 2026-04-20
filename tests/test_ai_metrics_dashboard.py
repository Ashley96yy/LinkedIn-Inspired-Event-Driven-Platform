"""
Unit tests for services/ai/metrics_dashboard.py.

DB-independent: we monkeypatch services.ai.metrics_dashboard._get_db with an
in-memory fake so tests run without a live MongoDB.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from services.ai import metrics_dashboard

# ── Fake MongoDB collection helpers ──────────────────────────────────────────


class _FakeCollection:
    """Minimal in-memory MongoDB-like collection."""

    def __init__(self, docs: list[dict]):
        self._docs = docs

    def count_documents(self, query: dict) -> int:
        return sum(1 for d in self._docs if self._match(d, query))

    def find(self, query: dict, projection: dict | None = None):
        return [d for d in self._docs if self._match(d, query)]

    def aggregate(self, pipeline: list):
        """Very small aggregation support: just enough for our tests."""
        docs = list(self._docs)
        for stage in pipeline:
            if "$match" in stage:
                docs = [d for d in docs if self._match(d, stage["$match"])]
            elif "$group" in stage:
                group_spec = stage["$group"]
                group_id = group_spec["_id"]
                result: dict = {}
                for d in docs:
                    if group_id is None:
                        key = None
                    elif isinstance(group_id, str) and group_id.startswith("$"):
                        key = d.get(group_id[1:])
                    else:
                        key = group_id
                    bucket = result.setdefault(key, {"_id": key, "_items": []})
                    bucket["_items"].append(d)
                # Apply accumulators
                for bucket in result.values():
                    items = bucket.pop("_items")
                    for field, accumulator in group_spec.items():
                        if field == "_id":
                            continue
                        if "$sum" in accumulator:
                            bucket[field] = len(items)
                        elif "$avg" in accumulator:
                            values = [i.get("duration_ms", 0) for i in items]
                            bucket[field] = sum(values) / len(values) if values else 0
                docs = list(result.values())
            elif "$project" in stage:
                # For simplicity, just carry docs through
                pass
        return docs

    @staticmethod
    def _match(doc: dict, query: dict) -> bool:
        for key, expected in query.items():
            if isinstance(expected, dict):
                if "$in" in expected:
                    if doc.get(key) not in expected["$in"]:
                        return False
                elif "$gte" in expected:
                    if doc.get(key) is None or doc[key] < expected["$gte"]:
                        return False
                elif "$exists" in expected:
                    if (key in doc) != expected["$exists"]:
                        return False
            else:
                if doc.get(key) != expected:
                    return False
        return True


class _FakeDB:
    def __init__(self):
        self._collections: dict[str, _FakeCollection] = {}

    def __getitem__(self, name: str) -> _FakeCollection:
        return self._collections.setdefault(name, _FakeCollection([]))


@pytest.fixture
def fake_db(monkeypatch):
    """Inject a fresh fake DB for each test."""
    db = _FakeDB()
    monkeypatch.setattr(metrics_dashboard, "_get_db", lambda: db)
    return db


# ── Tests ────────────────────────────────────────────────────────────────────


def test_approval_metrics_empty_db_returns_zeros(fake_db):
    result = metrics_dashboard.get_approval_metrics()
    assert result["total_approvals"] == 0
    assert result["total_rejections"] == 0
    assert result["total_decisions"] == 0
    assert result["approval_rate_percentage"] == 0.0
    assert result["decisions_by_status"] == {"approved": 0, "rejected": 0}


def test_approval_metrics_counts_decisions_correctly(fake_db):
    fake_db._collections["ai_metrics"] = _FakeCollection(
        [
            {"metric_type": "approval", "decision": "approved"},
            {"metric_type": "approval", "decision": "approved"},
            {"metric_type": "approval", "decision": "approved"},
            {"metric_type": "approval", "decision": "rejected"},
        ]
    )
    result = metrics_dashboard.get_approval_metrics()
    assert result["total_approvals"] == 3
    assert result["total_rejections"] == 1
    assert result["total_decisions"] == 4
    assert result["approval_rate_percentage"] == 75.0
    assert result["decisions_by_status"] == {"approved": 3, "rejected": 1}


def test_quality_metrics_empty_db_returns_zeros(fake_db):
    result = metrics_dashboard.get_quality_metrics()
    assert result["tasks_measured"] == 0
    assert result["avg_top_score"] == 0.0
    assert result["avg_match_count"] == 0.0
    assert result["score_distribution"] == {"high": 0, "medium": 0, "low": 0}


def test_quality_metrics_computes_averages(fake_db):
    fake_db._collections["ai_metrics"] = _FakeCollection(
        [
            {
                "metric_type": "match_quality",
                "top_scores": [0.8, 0.6, 0.3],
                "match_count": 3,
            },
            {
                "metric_type": "match_quality",
                "top_scores": [0.9, 0.5],
                "match_count": 2,
            },
        ]
    )
    result = metrics_dashboard.get_quality_metrics()
    assert result["tasks_measured"] == 2
    # Avg of top-1 scores: (0.8 + 0.9) / 2 = 0.85
    assert result["avg_top_score"] == 0.85
    # Avg match count: (3 + 2) / 2 = 2.5
    assert result["avg_match_count"] == 2.5
    # Distribution: 0.8=high, 0.6=medium, 0.3=low, 0.9=high, 0.5=medium
    assert result["score_distribution"] == {"high": 2, "medium": 2, "low": 1}


def test_workflow_metrics_empty_db(fake_db):
    result = metrics_dashboard.get_workflow_metrics()
    assert result["tasks_by_status"] == {}
    assert result["avg_workflow_duration_ms"] == 0.0
    assert result["tasks_last_24h"] == 0


def test_workflow_metrics_counts_by_status(fake_db):
    now = datetime.now(timezone.utc)
    fake_db._collections["ai_task_traces"] = _FakeCollection(
        [
            {"status": "completed", "created_at": now, "updated_at": now},
            {"status": "completed", "created_at": now, "updated_at": now},
            {"status": "rejected", "created_at": now, "updated_at": now},
            {"status": "awaiting_approval", "created_at": now, "updated_at": now},
            # Old task: outside 24h window
            {
                "status": "completed",
                "created_at": now - timedelta(days=5),
                "updated_at": now - timedelta(days=5),
            },
        ]
    )
    result = metrics_dashboard.get_workflow_metrics()
    assert result["tasks_by_status"]["completed"] == 3
    assert result["tasks_by_status"]["rejected"] == 1
    assert result["tasks_by_status"]["awaiting_approval"] == 1
    assert result["tasks_last_24h"] == 4  # 4 fresh tasks, 1 old


def test_overview_metrics_aggregates_all_sections(fake_db):
    fake_db._collections["ai_task_traces"] = _FakeCollection(
        [
            {"status": "completed", "created_at": datetime.now(timezone.utc)},
            {"status": "completed", "created_at": datetime.now(timezone.utc)},
        ]
    )
    fake_db._collections["ai_metrics"] = _FakeCollection(
        [
            {"metric_type": "approval", "decision": "approved"},
            {"metric_type": "match_quality", "top_scores": [0.8], "match_count": 1},
        ]
    )
    result = metrics_dashboard.get_overview_metrics()
    assert result["total_tasks"] == 2
    assert result["approval_rate_percentage"] == 100.0
    assert result["avg_top_match_score"] == 0.8


def test_full_dashboard_combines_all_four_sections(fake_db):
    result = metrics_dashboard.get_full_dashboard()
    assert set(result.keys()) == {"overview", "approval", "quality", "workflow"}
    assert "total_tasks" in result["overview"]
    assert "total_approvals" in result["approval"]
    assert "avg_top_score" in result["quality"]
    assert "tasks_by_status" in result["workflow"]
