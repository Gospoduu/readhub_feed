import asyncio
import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis
from redis.exceptions import ConnectionError as RedisConnectionError

from src.infra.rate_limit import rate_limit_redis
from src.interfaces.api.middleware.rate_limit import RateLimitMiddleware
from src.settings.rate_limit import RateLimitSettings

SERVICE = 'feed'


def make_app(namespace, *, redis=None, limit=3, window=60):
    settings = RateLimitSettings(rate_limit=limit, rate_window_seconds=window, _env_file=None)
    app = FastAPI()
    if redis is not None:
        app.state.redis = redis
    app.state.calls = 0
    policies = {
        '/api/v1/internal/reading-access/check': ('internal', 2),
        '/api/v1/payments/yookassa/webhook': ('webhook', 2),
    } if SERVICE == 'commerce' else {}
    app.add_middleware(RateLimitMiddleware, service=namespace, settings=settings, isolated_paths=policies)
    app.add_middleware(CORSMiddleware, allow_origins=['https://front.test'],
                       allow_methods=['GET', 'POST'], allow_headers=['Authorization'],
                       expose_headers=['Retry-After'])

    @app.api_route('/api/{path:path}', methods=['GET', 'POST'])
    async def handle(path: str):
        app.state.calls += 1
        return {'ok': True}

    @app.get('/health')
    async def health():
        return {'status': 'ok'}

    return app


class RateLimitFailureTests(unittest.IsolatedAsyncioTestCase):
    async def test_missing_or_failed_redis_blocks_handler(self):
        for redis in [None, SimpleNamespace(eval=AsyncMock(side_effect=RedisConnectionError('private details')))]:
            app = make_app('failure-test', redis=redis)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as api:
                response = await api.get('/api/v1/test')
                self.assertEqual(response.status_code, 503)
                self.assertEqual(app.state.calls, 0)
                self.assertNotIn('private details', response.text)

    async def test_preflight_and_non_api_routes_do_not_need_redis(self):
        app = make_app('preflight-test')
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as api:
            self.assertEqual((await api.get('/health')).status_code, 200)
            response = await api.options('/api/v1/test', headers={
                'Origin': 'https://front.test', 'Access-Control-Request-Method': 'POST',
            })
            self.assertEqual(response.status_code, 200)
            self.assertEqual(app.state.calls, 0)

    async def test_redis_closed_even_if_startup_ping_fails(self):
        redis = SimpleNamespace(ping=AsyncMock(side_effect=RedisConnectionError()), aclose=AsyncMock())
        with patch('src.infra.rate_limit.Redis.from_url', return_value=redis):
            with self.assertRaises(RedisConnectionError):
                async with rate_limit_redis(FastAPI()):
                    self.fail('startup must not succeed')
        redis.aclose.assert_awaited_once()

    async def test_actual_application_has_global_limiter_before_routing(self):
        env = {
            'DATABASE_URL': 'postgresql+asyncpg://localhost/rate_limit_test',
            'API_ALLOWED_ORIGINS': '["https://front.test"]',
            'API_FRONTEND_URL': 'https://front.test',
            'API_BASE_URL': 'http://books.test/api/v1/',
        }
        with patch.dict(os.environ, env):
            from src.interfaces.app.main import app
        previous = getattr(app.state, 'redis', None)
        app.state.redis = SimpleNamespace(eval=AsyncMock(return_value=[10**9, 60]))
        try:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as api:
                response = await api.get('/api/v1/nonexistent-route')
                self.assertEqual(response.status_code, 429)
                self.assertEqual(response.headers['retry-after'], '60')
        finally:
            app.state.redis = previous


@unittest.skipUnless(os.getenv('RATE_LIMIT_TEST_REDIS_URL'), 'test Redis not configured')
class RedisRateLimitTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.redis = Redis.from_url(os.environ['RATE_LIMIT_TEST_REDIS_URL'], decode_responses=True)
        await self.redis.ping()
        self.namespace = SERVICE + '-test-' + uuid4().hex
        self.app = make_app(self.namespace, redis=self.redis)
        self.api = httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app), base_url='http://test')

    async def asyncTearDown(self):
        await self.api.aclose()
        # Delete only this test's random namespace, never shared service data.
        keys = [key async for key in self.redis.scan_iter(match=f'rate-limit:{self.namespace}*')]
        if keys:
            await self.redis.delete(*keys)
        await self.redis.aclose()

    async def test_limit_is_shared_across_routes_methods_and_query_strings(self):
        for method, path in [('GET', '/api/v1/one'), ('POST', '/api/v1/two'), ('GET', '/api/v1/one?q=changed')]:
            self.assertEqual((await self.api.request(method, path)).status_code, 200)
        response = await self.api.get('/api/v1/another')
        self.assertEqual(response.status_code, 429)
        self.assertGreaterEqual(int(response.headers['retry-after']), 1)
        self.assertEqual(response.headers['cache-control'], 'no-store')
        self.assertEqual(self.app.state.calls, 3)

    async def test_concurrent_requests_cannot_exceed_limit(self):
        responses = await asyncio.gather(*(self.api.get('/api/v1/test') for _ in range(12)))
        self.assertEqual(sum(response.status_code == 200 for response in responses), 3)
        self.assertEqual(sum(response.status_code == 429 for response in responses), 9)
        self.assertEqual(self.app.state.calls, 3)

    async def test_workers_share_counter_but_services_and_ips_do_not(self):
        other_app = make_app(self.namespace, redis=self.redis)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=other_app), base_url='http://test') as worker:
            self.assertEqual((await self.api.get('/api/a')).status_code, 200)
            self.assertEqual((await worker.get('/api/b')).status_code, 200)
            self.assertEqual((await self.api.get('/api/a')).status_code, 200)
            self.assertEqual((await worker.get('/api/b')).status_code, 429)
        other_service = make_app(self.namespace + '-other-service', redis=self.redis)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=other_service), base_url='http://test') as api:
            self.assertEqual((await api.get('/api/a')).status_code, 200)
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=self.app, client=('192.0.2.10', 1234)), base_url='http://test',
        ) as other_ip:
            self.assertEqual((await other_ip.get('/api/a')).status_code, 200)

    async def test_spoofed_forwarding_headers_do_not_reset_budget(self):
        for i in range(3):
            response = await self.api.get('/api/a', headers={'X-Forwarded-For': f'192.0.2.{i}', 'X-Real-IP': f'192.0.2.{i}'})
            self.assertEqual(response.status_code, 200)
        self.assertEqual((await self.api.get('/api/a', headers={'X-Forwarded-For': '198.51.100.1'})).status_code, 429)

    async def test_window_expires_without_spam_extending_it(self):
        app = make_app(self.namespace + '-expiry', redis=self.redis, limit=1, window=1)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as api:
            self.assertEqual((await api.get('/api/a')).status_code, 200)
            self.assertEqual((await api.get('/api/a')).status_code, 429)
            await asyncio.sleep(1.1)
            self.assertEqual((await api.get('/api/a')).status_code, 200)

    async def test_persistent_counter_is_repaired_with_an_expiry(self):
        key = f'rate-limit:{self.namespace}:public:ip:127.0.0.1'
        await self.redis.set(key, '100')
        self.assertEqual((await self.api.get('/api/a')).status_code, 429)
        self.assertGreater(await self.redis.ttl(key), 0)

    async def test_rate_limit_response_preserves_cors(self):
        for _ in range(3):
            await self.api.get('/api/a')
        response = await self.api.get('/api/a', headers={'Origin': 'https://front.test'})
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.headers['access-control-allow-origin'], 'https://front.test')
        self.assertIn('Retry-After', response.headers['access-control-expose-headers'])

    @unittest.skipUnless(SERVICE == 'commerce', 'separate buckets are specific to Commerce')
    async def test_reading_and_webhook_budgets_are_separate_and_still_bounded(self):
        for _ in range(3):
            await self.api.get('/api/a')
        self.assertEqual((await self.api.get('/api/a')).status_code, 429)
        for path in ['/api/v1/internal/reading-access/check', '/api/v1/payments/yookassa/webhook']:
            for _ in range(2):
                self.assertEqual((await self.api.post(path)).status_code, 200)
            self.assertEqual((await self.api.post(path)).status_code, 429)


if __name__ == '__main__':
    unittest.main()
