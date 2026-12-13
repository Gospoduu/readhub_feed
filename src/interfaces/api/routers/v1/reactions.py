from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError

from src.infra.schemas.dto.reactions import (
    AddReactionRequest,
    DeleteReactionRequest,
)
from src.interfaces.api.dependencies.auth import get_current_user_id
from src.services.reactions import DeleteReactionError, ReactionsService
from src.interfaces.api.dependencies.services import get_reactions_service


router = APIRouter(prefix='/excerpts', tags=['reactions'])


class SetReactionBody(BaseModel):
    reaction: Literal[-1, 1]


ReactionsDependency = Annotated[ReactionsService, Depends(get_reactions_service)]
UserId = Annotated[UUID, Depends(get_current_user_id)]


@router.put('/{excerpt_id}/reaction', status_code=204, response_class=Response)
async def set_reaction(
    excerpt_id: UUID,
    body: SetReactionBody,
    user_id: UserId,
    service: ReactionsDependency,
) -> Response:
    try:
        await service.add_reaction(
            user_id,
            AddReactionRequest(excerpt_id=excerpt_id, reaction=body.reaction),
        )
    except IntegrityError as exc:
        # Единственный внешний ключ reactions ссылается на excerpts.
        sqlstate = getattr(exc.orig, 'sqlstate', None) or getattr(
            exc.orig, 'pgcode', None
        )
        if sqlstate == '23503':
            raise HTTPException(404, 'Excerpt not found') from exc
        raise

    return Response(status_code=204)


@router.delete('/{excerpt_id}/reaction', status_code=204, response_class=Response)
async def delete_reaction(
    excerpt_id: UUID,
    user_id: UserId,
    service: ReactionsDependency,
) -> Response:
    try:
        await service.delete_reaction(
            user_id,
            DeleteReactionRequest(excerpt_id=excerpt_id),
        )
    except DeleteReactionError:
        # В текущем сервисе это означает, что реакции уже нет.
        pass

    return Response(status_code=204)