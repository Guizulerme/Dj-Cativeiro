import asyncio
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from services.models import Track
from services.player import MusicPlayer
from services.prefetch import PrefetchCache


def track(name):
    return Track(name, 'unused', url='https://youtu.be/example')


async def eventually(predicate):
    async with asyncio.timeout(2):
        while not predicate():
            await asyncio.sleep(0.001)


class PrefetchTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.calls = []
        self.paths = []
        self.active = 0
        self.peak = 0
        self.cancelled = []
        self.gate = asyncio.Event()
        self.gate.set()

    async def download(self, item, directory):
        self.calls.append(item.title)
        self.active += 1
        self.peak = max(self.active, self.peak)
        try:
            await self.gate.wait()
            path = Path(directory) / 'test.webm'
            path.write_bytes(b'test')
            self.paths.append(path)
            return str(path)
        except asyncio.CancelledError:
            self.cancelled.append(item.title)
            raise
        finally:
            self.active -= 1

    async def test_buffer_and_reuse(self):
        player = MusicPlayer()
        voice = Mock()
        voice.is_connected.return_value = True
        for name in 'ABCDE':
            player.add(track(name))
        play_gate = asyncio.Event()
        async def play(voice, file):
            await play_gate.wait()
            return None, 10
        with patch('services.player.download_audio', self.download), patch.object(player, '_play_file', side_effect=play):
            player.play_next(voice)
            await eventually(lambda: player.cache and len(player.cache.ready) == 4)
            self.assertEqual(self.calls, list('ABCD'))
            self.assertEqual(self.peak, 1)
            play_gate.set()
            await player.task
        self.assertEqual(self.calls, list('ABCDE'))
        self.assertTrue(all(not p.exists() for p in self.paths))

    async def test_move_remove_clear(self):
        player = MusicPlayer()
        voice = Mock()
        voice.is_connected.return_value = True
        for name in 'ABCDEF':
            player.add(track(name))
        play_gate = asyncio.Event()
        async def play(voice, file):
            await play_gate.wait()
            return None, 10
        with patch('services.player.download_audio', self.download), patch.object(player, '_play_file', side_effect=play):
            player.play_next(voice)
            await eventually(lambda: player.cache and len(player.cache.ready) == 4)
            old = self.paths[1]
            player.remove_track(1)
            await eventually(lambda: 'E' in self.calls)
            self.assertFalse(old.exists())
            player.move_track(4, 1)
            await eventually(lambda: 'F' in self.calls)
            player.clear_queue()
            await eventually(lambda: len(player.cache.ready) == 1)
            self.assertTrue(self.paths[0].exists())
            play_gate.set()
            await player.task
        self.assertTrue(all(not p.exists() for p in self.paths))

    async def test_cancel_obsolete_download(self):
        self.gate.clear()
        a, b = track('A'), track('B')
        cache = PrefetchCache(self.download)
        try:
            cache.update([a, b])
            await eventually(lambda: self.calls == ['A'])
            cache.update([b])
            await eventually(lambda: self.calls == ['A', 'B'])
            self.assertEqual(self.cancelled, ['A'])
            self.gate.set()
            await cache.get(b)
        finally:
            await cache.close()
        self.assertEqual(self.peak, 1)
        self.assertTrue(all(not p.exists() for p in self.paths))

    async def test_skip_during_download(self):
        self.gate.clear()
        player = MusicPlayer()
        voice = Mock()
        voice.is_connected.return_value = True
        voice.is_playing.return_value = voice.is_paused.return_value = False
        for name in 'AB':
            player.add(track(name))
        async def play(voice, file):
            return None, 10
        with patch('services.player.download_audio', self.download), patch.object(player, '_play_file', side_effect=play):
            player.play_next(voice)
            await eventually(lambda: self.calls == ['A'])
            self.assertTrue(player.skip(voice))
            await eventually(lambda: self.calls == ['A', 'B'])
            self.gate.set()
            await player.task
        self.assertEqual(self.cancelled, ['A'])
        self.assertEqual([t.title for t in player.history], ['B'])

    async def test_stop_cancels_and_cleans(self):
        self.gate.clear()
        player = MusicPlayer()
        voice = Mock()
        voice.is_connected.return_value = True
        player.add(track('A'))
        with patch('services.player.download_audio', self.download):
            player.play_next(voice)
            await eventually(lambda: self.calls == ['A'])
            task = player.task
            player.stop(voice)
            await asyncio.gather(task, return_exceptions=True)
        self.assertEqual(self.cancelled, ['A'])
        self.assertIsNone(player.cache)
        self.assertEqual(self.active, 0)

    async def test_failed_prefetch(self):
        async def download(item, directory):
            if item.title == 'A':
                raise OSError('Falha simulada')
            return await self.download(item, directory)
        a, b = track('A'), track('B')
        cache = PrefetchCache(download)
        try:
            cache.update([a, b])
            with self.assertRaises(RuntimeError):
                await cache.get(a)
            self.assertTrue(Path(await cache.get(b)).exists())
        finally:
            await cache.close()
