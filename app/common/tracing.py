"""Names the worker's operations in Sentry traces. Does nothing when Sentry is off."""

from collections.abc import Callable, Coroutine
from functools import wraps
from typing import Any

import sentry_sdk

type AsyncFunction[**P, T] = Callable[P, Coroutine[Any, Any, T]]


def traced[**P, T](name: str) -> Callable[[AsyncFunction[P, T]], AsyncFunction[P, T]]:
    """Times an async function as a span. Arguments are never recorded."""

    def wrap(function: AsyncFunction[P, T]) -> AsyncFunction[P, T]:
        @wraps(function)
        async def inner(*args: P.args, **kwargs: P.kwargs) -> T:
            with sentry_sdk.start_span(name=name, attributes={"sentry.op": name}):
                return await function(*args, **kwargs)

        return inner

    return wrap
