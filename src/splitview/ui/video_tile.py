from __future__ import annotations

from pathlib import Path
import tkinter as tk
from tkinter import ttk
from typing import Callable

from splitview.models.video_slot import VideoSlot
from splitview.ui.windows_file_drop import WindowsFileDropTarget


class VideoTile(ttk.Frame):
    def __init__(
        self,
        master: tk.Misc,
        slot: VideoSlot,
        slot_number: int,
        on_mute_changed: Callable[[bool], None] | None = None,
        on_files_dropped: Callable[[VideoTile, list[Path]], None] | None = None,
        on_drop_error: Callable[[str], None] | None = None,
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
        self._on_files_dropped = on_files_dropped
        self._on_drop_error = on_drop_error
        self._drop_targets: list[WindowsFileDropTarget] = []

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
        self._register_file_drop_targets(
            (
                self,
                header,
                self.title_label,
                self.mute_button,
                self.video_surface,
                self.placeholder,
            )
        )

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

    def destroy(self) -> None:
        for target in self._drop_targets:
            target.close()
        self._drop_targets.clear()
        super().destroy()

    def _register_file_drop_targets(
        self, widgets: tuple[tk.Misc, ...]
    ) -> None:
        if self._on_files_dropped is None or self._on_drop_error is None:
            return

        for widget in widgets:
            self._drop_targets.append(
                WindowsFileDropTarget(
                    widget.winfo_id(),
                    self._handle_files_dropped,
                    self._on_drop_error,
                )
            )

    def _handle_files_dropped(self, paths: list[Path]) -> None:
        if len(paths) != 1:
            if self._on_drop_error is not None:
                self._on_drop_error("한 번에 하나의 영상 파일만 드롭할 수 있습니다.")
            return
        if self._on_files_dropped is not None:
            self._on_files_dropped(self, paths)

    def _update_mute_text(self) -> None:
        self.mute_button.configure(
            text="음소거 해제" if self.slot.muted else "음소거"
        )