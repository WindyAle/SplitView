from dataclasses import dataclass
import math
from pathlib import Path
import time
from typing import Callable, Protocol

from splitview.ui.video_tile import VideoTile
from splitview.playback.timeline import Timeline


class MediaPlayer(Protocol):
    ready_state: int
    duration: float
    current_time: float
    has_video: bool
    is_seeking: bool
    is_ended: bool
    native_video_size: tuple[int, int]

    def update_video_stream(
        self,
        destination: tuple[int, int, int, int] | None,
    ) -> None: ...

    def set_source(self, path: Path) -> None: ...

    def play(self) -> None: ...

    def pause(self) -> None: ...

    def seek(self, seconds: float) -> None: ...

    def set_muted(self, muted: bool) -> None: ...

    def close(self) -> None: ...


class MediaEngineProvider(Protocol):
    def create_player(
        self,
        hwnd: int,
        path: Path,
        muted: bool,
    ) -> MediaPlayer: ...

    def shutdown(self) -> None: ...


@dataclass
class _PlaybackEntry:
    tile: VideoTile
    player: MediaPlayer
    load_started_at: float
    ready: bool = False
    duration: float = 0.0
    position: float = 0.0
    ended: bool = False


class PlaybackController:
    LOAD_TIMEOUT_SECONDS = 20.0
    END_TOLERANCE_SECONDS = 0.05

    def __init__(
        self,
        media_engine: MediaEngineProvider,
        on_error: Callable[[VideoTile, str], None],
    ) -> None:
        self._media_engine = media_engine
        self._on_error = on_error
        self._entries: dict[VideoTile, _PlaybackEntry] = {}
        self.timeline = Timeline()
        self._is_playing = False
        self._autoplay_pending = False

    @property
    def is_playing(self) -> bool:
        return self._is_playing

    @property
    def has_media(self) -> bool:
        return bool(self._entries)

    @property
    def is_ready(self) -> bool:
        return bool(self._entries) and all(
            entry.ready for entry in self._entries.values()
        )

    def load(self, tile: VideoTile, path: Path) -> None:
        tile.prepare_video_output()
        previous = self._entries.get(tile)
        if previous is not None:
            previous.player.pause()
            previous.player.set_source(path)
            previous.load_started_at = time.monotonic()
            previous.ready = False
            previous.duration = 0.0
            previous.position = 0.0
            previous.ended = False
            tile.set_source(path)
            tile.set_playback_ended(False)
            self._refresh_timeline()
            return

        is_first_video = not self._entries
        player = self._media_engine.create_player(
            tile.video_output.winfo_id(),
            path,
            tile.slot.muted,
        )

        entry = _PlaybackEntry(tile, player, time.monotonic())
        self._entries[tile] = entry
        if is_first_video:
            self._autoplay_pending = True
        tile.set_source(path)
        tile.set_playback_ended(False)
        self._refresh_timeline()

    def unload(self, tile: VideoTile) -> None:
        entry = self._entries.pop(tile, None)
        if entry is None:
            return
        try:
            entry.player.close()
        finally:
            tile.set_playback_ended(False)
            self._is_playing = self._is_playing and bool(self._entries)
            self._refresh_timeline()

    def poll(self) -> None:
        now = time.monotonic()
        failed_entries: list[tuple[_PlaybackEntry, OSError]] = []
        for entry in tuple(self._entries.values()):
            try:
                if not entry.ready:
                    if entry.player.ready_state >= 1:
                        if not entry.player.has_video:
                            raise OSError("파일에 재생 가능한 영상 트랙이 없습니다.")
                        duration = entry.player.duration
                        if not math.isfinite(duration) or duration <= 0:
                            raise OSError("영상 길이를 확인할 수 없습니다.")
                        video_width, video_height = entry.player.native_video_size
                        if video_width <= 0 or video_height <= 0:
                            raise OSError("영상 크기를 확인할 수 없습니다.")
                        entry.ready = True
                        entry.duration = duration
                        entry.position = entry.player.current_time
                        if not math.isfinite(entry.position):
                            raise OSError("영상 재생 위치를 확인할 수 없습니다.")
                        entry.tile.set_video_size(video_width, video_height)
                        entry.player.update_video_stream(
                            entry.tile.video_output_rect
                        )
                        if self._is_playing:
                            entry.player.play()
                    elif now - entry.load_started_at > self.LOAD_TIMEOUT_SECONDS:
                        raise TimeoutError("영상 파일을 불러오는 시간이 초과되었습니다.")
                else:
                    entry.position = entry.player.current_time
                    if not math.isfinite(entry.position):
                        raise OSError("영상 재생 위치를 확인할 수 없습니다.")
                    is_ended = (
                        entry.player.is_ended
                        or entry.position
                        >= entry.duration - self.END_TOLERANCE_SECONDS
                    )
                    if is_ended != entry.ended:
                        entry.ended = is_ended
                        entry.tile.set_playback_ended(is_ended)
                        if is_ended:
                            entry.player.pause()
                    if entry.player.is_seeking and not entry.ended:
                        continue
            except OSError as error:
                failed_entries.append((entry, error))

        for entry, error in failed_entries:
            self._remove_failed_entry(entry, error)

        ready_entries = [
            entry for entry in self._entries.values() if entry.ready
        ]
        if self._is_playing and ready_entries and all(
            entry.ended for entry in ready_entries
        ):
            self._is_playing = False
        if self._autoplay_pending and self.is_ready:
            self._autoplay_pending = False
            self.play()
        self._refresh_timeline()

    def refresh_video_frames(self) -> None:
        failed_entries: list[tuple[_PlaybackEntry, OSError]] = []
        for entry in tuple(self._entries.values()):
            if not entry.ready:
                continue
            try:
                entry.player.update_video_stream(
                    entry.tile.video_output_rect
                )
            except OSError as error:
                failed_entries.append((entry, error))

        for entry, error in failed_entries:
            self._remove_failed_entry(entry, error)

    def play(self) -> None:
        if not self.is_ready:
            raise RuntimeError("모든 영상을 불러온 후 재생할 수 있습니다.")

        started: list[_PlaybackEntry] = []
        try:
            for entry in self._entries.values():
                if entry.position >= entry.duration:
                    entry.ended = True
                    entry.tile.set_playback_ended(True)
                    continue
                entry.player.play()
                entry.ended = False
                entry.tile.set_playback_ended(False)
                started.append(entry)
        except OSError:
            for entry in started:
                entry.player.pause()
            self._is_playing = False
            raise
        self._is_playing = bool(started)

    def pause(self) -> None:
        self._autoplay_pending = False
        first_error: OSError | None = None
        for entry in self._entries.values():
            if not entry.ready:
                continue
            try:
                entry.player.pause()
            except OSError as error:
                first_error = first_error or error
        self._is_playing = False
        if first_error is not None:
            raise first_error

    def stop(self) -> None:
        self._autoplay_pending = False
        first_error: OSError | None = None
        for entry in self._entries.values():
            if not entry.ready:
                continue
            try:
                entry.player.pause()
                entry.player.seek(0.0)
                entry.position = 0.0
                entry.ended = False
                entry.tile.set_playback_ended(False)
            except OSError as error:
                first_error = first_error or error
        self._is_playing = False
        self._refresh_timeline()
        if first_error is not None:
            raise first_error

    def seek(self, position: float) -> None:
        if not self.is_ready:
            raise RuntimeError("영상을 불러온 후 위치를 이동할 수 있습니다.")

        target = self.timeline.seek(position)
        first_error: OSError | None = None
        for entry in self._entries.values():
            entry_position = min(target, entry.duration)
            try:
                entry.player.seek(entry_position)
                entry.position = entry_position
                entry.ended = entry_position >= entry.duration
                entry.tile.set_playback_ended(entry.ended)
                if entry.ended:
                    entry.player.pause()
                elif self._is_playing:
                    entry.player.play()
            except OSError as error:
                first_error = first_error or error
        if first_error is not None:
            raise first_error
        self._refresh_timeline()

    def set_muted(self, tile: VideoTile, muted: bool) -> None:
        entry = self._entries.get(tile)
        if entry is not None:
            entry.player.set_muted(muted)

    def close(self) -> None:
        first_error: OSError | None = None
        for entry in tuple(self._entries.values()):
            try:
                entry.player.close()
            except OSError as error:
                first_error = first_error or error
        self._entries.clear()
        self._is_playing = False
        self._autoplay_pending = False
        self.timeline.update([], [])
        try:
            self._media_engine.shutdown()
        except OSError as error:
            first_error = first_error or error
        if first_error is not None:
            raise first_error

    def _refresh_timeline(self) -> None:
        entries = [
            entry for entry in self._entries.values() if entry.ready
        ]
        self.timeline.update(
            [entry.duration for entry in entries],
            [entry.position for entry in entries],
        )

    def _remove_failed_entry(
        self,
        entry: _PlaybackEntry,
        error: OSError,
    ) -> None:
        self._entries.pop(entry.tile, None)
        try:
            entry.player.close()
        except OSError as close_error:
            error = OSError(f"{error} 정리 중 오류: {close_error}")
        entry.tile.set_playback_ended(False)
        entry.tile.set_source(None)
        if not any(
            current.ready and not current.ended
            for current in self._entries.values()
        ):
            self._is_playing = False
        self._on_error(entry.tile, str(error))