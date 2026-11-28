from __future__ import annotations

from pathlib import Path
import tkinter as tk
from tkinter import ttk
from typing import Callable, Literal

from splitview.models.video_slot import VideoSlot
from splitview.ui.windows_file_drop import WindowsFileDropTarget


BoundaryStyle = Literal["clear", "gradient"]
DEFAULT_BOUNDARY_STYLE: BoundaryStyle = "clear"
VideoRect = tuple[int, int, int, int]
MAX_VIDEO_ZOOM = 4.0
VIDEO_ZOOM_STEP = 1.1


def _video_rectangle(
    viewport_width: int,
    viewport_height: int,
    video_width: int,
    video_height: int,
    zoom: float,
    pan_x: float,
    pan_y: float,
) -> VideoRect | None:
    if min(viewport_width, viewport_height, video_width, video_height) <= 0:
        return None

    scale = min(
        viewport_width / video_width,
        viewport_height / video_height,
    )
    width = video_width * scale * zoom
    height = video_height * scale * zoom
    left = round((viewport_width - width) / 2 + pan_x)
    top = round((viewport_height - height) / 2 + pan_y)
    return left, top, left + round(width), top + round(height)


class VideoTile(ttk.Frame):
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
        self._video_size: tuple[int, int] | None = None
        self._video_rect: VideoRect | None = None
        self._zoom = 1.0
        self._pan_x = 0.0
        self._pan_y = 0.0
        self._pan_origin: tuple[int, int, float, float] | None = None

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
            0,
            0,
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
        self.video_output = tk.Frame(
            self.video_surface,
            background="#000000",
            borderwidth=0,
            highlightthickness=0,
        )
        self.video_output.place(x=0, y=0, relwidth=1, relheight=1)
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
        self.video_surface.bind("<Configure>", self._on_video_surface_configure)
        for widget in (
            self.video_surface,
            self.video_output,
            self.ended_overlay,
            self.placeholder,
        ):
            widget.bind("<MouseWheel>", self._on_mousewheel)
            widget.bind("<ButtonPress-1>", self._on_pan_start)
            widget.bind("<B1-Motion>", self._on_pan_motion)
            widget.bind("<ButtonRelease-1>", self._on_pan_end)
        self._register_file_drop_targets(
            (
                self,
                self.boundary_canvas,
                self.content,
                header,
                self.title_label,
                self.mute_button,
                self.video_surface,
                self.video_output,
                self.ended_overlay,
                self.placeholder,
            )
        )

    def set_source(self, source: Path | None) -> None:
        self.slot.source = source
        self._video_size = None
        self._video_rect = None
        self._zoom = 1.0
        self._pan_x = 0.0
        self._pan_y = 0.0
        self._pan_origin = None
        self.prepare_video_output()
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

    def prepare_video_output(self) -> None:
        self.video_output.place(x=0, y=0, relwidth=1, relheight=1)
        self.video_output.update_idletasks()

    def set_video_size(self, width: int, height: int) -> None:
        if width <= 0 or height <= 0:
            raise ValueError("Video dimensions must be positive.")
        self._video_size = (width, height)
        self._update_video_view()

    @property
    def video_rect(self) -> VideoRect | None:
        return self._video_rect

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
        self.boundary_canvas.coords(
            self._content_window,
            0,
            0,
        )
        self.boundary_canvas.itemconfigure(
            self._content_window,
            width=max(1, width),
            height=max(1, height),
        )
        self.boundary_canvas.delete("soft-boundary")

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

    def _on_video_surface_configure(self, _event: tk.Event) -> None:
        self._update_video_view()

    def _update_video_view(self) -> None:
        if self._video_size is None:
            self._video_rect = None
            return
        width = self.video_surface.winfo_width()
        height = self.video_surface.winfo_height()
        rect = _video_rectangle(
            width,
            height,
            *self._video_size,
            self._zoom,
            self._pan_x,
            self._pan_y,
        )
        self._video_rect = rect

    def _on_mousewheel(self, event: tk.Event) -> str:
        if not self._video_size or event.delta == 0:
            return "break"

        zoom = min(
            max(
                self._zoom * VIDEO_ZOOM_STEP ** (event.delta / 120),
                1.0,
            ),
            MAX_VIDEO_ZOOM,
        )
        if zoom == self._zoom:
            return "break"

        cursor_x = event.x_root - self.video_surface.winfo_rootx()
        cursor_y = event.y_root - self.video_surface.winfo_rooty()
        self._zoom_at(zoom, cursor_x, cursor_y)
        return "break"

    def _zoom_at(self, zoom: float, cursor_x: float, cursor_y: float) -> None:
        if self._video_size is None or self._zoom <= 0:
            return

        viewport_width = self.video_surface.winfo_width()
        viewport_height = self.video_surface.winfo_height()
        current_rect = _video_rectangle(
            viewport_width,
            viewport_height,
            *self._video_size,
            self._zoom,
            self._pan_x,
            self._pan_y,
        )
        if current_rect is None:
            return

        current_width = current_rect[2] - current_rect[0]
        current_height = current_rect[3] - current_rect[1]
        if current_width <= 0 or current_height <= 0:
            return
        anchor_x = min(max((cursor_x - current_rect[0]) / current_width, 0), 1)
        anchor_y = min(max((cursor_y - current_rect[1]) / current_height, 0), 1)
        scale = min(
            viewport_width / self._video_size[0],
            viewport_height / self._video_size[1],
        )
        width = self._video_size[0] * scale * zoom
        height = self._video_size[1] * scale * zoom
        left = cursor_x - anchor_x * width
        top = cursor_y - anchor_y * height
        self._zoom = zoom
        self._pan_x = left - (viewport_width - width) / 2
        self._pan_y = top - (viewport_height - height) / 2
        self._clamp_pan(viewport_width, viewport_height, scale)
        self._update_video_view()

    def _on_pan_start(self, event: tk.Event) -> str | None:
        if self._zoom <= 1.0 or self._video_size is None:
            return None
        self._pan_origin = (
            event.x_root,
            event.y_root,
            self._pan_x,
            self._pan_y,
        )
        return "break"

    def _on_pan_motion(self, event: tk.Event) -> str | None:
        if self._pan_origin is None or self._video_size is None:
            return None
        start_x, start_y, pan_x, pan_y = self._pan_origin
        self._pan_x = pan_x + event.x_root - start_x
        self._pan_y = pan_y + event.y_root - start_y
        viewport_width = self.video_surface.winfo_width()
        viewport_height = self.video_surface.winfo_height()
        scale = min(
            viewport_width / self._video_size[0],
            viewport_height / self._video_size[1],
        )
        self._clamp_pan(viewport_width, viewport_height, scale)
        self._update_video_view()
        return "break"

    def _on_pan_end(self, _event: tk.Event) -> str | None:
        if self._pan_origin is None:
            return None
        self._pan_origin = None
        return "break"

    def _clamp_pan(
        self,
        viewport_width: int,
        viewport_height: int,
        scale: float,
    ) -> None:
        video_width, video_height = self._video_size or (0, 0)
        max_x = abs(video_width * scale * self._zoom - viewport_width) / 2
        max_y = abs(video_height * scale * self._zoom - viewport_height) / 2
        self._pan_x = min(max(self._pan_x, -max_x), max_x)
        self._pan_y = min(max(self._pan_y, -max_y), max_y)