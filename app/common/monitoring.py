"""Sends errors, traces and warning logs to Sentry when SENTRY_DSN is set."""

import logging
import re
from typing import TYPE_CHECKING

import sentry_sdk
from sentry_sdk.integrations.logging import LoggingIntegration

from app.common.logging import SERVICE_NAME
from app.config.settings import Settings

if TYPE_CHECKING:
    from sentry_sdk._types import DataCollectionUserOptions, KeyValueCollectionBehaviour

PRODUCTION_TRACE_RATE = 0.1
LOCAL_TRACE_RATE = 1.0
# Health checks would only use up the trace quota.
HEALTH_CHECK = re.compile(r"/health")

# Nothing that can carry a key, token or personal data. Key-value categories
# need {"mode": "off"}: a plain False falls back to collecting them.
_OFF: "KeyValueCollectionBehaviour" = {"mode": "off"}
DATA_COLLECTION: "DataCollectionUserOptions" = {
    "user_info": False,
    "cookies": _OFF,
    "http_headers": {"request": _OFF},
    "http_bodies": [],
    "url_query_params": _OFF,
    "database_query_data": False,
    "queues": False,
    "stack_frame_variables": False,
    "gen_ai": {"inputs": False, "outputs": False},
}


def init_monitoring(settings: Settings) -> None:
    if settings.sentry_dsn is None or settings.app_env == "test":
        return
    default_rate = PRODUCTION_TRACE_RATE if settings.is_production else LOCAL_TRACE_RATE
    configured = settings.sentry_traces_sample_rate
    sentry_sdk.init(
        dsn=settings.sentry_dsn.get_secret_value(),
        environment=settings.app_env,
        traces_sample_rate=default_rate if configured is None else configured,
        ignore_spans=[HEALTH_CHECK],
        # The worker calls only outside services, which must not get trace headers.
        trace_propagation_targets=[],
        data_collection=DATA_COLLECTION,
        # Warnings become Sentry logs; errors also become issues, so that the
        # failures RequestMiddleware catches are reported.
        integrations=[LoggingIntegration(level=logging.WARNING, event_level=logging.ERROR)],
    )
    sentry_sdk.get_global_scope().set_tag("service", SERVICE_NAME)
