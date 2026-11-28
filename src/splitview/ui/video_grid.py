import tkinter as tk
from tkinter import ttk

from splitview.models.video_slot import VideoSlot
from splitview.ui.video_tile import VideoTile


class VideoGrid(ttk.Frame):
    def __init__(self, master: tk.Misc, split_count: int = 1) -> None:
        super().__init__(master, style="App.TFrame")
        self._slots: list[VideoSlot] = []
        self._tiles: list[VideoTile] = []
        self.set_split_count(split_count)

    @property
    def slots(self) -> tuple[VideoSlot, ...]:
        return tuple(self._slots)

    @property
    def tiles(self) -> tuple[VideoTile, ...]:
        return tuple(self._tiles)

    def set_split_count(self, count: int) -> None:
        if isinstance(count, bool) or not isinstance(count, int) or count not in range(1, 5):
            raise ValueError("Split count must be an integer from 1 to 4.")

        while len(self._slots) > count:
            tile = self._tiles.pop()
            tile.destroy()
            self._slots.pop()

        while len(self._slots) < count:
            slot = VideoSlot()
            self._slots.append(slot)
            self._tiles.append(VideoTile(self, slot, len(self._tiles) + 1))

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