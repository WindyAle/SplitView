from pathlib import Path
import tkinter as tk
from tkinter import ttk
from typing import Callable

from splitview.models.video_slot import VideoSlot


class VideoTile(ttk.Frame):
    def __init__(
        self,
        master: tk.Misc,
        slot: VideoSlot,
        slot_number: int,
        on_mute_changed: Callable[[bool], None] | None = None,
    ) -> None:
        super().__init__(
            master,
            style="Tile.TFrame",
            padding=4,
            relief="solid",
            borderwidth=1,
        )
        self.slot = slot
        self._slot_number = slot_number
        self._on_mute_changed = on_mute_changed

        header = ttk.Frame(self, style="Tile.TFrame")
        header.pack(fill="x", pady=(0, 4))
        self.title_label = ttk.Label(
            header,
            text=f"영상 {slot_number}",
            style="Toolbar.TLabel",
        )
        self.title_label.pack(side="left", padx=4)

        self.mute_button = ttk.Button(
            header,
            text="음소거",
            command=self.toggle_mute,
            state="disabled",
        )
        self.mute_button.pack(side="right", padx=2)

        self.video_surface = tk.Frame(self, background="#000000")
        self.video_surface.pack(fill="both", expand=True)
        self.placeholder = ttk.Label(
            self.video_surface,
            text="영상 없음",
            style="Placeholder.TLabel",
            anchor="center",
        )
        self.placeholder.place(relx=0.5, rely=0.5, anchor="center")

    def set_source(self, source: Path | None) -> None:
        self.slot.source = source
        if source is None:
            self.title_label.configure(text=f"영상 {self.slot_number}")
            self.placeholder.place(relx=0.5, rely=0.5, anchor="center")
            self.mute_button.state(["disabled"])
            return

        self.title_label.configure(text=source.name)
        self.placeholder.place_forget()
        self.mute_button.state(["!disabled"])
        self._update_mute_text()

    @property
    def slot_number(self) -> int:
        return self._slot_number

    def toggle_mute(self) -> None:
        if self.slot.source is None:
            return
        self.slot.muted = not self.slot.muted
        self._update_mute_text()
        if self._on_mute_changed is not None:
            self._on_mute_changed(self.slot.muted)

    def _update_mute_text(self) -> None:
        self.mute_button.configure(
            text="음소거 해제" if self.slot.muted else "음소거"
        )