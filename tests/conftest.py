from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.app_setup import create_app
from app.config.settings import Settings

API_KEY = "test-key-" + "x" * 32
ORIGIN = "http://localhost:3000"


def make_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {"app_env": "test", "internal_api_key": API_KEY, **overrides}
    return Settings(_env_file=None, **values)  # type: ignore[arg-type]


@pytest.fixture
def app() -> FastAPI:
    settings = make_settings(
        cors_origin=ORIGIN, mongodb_uri=None, redis_url=None, groq_api_key=None, gemini_api_key=None
    )
    return create_app(settings)


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client
