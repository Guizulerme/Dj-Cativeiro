import unittest
from types import SimpleNamespace
from unittest.mock import patch

from config import MAX_PLAYLIST
from services.models import Track
from services.playlists import is_playlist_link, playlist_url, extract_playlist
from views.embeds import queue_embed


class RoutingTests(unittest.TestCase):
    def test_video(self):
        self.assertFalse(is_playlist_link('https://youtu.be/abcdefghijk'))

    def test_playlist(self):
        self.assertTrue(is_playlist_link('https://youtube.com/playlist?list=PLabc'))

    def test_video_with_playlist(self):
        self.assertTrue(is_playlist_link('https://youtube.com/watch?v=abcdefghijk&list=PLabc'))

    def test_invalid_host(self):
        with self.assertRaises(ValueError):
            is_playlist_link('https://example.com/?list=PLabc')

    def test_empty_playlist_id(self):
        with self.assertRaises(ValueError):
            playlist_url('https://youtube.com/playlist?list=')

    @patch('services.playlists.yt_dlp.YoutubeDL')
    def test_import_limit(self, ydl):
        instance = ydl.return_value.__enter__.return_value
        instance.extract_info.return_value = {
            'entries': [
                {'id': 'abcdefghijk', 'title': str(i)}
                for i in range(MAX_PLAYLIST + 20)
            ]
        }
        result = extract_playlist('https://youtube.com/playlist?list=PLabc')
        self.assertEqual(len(result.tracks), MAX_PLAYLIST)
        self.assertEqual(ydl.call_args.args[0]['playlistend'], MAX_PLAYLIST)


class QueuePageTests(unittest.TestCase):
    def test_four_pages(self):
        player = SimpleNamespace(
            current=None,
            queue=[Track(str(i), '') for i in range(80)]
        )
        for page in range(1, 5):
            embed = queue_embed(player, page)
            self.assertEqual(len(embed.description.splitlines()), 20)
            self.assertTrue(embed.description.startswith(f'{(page - 1) * 20 + 1}. '))
            self.assertIn(f'Página {page}/4', embed.footer.text)

    def test_empty_queue(self):
        player = SimpleNamespace(current=None, queue=[])
        self.assertEqual(queue_embed(player).description, 'A fila está vazia.')
