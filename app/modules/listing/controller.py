"""HTTP only: turns the service's events into Server-Sent Events."""

import logging
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.sse import EventSourceResponse, ServerSentEvent

from app.common.llm_errors import llm_status
from app.common.responses import ErrorResponse, SuccessResponse
from app.common.security import require_internal_key
from app.integrations.llm.client import LlmDep, LlmError
from app.modules.listing.dto import SuggestListingRequest
from app.modules.listing.service import ListingService

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/listing",
    tags=["listing"],
    dependencies=[Depends(require_internal_key)],
    responses={code: {"model": ErrorResponse} for code in (400, 401)},
)


def get_listing_service(llm: LlmDep) -> ListingService:
    return ListingService(llm)


@router.post("/suggest", response_class=EventSourceResponse)
async def suggest_listing(
    request: SuggestListingRequest,
    service: Annotated[ListingService, Depends(get_listing_service)],
) -> AsyncIterator[ServerSentEvent]:
    # The 200 status is already sent, so failures arrive as an `error` event.
    try:
        async for name, data in service.suggest(request):
            if name == "done":
                data = SuccessResponse(message="Listing suggested", data=data)
            yield ServerSentEvent(event=name, data=data)
    except LlmError as error:
        yield _error_event(llm_status(error), str(error))
    except Exception:
        logger.exception("Listing stream failed")
        yield _error_event(500, "Internal server error")


def _error_event(status: int, message: str) -> ServerSentEvent:
    return ServerSentEvent(event="error", data=ErrorResponse(status=status, message=message))
