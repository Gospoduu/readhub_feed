import uuid

from src.infra.repo.reactions import ReactionsRepository
from src.infra.schemas.dto.reactions import AddReactionRequest, DeleteReactionRequest
from src.infra.db_engine import get_connection

class NoneReactionError(ValueError):
    pass

class DeleteReactionError(ValueError):
    pass

class ReactionsService:
    def __init__(self, repository: ReactionsRepository):
        self._repository = repository
        self._connection_factory = get_connection

    async def add_reaction(self, user_id: uuid.UUID, req: AddReactionRequest):
        async with self._connection_factory() as conn:
            reaction = await self._repository.create(
                conn,
                user_id=user_id,
                **req.model_dump(),
            )
            if reaction is None:
                raise NoneReactionError()
    async def delete_reaction(
            self,
            user_id: uuid.UUID,
            req: DeleteReactionRequest,
    ):
        async with self._connection_factory() as conn:
            res = await self._repository.delete(conn, user_id=user_id, excerpt_id=req.excerpt_id)
            if res != 1:
                raise DeleteReactionError()
            return
