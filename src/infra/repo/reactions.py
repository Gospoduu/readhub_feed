# src/infra/repo/reactions.py

from typing import Any, TypedDict
import uuid

from sqlalchemy import delete, select, func, and_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from src.infra.models.public import reactions
from src.infra.repo.base import BaseRepository
from src.infra.schemas.reactions import Reaction

class ReactionCounts(TypedDict):
    likes: int
    dislikes: int

class ReactionsRepository(BaseRepository):
    model = reactions
    schema_class = Reaction

    async def create(
            self,
            connection: AsyncConnection,
            **kwargs: Any,
    ) -> Reaction:
        statement = insert(self.model).values(**kwargs)
        statement = statement.on_conflict_do_update(
            index_elements=[self.model.c.excerpt_id, self.model.c.user_id],
            set_={'reaction': statement.excluded.reaction},
        ).returning(self.model)

        result = await connection.execute(statement)
        return self.from_row(result.one())

    async def delete(self, connection: AsyncConnection, user_id: uuid.UUID, excerpt_id: uuid.UUID) -> bool:
        query = delete(self.model).where(and_(self.model.c.user_id == user_id, self.model.c.excerpt_id == excerpt_id))
        result = await connection.execute(query)
        return result.rowcount == 1

    async def get_counts_by_excerpt_ids(
        self,
        connection: AsyncConnection,
        excerpt_ids: list[uuid.UUID],
    ) -> dict[uuid.UUID, ReactionCounts]:
        if not excerpt_ids:
            return {}

        columns = self.model.c
        statement = (
            select(
                columns.excerpt_id,
                func.count().filter(columns.reaction == 1).label('likes'),
                func.count().filter(columns.reaction == -1).label('dislikes'),
            )
            .where(columns.excerpt_id.in_(excerpt_ids))
            .group_by(columns.excerpt_id)
        )

        counts: dict[uuid.UUID, ReactionCounts] = {
            excerpt_id: {'likes': 0, 'dislikes': 0}
            for excerpt_id in excerpt_ids
        }

        result = await connection.execute(statement)
        for excerpt_id, likes, dislikes in result:
            counts[excerpt_id] = {'likes': likes, 'dislikes': dislikes}

        return counts

