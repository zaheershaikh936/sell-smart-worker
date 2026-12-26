"""HTTP only: call one service method and return the result."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.common.llm_errors import llm_http_errors
from app.common.responses import ErrorResponse, SuccessResponse
from app.common.security import require_internal_key
from app.integrations.llm.client import LlmDep
from app.modules.offers.dto import Offers, SuggestOffersRequest
from app.modules.offers.service import OffersService

router = APIRouter(
    prefix="/offers",
    tags=["offers"],
    dependencies=[Depends(require_internal_key)],
    responses={code: {"model": ErrorResponse} for code in (400, 401, 429, 502, 503)},
)


def get_offers_service(llm: LlmDep) -> OffersService:
    return OffersService(llm)


@router.post("/suggest")
async def suggest_offers(
    request: SuggestOffersRequest,
    service: Annotated[OffersService, Depends(get_offers_service)],
) -> SuccessResponse[Offers]:
    with llm_http_errors():
        result = await service.suggest(request)
    return SuccessResponse(message="Offers suggested", data=result)
