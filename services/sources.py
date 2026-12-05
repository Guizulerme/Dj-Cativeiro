import asyncio
import shlex
from urllib.parse import urlparse

import yt_dlp

from services.models import Track


YDL_OPTIONS = {
    'format': 'bestaudio/best',
    'noplaylist': True,
    'quiet': True,
    'socket_timeout': 15,
}

HOSTS = {
    'youtube.com',
    'www.youtube.com',
    'music.youtube.com',
    'm.youtube.com',
    'youtu.be'
}


def validate_link(query):
    parsed = urlparse(query)

    if (
        parsed.scheme not in ('https', 'http')
        or parsed.hostname not in HOSTS
        or parsed.username
        or parsed.password
    ):
        raise ValueError(
            'Link do YouTube inválido ou não suportado.'
        )


def extract_audio(query):
    query = query.strip()
    validate_link(query)

    with yt_dlp.YoutubeDL(YDL_OPTIONS) as ydl:
        info = ydl.extract_info(
            query,
            download=False
        )

        if (
            not info
            or 'entries' in info
            or not info.get('url')
        ):
            raise ValueError(
                'Envie o link de um vídeo individual.'
            )

        headers = info.get('http_headers') or {}

        header_text = ''.join(
            f'{key}: {value}\r\n'
            for key, value in headers.items()
            if key.lower() in (
                'user-agent',
                'referer',
                'origin',
                'accept'
            )
            and '\r' not in str(value)
            and '\n' not in str(value)
        )

        before_options = (
            f'-headers {shlex.quote(header_text)}'
            if header_text else None
        )

        url = info.get('webpage_url') or query
        validate_link(url)

        return Track(
            title=info.get('title') or 'Sem título',
            source=info['url'],
            before_options=before_options,
            url=url,
            duration=info.get('duration'),
            artist=info.get('artist') or info.get('uploader'),
            thumbnail=info.get('thumbnail'),
        )


async def search_audio(query):
    return await asyncio.wait_for(
        asyncio.to_thread(extract_audio, query),
        45
    )
