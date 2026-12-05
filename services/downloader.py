
import asyncio
import sys
from pathlib import Path

from config import DOWNLOAD_MAX_SIZE, DOWNLOAD_TIMEOUT


async def download_audio(track, directory):

    if not track.url:
        raise ValueError('Link original indisponível.')

    destination = str(
        Path(directory) / 'audio.%(ext)s'
    )

    spawn = asyncio.create_task(
        asyncio.create_subprocess_exec(
            sys.executable,
            '-m',
            'yt_dlp',
            '--ignore-config',
            '--no-playlist',
            '--no-progress',
            '--no-simulate',
            '--encoding',
            'utf-8',
            '-f',
            'bestaudio',
            '--max-filesize',
            DOWNLOAD_MAX_SIZE,
            '--print',
            'after_move:filepath',
            '-o',
            destination,
            '--',
            track.url,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
    )

    # Protege a criação do processo contra
    # cancelamentos durante sua inicialização.

    try:

        process = await asyncio.shield(spawn)

    except asyncio.CancelledError:

        process = await spawn

        if process.returncode is None:

            try:
                process.kill()

            except ProcessLookupError:
                pass

        await process.communicate()

        raise

    communication = asyncio.create_task(
        process.communicate()
    )

    try:

        stdout, stderr = await asyncio.wait_for(
            asyncio.shield(communication),
            timeout=DOWNLOAD_TIMEOUT
        )

    except (asyncio.CancelledError, TimeoutError):

        if process.returncode is None:

            try:
                process.kill()

            except ProcessLookupError:
                pass

        await communication

        raise

    if process.returncode != 0:

        raise RuntimeError(
            f'Download falhou: código '
            f'{process.returncode}'
        )

    paths = stdout.decode(
        'utf-8',
        errors='replace'
    ).strip().splitlines()

    if not paths:
        raise RuntimeError(
            'Nenhum arquivo foi baixado.'
        )

    file = Path(paths[-1]).resolve()

    if (
        not file.is_file()
        or file.parent != Path(directory).resolve()
    ):

        raise RuntimeError(
            'Arquivo de áudio inválido.'
        )

    print(
        f'Áudio temporário preparado: {track.title}'
    )

    return str(file)
