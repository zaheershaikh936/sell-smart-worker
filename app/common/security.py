"""Guard for service-to-service routes."""

from secrets import compare_digest
from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import APIKeyHeader

from app.common.constants import INTERNAL_API_KEY_HEADER
from app.config.settings import Settings, get_settings

api_key_header = APIKeyHeader(name=INTERNAL_API_KEY_HEADER, auto_error=False)


def require_internal_key(
    settings: Annotated[Settings, Depends(get_settings)],
    api_key: Annotated[str | None, Depends(api_key_header)],
) -> None:
    expected = settings.internal_api_key.get_secret_value()
    if api_key is None or not compare_digest(api_key.encode(), expected.encode()):
        raise HTTPException(status_code=401, detail="Unauthorized")
