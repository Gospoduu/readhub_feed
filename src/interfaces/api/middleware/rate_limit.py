import logging
from collections.abc import Mapping

from redis.exceptions import RedisError
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from src.infra.rate_limit import check_rate_limit
from src.settings.rate_limit import RateLimitSettings

logger = logging.getLogger(__name__)


class RateLimitMiddleware:
    def __init__(
        self, app: ASGIApp, *, service: str, settings: RateLimitSettings,
        isolated_paths: Mapping[str, tuple[str, int]] | None = None,
    ) -> None:
        self.app = app
        self.service = service
        self.settings = settings
        self.isolated_paths = dict(isolated_paths or {})

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        path = scope.get('path', '')
        if (scope['type'] != 'http' or scope.get('method') == 'OPTIONS'
                or not (path == '/api' or path.startswith('/api/'))):
            await self.app(scope, receive, send)
            return
        client = scope.get('client')
        if not client:
            await self._respond(scope, receive, send, 400, 'Client address is unavailable')
            return

        # Do not trust X-Forwarded-For or arbitrary JWT claims. ASGI's client
        # address may only be rewritten by a correctly configured trusted proxy.
        bucket, limit = self.isolated_paths.get(path, ('public', self.settings.rate_limit))
        key = f'rate-limit:{self.service}:{bucket}:ip:{client[0]}'
        redis = getattr(scope['app'].state, 'redis', None)
        if redis is None:
            await self._respond(scope, receive, send, 503, 'Service temporarily unavailable')
            return
        try:
            count, ttl = await check_rate_limit(redis, key, window_seconds=self.settings.rate_window_seconds)
        except (RedisError, OSError, ValueError, TypeError):
            logger.warning('Redis rate limiting is unavailable')
            await self._respond(scope, receive, send, 503, 'Service temporarily unavailable')
            return
        if count > limit:
            await self._respond(scope, receive, send, 429, 'Too many requests',
                                headers={'Retry-After': str(max(ttl, 1))})
            return
        await self.app(scope, receive, send)

    @staticmethod
    async def _respond(scope, receive, send, status_code, detail, headers=None) -> None:
        response = JSONResponse(
            status_code=status_code, content={'detail': detail},
            headers={'Cache-Control': 'no-store', **(headers or {})},
        )
        await response(scope, receive, send)
