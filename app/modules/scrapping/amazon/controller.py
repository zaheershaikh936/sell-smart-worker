"""HTTP only: call one service method and return the result."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Request

from app.common.responses import ErrorResponse, SuccessResponse
from app.common.security import require_internal_key
from app.integrations.amazon.client import (
    AmazonClient,
    AmazonNotFoundError,
    AmazonUnavailableError,
)
from app.integrations.browser.client import BrowserClient
from app.modules.scrapping.amazon.dto import ProductReviews
from app.modules.scrapping.amazon.service import AmazonReviewService

router = APIRouter(
    prefix="/scrapping/amazon",
    tags=["scrapping: amazon"],
    dependencies=[Depends(require_internal_key)],
    responses={code: {"model": ErrorResponse} for code in (400, 401, 404, 502)},
)


def get_browser(request: Request) -> BrowserClient:
    browser: BrowserClient = request.app.state.browser
    return browser


def get_review_service(
    request: Request, browser: Annotated[BrowserClient, Depends(get_browser)]
) -> AmazonReviewService:
    return AmazonReviewService(AmazonClient(browser), request.app.state.review_cache)


@router.get("/reviews/{asin}")
async def get_reviews(
    service: Annotated[AmazonReviewService, Depends(get_review_service)],
    asin: Annotated[str, Path(pattern="^[A-Za-z0-9]{10}$")],
    refresh: bool = False,
) -> SuccessResponse[ProductReviews]:
    try:
        result = await service.reviews(asin.upper(), refresh)
    except AmazonNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except AmazonUnavailableError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    missing = bool(result.rating_count) and not result.reviews
    message = "Ratings fetched; Amazon showed no reviews" if missing else "Reviews fetched"
    return SuccessResponse(message=message, data=result)
