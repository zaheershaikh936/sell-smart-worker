"""MongoDB and Redis clients. Each is optional until its URL is set."""

import asyncio
import logging
from collections.abc import Awaitable
from dataclasses import dataclass
from typing import Any, Literal

from pymongo import AsyncMongoClient
from redis.asyncio import Redis

from app.common.constants import DEPENDENCY_TIMEOUT_SECONDS
from app.config.settings import Settings

logger = logging.getLogger(__name__)

DependencyState = Literal["up", "down", "not_configured"]


@dataclass
class Connections:
    mongo: AsyncMongoClient[dict[str, Any]] | None = None
    redis: Redis | None = None

    @classmethod
    def open(cls, settings: Settings) -> "Connections":
        """Creates the clients. Neither one connects until it is first used."""
        connections = cls()
        if settings.mongodb_uri:
            connections.mongo = AsyncMongoClient(
                settings.mongodb_uri.get_secret_value(),
                serverSelectionTimeoutMS=DEPENDENCY_TIMEOUT_SECONDS * 1000,
            )
        if settings.redis_url:
            connections.redis = Redis.from_url(
                settings.redis_url.get_secret_value(),
                socket_connect_timeout=DEPENDENCY_TIMEOUT_SECONDS,
                socket_timeout=DEPENDENCY_TIMEOUT_SECONDS,
            )
        return connections

    async def check_mongo(self) -> DependencyState:
        if self.mongo is None:
            return "not_configured"
        return await _probe("mongodb", self.mongo.admin.command("ping"))

    async def check_redis(self) -> DependencyState:
        if self.redis is None:
            return "not_configured"
        return await _probe("redis", self.redis.ping())

    async def close(self) -> None:
        if self.mongo is not None:
            await self.mongo.close()
        if self.redis is not None:
            await self.redis.aclose()


async def _probe(name: str, ping: Awaitable[object]) -> DependencyState:
    try:
        await asyncio.wait_for(ping, DEPENDENCY_TIMEOUT_SECONDS)
    except Exception as error:
        # The type only: driver messages can include the connection URL.
        logger.warning("%s ping failed: %s", name, type(error).__name__)
        return "down"
    return "up"
