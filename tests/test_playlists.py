
import unittest
from unittest.mock import patch

from config import MAX_QUEUE
from services.playlists import extract_playlist, playlist_url


class PlaylistTests(unittest.TestCase):

    def test_normalize(self):

        self.assertEqual(
            playlist_url(
                'https://www.youtube.com/watch?v=abcdefghijk&list=PLabc'
            ),
            'https://www.youtube.com/playlist?list=PLabc'
        )

    def test_reject_invalid(self):

        for link in (
            'https://example.com/?list=PLabc',
            'https://youtu.be/abcdefghijk',
            'https://youtube.com/playlist?list=PLabc&list=PLdef'
        ):

            with self.assertRaises(ValueError):
                playlist_url(link)

    @patch('services.playlists.yt_dlp.YoutubeDL')
    def test_order_and_metadata(self, ydl):

        entries = [
            {
                'id': 'abcdefghijk',
                'title': 'A',
                'duration': 120
            },
            None,
            {
                'id': 'lmnopqrstuv',
                'title': 'B'
            },
            {
                'id': '12345678901',
                'title': 'Private video'
            }
        ]

        instance = ydl.return_value.__enter__.return_value

        instance.extract_info.return_value = {
            'title': 'Teste',
            'entries': entries
        }

        result = extract_playlist(
            'https://youtube.com/playlist?list=PLabc'
        )

        self.assertEqual(
            [track.title for track in result.tracks],
            ['A', 'B']
        )

        self.assertEqual(result.skipped, 2)
        self.assertEqual(result.tracks[0].duration, 120)
        self.assertIsNone(result.tracks[1].duration)

        instance.extract_info.assert_called_once_with(
            'https://www.youtube.com/playlist?list=PLabc',
            download=False
        )

    @patch('services.playlists.yt_dlp.YoutubeDL')
    def test_limit(self, ydl):

        instance = ydl.return_value.__enter__.return_value

        instance.extract_info.return_value = {
            'entries': [
                {
                    'id': 'abcdefghijk',
                    'title': str(i)
                }
                for i in range(MAX_QUEUE + 5)
            ]
        }

        result = extract_playlist(
            'https://youtube.com/playlist?list=PLabc'
        )

        self.assertEqual(
            len(result.tracks),
            MAX_QUEUE
        )

        self.assertEqual(
            ydl.call_args.args[0]['playlistend'],
            MAX_QUEUE
        )

    @patch('services.playlists.yt_dlp.YoutubeDL')
    def test_empty(self, ydl):

        instance = ydl.return_value.__enter__.return_value

        instance.extract_info.return_value = {
            'entries': []
        }

        self.assertEqual(
            extract_playlist(
                'https://youtube.com/playlist?list=PLabc'
            ).tracks,
            []
        )
