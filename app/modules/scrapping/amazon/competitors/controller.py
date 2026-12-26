"""HTTP only: sends each result as a Server-Sent Event as soon as it is ready."""

from collections.abc import AsyncIterator
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent

from app.common.responses import ErrorResponse
from app.common.security import require_internal_key
from app.integrations.amazon.client import AmazonClient
from app.integrations.browser.client import BrowserClient
from app.integrations.llm.client import LlmDep
from app.modules.scrapping.amazon.competitors.dto import (
    CompetitorsRequest,
    FailedProduct,
    Summary,
)
from app.modules.scrapping.amazon.competitors.service import CompetitorService
from app.modules.scrapping.amazon.controller import get_browser
from app.modules.scrapping.amazon.dto import CamelModel

router = APIRouter(
    prefix="/scrapping/amazon",
    tags=["scrapping: amazon"],
    dependencies=[Depends(require_internal_key)],
    responses={code: {"model": ErrorResponse} for code in (400, 401)},
)


def get_competitor_service(
    request: Request, llm: LlmDep, browser: Annotated[BrowserClient, Depends(get_browser)]
) -> CompetitorService:
    return CompetitorService(AmazonClient(browser), llm, request.app.state.competitor_cache)


def _json(model: CamelModel) -> dict[str, Any]:
    """Events skip FastAPI's response serialisation, so apply the camelCase names here."""
    return model.model_dump(mode="json", by_alias=True)


@router.post("/competitors", response_class=EventSourceResponse)
async def find_competitors(
    body: CompetitorsRequest,
    service: Annotated[CompetitorService, Depends(get_competitor_service)],
) -> AsyncIterator[ServerSentEvent]:
    failed = 0
    async for result in service.find(body):
        if isinstance(result, FailedProduct):
            failed += 1
            yield ServerSentEvent(event="failed", data=_json(result))
        else:
            yield ServerSentEvent(event="product", data=_json(result))
    total = len(body.asins)
    summary = Summary(total=total, succeeded=total - failed, failed=failed)
    yield ServerSentEvent(event="done", data=_json(summary))
