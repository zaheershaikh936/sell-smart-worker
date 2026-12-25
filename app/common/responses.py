"""The one response shape for the whole API (same as the NestJS backend)."""

from fastapi.responses import JSONResponse
from pydantic import BaseModel


class SuccessResponse[T](BaseModel):
    status: int = 200
    success: bool = True
    message: str
    data: T


class ErrorResponse(BaseModel):
    status: int
    success: bool = False
    message: str


def error_response(status: int, message: str) -> JSONResponse:
    body = ErrorResponse(status=status, message=message)
    return JSONResponse(body.model_dump(), status_code=status)
