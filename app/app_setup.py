"""Builds the application: middleware, error handlers, routes and connections."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.common.cache import ResultCache
from app.common.constants import API_PREFIX, APP_NAME, INTERNAL_API_KEY_HEADER
from app.common.errors import register_exception_handlers
from app.common.logging import configure_logging
from app.common.middleware import RequestMiddleware
from app.common.monitoring import init_monitoring
from app.config.settings import Settings, get_settings
from app.database.connections import Connections
from app.integrations.browser.client import BrowserClient
from app.integrations.llm.client import build_llm_client
from app.modules.competitor_count.controller import router as competitor_count_router
from app.modules.competitor_count.service import CACHE_SECONDS as COUNT_CACHE_SECONDS
from app.modules.health.controller import router as health_router
from app.modules.identity.controller import router as identity_router
from app.modules.internal.controller import router as internal_router
from app.modules.listing.controller import router as listing_router
from app.modules.offers.controller import router as offers_router
from app.modules.pricing.controller import router as pricing_router
from app.modules.product_form.controller import router as product_form_router
from app.modules.product_form.service import CACHE_SECONDS as PRODUCT_FORM_CACHE_SECONDS
from app.modules.scrapping.amazon.competitors.controller import router as competitors_router
from app.modules.scrapping.amazon.controller import router as amazon_router


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level, settings.app_env)
    # Before FastAPI() is built, so Sentry can instrument it.
    init_monitoring(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.connections = Connections.open(settings)
        app.state.llm = build_llm_client(settings)
        app.state.browser = BrowserClient()
        app.state.review_cache = ResultCache()
        app.state.competitor_cache = ResultCache()
        app.state.competitor_count_cache = ResultCache(COUNT_CACHE_SECONDS)
        app.state.product_form_cache = ResultCache(PRODUCT_FORM_CACHE_SECONDS)
        yield
        await app.state.browser.close()
        await app.state.llm.close()
        await app.state.connections.close()

    app = FastAPI(
        title=APP_NAME,
        lifespan=lifespan,
        docs_url=None if settings.is_production else "/docs",
        redoc_url=None,
        openapi_url=None if settings.is_production else "/openapi.json",
    )
    app.dependency_overrides[get_settings] = lambda: settings
    _add_middleware(app, settings)
    register_exception_handlers(app)
    _add_routes(app)
    return app


def _add_middleware(app: FastAPI, settings: Settings) -> None:
    app.add_middleware(RequestMiddleware)
    # Added last so it is outermost: error responses also get CORS headers.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", INTERNAL_API_KEY_HEADER],
    )


def _add_routes(app: FastAPI) -> None:
    api = APIRouter(prefix=API_PREFIX)
    api.include_router(health_router)
    api.include_router(internal_router)
    api.include_router(pricing_router)
    api.include_router(listing_router)
    api.include_router(offers_router)
    api.include_router(identity_router)
    api.include_router(product_form_router)
    api.include_router(amazon_router)
    api.include_router(competitors_router)
    api.include_router(competitor_count_router)
    app.include_router(api)
