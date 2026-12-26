"""Gives each request an id, logs it, and catches unhandled errors."""

import logging
import time
from uuid import uuid4

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from app.common.constants import REQUEST_ID_HEADER
from app.common.responses import error_response

logger = logging.getLogger("app.request")


class RequestMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = uuid4().hex
        started = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            logger.exception("Unhandled error, request_id=%s", request_id)
            response = error_response(500, "Internal server error")
        response.headers[REQUEST_ID_HEADER] = request_id
        logger.info(
            "%s %s %s %.1fms request_id=%s",
            request.method,
            request.url.path,
            response.status_code,
            (time.perf_counter() - started) * 1000,
            request_id,
            extra={
                "request_id": request_id,
                "method": request.method,
                # The route template groups requests; the address may hold ids.
                "route": getattr(request.scope.get("route"), "path", None),
                "status_code": response.status_code,
                "duration_ms": round((time.perf_counter() - started) * 1000, 1),
            },
        )
        return response
