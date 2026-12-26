import json
import logging
from datetime import UTC, datetime

import sentry_sdk

LOG_FORMAT = "%(asctime)s %(levelname)s [%(name)s] %(message)s"
SERVICE_NAME = "worker"
# Fields a caller may attach with `extra=`, and their names in the JSON line.
EXTRA_FIELDS = {
    "request_id": "requestId",
    "method": "method",
    "route": "route",
    "status_code": "statusCode",
    "duration_ms": "durationMs",
}


class JsonFormatter(logging.Formatter):
    """One searchable JSON object per line, carrying the trace id."""

    def __init__(self, environment: str) -> None:
        super().__init__()
        self._environment = environment

    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, object] = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "service": SERVICE_NAME,
            "environment": self._environment,
            "level": record.levelname.lower(),
            "logger": record.name,
            "traceId": _trace_id(),
            "message": record.getMessage(),
        }
        for attribute, field in EXTRA_FIELDS.items():
            if hasattr(record, attribute):
                entry[field] = getattr(record, attribute)
        if record.exc_info:
            entry["stack"] = self.formatException(record.exc_info)
        return json.dumps(entry, default=str)


def _trace_id() -> str | None:
    parent = sentry_sdk.get_traceparent()
    return parent.split("-")[0] if parent else None


def configure_logging(level: str, environment: str = "development") -> None:
    handler = logging.StreamHandler()
    production = environment == "production"
    handler.setFormatter(
        JsonFormatter(environment) if production else logging.Formatter(LOG_FORMAT)
    )
    logging.basicConfig(level=level, handlers=[handler], force=True)
