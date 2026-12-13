# src/infra/repo/excerpts.py

from datetime import datetime
from uuid import UUID

from sqlalchemy import select, tuple_
from sqlalchemy.ext.asyncio import AsyncConnection

from src.infra.models.public import excerpts
from src.infra.repo.base import BaseRepository
from src.infra.schemas.excerpts import Excerpt


class ExcerptsRepository(BaseRepository):
    model = excerpts
    schema_class = Excerpt

    async def get_feed_batch(
        self,
        connection: AsyncConnection,
        *,
        limit: int,
        after: tuple[datetime, UUID] | None = None,
    ) -> list[Excerpt]:
        columns = self.model.c
        statement = select(self.model)

        if after is not None:
            statement = statement.where(
                tuple_(columns.created_at, columns.id) < after
            )

        statement = statement.order_by(
            columns.created_at.desc(),
            columns.id.desc(),
        ).limit(limit)

        result = await connection.execute(statement)
        return [self.from_row(row) for row in result]

    async def get_feed_batch_by_book_ids(
            self,
            connection: AsyncConnection,
            *,
            book_ids: list[UUID],
            limit: int,
            after: tuple[datetime, UUID] | None = None,
    ) -> list[Excerpt]:
        if not book_ids:
            return []

        columns = self.model.c
        statement = select(self.model).where(columns.book_id.in_(book_ids))

        if after is not None:
            statement = statement.where(
                tuple_(columns.created_at, columns.id) < after
            )

        statement = statement.order_by(
            columns.created_at.desc(),
            columns.id.desc(),
        ).limit(limit)

        result = await connection.execute(statement)
        return [self.from_row(row) for row in result]