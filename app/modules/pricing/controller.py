"""HTTP only: call one service method and return the result."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app.common.llm_errors import llm_http_errors
from app.common.responses import ErrorResponse, SuccessResponse
from app.common.security import require_internal_key
from app.config.settings import Settings, get_settings
from app.integrations.llm.client import LlmDep
from app.modules.pricing.dto import SuggestPriceRequest
from app.modules.pricing.service import NoComparablePriceError, PricingService

router = APIRouter(
    prefix="/pricing",
    tags=["pricing"],
    dependencies=[Depends(require_internal_key)],
    responses={code: {"model": ErrorResponse} for code in (400, 401, 404, 429, 502, 503)},
)


def get_pricing_service(
    llm: LlmDep, settings: Annotated[Settings, Depends(get_settings)]
) -> PricingService:
    return PricingService(llm, settings.price_undercut_percent)


@router.post("/suggest-price")
async def suggest_price(
    request: SuggestPriceRequest,
    service: Annotated[PricingService, Depends(get_pricing_service)],
) -> SuccessResponse[float]:
    try:
        with llm_http_errors():
            price = await service.suggest(request)
    except NoComparablePriceError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    return SuccessResponse(message="Price suggested", data=price)
