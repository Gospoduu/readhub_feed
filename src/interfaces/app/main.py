# src/interfaces/app/main.py

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.interfaces.api.routers.v1 import excerpts, reactions
from src.services.feed import FeedCatalog
from src.settings.api import ApiSettings
from src.infra.rate_limit import rate_limit_redis
from src.interfaces.api.middleware.rate_limit import RateLimitMiddleware
from src.settings.rate_limit import RateLimitSettings


def create_app(settings: ApiSettings | None = None) -> FastAPI:
    api_settings = settings if settings is not None else ApiSettings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with rate_limit_redis(app):
            catalog = FeedCatalog(api_settings)
            app.state.feed_catalog = catalog
            try:
                yield
            finally:
                await catalog.aclose()

    app = FastAPI(title='Excerpts API', lifespan=lifespan)

    app.add_middleware(RateLimitMiddleware, service='feed', settings=RateLimitSettings())

    app.add_middleware(
        CORSMiddleware,
        allow_origins=api_settings.allowed_origins,
        allow_credentials=False,
        allow_methods=['GET', 'POST', 'PUT', 'DELETE'],
        allow_headers=['Authorization', 'Content-Type'],
        expose_headers=['Retry-After'],
    )

    app.include_router(excerpts.router, prefix='/api/v1')
    app.include_router(reactions.router, prefix='/api/v1')

    return app


app = create_app()
