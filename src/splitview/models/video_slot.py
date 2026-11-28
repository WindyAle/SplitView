from dataclasses import dataclass
from pathlib import Path


@dataclass
class VideoSlot:
    source: Path | None = None
    muted: bool = False