
import asyncio
import time

import discord
from discord import app_commands
from discord.ext import commands, tasks

from config import IDLE_SECONDS, MAX_QUEUE, PANEL_REFRESH_SECONDS
from services.player import MusicPlayer
from services.playlists import playlist_url, search_playlist
from services.sources import search_audio, validate_link
from views.embeds import queue_embed, history_embed
from views.panel_manager import PanelManager


class Music(commands.Cog):

    def __init__(self, bot):
        self.bot = bot
        self.players = {}
        self.panel_manager = PanelManager(self)

    async def cog_load(self):
        self.maintenance.start()

    def cog_unload(self):
        self.maintenance.cancel()

        for guild_id, player in self.players.items():
            guild = self.bot.get_guild(guild_id)
            player.stop(guild.voice_client if guild else None)

        self.panel_manager.close()

    def get_player(self, guild_id):
        if guild_id not in self.players:
            self.players[guild_id] = MusicPlayer()

        return self.players[guild_id]

    async def get_voice(self, interaction):
        voice = interaction.guild.voice_client if interaction.guild else None
        user_voice = getattr(interaction.user, 'voice', None)

        error = None

        if not voice or not voice.is_connected():
            error = 'Nem estou na call, cidadão!'

        elif not user_voice or user_voice.channel != voice.channel:
            error = 'Entra na minha call primeiro!'

        if error:

            if interaction.response.is_done():
                await interaction.followup.send(error, ephemeral=True)

            else:
                await interaction.response.send_message(error, ephemeral=True)

            return None

        return voice

    @tasks.loop(seconds=PANEL_REFRESH_SECONDS)
    async def maintenance(self):

        for guild_id, player in list(self.players.items()):

            try:
                guild = self.bot.get_guild(guild_id)
                voice = guild.voice_client if guild else None

                async with player.lock:

                    if not voice or not voice.is_connected():

                        if player.task or player.queue:
                            player.stop(voice)

                        player.empty_since = player.idle_since = None

                    else:

                        now = time.monotonic()

                        humans = any(
                            not member.bot
                            for member in voice.channel.members
                        )

                        if humans:
                            player.empty_since = None

                        elif player.empty_since is None:
                            player.empty_since = now

                        if player.task is None or voice.is_paused():

                            if player.idle_since is None:
                                player.idle_since = now

                        else:
                            player.idle_since = None

                        idle = (
                            player.idle_since is not None
                            and now - player.idle_since >= IDLE_SECONDS
                        )

                        empty = (
                            player.empty_since is not None
                            and now - player.empty_since >= IDLE_SECONDS
                        )

                        if idle or empty:
                            player.stop(voice)
                            await voice.disconnect()

                await self.panel_manager.refresh_panel(guild_id)

            except Exception as error:
                print(f'Erro na manutenção do servidor {guild_id}: {error}')

    @maintenance.before_loop
    async def before_maintenance(self):
        await self.bot.wait_until_ready()

    @app_commands.command(
        name='join',
        description='Convoca o DJ Cativeiro.'
    )
    @app_commands.guild_only()
    async def join(self, interaction: discord.Interaction):

        user_voice = interaction.user.voice

        if not user_voice or not user_voice.channel:

            await interaction.response.send_message(
                'Entra numa call primeiro, criatura!',
                ephemeral=True
            )

            return

        await interaction.response.defer()

        player = self.get_player(interaction.guild_id)

        async with player.lock:

            voice = interaction.guild.voice_client

            if voice and voice.channel != user_voice.channel:

                await interaction.followup.send(
                    'Já estou trabalhando em outra call!'
                )

                return

            if not voice or not voice.is_connected():

                try:
                    await user_voice.channel.connect()

                except (discord.DiscordException, asyncio.TimeoutError) as error:

                    print(f'Erro de conexão: {error}')

                    await interaction.followup.send(
                        'Não consegui entrar na call.'
                    )

                    return

                player.idle_since = time.monotonic()
                player.empty_since = None

        await interaction.followup.send(
            'O cativeiro musical está aberto!'
        )

    @app_commands.command(
        name='play',
        description='Adiciona uma música pelo link do YouTube.'
    )
    @app_commands.describe(link='Link de um vídeo individual')
    @app_commands.guild_only()
    async def play(self, interaction: discord.Interaction, link: str):

        user_voice = interaction.user.voice

        if not user_voice or not user_voice.channel:

            await interaction.response.send_message(
                'Entra na call primeiro, desgraça!',
                ephemeral=True
            )

            return

        link = link.strip()

        try:
            validate_link(link)

        except ValueError as error:

            await interaction.response.send_message(
                str(error),
                ephemeral=True
            )

            return

        channel = user_voice.channel
        player = self.get_player(interaction.guild_id)

        await interaction.response.defer()

        voice = interaction.guild.voice_client

        if voice and voice.channel != channel:

            await interaction.followup.send(
                'Já estou trabalhando em outra call!'
            )

            return

        try:
            track = await search_audio(link)

        except Exception as error:

            print(f'Erro na pesquisa: {error}')

            await interaction.followup.send(
                'Deu merda! Não consegui carregar a música.'
            )

            return

        async with player.lock:

            if (
                not interaction.user.voice
                or interaction.user.voice.channel != channel
            ):

                await interaction.followup.send(
                    'Tu saiu da call, criatura!'
                )

                return

            voice = interaction.guild.voice_client

            if voice and voice.channel != channel:

                await interaction.followup.send(
                    'Já estou trabalhando em outra call!'
                )

                return

            if len(player.queue) >= MAX_QUEUE:

                await interaction.followup.send(
                    'O cativeiro atingiu sua lotação!'
                )

                return

            if not voice or not voice.is_connected():

                try:
                    voice = await channel.connect()

                except (discord.DiscordException, asyncio.TimeoutError) as error:

                    print(f'Erro de conexão: {error}')

                    await interaction.followup.send(
                        'Não consegui entrar na call.'
                    )

                    return

                player.empty_since = None

            player.add(track)

            started = player.play_next(voice)

            if started:
                text = f'Carregando: **{track.title[:200]}**'

            else:
                text = f'**{track.title[:200]}** adicionada à fila.'

        await interaction.followup.send(
            text,
            allowed_mentions=discord.AllowedMentions.none()
        )

        if not await self.panel_manager.refresh_panel(interaction.guild_id):
            await self.panel_manager.show_panel(interaction)

    @app_commands.command(
        name='playlist',
        description='Importa até 20 faixas de uma playlist do YouTube.'
    )
    @app_commands.describe(
        link='Link da playlist (somente conteúdo autorizado)'
    )
    @app_commands.guild_only()
    async def playlist(self, interaction: discord.Interaction, link: str):

        user_voice = interaction.user.voice

        if not user_voice or not user_voice.channel:

            await interaction.response.send_message(
                'Entra na call primeiro!',
                ephemeral=True
            )

            return

        channel = user_voice.channel

        try:
            link = playlist_url(link.strip())

        except ValueError as error:

            await interaction.response.send_message(
                str(error),
                ephemeral=True
            )

            return

        player = self.get_player(interaction.guild_id)

        await interaction.response.defer()

        voice = interaction.guild.voice_client

        if voice and voice.channel != channel:

            await interaction.followup.send(
                'Já estou trabalhando em outra call!'
            )

            return

        if len(player.queue) >= MAX_QUEUE:

            await interaction.followup.send(
                'O cativeiro atingiu sua lotação!'
            )

            return

        try:
            result = await search_playlist(link)

        except Exception as error:

            print(f'Erro ao importar playlist: {type(error).__name__}')

            await interaction.followup.send(
                'Não consegui ler essa playlist.'
            )

            return

        if not result.tracks:

            await interaction.followup.send(
                'Nenhuma faixa utilizável encontrada.'
            )

            return

        async with player.lock:

            if (
                not interaction.user.voice
                or interaction.user.voice.channel != channel
            ):

                await interaction.followup.send(
                    'Tu saiu da call, criatura!'
                )

                return

            voice = interaction.guild.voice_client

            if voice and voice.channel != channel:

                await interaction.followup.send(
                    'Já estou trabalhando em outra call!'
                )

                return

            available = max(
                0,
                MAX_QUEUE - len(player.queue)
            )

            selected = result.tracks[:available]

            if not selected:

                await interaction.followup.send(
                    'O cativeiro atingiu sua lotação!'
                )

                return

            if not voice or not voice.is_connected():

                try:
                    voice = await channel.connect()

                except (discord.DiscordException, asyncio.TimeoutError):

                    await interaction.followup.send(
                        'Não consegui entrar na call.'
                    )

                    return

                player.empty_since = None

            # Adiciona todas as faixas selecionadas.
            for track in selected:
                player.add(track)

            player.play_next(voice)

        title = discord.utils.escape_markdown(
            result.title[:150]
        )

        text = (
            f'**{title}**: '
            f'{len(selected)} detentos musicais adicionados.\n'
            f'{result.skipped} entradas descartadas; '
            f'{len(result.tracks) - len(selected)} sem espaço na fila.\n'
            f'Foram consultadas até {MAX_QUEUE} entradas da playlist.'
        )

        await interaction.followup.send(
            text,
            allowed_mentions=discord.AllowedMentions.none()
        )

        if not await self.panel_manager.refresh_panel(interaction.guild_id):
            await self.panel_manager.show_panel(interaction)

    async def control(self, interaction, action, value=None):

        voice = await self.get_voice(interaction)

        if voice is None:
            return

        await interaction.response.defer(
            ephemeral=True,
            thinking=True
        )

        player = self.get_player(interaction.guild_id)

        async with player.lock:

            if (
                not voice.is_connected()
                or not interaction.user.voice
                or interaction.user.voice.channel != voice.channel
            ):

                await interaction.followup.send(
                    'A call mudou. Tente novamente.',
                    ephemeral=True
                )

                return

            if action == 'queue':

                await interaction.followup.send(
                    embed=queue_embed(player),
                    ephemeral=True
                )

                return

            if action == 'history':

                await interaction.followup.send(
                    embed=history_embed(player),
                    ephemeral=True
                )

                return

            if action == 'toggle':
                action = 'resume' if voice.is_paused() else 'pause'

            if action == 'pause':

                text = (
                    'Intervalo para os desgraçados.'
                    if player.pause(voice)
                    else 'Não tem música tocando!'
                )

            elif action == 'resume':

                text = (
                    'Acabou a liberdade condicional.'
                    if player.resume(voice)
                    else 'Não tem música pausada!'
                )

                if voice.is_playing():
                    player.idle_since = None

            elif action == 'skip':

                text = (
                    'Censura musical detectada.'
                    if player.skip(voice)
                    else 'Nada para pular!'
                )

            elif action == 'previous':

                text = (
                    'Reincidência musical detectada.'
                    if player.previous(voice)
                    else 'Não é possível voltar agora!'
                )

            elif action == 'loop':

                player.loop = not player.loop

                text = f'Loop {"ligado" if player.loop else "desligado"}.'

            elif action == 'shuffle':

                text = (
                    f'Shuffle '
                    f'{"ligado" if player.toggle_shuffle() else "desligado"}.'
                )

            elif action == 'volume':

                player.set_volume(voice, value)

                text = (
                    f'Sofrimento auditivo: '
                    f'{round(player.volume * 100)}%.'
                )

            elif action == 'stop':

                player.stop(voice)

                text = 'A festa acabou, seus felas da puta!'

            elif action == 'leave':

                player.stop(voice)

                await voice.disconnect()

                text = 'Cativeiro encerrado. Vão com Deus.'

            else:

                text = 'Comando desconhecido.'

        await interaction.followup.send(
            text,
            ephemeral=True
        )

        await self.panel_manager.refresh_panel(interaction.guild_id)

    @app_commands.command(
        name='pause',
        description='Pausa a música.'
    )
    @app_commands.guild_only()
    async def pause(self, interaction: discord.Interaction):
        await self.control(interaction, 'pause')

    @app_commands.command(
        name='resume',
        description='Continua a música.'
    )
    @app_commands.guild_only()
    async def resume(self, interaction: discord.Interaction):
        await self.control(interaction, 'resume')

    @app_commands.command(
        name='skip',
        description='Pula para a próxima música.'
    )
    @app_commands.guild_only()
    async def skip(self, interaction: discord.Interaction):
        await self.control(interaction, 'skip')

    @app_commands.command(
        name='loop',
        description='Liga ou desliga a repetição da faixa atual.'
    )
    @app_commands.guild_only()
    async def loop(self, interaction: discord.Interaction):
        await self.control(interaction, 'loop')

    @app_commands.command(
        name='shuffle',
        description='Liga ou desliga o embaralhamento da fila.'
    )
    @app_commands.guild_only()
    async def shuffle(self, interaction: discord.Interaction):
        await self.control(interaction, 'shuffle')

    @app_commands.command(
        name='queue',
        description='Mostra a fila de músicas.'
    )
    @app_commands.guild_only()
    async def queue(self, interaction: discord.Interaction):

        await interaction.response.send_message(
            embed=queue_embed(
                self.get_player(interaction.guild_id)
            )
        )

    @app_commands.command(
        name='volume',
        description='Ajusta o sofrimento auditivo.'
    )
    @app_commands.guild_only()
    async def volume(
        self,
        interaction: discord.Interaction,
        nivel: app_commands.Range[int, 0, 100]
    ):
        await self.control(interaction, 'volume', nivel)

    @app_commands.command(
        name='remove',
        description='Expulsa uma música da fila.'
    )
    @app_commands.guild_only()
    async def remove(
        self,
        interaction: discord.Interaction,
        posicao: int
    ):
        await self.edit_queue(interaction, 'remove', posicao)

    @app_commands.command(
        name='move',
        description='Muda uma música de posição na fila.'
    )
    @app_commands.guild_only()
    async def move(
        self,
        interaction: discord.Interaction,
        origem: int,
        destino: int
    ):
        await self.edit_queue(
            interaction,
            'move',
            origem,
            destino
        )

    @app_commands.command(
        name='clearqueue',
        description='Limpa a fila sem parar a música atual.'
    )
    @app_commands.guild_only()
    async def clearqueue(self, interaction: discord.Interaction):
        await self.edit_queue(interaction, 'clear')

    async def edit_queue(
        self,
        interaction,
        action,
        origin=None,
        destination=None
    ):

        voice = await self.get_voice(interaction)

        if voice is None:
            return

        await interaction.response.defer(ephemeral=True)

        player = self.get_player(interaction.guild_id)

        async with player.lock:

            if (
                not voice.is_connected()
                or not interaction.user.voice
                or interaction.user.voice.channel != voice.channel
            ):

                message = 'A call mudou. Tente novamente.'

            else:

                try:

                    if action == 'remove':

                        track = player.remove_track(origin)

                        message = (
                            f'**{track.title[:200]}** '
                            'foi expulsa do cativeiro.'
                        )

                    elif action == 'move':

                        track = player.move_track(
                            origin,
                            destination
                        )

                        message = (
                            f'**{track.title[:200]}** '
                            f'movida para a posição {destination}.'
                        )

                    else:

                        quantity = player.clear_queue()

                        message = (
                            f'{quantity} detentos musicais '
                            'foram libertados.'
                        )

                except ValueError as error:
                    message = str(error)

        await interaction.followup.send(
            message,
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none()
        )

        await self.panel_manager.refresh_panel(interaction.guild_id)

    @app_commands.command(
        name='history',
        description='Mostra o histórico musical.'
    )
    @app_commands.guild_only()
    async def history(self, interaction: discord.Interaction):

        player = self.get_player(interaction.guild_id)

        await interaction.response.send_message(
            embed=history_embed(player),
            ephemeral=True
        )

    @app_commands.command(
        name='previous',
        description='Volta para a música anterior.'
    )
    @app_commands.guild_only()
    async def previous(self, interaction: discord.Interaction):
        await self.control(interaction, 'previous')

    @app_commands.command(
        name='nowplaying',
        description='Abre o painel do DJ Cativeiro.'
    )
    @app_commands.guild_only()
    async def nowplaying(self, interaction: discord.Interaction):

        if await self.get_voice(interaction) is None:
            return

        await interaction.response.defer(ephemeral=True)

        if await self.panel_manager.show_panel(interaction):

            await interaction.followup.send(
                'Painel aberto!',
                ephemeral=True
            )

    @app_commands.command(
        name='stop',
        description='Para a música e limpa a fila.'
    )
    @app_commands.guild_only()
    async def stop(self, interaction: discord.Interaction):
        await self.control(interaction, 'stop')

    @app_commands.command(
        name='leave',
        description='Encerra o cativeiro.'
    )
    @app_commands.guild_only()
    async def leave(self, interaction: discord.Interaction):
        await self.control(interaction, 'leave')


async def setup(bot):
    await bot.add_cog(Music(bot))
