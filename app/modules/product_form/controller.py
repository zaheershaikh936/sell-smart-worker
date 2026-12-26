"""HTTP only: call one service method and return the result."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.common.llm_errors import llm_http_errors
from app.common.responses import ErrorResponse, SuccessResponse
from app.common.security import require_internal_key
from app.integrations.llm.client import LlmDep
from app.modules.product_form.dto import ProductForm, QuestionsRequest
from app.modules.product_form.service import ProductFormService

router = APIRouter(
    prefix="/product-form",
    tags=["product form"],
    dependencies=[Depends(require_internal_key)],
    responses={code: {"model": ErrorResponse} for code in (400, 401, 429, 502, 503)},
)


def get_product_form_service(request: Request, llm: LlmDep) -> ProductFormService:
    return ProductFormService(llm, request.app.state.product_form_cache)


@router.post("/questions")
async def product_questions(
    body: QuestionsRequest,
    service: Annotated[ProductFormService, Depends(get_product_form_service)],
) -> SuccessResponse[ProductForm]:
    with llm_http_errors():
        result = await service.questions(body.product_name)
    return SuccessResponse(message="Questions ready", data=result)
