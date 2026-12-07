import asyncio
import threading
import unittest
from types import SimpleNamespace

from services.rate_limiter import (
    RequestLimiter, RateLimitError, allowed_duration
)


class RateLimiterTests(unittest.IsolatedAsyncioTestCase):

    def setUp(self):
        self.now = 100
        self.limiter = RequestLimiter(clock=lambda: self.now)

    async def search(self, guild=1, user=1, cooldown=3, lookup=str,
                     timeout=1):
        return await self.limiter.search(
            guild, user, cooldown, lookup, 'link', timeout=timeout
        )

    async def test_accepts_first_request(self):
        self.assertEqual(await self.search(), 'link')

    async def test_cooldown_expires(self):
        await self.search()
        with self.assertRaises(RateLimitError):
            await self.search()
        self.now += 3
        self.assertEqual(await self.search(), 'link')

    async def test_playlist_cooldown_shared_with_video(self):
        await self.search(cooldown=15)
        self.now += 3
        with self.assertRaises(RateLimitError):
            await self.search(cooldown=3)
        self.now += 12
        self.assertEqual(await self.search(), 'link')

    async def test_different_users_and_guilds(self):
        await self.search()
        self.assertEqual(await self.search(user=2), 'link')
        self.assertEqual(await self.search(guild=2), 'link')

    async def test_concurrent_search_same_guild(self):
        gate = threading.Event()
        started = threading.Event()

        def slow(link):
            started.set()
            gate.wait(3)
            return link

        task = asyncio.create_task(self.search(lookup=slow))
        try:
            self.assertTrue(await asyncio.to_thread(started.wait, 1))
            with self.assertRaises(RateLimitError):
                await self.search(user=2)
            self.assertEqual(await self.search(guild=2), 'link')
        finally:
            gate.set()
            await task

    async def test_timeout_keeps_slot_until_thread_finishes(self):
        gate = threading.Event()

        def slow(link):
            gate.wait(3)
            return link

        try:
            with self.assertRaises(TimeoutError):
                await self.search(lookup=slow, timeout=0.02)
            with self.assertRaises(RateLimitError):
                await self.search(user=2)
        finally:
            gate.set()
            for _ in range(100):
                if not self.limiter.active:
                    break
                await asyncio.sleep(0.01)

        self.assertEqual(await self.search(user=2), 'link')

    async def test_failure_releases_slot(self):
        def fail(link):
            raise ValueError('falha simulada')

        with self.assertRaises(ValueError):
            await self.search(lookup=fail)

        self.assertEqual(await self.search(user=2), 'link')

    async def test_cancelled_command_keeps_slot(self):
        gate = threading.Event()
        started = threading.Event()

        def slow(link):
            started.set()
            gate.wait(3)
            return link

        task = asyncio.create_task(self.search(lookup=slow))
        try:
            self.assertTrue(await asyncio.to_thread(started.wait, 1))
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            with self.assertRaises(RateLimitError):
                await self.search(user=2)
        finally:
            gate.set()
            for _ in range(100):
                if not self.limiter.active:
                    break
                await asyncio.sleep(0.01)

        self.assertEqual(await self.search(user=2), 'link')


class DurationTests(unittest.TestCase):

    def test_duration_boundary(self):
        for duration in (1, 899, 900):
            with self.subTest(duration=duration):
                self.assertTrue(allowed_duration(
                    SimpleNamespace(duration=duration), 900
                ))

    def test_invalid_or_excessive_duration(self):
        for duration in (None, 0, -1, 901, float('nan'),
                         float('inf'), '120', True):
            with self.subTest(duration=duration):
                self.assertFalse(allowed_duration(
                    SimpleNamespace(duration=duration), 900
                ))


if __name__ == '__main__':
    unittest.main()
