from fastapi.testclient import TestClient

from src.main import app


def test_health_endpoint() -> None:
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"


def test_latest_assessment_endpoint() -> None:
    client = TestClient(app)
    response = client.get("/api/v1/latest")
    assert response.status_code == 200
    payload = response.json()
    assert payload["run_id"].startswith("run_")
    assert "scores" in payload

