from __future__ import annotations

from pathlib import Path
import tkinter as tk
from tkinter import ttk
from typing import Callable, Literal

from splitview.models.video_slot import VideoSlot
from splitview.ui.windows_file_drop import WindowsFileDropTarget


BoundaryStyle = Literal["clear", "gradient"]
DEFAULT_BOUNDARY_STYLE: BoundaryStyle = "clear"


class VideoTile(ttk.Frame):
    CLEAR_BOUNDARY_INSET = 2
    CLEAR_BOUNDARY_COLOR = "#9aa0a6"
    BOUNDARY_COLORS = (
        "#222326",
        "#232427",
        "#252629",
        "#28292c",
        "#2b2c2f",
        "#2f3033",
    )
    BOUNDARY_INSET = len(BOUNDARY_COLORS)

    def __init__(
        self,
        master: tk.Misc,
        slot: VideoSlot,
        slot_number: int,
        on_mute_changed: Callable[[VideoTile, bool], bool | None] | None = None,
        on_files_dropped: Callable[[VideoTile, list[Path]], None] | None = None,
        on_drop_error: Callable[[str], None] | None = None,
        boundary_style: BoundaryStyle = DEFAULT_BOUNDARY_STYLE,
    ) -> None:
        super().__init__(
            master,
            style="App.TFrame",
        )
        self.slot = slot
        self._slot_number = slot_number
        self.boundary_style = boundary_style
        self._on_mute_changed = on_mute_changed
        self._on_files_dropped = on_files_dropped
        self._on_drop_error = on_drop_error
        self._drop_targets: list[WindowsFileDropTarget] = []

        self.boundary_canvas = tk.Canvas(
            self,
            background="#202124",
            borderwidth=0,
            highlightthickness=0,
        )
        self.boundary_canvas.pack(fill="both", expand=True)
        self.content = ttk.Frame(
            self.boundary_canvas,
            style="Tile.TFrame",
            padding=4,
        )
        self._content_window = self.boundary_canvas.create_window(
            self.BOUNDARY_INSET,
            self.BOUNDARY_INSET,
            anchor="nw",
            window=self.content,
            tags="tile-content",
        )
        self.boundary_canvas.bind("<Configure>", self._draw_boundary)

        header = ttk.Frame(self.content, style="Tile.TFrame")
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

        self.video_surface = tk.Frame(self.content, background="#000000")
        self.video_surface.pack(fill="both", expand=True)
        self.ended_overlay = tk.Frame(
            self.video_surface,
            background="#000000",
        )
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
                self.boundary_canvas,
                self.content,
                header,
                self.title_label,
                self.mute_button,
                self.video_surface,
                self.ended_overlay,
                self.placeholder,
            )
        )

    def set_source(self, source: Path | None) -> None:
        self.slot.source = source
        if source is None:
            self.set_playback_ended(False)
            self.title_label.configure(text=f"영상 {self.slot_number}")
            self.placeholder.place(relx=0.5, rely=0.5, anchor="center")
            self.mute_button.state(["disabled"])
            return

        self.title_label.configure(text=source.name)
        self.placeholder.place_forget()
        self.mute_button.state(["!disabled"])
        self._update_mute_text()

    def set_playback_ended(self, ended: bool) -> None:
        if ended:
            self.ended_overlay.place(
                relx=0,
                rely=0,
                relwidth=1,
                relheight=1,
            )
            self.ended_overlay.lift()
        else:
            self.ended_overlay.place_forget()

    @property
    def slot_number(self) -> int:
        return self._slot_number

    def toggle_mute(self) -> None:
        if self.slot.source is None:
            return
        muted = not self.slot.muted
        if (
            self._on_mute_changed is not None
            and self._on_mute_changed(self, muted) is False
        ):
            return
        self.slot.muted = muted
        self._update_mute_text()

    def set_boundary_style(self, style: BoundaryStyle) -> None:
        if style not in ("clear", "gradient"):
            raise ValueError("Boundary style must be 'clear' or 'gradient'.")
        self.boundary_style = style
        self._render_boundary(
            self.boundary_canvas.winfo_width(),
            self.boundary_canvas.winfo_height(),
        )

    def destroy(self) -> None:
        for target in self._drop_targets:
            target.close()
        self._drop_targets.clear()
        super().destroy()

    def _draw_boundary(self, event: tk.Event) -> None:
        self._render_boundary(event.width, event.height)

    def _render_boundary(self, width: int, height: int) -> None:
        inset = self._boundary_inset()
        self.boundary_canvas.coords(
            self._content_window,
            inset,
            inset,
        )
        self.boundary_canvas.itemconfigure(
            self._content_window,
            width=max(1, width - inset * 2),
            height=max(1, height - inset * 2),
        )
        self.boundary_canvas.delete("soft-boundary")
        if width <= inset * 2 or height <= inset * 2:
            return

        if self.boundary_style == "clear":
            self.boundary_canvas.create_rectangle(
                1,
                1,
                width - 1,
                height - 1,
                outline=self.CLEAR_BOUNDARY_COLOR,
                width=2,
                tags="soft-boundary",
            )
        else:
            for offset, color in enumerate(self.BOUNDARY_COLORS):
                edge = offset + 0.5
                self.boundary_canvas.create_rectangle(
                    edge,
                    edge,
                    width - edge,
                    height - edge,
                    outline=color,
                    width=1,
                    tags="soft-boundary",
                )
        self.boundary_canvas.tag_lower(
            "soft-boundary",
            self._content_window,
        )

    def _boundary_inset(self) -> int:
        if self.boundary_style == "clear":
            return self.CLEAR_BOUNDARY_INSET
        return self.BOUNDARY_INSET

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