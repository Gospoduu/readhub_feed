from contextlib import asynccontextmanager

from fastapi import FastAPI
from redis.asyncio import Redis

from src.settings.redis import RedisSettings


RATE_LIMIT_SCRIPT = """
local count = redis.call('INCR', KEYS[1])
local ttl = redis.call('TTL', KEYS[1])
if count == 1 or ttl < 0 then
    redis.call('EXPIRE', KEYS[1], ARGV[1])
    ttl = tonumber(ARGV[1])
end
return {count, ttl}
"""


async def check_rate_limit(redis: Redis, key: str, *, window_seconds: int) -> tuple[int, int]:
    # One atomic operation across processes; expiry is never extended by spam.
    count, ttl = await redis.eval(RATE_LIMIT_SCRIPT, 1, key, window_seconds)
    return int(count), int(ttl)


@asynccontextmanager
async def rate_limit_redis(app: FastAPI):
    settings = RedisSettings()
    redis = Redis.from_url(
        settings.url, decode_responses=True, max_connections=settings.max_connections,
        socket_connect_timeout=settings.socket_timeout_seconds,
        socket_timeout=settings.socket_timeout_seconds,
    )
    app.state.redis = redis
    try:
        await redis.ping()
        yield redis
    finally:
        await redis.aclose()
