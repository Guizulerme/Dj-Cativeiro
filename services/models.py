import time
from dataclasses import dataclass, field

@dataclass
class Track:
    title: str
    source: str
    before_options: str | None = None
    url: str | None = None
    duration: float | None = None
    artist: str | None = None
    thumbnail: str | None = None

    fetched_at: float = field(
        default_factory=time.monotonic
    )
