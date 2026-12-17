import asyncio
import unittest
from collections import deque
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import discord

from cogs.music import Music


class MusicRequestTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.cog = Mock()
        self.cog.closing = False
        self.cog.ensure_voice = Music.ensure_voice.__get__(self.cog)
        self.cog.music_channel_id.return_value = 10
        self.cog.panel_manager.refresh_panel = AsyncMock(return_value=True)
        self.cog.request_music = AsyncMock(return_value=(True, 'Pedido aceito'))
        self.channel = Mock(id=20)
        self.channel.connect = AsyncMock()
        self.voice = Mock(channel=self.channel)
        self.voice.disconnect = AsyncMock()
        self.voice.is_connected.return_value = True
        self.guild = SimpleNamespace(id=1, voice_client=self.voice)
        self.member = SimpleNamespace(id=2, bot=False, voice=SimpleNamespace(channel=self.channel))
        self.message = SimpleNamespace(guild=self.guild, author=self.member,
            webhook_id=None, channel=SimpleNamespace(id=10), content='https://youtu.be/example',
            reply=AsyncMock())
        self.player = Mock(queue=deque(), lock=asyncio.Lock())
        self.cog.get_player.return_value = self.player
        self.cog.request_limiter.search = AsyncMock()

    async def test_message_dispatches_to_shared_request(self):
        await Music.on_message(self.cog, self.message)
        self.cog.request_music.assert_awaited_once_with(
            self.guild, self.member, self.message.content, request_channel_id=10)
        self.message.reply.assert_awaited_once()

    async def test_other_channels_and_bots_ignored(self):
        self.message.channel.id = 11
        await Music.on_message(self.cog, self.message)
        self.message.channel.id = 10
        self.member.bot = True
        await Music.on_message(self.cog, self.message)
        self.member.bot = False
        self.message.webhook_id = 123
        await Music.on_message(self.cog, self.message)
        self.cog.request_music.assert_not_awaited()
        self.message.reply.assert_not_awaited()

    async def test_no_voice_no_search(self):
        self.member.voice = None
        ok, _ = await Music.request_music(self.cog, self.guild, self.member, self.message.content)
        self.assertFalse(ok)
        self.cog.request_limiter.search.assert_not_awaited()

    async def test_full_queue_no_search(self):
        self.player.queue.extend([None] * 80)
        with patch('cogs.music.is_playlist_link', return_value=False):
            ok, _ = await Music.request_music(self.cog, self.guild, self.member, self.message.content)
        self.assertFalse(ok)
        self.cog.request_limiter.search.assert_not_awaited()

    async def test_single_track_uses_existing_player(self):
        track = SimpleNamespace(title='Faixa', duration=180)
        self.cog.request_limiter.search.return_value = track
        with patch('cogs.music.is_playlist_link', return_value=False), patch('cogs.music.allowed_duration', return_value=True):
            ok, _ = await Music.request_music(self.cog, self.guild, self.member, self.message.content)
        self.assertTrue(ok)
        self.player.add.assert_called_once_with(track)
        self.player.play_next.assert_called_once_with(self.voice)
        self.voice.disconnect.assert_not_awaited()
        self.channel.connect.assert_not_awaited()

    async def test_channel_change_during_search_rejects_old_request(self):
        track = SimpleNamespace(title='Faixa', duration=180)
        self.cog.request_limiter.search.return_value = track
        self.cog.music_channel_id.return_value = 11
        with patch('cogs.music.is_playlist_link', return_value=False), patch('cogs.music.allowed_duration', return_value=True):
            ok, _ = await Music.request_music(self.cog, self.guild, self.member, self.message.content, request_channel_id=10)
        self.assertFalse(ok)
        self.player.add.assert_not_called()

    async def test_waits_for_existing_voice_to_reconnect(self):
        self.voice.is_connected.return_value = False

        async def reconnect(delay):
            self.voice.is_connected.return_value = True

        with patch('cogs.music.asyncio.sleep', side_effect=reconnect):
            voice, error = await self.cog.ensure_voice(self.guild, self.member, self.channel, self.player)

        self.assertIs(voice, self.voice)
        self.assertIsNone(error)
        self.voice.disconnect.assert_not_awaited()
        self.channel.connect.assert_not_awaited()

    async def test_request_replaces_stale_voice_and_starts_queue(self):
        self.voice.is_connected.return_value = False
        replacement = Mock()

        async def disconnect(**kwargs):
            self.guild.voice_client = None

        async def connect():
            self.assertIsNone(self.guild.voice_client)
            return replacement

        self.voice.disconnect.side_effect = disconnect
        self.channel.connect.side_effect = connect
        self.cog.request_limiter.search.return_value = SimpleNamespace(title='Faixa', duration=180)
        with patch('cogs.music.VOICE_RECONNECT_GRACE_SECONDS', 0):
            ok, _ = await Music.request_music(self.cog, self.guild, self.member, self.message.content)

        self.assertTrue(ok)
        self.voice.disconnect.assert_awaited_once_with(force=True)
        self.channel.connect.assert_awaited_once()
        self.player.stop.assert_not_called()
        self.player.play_next.assert_called_once_with(replacement)

    async def test_reconnect_does_not_join_if_member_left_during_disconnect(self):
        self.voice.is_connected.return_value = False

        async def disconnect(**kwargs):
            self.guild.voice_client = None
            self.member.voice = None

        self.voice.disconnect.side_effect = disconnect
        with patch('cogs.music.VOICE_RECONNECT_GRACE_SECONDS', 0):
            voice, error = await self.cog.ensure_voice(self.guild, self.member, self.channel, self.player)

        self.assertIsNone(voice)
        self.assertIn('saiu da call', error)
        self.channel.connect.assert_not_awaited()

    async def test_connect_failure_logs_and_does_not_retry(self):
        self.guild.voice_client = None
        self.channel.connect.side_effect = discord.ClientException()
        with patch('cogs.music.log_failure') as log:
            voice, error = await self.cog.ensure_voice(self.guild, self.member, self.channel, self.player)

        self.assertIsNone(voice)
        self.assertEqual(error, 'Não consegui entrar na call.')
        self.channel.connect.assert_awaited_once()
        log.assert_called_once()

    async def test_does_not_connect_while_old_voice_is_still_registered(self):
        self.voice.is_connected.return_value = False
        with patch('cogs.music.VOICE_RECONNECT_GRACE_SECONDS', 0):
            voice, error = await self.cog.ensure_voice(self.guild, self.member, self.channel, self.player)

        self.assertIsNone(voice)
        self.assertEqual(error, 'Não consegui recuperar a conexão de voz.')
        self.voice.disconnect.assert_awaited_once_with(force=True)
        self.channel.connect.assert_not_awaited()

    async def test_does_not_disconnect_other_channel(self):
        self.voice.channel = Mock()
        voice, error = await self.cog.ensure_voice(self.guild, self.member, self.channel, self.player)
        self.assertIsNone(voice)
        self.assertIn('outra call', error)
        self.voice.disconnect.assert_not_awaited()
        self.channel.connect.assert_not_awaited()


if __name__ == '__main__':
    unittest.main()
