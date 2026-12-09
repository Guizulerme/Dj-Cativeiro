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
        await self.play([(RuntimeError('fake audio error'), 0)])
        self.assertEqual(self.db.get_history(123), [])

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
