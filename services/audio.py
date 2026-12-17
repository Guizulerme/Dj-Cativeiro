import threading
import time

import discord

class CachedAudio(discord.PCMVolumeTransformer):

    def __init__(self, source, volume, loop, cleaned):
        super().__init__(source, volume=volume)

        self.event_loop = loop
        self.cleaned = cleaned
        self.last_frame_at = time.monotonic()
        self._cleanup_lock = threading.Lock()
        self._cleanup_started = False

    def read(self):
        frame = super().read()
        if frame:
            self.last_frame_at = time.monotonic()
        return frame

    def cleanup(self):
        if not hasattr(self, '_cleanup_lock'):
            return
        with self._cleanup_lock:
            if self._cleanup_started:
                return
            self._cleanup_started = True
        try:
            super().cleanup()
        finally:
            try:
                self.event_loop.call_soon_threadsafe(self.cleaned.set)
            except RuntimeError:
                pass
