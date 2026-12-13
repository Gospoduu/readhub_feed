from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Annotated
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.security import HTTPAuthorizationCredentials

from src.infra.schemas.dto.excerpts import CreateExcerptRequest
from src.infra.schemas.excerpts import Excerpt
from src.interfaces.api.dependencies.auth import (
    bearer,
    get_current_user_id,
    unauthorized,
)
from src.services.feed import FeedCursor, FeedPage, FeedService
from src.interfaces.api.dependencies.services import get_feed_service


router = APIRouter(tags=['excerpts'])


def get_access_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    _user_id: Annotated[UUID, Depends(get_current_user_id)],
) -> str:
    if credentials is None:
        raise unauthorized()

    return credentials.credentials


FeedDependency = Annotated[FeedService, Depends(get_feed_service)]
AccessToken = Annotated[str, Depends(get_access_token)]
FeedLimit = Annotated[int, Query(ge=1, le=100)]


def get_feed_cursor(
    after_created_at: datetime | None = None,
    after_id: UUID | None = None,
) -> FeedCursor | None:
    if after_created_at is None and after_id is None:
        return None

    if after_created_at is None or after_id is None:
        raise HTTPException(422, 'Pass both after_created_at and after_id')

    return FeedCursor(created_at=after_created_at, id=after_id)


CursorDependency = Annotated[FeedCursor | None, Depends(get_feed_cursor)]


@contextmanager
def handle_catalog_errors(*, write: bool = False) -> Iterator[None]:
    try:
        yield
    except httpx.TimeoutException as exc:
        raise HTTPException(504, 'Catalog request timed out') from exc
    except httpx.RequestError as exc:
        raise HTTPException(502, 'Catalog unavailable') from exc
    except httpx.HTTPStatusError as exc:
        status_code = exc.response.status_code

        if write and status_code == 401:
            raise unauthorized() from exc
        if write and status_code == 403:
            raise HTTPException(403, 'Catalog denied access') from exc
        if write and status_code == 404:
            raise HTTPException(404, 'Book, chapter or excerpt not found') from exc
        if write and status_code == 422:
            raise HTTPException(422, 'Catalog could not validate the excerpt') from exc

        raise HTTPException(502, 'Unexpected response from catalog') from exc


@router.get('/feed', response_model=FeedPage)
async def get_feed(
    service: FeedDependency,
    cursor: CursorDependency,
    limit: FeedLimit = 20,
) -> FeedPage:
    with handle_catalog_errors():
        return await service.get_page(limit=limit, cursor=cursor)


@router.get('/feed/authors/{author_id}', response_model=FeedPage)
async def get_author_feed(
    author_id: UUID,
    service: FeedDependency,
    cursor: CursorDependency,
    limit: FeedLimit = 20,
) -> FeedPage:
    with handle_catalog_errors():
        return await service.get_excerpts_by_author(
            author_id,
            limit=limit,
            cursor=cursor,
        )


@router.post('/excerpts', response_model=Excerpt, status_code=201)
async def create_excerpt(
    body: CreateExcerptRequest,
    service: FeedDependency,
    access_token: AccessToken,
) -> Excerpt:
    with handle_catalog_errors(write=True):
        return await service.create_excerpt(body, access_token=access_token)


@router.delete('/excerpts/{excerpt_id}', status_code=204, response_class=Response)
async def delete_excerpt(
    excerpt_id: UUID,
    service: FeedDependency,
    access_token: AccessToken,
) -> Response:
    with handle_catalog_errors(write=True):
        deleted = await service.delete_excerpt(
            excerpt_id,
            access_token=access_token,
        )

    if not deleted:
        raise HTTPException(404, 'Excerpt not found')

    return Response(status_code=204)