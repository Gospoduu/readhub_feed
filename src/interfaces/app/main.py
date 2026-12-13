# src/interfaces/app/main.py

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.interfaces.api.routers.v1 import excerpts, reactions
from src.services.feed import FeedCatalog
from src.settings.api import ApiSettings


def create_app(settings: ApiSettings | None = None) -> FastAPI:
    api_settings = settings if settings is not None else ApiSettings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        catalog = FeedCatalog(api_settings)
        app.state.feed_catalog = catalog

        try:
            yield
        finally:
            await catalog.aclose()

    app = FastAPI(title='Excerpts API', lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=api_settings.allowed_origins,
        allow_credentials=False,
        allow_methods=['GET', 'POST', 'PUT', 'DELETE'],
        allow_headers=['Authorization', 'Content-Type'],
    )

    app.include_router(excerpts.router, prefix='/api/v1')
    app.include_router(reactions.router, prefix='/api/v1')

    return app


app = create_app()