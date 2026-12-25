from pydantic import BaseModel

from app.database.connections import DependencyState


class LivenessResponse(BaseModel):
    state: str


class ReadinessResponse(BaseModel):
    mongodb: DependencyState
    redis: DependencyState
