import discord

class CachedAudio(discord.PCMVolumeTransformer):

    def __init__(self, source, volume, loop, cleaned):
        super().__init__(source, volume=volume)

        self.event_loop = loop
        self.cleaned = cleaned

    def cleanup(self):

        try:
            super().cleanup()

        finally:
            try:
                self.event_loop.call_soon_threadsafe(
                    self.cleaned.set
                )

            except RuntimeError:
                pass
