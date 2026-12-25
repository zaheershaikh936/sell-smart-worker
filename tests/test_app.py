import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from tests.conftest import API_KEY, ORIGIN, make_settings


def test_internal_route_needs_the_key(client: TestClient) -> None:
    assert client.get("/api/v1/internal/ping").status_code == 401
    wrong = client.get("/api/v1/internal/ping", headers={"X-Internal-Api-Key": "wrong"})
    assert wrong.status_code == 401
    right = client.get("/api/v1/internal/ping", headers={"X-Internal-Api-Key": API_KEY})
    assert right.status_code == 200


def test_cors_allows_only_listed_origins(client: TestClient) -> None:
    preflight = {"Access-Control-Request-Method": "GET"}
    allowed = client.options("/api/v1/health", headers={"Origin": ORIGIN, **preflight})
    blocked = client.options("/api/v1/health", headers={"Origin": "http://evil.test", **preflight})

    assert allowed.headers["access-control-allow-origin"] == ORIGIN
    assert "access-control-allow-origin" not in blocked.headers


def test_unhandled_error_keeps_shape_and_cors(app: FastAPI) -> None:
    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError("secret detail")

    with TestClient(app) as client:
        response = client.get("/boom", headers={"Origin": ORIGIN})

    assert response.json() == {"status": 500, "success": False, "message": "Internal server error"}
    assert response.headers["access-control-allow-origin"] == ORIGIN


def test_validation_error_is_400(app: FastAPI) -> None:
    @app.get("/number")
    def number(value: int) -> None: ...

    with TestClient(app) as client:
        response = client.get("/number", params={"value": "abc"})

    assert response.status_code == 400
    assert "abc" not in response.json()["message"]


@pytest.mark.parametrize("overrides", [{"cors_origin": "*"}, {"internal_api_key": "short"}])
def test_unsafe_settings_are_rejected(overrides: dict[str, str]) -> None:
    with pytest.raises(ValidationError):
        make_settings(**overrides)
