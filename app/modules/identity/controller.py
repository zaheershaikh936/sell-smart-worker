"""HTTP only: call one service method and return the result."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.common.llm_errors import llm_http_errors
from app.common.responses import ErrorResponse, SuccessResponse
from app.common.security import require_internal_key
from app.integrations.llm.client import LlmDep
from app.modules.identity.dto import ExtractIdentityRequest, ProductIdentity
from app.modules.identity.service import IdentityService

router = APIRouter(
    prefix="/identity",
    tags=["identity"],
    dependencies=[Depends(require_internal_key)],
    responses={code: {"model": ErrorResponse} for code in (400, 401, 429, 502, 503)},
)


def get_identity_service(llm: LlmDep) -> IdentityService:
    return IdentityService(llm)


@router.post("/extract")
async def extract_identity(
    request: ExtractIdentityRequest,
    service: Annotated[IdentityService, Depends(get_identity_service)],
) -> SuccessResponse[ProductIdentity]:
    with llm_http_errors():
        result = await service.extract(request.product_name)
    return SuccessResponse(message="Product identified", data=result)
