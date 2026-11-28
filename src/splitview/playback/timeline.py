from dataclasses import dataclass
import math
from collections.abc import Sequence


@dataclass
class Timeline:
    duration: float = 0.0
    position: float = 0.0

    def update(
        self,
        durations: Sequence[float],
        positions: Sequence[float],
    ) -> None:
        if len(durations) != len(positions):
            raise ValueError("Durations and positions must have equal lengths.")
        if not durations:
            self.duration = 0.0
            self.position = 0.0
            return

        for duration, position in zip(durations, positions):
            if not math.isfinite(duration) or duration < 0:
                raise ValueError("Video durations must be finite and non-negative.")
            if not math.isfinite(position):
                raise ValueError("Video positions must be finite.")

        longest_index = max(
            range(len(durations)),
            key=durations.__getitem__,
        )
        self.duration = float(durations[longest_index])
        self.position = self._clamp(
            float(positions[longest_index]),
            self.duration,
        )

    def seek(self, position: float) -> float:
        self.position = self._clamp(position, self.duration)
        return self.position

    @staticmethod
    def _clamp(position: float, duration: float) -> float:
        if not math.isfinite(position):
            raise ValueError("Timeline position must be finite.")
        return min(max(float(position), 0.0), duration)


def format_time(seconds: float) -> str:
    if not math.isfinite(seconds):
        raise ValueError("Time value must be finite.")
    total_seconds = max(0, int(seconds))
    minutes, remaining_seconds = divmod(total_seconds, 60)
    return f"{minutes:02d}:{remaining_seconds:02d}"