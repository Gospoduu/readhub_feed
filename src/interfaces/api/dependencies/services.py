from fastapi import Request

from src.infra.repo.excerpts import ExcerptsRepository
from src.infra.repo.reactions import ReactionsRepository
from src.services.feed import FeedService
from src.services.reactions import ReactionsService


def get_feed_service(request: Request) -> FeedService:
    return FeedService(
        excerpts_repository=ExcerptsRepository(),
        reactions_repository=ReactionsRepository(),
        catalog=request.app.state.feed_catalog,
    )


def get_reactions_service() -> ReactionsService:
    return ReactionsService(repository=ReactionsRepository())