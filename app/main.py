"""ASGI entry point: `fastapi dev` and Uvicorn load `app` from here."""

from app.app_setup import create_app

app = create_app()
