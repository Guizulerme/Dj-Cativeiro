import asyncio
import logging

import discord

from views.embeds import panel_embed
from views.music_panel import MusicView
from utils.logging_setup import log_failure

logger = logging.getLogger('dj_cativeiro.panel')


class PanelManager:
    def __init__(self, cog):
        self.cog = cog
        self.panels = {}
        self.panel_locks = {}

    def close(self):
        for _, view in self.panels.values():
            view.stop()
        self.panels.clear()

    def panel_lock(self, guild_id):
        return self.panel_locks.setdefault(guild_id, asyncio.Lock())

    async def _remove_panel(self, guild_id):
        old = self.panels.pop(guild_id, None)
        if old:
            message, view = old
            view.stop()
            try:
                await message.edit(view=None)
            except discord.HTTPException:
                pass

    async def refresh_panel(self, guild_id):
        async with self.panel_lock(guild_id):
            panel = self.panels.get(guild_id)
            if not panel:
                return False
            message, view = panel
            player = self.cog.get_player(guild_id)
            guild = self.cog.bot.get_guild(guild_id)
            voice = guild.voice_client if guild else None
            if not voice or not voice.is_connected():
                await self._remove_panel(guild_id)
                return False
            view.update_buttons()
            try:
                await message.edit(embed=panel_embed(player), view=view)
                return True
            except discord.HTTPException:
                self.panels.pop(guild_id, None)
                view.stop()
                return False

    async def show_panel(self, interaction):
        guild_id = interaction.guild_id
        async with self.panel_lock(guild_id):
            await self._remove_panel(guild_id)
            view = MusicView(self.cog, guild_id)
            try:
                message = await interaction.channel.send(
                    embed=panel_embed(self.cog.get_player(guild_id)), view=view,
                    allowed_mentions=discord.AllowedMentions.none()
                )
            except discord.HTTPException as error:
                view.stop()
                log_failure(logger, 'Falha ao publicar painel', error)
                await interaction.followup.send('Não consegui publicar o painel neste canal.', ephemeral=True)
                return False
            self.panels[guild_id] = (message, view)
            return True
