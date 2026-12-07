"""Limites de pesquisas e validação de duração das faixas."""

import asyncio
import math
import time


class RateLimitError(Exception):
    """Uma nova pesquisa não pode ser iniciada agora."""


class RequestLimiter:

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.deadlines = {}
        self.active = set()

    async def search(self, guild_id, user_id, cooldown, lookup, link,
                     *, timeout=45):
        now = self.clock()

        # Remove registros vencidos para não acumular usuários antigos.
        self.deadlines = {
            key: deadline
            for key, deadline in self.deadlines.items()
            if deadline > now
        }

        key = (guild_id, user_id)

        if key in self.deadlines:
            remaining = math.ceil(self.deadlines[key] - now)
            raise RateLimitError(f'Calma, cidadão! Aguarde {remaining}s.')

        if guild_id in self.active:
            raise RateLimitError(
                'Já estou pesquisando outro pedido neste servidor.'
            )

        # Não há await entre a verificação e a reserva da vaga.
        self.active.add(guild_id)
        self.deadlines[key] = now + cooldown

        try:
            task = asyncio.create_task(asyncio.to_thread(lookup, link))
        except BaseException:
            self.active.discard(guild_id)
            self.deadlines.pop(key, None)
            raise

        def finished(done):
            self.active.discard(guild_id)
            # Recupera erros mesmo se o comando já tiver expirado.
            if not done.cancelled():
                done.exception()

        task.add_done_callback(finished)

        # Timeout do pedido não interrompe uma thread já em execução.
        # A vaga só é liberada quando a pesquisa realmente terminar.
        return await asyncio.wait_for(asyncio.shield(task), timeout=timeout)


def allowed_duration(track, maximum):
    duration = track.duration
    return (
        isinstance(duration, (int, float))
        and not isinstance(duration, bool)
        and 0 < duration <= maximum
    )
