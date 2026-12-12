import discord

from utils.formatters import format_time

def queue_embed(player, page=1):
    per_page = 20
    tracks = list(player.queue)
    total_pages = max(1, (len(tracks) + per_page - 1) // per_page)
    page = max(1, min(page, total_pages))
    start = (page - 1) * per_page

    embed = discord.Embed(
        title='Lista de detentos musicais', color=discord.Color.red()
    )
    if player.current:
        embed.add_field(name='Faixa atual', value=player.current.title[:200], inline=False)

    embed.description = '\n'.join(
        f'{i}. {discord.utils.escape_markdown(track.title[:80])}'
        for i, track in enumerate(tracks[start:start + per_page], start + 1)
    ) or 'A fila está vazia.'
    embed.set_footer(text=f'Página {page}/{total_pages} | {len(tracks)} na fila | /queue pagina')
    return embed


def panel_embed(player, permanent=False):
    track = player.current
    embed = discord.Embed(title='🎧 Cativeiro musical', color=discord.Color.red())
    if track:
        embed.description = f'**{discord.utils.escape_markdown(track.title[:200])}**'
        if track.artist:
            embed.description += f'\n{discord.utils.escape_markdown(track.artist[:150])}'
        if track.url:
            embed.url = track.url
        if track.thumbnail:
            embed.set_thumbnail(url=track.thumbnail)
        elapsed = player.elapsed
        if track.duration and track.duration > 0:
            count = min(16, int(elapsed / track.duration * 16))
            progress = '▰' * count + '▱' * (16 - count)
            timing = f'{progress}\n`{format_time(elapsed)} / {format_time(track.duration)}`'
        else:
            timing = f'`{format_time(elapsed)} / duração indisponível`'
        embed.add_field(name='Progresso aproximado', value=timing, inline=False)
    else:
        embed.description = 'Nenhuma faixa em reprodução.'
    embed.add_field(name='Estado', value=player.status, inline=False)
    embed.add_field(name='Fila', value=str(len(player.queue)))
    embed.add_field(name='Loop', value='Ligado' if player.loop else 'Desligado')
    embed.add_field(name='Shuffle', value='Ligado' if player.shuffle else 'Desligado')
    if player.queue:
        embed.add_field(name='Próxima', value=player.queue[0].title[:150], inline=False)
    footer = 'Você tem direito a permanecer ouvindo.'
    if permanent:
        footer = 'Cole um link de música, playlist ou Mix neste canal.'
    embed.set_footer(text=footer)
    return embed


def history_embed(player):
    embed = discord.Embed(
        title='Ficha criminal musical',
        color=discord.Color.red()
    )
    embed.description = '\n'.join(
        f'{i}. {track.title[:100]}'
        for i, track in enumerate(reversed(player.history), 1)
    ) or 'Nenhum antecedente musical.'
    return embed


def persistent_history_embed(rows):
    embed = discord.Embed(
        title='Ficha criminal musical', color=discord.Color.red()
    )
    lines = []
    for i, row in enumerate(rows[:20], 1):
        title = ' '.join(row['title'].split())[:70]
        title = discord.utils.escape_markdown(title) or 'Sem título'
        date = row['played_at'][:16]
        lines.append(f'{i}. {title} | {date} UTC')
    embed.description = '\n'.join(lines) or 'Nenhum antecedente musical.'
    embed.set_footer(text='Últimas 20 faixas registradas • Horário UTC')
    return embed
