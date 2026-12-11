from fastapi.testclient import TestClient
import pytest

from app.core.config import Settings
from app.main import create_app


def test_health_endpoint_returns_ok() -> None:
    client = TestClient(create_app())
    response = client.get("/health", headers={"x-correlation-id": "test-corr-123"})

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "transaction-engine"
    assert body["correlation_id"] == "test-corr-123"
    assert "timestamp" in body


def test_db_health_endpoint_reports_degraded_when_unconfigured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "app.core.database.get_settings",
        lambda: Settings(_env_file=None, DATABASE_URL=None),
    )
    client = TestClient(create_app())
    response = client.get("/health/db")

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "degraded"
    assert body["database"] == "DATABASE_URL is not configured"
