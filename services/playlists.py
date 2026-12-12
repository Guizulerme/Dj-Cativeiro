"""Importação de metadados, sem baixar o áudio da playlist."""

import asyncio
import re
from dataclasses import dataclass
from itertools import islice
from urllib.parse import parse_qs, urlencode, urlparse

import yt_dlp

from config import MAX_PLAYLIST
from services.models import Track
from services.sources import validate_link


@dataclass
class Playlist:
    title: str
    tracks: list[Track]
    skipped: int


def is_playlist_link(link):
    validate_link(link)
    parsed = urlparse(link)
    params = parse_qs(parsed.query, keep_blank_values=True)
    return parsed.path.rstrip('/') == '/playlist' or 'list' in params


def playlist_url(link):
    validate_link(link)
    parsed = urlparse(link)
    params = parse_qs(parsed.query, keep_blank_values=True)
    values = params.get('list', [])

    if len(values) != 1 or not re.fullmatch(r'[A-Za-z0-9_-]+', values[0]):
        raise ValueError('Envie um link com uma playlist do YouTube.')

    playlist_id = values[0]

    # Mixes são rádios dinâmicas: preservar o vídeo de referência.
    if playlist_id.startswith('RD'):
        seeds = params.get('v', [])
        if not seeds and parsed.hostname == 'youtu.be':
            seeds = [parsed.path.strip('/')]
        if not seeds and re.fullmatch(r'RD[A-Za-z0-9_-]{11}', playlist_id):
            seeds = [playlist_id[2:]]

        if len(seeds) != 1 or not re.fullmatch(r'[A-Za-z0-9_-]{11}', seeds[0]):
            raise ValueError('Envie o link do Mix aberto em um vídeo do YouTube.')

        return 'https://www.youtube.com/watch?' + urlencode({
            'v': seeds[0],
            'list': playlist_id,
            'start_radio': '1',
        })

    return 'https://www.youtube.com/playlist?' + urlencode({'list': playlist_id})


def extract_playlist(link):
    url = playlist_url(link)
    is_mix = parse_qs(urlparse(url).query)['list'][0].startswith('RD')

    options = {
        'extract_flat': 'in_playlist',
        'noplaylist': False,
        'playlistend': MAX_PLAYLIST,
        'ignoreerrors': True,
        'quiet': True,
        'socket_timeout': 15,
    }

    tracks = []
    skipped = 0
    seen = set()

    with yt_dlp.YoutubeDL(options) as ydl:
        info = ydl.extract_info(url, download=False)

        if not info or info.get('entries') is None:
            raise ValueError('Não consegui ler essa playlist.')

        for entry in islice(info['entries'], MAX_PLAYLIST):

            if not isinstance(entry, dict):
                skipped += 1
                continue

            video_id = entry.get('id')
            title = entry.get('title') or 'Sem título'

            if (
                not isinstance(video_id, str)
                or not re.fullmatch(r'[A-Za-z0-9_-]{11}', video_id)
                or entry.get('availability') in {
                    'private', 'premium_only',
                    'subscriber_only', 'needs_auth'
                }
                or title.casefold() in {
                    '[private video]', '[deleted video]',
                    'private video', 'deleted video'
                }
                or entry.get('is_live')
                or entry.get('live_status') in {
                    'is_live', 'is_upcoming'
                }
            ):
                skipped += 1
                continue

            # Evita repetições da rádio, mas preserva playlists manuais.
            if is_mix and video_id in seen:
                skipped += 1
                continue
            seen.add(video_id)

            video_url = f'https://www.youtube.com/watch?v={video_id}'
            duration = entry.get('duration')

            if not isinstance(duration, (int, float)) or not 0 < duration < float('inf'):
                duration = None

            thumbnails = entry.get('thumbnails') or []

            thumbnail = entry.get('thumbnail') or next(
                (
                    t.get('url')
                    for t in reversed(thumbnails)
                    if isinstance(t, dict) and t.get('url')
                ),
                None
            )

            tracks.append(
                Track(
                    title=title,
                    source=video_url,
                    url=video_url,
                    duration=duration,
                    artist=(
                        entry.get('artist')
                        or entry.get('uploader')
                        or entry.get('channel')
                    ),
                    thumbnail=thumbnail
                )
            )

        return Playlist(
            info.get('title') or ('YouTube Mix' if is_mix else 'Playlist'),
            tracks,
            skipped
        )
    
async def search_playlist(link):
    return await asyncio.wait_for(
        asyncio.to_thread(extract_playlist, link),
        timeout=45
    )
