import tempfile
import unittest
from pathlib import Path
from services.database import Database


class SettingsStatsTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db = Database(Path(directory.name) / 'test.db')
        self.db.initialize()

    def test_settings_defaults_and_reopen(self):
        self.db.save_setting(1, 'volume', 35)
        saved = Database(self.db.path).load_settings()['1']
        self.assertEqual(saved['volume'], 35)
        self.assertEqual(saved['idle_seconds'], 300)
        self.assertEqual(saved['loop'], 0)
        self.assertIsNone(saved['music_channel_id'])

    def test_settings_upsert_preserves_other_fields(self):
        self.db.save_setting(1, 'volume', 35)
        self.db.save_setting(1, 'loop', True)
        self.db.save_setting(1, 'idle_seconds', 600)
        self.db.save_setting(1, 'shuffle', True)
        saved = self.db.load_settings()['1']
        self.assertEqual((saved['volume'], saved['loop'], saved['idle_seconds'], saved['shuffle']), (35, 1, 600, 1))

    def test_settings_guild_isolation(self):
        self.db.save_setting(1, 'volume', 10)
        self.db.save_setting(2, 'volume', 90)
        saved = self.db.load_settings()
        self.assertEqual((saved['1']['volume'], saved['2']['volume']), (10, 90))

    def test_invalid_settings(self):
        for field, value in [('volume', 101), ('loop', 2), ('idle_seconds', 59), ('unknown', 1), ('volume', '50')]:
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                self.db.save_setting(1, field, value)
        self.assertEqual(self.db.load_settings(), {})

    def test_channel_id_roundtrip(self):
        self.db.save_setting(1, 'music_channel_id', 123456789012345678)
        self.assertEqual(self.db.load_settings()['1']['music_channel_id'], '123456789012345678')
        self.db.save_setting(1, 'music_channel_id', None)
        self.assertIsNone(self.db.load_settings()['1']['music_channel_id'])

    def test_empty_stats(self):
        self.assertEqual(self.db.get_stats(1), {'total': 0, 'unique_tracks': 0, 'top': []})

    def test_stats_groups_by_url_and_isolates_guild(self):
        self.db.record_play(1, 'A', 'https://example.org/a')
        self.db.record_play(1, 'B', 'https://example.org/b')
        self.db.record_play(1, 'A novo', 'https://example.org/a')
        self.db.record_play(2, 'B', 'https://example.org/b')
        stats = self.db.get_stats(1)
        self.assertEqual((stats['total'], stats['unique_tracks']), (3, 2))
        self.assertEqual(stats['top'], [{'title': 'A novo', 'plays': 2}, {'title': 'B', 'plays': 1}])

    def test_top_five_and_existing_history_preserved(self):
        for i in range(7):
            self.db.record_play(1, f'Track {i}', f'https://example.org/{i}')
        self.db.initialize()
        self.assertEqual(len(self.db.get_stats(1)['top']), 5)
        self.assertEqual(len(self.db.get_history(1)), 7)


if __name__ == '__main__':
    unittest.main()

