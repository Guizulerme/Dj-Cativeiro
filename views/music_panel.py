import discord

from utils.interaction_errors import handle_interaction_error

class MusicView(discord.ui.View):
    def __init__(self, cog, guild_id):
        super().__init__(timeout=None)
        self.cog = cog
        self.guild_id = guild_id
        self.update_buttons()

    def update_buttons(self):
        player = self.cog.get_player(self.guild_id)
        self.toggle_pause.label = 'Continuar' if player.paused_at is not None else 'Pausar'
        self.toggle_loop.style = discord.ButtonStyle.success if player.loop else discord.ButtonStyle.secondary
        self.toggle_shuffle.style = discord.ButtonStyle.success if player.shuffle else discord.ButtonStyle.secondary

    async def interaction_check(self, interaction):
        panel = self.cog.panel_manager.panels.get(self.guild_id)
        if (interaction.guild_id != self.guild_id or not panel
                or panel[1] is not self or interaction.message is None
                or interaction.message.id != panel[0].id):
            await interaction.response.send_message('Use o painel mais recente.', ephemeral=True)
            return False
        return await self.cog.get_voice(interaction) is not None

    async def on_error(self, interaction, error, item):
        await handle_interaction_error(interaction, error, source='botão do painel')

    async def apply(self, interaction, action):
        await self.cog.control(interaction, action)

    @discord.ui.button(label='Shuffle', emoji='🔀', style=discord.ButtonStyle.secondary, row=0, custom_id='dj_cativeiro:shuffle')
    async def toggle_shuffle(self, interaction, button):
        await self.apply(interaction, 'shuffle')

    @discord.ui.button(label='Anterior', emoji='⏮️', style=discord.ButtonStyle.secondary, row=0, custom_id='dj_cativeiro:previous')
    async def previous(self, interaction, button):
        await self.apply(interaction, 'previous')

    @discord.ui.button(label='Pausar', emoji='⏯️', style=discord.ButtonStyle.primary, row=0, custom_id='dj_cativeiro:toggle')
    async def toggle_pause(self, interaction, button):
        await self.apply(interaction, 'toggle')

    @discord.ui.button(label='Pular', emoji='⏭️', style=discord.ButtonStyle.secondary, row=0, custom_id='dj_cativeiro:skip')
    async def skip(self, interaction, button):
        await self.apply(interaction, 'skip')

    @discord.ui.button(label='Loop', emoji='🔁', style=discord.ButtonStyle.secondary, row=0, custom_id='dj_cativeiro:loop')
    async def toggle_loop(self, interaction, button):
        await self.apply(interaction, 'loop')

    @discord.ui.button(label='Fila', emoji='📋', style=discord.ButtonStyle.secondary, row=1, custom_id='dj_cativeiro:queue')
    async def show_queue(self, interaction, button):
        await self.apply(interaction, 'queue')

    @discord.ui.button(label='Histórico', emoji='📜', style=discord.ButtonStyle.secondary, row=1, custom_id='dj_cativeiro:history')
    async def show_history(self, interaction, button):
        await self.apply(interaction, 'history')

    @discord.ui.button(label='Parar', emoji='⏹️', style=discord.ButtonStyle.danger, row=1, custom_id='dj_cativeiro:stop')
    async def stop_music(self, interaction, button):
        await self.apply(interaction, 'stop')

    @discord.ui.button(label='Sair', style=discord.ButtonStyle.danger, row=1, custom_id='dj_cativeiro:leave')
    async def leave_call(self, interaction, button):
        await self.apply(interaction, 'leave')
