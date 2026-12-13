# src/services/feed.py

import uuid
from datetime import datetime
from collections import defaultdict

from pydantic import BaseModel
from httpx import AsyncClient

from src.infra.db_engine import get_connection
from src.infra.repo.excerpts import ExcerptsRepository
from src.infra.repo.reactions import ReactionsRepository
from src.infra.schemas.excerpts import Excerpt
from src.infra.schemas.dto.excerpts import CreateExcerptRequest
from src.settings.api import ApiSettings


class FeedCursor(BaseModel):
    created_at: datetime
    id: uuid.UUID


class FeedSource(BaseModel):
    book_title: str
    author_id: uuid.UUID
    author_name: str


class FeedItem(Excerpt):
    book_title: str
    author_id: uuid.UUID
    author_name: str
    likes: int
    dislikes: int


class FeedPage(BaseModel):
    items: list[FeedItem]
    next_cursor: FeedCursor | None


class FeedCatalog:
    def __init__(
            self,
            api_settings: ApiSettings,
    ):
        self._client = AsyncClient(base_url=str(api_settings.base_url))

    async def aclose(self):
        await self._client.aclose()

    async def get_published_sources(
            self,
            sources: set[tuple[uuid.UUID, uuid.UUID]],
    ) -> dict[tuple[uuid.UUID, uuid.UUID], FeedSource]:
        chapters_by_book: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
        for book_id, chapter_id in sources:
            chapters_by_book[book_id].add(chapter_id)


        published: dict[tuple[uuid.UUID, uuid.UUID], FeedSource] = {}

        for book_id, chapter_ids in chapters_by_book.items():
            book_response = await self._client.get(f'books/{book_id}')
            if book_response.status_code == 404:
                continue
            book_response.raise_for_status()
            book = book_response.json()

            chapters_response = await self._client.get(f'books/{book_id}/chapters')
            if chapters_response.status_code == 404:
                continue
            chapters_response.raise_for_status()

            published_ids = {
                uuid.UUID(chapter['id'])
                for chapter in chapters_response.json()
            }
            visible_ids = chapter_ids & published_ids
            if not visible_ids:
                continue

            author = book['author']
            source = FeedSource(
                book_title=book['title'],
                author_id=uuid.UUID(author['id']),
                author_name=author['display_name'],
            )
            for chapter_id in visible_ids:
                published[(book_id, chapter_id)] = source

        return published

    async def ensure_book_owner(
            self,
            book_id: uuid.UUID,
            *,
            access_token: str,
    ) -> None:
        response = await self._client.get(
            f'books/me/{book_id}',
            headers={'Authorization': f'Bearer {access_token}'},
        )
        response.raise_for_status()

    async def validate_excerpt(
            self,
            *,
            book_id: uuid.UUID,
            chapter_id: uuid.UUID,
            text: str,
            access_token: str,
    ) -> None:
        response = await self._client.post(
            f'books/{book_id}/chapters/{chapter_id}/validate-excerpt',
            json={'text': text},
            headers={'Authorization': f'Bearer {access_token}'},
        )

        response.raise_for_status()
        if response.status_code != 204:
            raise RuntimeError(
                f'Expected 204 from catalog, got {response.status_code}'
            )

    async def get_published_book_ids_by_author(self, author_id: uuid.UUID) -> list[uuid.UUID]:
        response = await self._client.get(f'books/authors/{author_id}/published')
        response.raise_for_status()
        return [uuid.UUID(book_id) for book_id in response.json()['books']]


class FeedService:
    def __init__(
        self,
        excerpts_repository: ExcerptsRepository,
        reactions_repository: ReactionsRepository,
        catalog: FeedCatalog,

    ) -> None:
        self._excerpts = excerpts_repository
        self._reactions = reactions_repository
        self._catalog = catalog

    async def get_page(
        self,
        *,
        limit: int = 20,
        cursor: FeedCursor | None = None,
    ) -> FeedPage:
        if not 1 <= limit <= 100:
            raise ValueError('limit must be between 1 and 100')

        after = (cursor.created_at, cursor.id) if cursor else None
        batch_size = limit + 1
        visible: list[tuple[Excerpt, FeedSource]] = []

        while len(visible) <= limit:
            async with get_connection() as conn:
                batch = await self._excerpts.get_feed_batch(
                    conn,
                    limit=batch_size,
                    after=after,
                )

            if not batch:
                break

            sources = await self._catalog.get_published_sources(
                {(excerpt.book_id, excerpt.chapter_id) for excerpt in batch}
            )

            for excerpt in batch:
                source = sources.get((excerpt.book_id, excerpt.chapter_id))
                if source is not None:
                    visible.append((excerpt, source))
                    if len(visible) > limit:
                        break

            if len(batch) < batch_size:
                break

            after = (batch[-1].created_at, batch[-1].id)

        page = visible[:limit]
        if not page:
            return FeedPage(items=[], next_cursor=None)

        async with get_connection() as conn:
            counts = await self._reactions.get_counts_by_excerpt_ids(
                conn,
                [excerpt.id for excerpt, _ in page],
            )

        items = [
            FeedItem(
                **excerpt.model_dump(),
                **source.model_dump(),
                **counts[excerpt.id],
            )
            for excerpt, source in page
        ]

        next_cursor = None
        if len(visible) > limit:
            last = page[-1][0]
            next_cursor = FeedCursor(created_at=last.created_at, id=last.id)

        return FeedPage(items=items, next_cursor=next_cursor)

    async def create_excerpt(
            self,
            req: CreateExcerptRequest,
            *,
            access_token: str,
    ) -> Excerpt:
        await self._catalog.validate_excerpt(
            book_id=req.book_id,
            chapter_id=req.chapter_id,
            text=req.text,
            access_token=access_token,
        )

        async with get_connection() as conn:
            return await self._excerpts.create(
                conn,
                book_id=req.book_id,
                chapter_id=req.chapter_id,
                text=req.text,
            )

    async def delete_excerpt(
            self,
            excerpt_id: uuid.UUID,
            *,
            access_token: str,
    ) -> bool:
        async with get_connection() as conn:
            excerpt = await self._excerpts.get_one_by_id(conn, excerpt_id)

        if excerpt is None:
            return False

        await self._catalog.ensure_book_owner(
            excerpt.book_id,
            access_token=access_token,
        )

        async with get_connection() as conn:
            return await self._excerpts.delete_by_id(conn, excerpt_id)

    async def get_excerpts_by_author(
        self,
        author_id: uuid.UUID,
        *,
        limit: int = 20,
        cursor: FeedCursor | None = None,
    ) -> FeedPage:
        if not 1 <= limit <= 100:
            raise ValueError('limit must be between 1 and 100')

        after = (cursor.created_at, cursor.id) if cursor else None
        batch_size = limit + 1
        visible: list[tuple[Excerpt, FeedSource]] = []

        book_ids = await self._catalog.get_published_book_ids_by_author(author_id)

        while len(visible) <= limit:
            async with get_connection() as conn:
                batch = await self._excerpts.get_feed_batch_by_book_ids(
                    conn,
                    book_ids=book_ids,
                    limit=batch_size,
                    after=after,
                )

            if not batch:
                break

            sources = await self._catalog.get_published_sources(
                {(excerpt.book_id, excerpt.chapter_id) for excerpt in batch}
            )

            for excerpt in batch:
                source = sources.get((excerpt.book_id, excerpt.chapter_id))
                if source is not None:
                    visible.append((excerpt, source))
                    if len(visible) > limit:
                        break

            if len(batch) < batch_size:
                break

            after = (batch[-1].created_at, batch[-1].id)

        page = visible[:limit]
        if not page:
            return FeedPage(items=[], next_cursor=None)

        async with get_connection() as conn:
            counts = await self._reactions.get_counts_by_excerpt_ids(
                conn,
                [excerpt.id for excerpt, _ in page],
            )

        items = [
            FeedItem(
                **excerpt.model_dump(),
                **source.model_dump(),
                **counts[excerpt.id],
            )
            for excerpt, source in page
        ]

        next_cursor = None
        if len(visible) > limit:
            last = page[-1][0]
            next_cursor = FeedCursor(created_at=last.created_at, id=last.id)

        return FeedPage(items=items, next_cursor=next_cursor)
