import unittest
from unittest.mock import patch

from config import MAX_PLAYLIST
from services.playlists import extract_playlist, is_playlist_link, playlist_url

MIX = 'https://www.youtube.com/watch?v=_t2TzJOyops&list=RD_t2TzJOyops&start_radio=1'
NORMAL = 'https://www.youtube.com/playlist?list=PLabc'


class YouTubeMixTests(unittest.TestCase):
    def test_original_mix(self):
        self.assertTrue(is_playlist_link(MIX))
        self.assertEqual(playlist_url(MIX), MIX)

    def test_normalization_idempotent(self):
        self.assertEqual(playlist_url(playlist_url(MIX)), MIX)

    def test_short_mix_url(self):
        self.assertEqual(playlist_url('https://youtu.be/_t2TzJOyops?list=RD_t2TzJOyops'), MIX)

    def test_mix_without_seed_in_query(self):
        self.assertEqual(playlist_url('https://youtube.com/playlist?list=RD_t2TzJOyops'), MIX)

    def test_normal_playlist(self):
        self.assertEqual(playlist_url('https://youtube.com/watch?v=_t2TzJOyops&list=PLabc'), NORMAL)
        self.assertFalse(is_playlist_link('https://youtu.be/_t2TzJOyops'))

    def test_invalid_mix(self):
        for link in ('https://example.com/watch?v=_t2TzJOyops&list=RD_t2TzJOyops',
                     'https://youtube.com/watch?v=bad&list=RD_t2TzJOyops',
                     'https://youtube.com/playlist?list=RDMM'):
            with self.subTest(link=link), self.assertRaises(ValueError):
                playlist_url(link)

    @patch('services.playlists.yt_dlp.YoutubeDL')
    def test_mix_extract_and_deduplicate(self, ydl):
        instance = ydl.return_value.__enter__.return_value
        instance.extract_info.return_value = {'entries': [
            {'id': '_t2TzJOyops', 'title': 'A', 'duration': 120},
            {'id': '_t2TzJOyops', 'title': 'A', 'duration': 120},
            {'id': 'abcdefghijk', 'title': 'B', 'duration': 180},
        ]}
        result = extract_playlist(MIX)
        instance.extract_info.assert_called_once_with(MIX, download=False)
        self.assertFalse(ydl.call_args.args[0]['noplaylist'])
        self.assertEqual([t.title for t in result.tracks], ['A', 'B'])
        self.assertEqual(result.skipped, 1)
        self.assertEqual(result.tracks[0].url, 'https://www.youtube.com/watch?v=_t2TzJOyops')

    @patch('services.playlists.yt_dlp.YoutubeDL')
    def test_mix_limit(self, ydl):
        instance = ydl.return_value.__enter__.return_value
        instance.extract_info.return_value = {'entries': (
            {'id': f'{i:011d}', 'title': str(i), 'duration': 120}
            for i in range(MAX_PLAYLIST + 20)
        )}
        result = extract_playlist(MIX)
        self.assertEqual(len(result.tracks), MAX_PLAYLIST)
        self.assertEqual(ydl.call_args.args[0]['playlistend'], MAX_PLAYLIST)

    @patch('services.playlists.yt_dlp.YoutubeDL')
    def test_normal_playlist_preserves_duplicates(self, ydl):
        instance = ydl.return_value.__enter__.return_value
        instance.extract_info.return_value = {'entries': [
            {'id': 'abcdefghijk', 'title': 'A', 'duration': 120},
            {'id': 'abcdefghijk', 'title': 'A', 'duration': 120},
        ]}
        self.assertEqual(len(extract_playlist(NORMAL).tracks), 2)

    @patch('services.playlists.yt_dlp.YoutubeDL')
    def test_unavailable_mix(self, ydl):
        ydl.return_value.__enter__.return_value.extract_info.return_value = None
        with self.assertRaises(ValueError):
            extract_playlist(MIX)
