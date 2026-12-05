import unittest
from unittest.mock import Mock, AsyncMock, patch

from config import HISTORY_LIMIT, MAX_QUEUE
from services.models import Track
from services.player import MusicPlayer
from utils.formatters import format_time


def track(name):
    return Track(name, 'unused', url='https://youtu.be/example')


class PlayerTests(unittest.TestCase):
    def setUp(self):
        self.player = MusicPlayer()
        for name in 'ABC':
            self.player.add(track(name))

    def test_remove(self):
        self.assertEqual(self.player.remove_track(2).title, 'B')
        self.assertEqual([t.title for t in self.player.queue], ['A', 'C'])

    def test_invalid_position(self):
        for position in (0, -1, 4):
            with self.assertRaises(ValueError):
                self.player.remove_track(position)

    def test_move(self):
        self.player.move_track(3, 1)
        self.assertEqual([t.title for t in self.player.queue], ['C', 'A', 'B'])

    def test_invalid_move(self):
        with self.assertRaises(ValueError):
            self.player.move_track(1, 4)
        self.assertEqual([t.title for t in self.player.queue], ['A', 'B', 'C'])

    def test_clear_keeps_current(self):
        self.player.current = track('X')
        self.assertEqual(self.player.clear_queue(), 3)
        self.assertEqual(self.player.current.title, 'X')

    def test_previous(self):
        self.player.current = track('X')
        self.player.history.append(track('Z'))
        voice = Mock()
        voice.is_playing.return_value = True
        self.assertTrue(self.player.previous(voice))
        self.assertEqual([t.title for t in self.player.queue], ['Z', 'X', 'A', 'B', 'C'])
        self.assertTrue(self.player.returning)
        self.assertFalse(self.player.previous(voice))
        voice.stop.assert_called_once()

    def test_previous_empty(self):
        self.player.current = track('X')
        self.assertFalse(self.player.previous(Mock()))

    def test_previous_full_queue(self):
        self.player.current = track('X')
        self.player.history.append(track('Z'))
        while len(self.player.queue) < MAX_QUEUE:
            self.player.add(track('Y'))
        self.assertFalse(self.player.previous(Mock()))
        self.assertEqual(len(self.player.history), 1)

    def test_history_limit(self):
        for i in range(HISTORY_LIMIT + 1):
            self.player.history.append(track(str(i)))
        self.assertEqual(len(self.player.history), HISTORY_LIMIT)
        self.assertEqual(self.player.history[0].title, '1')

    def test_shuffle_preserves_tracks(self):
        self.player.toggle_shuffle()
        self.assertCountEqual([t.title for t in self.player.queue], list('ABC'))

    def test_format_time(self):
        self.assertEqual(format_time(65), '01:05')
        self.assertEqual(format_time(3661), '1:01:01')


class PlaybackTests(unittest.IsolatedAsyncioTestCase):
    async def test_queue_and_history(self):
        player = MusicPlayer()
        voice = Mock()
        voice.is_connected.return_value = True
        player.add(track('A'))
        player.add(track('B'))
        with patch('services.player.download_audio', new=AsyncMock(return_value='fake.webm')) as download:
            with patch.object(player, '_play_file', new=AsyncMock(return_value=(None, 10))):
                self.assertTrue(player.play_next(voice))
                await player.task
        self.assertEqual(download.await_count, 2)
        self.assertEqual([t.title for t in player.history], ['A', 'B'])
        self.assertIsNone(player.task)
        self.assertIsNone(player.current)
        self.assertFalse(player.queue)

    async def test_loop_reuses_download(self):
        player = MusicPlayer()
        player.loop = True
        voice = Mock()
        voice.is_connected.return_value = True
        player.add(track('A'))
        plays = 0
        async def play(voice, file):
            nonlocal plays
            plays += 1
            if plays == 2:
                player.loop = False
            return None, 10
        with patch('services.player.download_audio', new=AsyncMock(return_value='fake.webm')) as download:
            with patch.object(player, '_play_file', side_effect=play):
                player.play_next(voice)
                await player.task
        self.assertEqual(plays, 2)
        self.assertEqual(download.await_count, 1)
        self.assertEqual(len(player.history), 1)


if __name__ == '__main__':
    unittest.main()
