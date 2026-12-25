from fastapi.testclient import TestClient

from app.app_setup import create_app
from tests.conftest import make_settings


def test_liveness(client: TestClient) -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json()["data"] == {"state": "ok"}
    assert response.headers["x-request-id"]


def test_ready_without_dependencies(client: TestClient) -> None:
    response = client.get("/api/v1/health/ready")

    assert response.json()["data"] == {"mongodb": "not_configured", "redis": "not_configured"}


def test_not_ready_when_a_dependency_is_down() -> None:
    settings = make_settings(redis_url="redis://127.0.0.1:1", mongodb_uri=None)

    with TestClient(create_app(settings)) as client:
        response = client.get("/api/v1/health/ready")

    assert response.status_code == 503
    assert response.json() == {"status": 503, "success": False, "message": "Not ready: redis down"}
