import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from services.database import Database
from services.models import Track
from services.player import MusicPlayer


class HistoryIntegrationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db = Database(Path(directory.name) / 'history.db')
        self.db.initialize()
        self.player = MusicPlayer(database=self.db, guild_id=123)
        self.voice = MagicMock()
        self.voice.is_connected.return_value = True
        self.cache = MagicMock()
        self.cache.get = AsyncMock(return_value='fake.audio')
        self.cache.close = AsyncMock()
        cache_patch = patch('services.player.PrefetchCache', return_value=self.cache)
        cache_patch.start()
        self.addCleanup(cache_patch.stop)

    async def play(self, outcomes, titles=('A',)):
        for title in titles:
            self.player.add(Track(title=title, source='fake',
                                  url='https://example.org/' + title, duration=10))
        with patch.object(self.player, '_play_file', new=AsyncMock(side_effect=outcomes)):
            self.assertTrue(self.player.play_next(self.voice))
            await self.player.task

    async def test_play_is_persisted_and_ram_preserved(self):
        await self.play([(None, 10)])
        reopened = Database(self.db.path)
        self.assertEqual(reopened.get_history(123)[0]['title'], 'A')
        self.assertEqual(self.player.history[0].title, 'A')

    async def test_failed_play_is_not_recorded(self):
        await self.play([(RuntimeError('fake audio error'), 9)])
        self.assertEqual(self.db.get_history(123), [])

    async def test_early_end_stays_in_session_history_only(self):
        await self.play([(None, 3)])
        self.assertEqual(self.db.get_history(123), [])
        self.assertEqual([track.title for track in self.player.history], ['A'])
        self.player.current = Track('B', 'fake')
        self.assertTrue(self.player.previous(self.voice))
        self.assertEqual([track.title for track in self.player.queue], ['A', 'B'])

    async def test_skip_near_end_is_not_counted(self):
        self.player.add(Track('A', 'fake', url='https://example.org/A', duration=10))

        async def skip(voice, file):
            self.assertTrue(self.player.skip(voice))
            return None, 9

        with patch.object(self.player, '_play_file', side_effect=skip):
            self.assertTrue(self.player.play_next(self.voice))
            await self.player.task

        self.assertEqual(self.db.get_history(123), [])
        self.assertEqual([track.title for track in self.player.history], ['A'])

    async def test_disconnect_near_end_is_not_counted(self):
        self.player.add(Track('A', 'fake', url='https://example.org/A', duration=10))

        async def disconnect(voice, file):
            voice.is_connected.return_value = False
            return None, 9

        with patch.object(self.player, '_play_file', side_effect=disconnect):
            self.assertTrue(self.player.play_next(self.voice))
            await self.player.task

        self.assertEqual(self.db.get_history(123), [])

    async def test_completed_loop_cycles_count_even_if_next_cycle_is_skipped(self):
        self.player.loop = True
        self.player.add(Track('A', 'fake', url='https://example.org/A', duration=10))
        cycles = 0

        async def play_cycle(voice, file):
            nonlocal cycles
            cycles += 1
            if cycles == 3:
                self.assertTrue(self.player.skip(voice))
                return None, 9
            return None, 8

        with patch.object(self.player, '_play_file', side_effect=play_cycle):
            self.assertTrue(self.player.play_next(self.voice))
            await self.player.task

        self.assertEqual([row['title'] for row in self.db.get_history(123)], ['A', 'A'])
        self.assertEqual(self.db.get_stats(123)['total'], 2)
        self.assertEqual([track.title for track in self.player.history], ['A'])

    async def test_playback_order_and_guild_isolation(self):
        await self.play([(None, 10), (None, 10)], ('A', 'B'))
        self.assertEqual([r['title'] for r in self.db.get_history(123)], ['B', 'A'])
        self.assertEqual(self.db.get_history(456), [])

    async def test_write_failure_does_not_stop_queue(self):
        with patch.object(self.db, 'record_play', side_effect=OSError('fake disk error')):
            await self.play([(None, 10), (None, 10)], ('A', 'B'))
        self.assertEqual([t.title for t in self.player.history], ['A', 'B'])
        self.assertEqual(self.db.get_history(123), [])

    async def test_no_database_remains_supported(self):
        self.player.database = None
        await self.play([(None, 10)])
        self.assertEqual(self.player.history[0].title, 'A')
        self.assertEqual(self.db.get_history(123), [])


if __name__ == '__main__':
    unittest.main()
