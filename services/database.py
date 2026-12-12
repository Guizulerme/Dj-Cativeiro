import sqlite3
from contextlib import closing
from pathlib import Path


DB_PATH = Path(__file__).resolve().parents[1] / 'data' / 'dj_cativeiro.db'


class Database:

    def __init__(self, path=DB_PATH):
        self.path = Path(path)

    def initialize(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)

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
                CREATE TABLE IF NOT EXISTS guild_settings (
                    guild_id TEXT PRIMARY KEY NOT NULL,
                    volume INTEGER NOT NULL DEFAULT 50 CHECK(volume BETWEEN 0 AND 100),
                    shuffle INTEGER NOT NULL DEFAULT 0 CHECK(shuffle IN (0, 1)),
                    loop INTEGER NOT NULL DEFAULT 0 CHECK(loop IN (0, 1)),
                    idle_seconds INTEGER NOT NULL DEFAULT 300 CHECK(idle_seconds BETWEEN 60 AND 3600),
                    music_channel_id TEXT,
                    panel_message_id TEXT
                )
            ''')
            # Migração da v0.10: preserva os registros existentes.
            columns = {row[1] for row in conn.execute('PRAGMA table_info(guild_settings)')}
            if 'panel_message_id' not in columns:
                conn.execute('ALTER TABLE guild_settings ADD COLUMN panel_message_id TEXT')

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

    def load_settings(self):
        """Lê as configurações salvas para restaurá-las na inicialização."""
        with closing(sqlite3.connect(self.path)) as conn:
            conn.row_factory = sqlite3.Row
            return {
                row['guild_id']: dict(row)
                for row in conn.execute('SELECT * FROM guild_settings')
            }

    def save_setting(self, guild_id, field, value):
        # Só nomes de colunas conhecidos entram na instrução SQL.
        if field == 'volume':
            valid = type(value) is int and 0 <= value <= 100
        elif field in ('shuffle', 'loop'):
            valid = type(value) in (int, bool) and value in (0, 1)
        elif field == 'idle_seconds':
            valid = type(value) is int and 60 <= value <= 3600
        elif field == 'music_channel_id':
            valid = value is None or (type(value) is int and value > 0)
            if value is not None and valid:
                value = str(value)
        else:
            raise ValueError('Configuração desconhecida.')
        if not valid:
            raise ValueError('Valor de configuração inválido.')

        with closing(sqlite3.connect(self.path)) as conn, conn:
            if field == 'music_channel_id':
                conn.execute('UPDATE guild_settings SET panel_message_id = NULL WHERE guild_id = ? AND music_channel_id IS NOT ?', (str(guild_id), value))
            conn.execute(f'''
                INSERT INTO guild_settings (guild_id, {field})
                VALUES (?, ?)
                ON CONFLICT(guild_id) DO UPDATE SET {field} = excluded.{field}
            ''', (str(guild_id), value))

    def save_music_panel(self, guild_id, channel_id, message_id):
        """Salva o canal e a mensagem em uma única transação."""
        for value in (guild_id, channel_id, message_id):
            if type(value) is not int or value <= 0:
                raise ValueError('Identificador inválido.')
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute('''
                INSERT INTO guild_settings (guild_id, music_channel_id, panel_message_id)
                VALUES (?, ?, ?)
                ON CONFLICT(guild_id) DO UPDATE SET
                    music_channel_id = excluded.music_channel_id,
                    panel_message_id = excluded.panel_message_id
            ''', (str(guild_id), str(channel_id), str(message_id)))

    def get_stats(self, guild_id):
        with closing(sqlite3.connect(self.path)) as conn:
            conn.row_factory = sqlite3.Row
            conn.execute('BEGIN')
            totals = conn.execute('''
                SELECT COUNT(*) AS total,
                       COUNT(DISTINCT url) AS unique_tracks
                FROM playback_history WHERE guild_id = ?
            ''', (str(guild_id),)).fetchone()
            top = conn.execute('''
                SELECT h.title, grouped.plays
                FROM (
                    SELECT url, COUNT(*) AS plays, MAX(id) AS latest_id
                    FROM playback_history WHERE guild_id = ?
                    GROUP BY url
                    ORDER BY plays DESC, latest_id DESC
                    LIMIT 5
                ) AS grouped
                JOIN playback_history AS h ON h.id = grouped.latest_id
                ORDER BY grouped.plays DESC, grouped.latest_id DESC
            ''', (str(guild_id),)).fetchall()
            return {
                'total': totals['total'],
                'unique_tracks': totals['unique_tracks'],
                'top': [dict(row) for row in top]
            }
