"""HTTP only: call one service method and return the result."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request

from app.common.llm_errors import llm_status
from app.common.responses import ErrorResponse, SuccessResponse
from app.common.security import require_internal_key
from app.integrations.amazon.client import AmazonClient
from app.integrations.browser.client import BrowserClient
from app.integrations.llm.client import LlmDep
from app.modules.competitor_count.dto import CompetitorCount, CountRequest
from app.modules.competitor_count.service import CompetitorCountService, NothingCheckedError
from app.modules.scrapping.amazon.controller import get_browser

router = APIRouter(
    prefix="/competitor-count",
    tags=["competitor count"],
    dependencies=[Depends(require_internal_key)],
    responses={code: {"model": ErrorResponse} for code in (400, 401, 429, 502, 503)},
)


def get_count_service(
    request: Request, llm: LlmDep, browser: Annotated[BrowserClient, Depends(get_browser)]
) -> CompetitorCountService:
    return CompetitorCountService(
        AmazonClient(browser), llm, request.app.state.competitor_count_cache
    )


@router.post("")
async def count_competitors(
    body: CountRequest,
    service: Annotated[CompetitorCountService, Depends(get_count_service)],
) -> SuccessResponse[CompetitorCount]:
    try:
        result = await service.count(body)
    except NothingCheckedError as error:
        status = llm_status(error.llm_error) if error.llm_error else 502
        raise HTTPException(status_code=status, detail=str(error)) from error
    return SuccessResponse(message="Competitors counted", data=result)
