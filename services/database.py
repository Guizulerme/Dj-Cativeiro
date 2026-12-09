
import sqlite3
from contextlib import closing
from pathlib import Path


DB_PATH = (
    Path(__file__).resolve().parents[1]
    / 'data'
    / 'dj_cativeiro.db'
)


class Database:

    def __init__(self, path=DB_PATH):
        self.path = Path(path)

    def initialize(self):

        self.path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        with closing(sqlite3.connect(self.path)) as conn, conn:

            conn.execute('''
                CREATE TABLE IF NOT EXISTS playback_history (
                    id INTEGER PRIMARY KEY,
                    guild_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    url TEXT NOT NULL,
                    played_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            ''')

            conn.execute('''
                CREATE INDEX IF NOT EXISTS idx_history_guild
                ON playback_history (guild_id, id)
            ''')

    def record_play(self, guild_id, title, url):

        with closing(sqlite3.connect(self.path)) as conn, conn:

            conn.execute('''
                INSERT INTO playback_history (guild_id, title, url)
                VALUES (?, ?, ?)
            ''', (str(guild_id), title, url))

    def get_history(self, guild_id, limit=20):

        if not isinstance(limit, int) or not 1 <= limit <= 100:
            raise ValueError('Limite deve estar entre 1 e 100.')

        with closing(sqlite3.connect(self.path)) as conn:

            conn.row_factory = sqlite3.Row

            rows = conn.execute('''
                SELECT id, title, url, played_at
                FROM playback_history
                WHERE guild_id = ?
                ORDER BY id DESC
                LIMIT ?
            ''', (str(guild_id), limit)).fetchall()

            return [dict(row) for row in rows]
