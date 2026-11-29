from pathlib import Path
import tkinter as tk
from tkinter import ttk
from typing import Callable

from splitview.models.video_slot import VideoSlot
from splitview.ui.video_tile import (
    DEFAULT_BOUNDARY_STYLE,
    BoundaryStyle,
    VideoRect,
    VideoTile,
)


class VideoGrid(ttk.Frame):
    SASH_SIZE = 8
    MIN_PANE_RATIO = 0.15

    def __init__(
        self,
        master: tk.Misc,
        split_count: int = 1,
        on_files_dropped: Callable[[VideoTile, list[Path]], None] | None = None,
        on_drop_error: Callable[[str], None] | None = None,
        on_mute_changed: Callable[[VideoTile, bool], bool | None] | None = None,
        on_tile_removed: Callable[[VideoTile], None] | None = None,
        on_video_rect_changed: (
            Callable[[VideoTile, VideoRect | None], None] | None
        ) = None,
    ) -> None:
        super().__init__(master, style="App.TFrame")
        self._slots: list[VideoSlot] = []
        self._tiles: list[VideoTile] = []
        self._on_files_dropped = on_files_dropped
        self._on_drop_error = on_drop_error
        self._on_mute_changed = on_mute_changed
        self._on_tile_removed = on_tile_removed
        self._on_video_rect_changed = on_video_rect_changed
        self._boundary_style: BoundaryStyle = DEFAULT_BOUNDARY_STYLE
        self._split_count = 0
        self._column_ratio = 0.5
        self._row_ratio = 0.5
        self._column_sash: tk.Frame | None = None
        self._row_sash: tk.Frame | None = None
        self.bind("<Configure>", self._position_sashes, add="+")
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

        if count != self._split_count:
            self._column_ratio = 0.5
            self._row_ratio = 0.5
            self._split_count = count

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
                    on_video_rect_changed=self._on_video_rect_changed,
                )
            )

        self._layout_tiles(count)

    def _layout_tiles(self, count: int) -> None:
        for tile in self._tiles:
            tile.grid_forget()
        for sash in (self._column_sash, self._row_sash):
            if sash is not None:
                sash.destroy()
        self._column_sash = None
        self._row_sash = None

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
        self._configure_grid_weights(row_count, column_count)

        for tile, (row, column, rowspan, columnspan) in zip(
            self._tiles, positions
        ):
            tile.grid(
                row=row,
                column=column,
                rowspan=rowspan,
                columnspan=columnspan,
                sticky="nsew",
                padx=0,
                pady=0,
            )

        if column_count == 2:
            self._column_sash = self._create_sash(
                "column",
                "sb_h_double_arrow",
            )
        if row_count == 2:
            self._row_sash = self._create_sash(
                "row",
                "sb_v_double_arrow",
            )
        self._position_sashes()

    def _configure_grid_weights(
        self,
        row_count: int,
        column_count: int,
    ) -> None:
        for row in range(2):
            self.rowconfigure(row, weight=0, uniform="")
        for column in range(2):
            self.columnconfigure(column, weight=0, uniform="")

        if row_count == 2:
            first, second = self._ratio_weights(self._row_ratio)
            self.rowconfigure(0, weight=first, uniform="video-row")
            self.rowconfigure(1, weight=second, uniform="video-row")
        else:
            self.rowconfigure(0, weight=1, uniform="video-row")
        if column_count == 2:
            first, second = self._ratio_weights(self._column_ratio)
            self.columnconfigure(0, weight=first, uniform="video-column")
            self.columnconfigure(1, weight=second, uniform="video-column")
        else:
            self.columnconfigure(0, weight=1, uniform="video-column")

    def _create_sash(self, axis: str, cursor: str) -> tk.Frame:
        sash = tk.Frame(
            self,
            background="#202124",
            borderwidth=0,
            highlightthickness=0,
            cursor=cursor,
        )
        sash.bind(
            "<B1-Motion>",
            lambda event, selected_axis=axis: self._resize_from_event(
                selected_axis,
                event,
            ),
        )
        return sash

    def _resize_from_event(self, axis: str, event: tk.Event) -> None:
        if axis == "column":
            size = self.winfo_width()
            if size <= 0:
                return
            ratio = (event.x_root - self.winfo_rootx()) / size
            self._column_ratio = self._clamp_ratio(ratio)
        else:
            size = self.winfo_height()
            if size <= 0:
                return
            ratio = (event.y_root - self.winfo_rooty()) / size
            self._row_ratio = self._clamp_ratio(ratio)

        row_count = 2 if self._split_count in (3, 4) else 1
        column_count = 2 if self._split_count in (2, 3, 4) else 1
        self._configure_grid_weights(row_count, column_count)
        self._position_sashes()

    def _position_sashes(self, _event: tk.Event | None = None) -> None:
        width = self.winfo_width()
        height = self.winfo_height()
        if width <= 1 or height <= 1:
            return

        if self._column_sash is not None:
            x = round(width * self._column_ratio - self.SASH_SIZE / 2)
            self._column_sash.place(
                x=x,
                y=0,
                width=self.SASH_SIZE,
                height=height,
            )
            self._column_sash.lift()

        if self._row_sash is not None:
            y = round(height * self._row_ratio - self.SASH_SIZE / 2)
            if self._split_count == 3:
                x = round(width * self._column_ratio)
                sash_width = max(1, width - x)
            else:
                x = 0
                sash_width = width
            self._row_sash.place(
                x=x,
                y=y,
                width=sash_width,
                height=self.SASH_SIZE,
            )
            self._row_sash.lift()

    def _ratio_weights(self, ratio: float) -> tuple[int, int]:
        first = round(ratio * 1000)
        return first, 1000 - first

    def _clamp_ratio(self, ratio: float) -> float:
        return min(
            max(ratio, self.MIN_PANE_RATIO),
            1.0 - self.MIN_PANE_RATIO,
        )