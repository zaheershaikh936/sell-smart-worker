"""Routes for other services. Every route here needs the internal API key."""

from fastapi import APIRouter, Depends

from app.common.responses import ErrorResponse, SuccessResponse
from app.common.security import require_internal_key

router = APIRouter(
    prefix="/internal",
    tags=["internal"],
    dependencies=[Depends(require_internal_key)],
    responses={401: {"model": ErrorResponse}},
)


@router.get("/ping")
async def ping() -> SuccessResponse[None]:
    return SuccessResponse(message="pong", data=None)
