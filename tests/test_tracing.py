import asyncio
from unittest.mock import patch

from app.common.tracing import traced


@traced("worker.example")
async def double(value: int) -> int:
    return value * 2


def test_runs_the_function_inside_a_named_span() -> None:
    with patch("sentry_sdk.start_span") as start_span:
        assert asyncio.run(double(2)) == 4

    start_span.assert_called_once_with(
        name="worker.example", attributes={"sentry.op": "worker.example"}
    )
