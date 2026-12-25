"""HTTP only: call one service method and return the result."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request

from app.common.responses import ErrorResponse, SuccessResponse
from app.modules.health.dto import LivenessResponse, ReadinessResponse
from app.modules.health.service import HealthService

router = APIRouter(prefix="/health", tags=["health"])


def get_health_service(request: Request) -> HealthService:
    return HealthService(request.app.state.connections)


@router.get("")
async def liveness() -> SuccessResponse[LivenessResponse]:
    return SuccessResponse(message="Service is running", data=LivenessResponse(state="ok"))


@router.get("/ready", responses={503: {"model": ErrorResponse}})
async def readiness(
    service: Annotated[HealthService, Depends(get_health_service)],
) -> SuccessResponse[ReadinessResponse]:
    result = await service.readiness()
    down = [name for name, state in result.model_dump().items() if state == "down"]
    if down:
        raise HTTPException(status_code=503, detail=f"Not ready: {', '.join(down)} down")
    return SuccessResponse(message="Service is ready", data=result)
