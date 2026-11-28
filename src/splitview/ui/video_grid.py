import tkinter as tk
from tkinter import ttk
from pathlib import Path
from typing import Callable

from splitview.models.video_slot import VideoSlot
from splitview.ui.video_tile import (
    DEFAULT_BOUNDARY_STYLE,
    BoundaryStyle,
    VideoTile,
)


class VideoGrid(ttk.Frame):
    def __init__(
        self,
        master: tk.Misc,
        split_count: int = 1,
        on_files_dropped: Callable[[VideoTile, list[Path]], None] | None = None,
        on_drop_error: Callable[[str], None] | None = None,
        on_mute_changed: Callable[[VideoTile, bool], bool | None] | None = None,
        on_tile_removed: Callable[[VideoTile], None] | None = None,
    ) -> None:
        super().__init__(master, style="App.TFrame")
        self._slots: list[VideoSlot] = []
        self._tiles: list[VideoTile] = []
        self._on_files_dropped = on_files_dropped
        self._on_drop_error = on_drop_error
        self._on_mute_changed = on_mute_changed
        self._on_tile_removed = on_tile_removed
        self._boundary_style: BoundaryStyle = DEFAULT_BOUNDARY_STYLE
        self.set_split_count(split_count)

    @property
    def slots(self) -> tuple[VideoSlot, ...]:
        return tuple(self._slots)

    @property
    def tiles(self) -> tuple[VideoTile, ...]:
        return tuple(self._tiles)

    def first_empty_tile(self) -> VideoTile | None:
        return next(
            (tile for tile in self._tiles if tile.slot.source is None),
            None,
        )

    def set_boundary_style(self, style: BoundaryStyle) -> None:
        if style not in ("clear", "gradient"):
            raise ValueError("Boundary style must be 'clear' or 'gradient'.")
        self._boundary_style = style
        for tile in self._tiles:
            tile.set_boundary_style(style)

    def set_split_count(self, count: int) -> None:
        if isinstance(count, bool) or not isinstance(count, int) or count not in range(1, 5):
            raise ValueError("Split count must be an integer from 1 to 4.")

        while len(self._slots) > count:
            tile = self._tiles.pop()
            if self._on_tile_removed is not None:
                self._on_tile_removed(tile)
            tile.destroy()
            self._slots.pop()

        while len(self._slots) < count:
            slot = VideoSlot()
            self._slots.append(slot)
            self._tiles.append(
                VideoTile(
                    self,
                    slot,
                    len(self._tiles) + 1,
                    on_mute_changed=self._on_mute_changed,
                    on_files_dropped=self._on_files_dropped,
                    on_drop_error=self._on_drop_error,
                    boundary_style=self._boundary_style,
                )
            )

        self._layout_tiles(count)

    def _layout_tiles(self, count: int) -> None:
        for tile in self._tiles:
            tile.grid_forget()

        for row in range(2):
            self.rowconfigure(row, weight=0, uniform="")
        for column in range(2):
            self.columnconfigure(column, weight=0, uniform="")

        positions = {
            1: ((0, 0, 1, 1),),
            2: ((0, 0, 1, 1), (0, 1, 1, 1)),
            3: ((0, 0, 2, 1), (0, 1, 1, 1), (1, 1, 1, 1)),
            4: (
                (0, 0, 1, 1),
                (0, 1, 1, 1),
                (1, 0, 1, 1),
                (1, 1, 1, 1),
            ),
        }[count]

        row_count = 2 if count in (3, 4) else 1
        column_count = 2 if count in (2, 3, 4) else 1
        for row in range(row_count):
            self.rowconfigure(row, weight=1, uniform="video-row")
        for column in range(column_count):
            self.columnconfigure(column, weight=1, uniform="video-column")

        for tile, (row, column, rowspan, columnspan) in zip(
            self._tiles, positions
        ):
            tile.grid(
                row=row,
                column=column,
                rowspan=rowspan,
                columnspan=columnspan,
                sticky="nsew",
                padx=3,
                pady=3,
            )