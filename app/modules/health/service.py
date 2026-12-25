import asyncio

from app.database.connections import Connections
from app.modules.health.dto import ReadinessResponse


class HealthService:
    def __init__(self, connections: Connections) -> None:
        self._connections = connections

    async def readiness(self) -> ReadinessResponse:
        mongodb, redis = await asyncio.gather(
            self._connections.check_mongo(), self._connections.check_redis()
        )
        return ReadinessResponse(mongodb=mongodb, redis=redis)
