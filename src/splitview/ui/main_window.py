import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from splitview.playback.controller import PlaybackController
from splitview.playback.timeline import format_time
from splitview.playback.windows_media_foundation import WindowsMediaFoundation
from splitview.ui.video_grid import VideoGrid
from splitview.ui.video_tile import (
    DEFAULT_BOUNDARY_STYLE,
    BoundaryStyle,
    VideoTile,
)


SUPPORTED_VIDEO_EXTENSIONS = {".mp4"}


class MainWindow(ttk.Frame):
    def __init__(self, master: tk.Tk) -> None:
        super().__init__(master, padding=8)
        self.master = master
        self.master.title("SplitView")
        self.master.geometry("1100x720")
        self.master.minsize(720, 480)
        self.master.configure(background="#202124")

        self._split_value = tk.IntVar(master=self, value=1)
        self._boundary_style_value = tk.StringVar(
            master=self,
            value=DEFAULT_BOUNDARY_STYLE,
        )
        self._closing = False
        self._updating_timeline = False
        self._playback_poll_id: str | None = None
        self._video_refresh_id: str | None = None
        self._configure_style()
        self._build_header()
        self.playback_controller = PlaybackController(
            WindowsMediaFoundation(),
            on_error=self._show_playback_error,
        )
        self._build_video_area()
        self._build_controls()
        self.pack(fill="both", expand=True)
        self.master.protocol("WM_DELETE_WINDOW", self._close_application)
        self.master.bind("<space>", self._on_space_key, add="+")
        self.master.bind("<BackSpace>", self._on_backspace_key, add="+")
        self._playback_poll_id = self.master.after(100, self._poll_playback)
        self._video_refresh_id = self.master.after(33, self._refresh_video_frames)

    def set_split_count(self, count: int) -> None:
        self.video_grid.set_split_count(count)
        self._split_value.set(count)

    def set_boundary_style(self, style: BoundaryStyle) -> None:
        self.video_grid.set_boundary_style(style)
        self._boundary_style_value.set(style)

    def _configure_style(self) -> None:
        style = ttk.Style(self.master)
        style.configure("App.TFrame", background="#202124")
        style.configure("Toolbar.TFrame", background="#292a2d")
        style.configure(
            "App.TLabel",
            background="#202124",
            foreground="#f1f3f4",
        )
        style.configure(
            "Toolbar.TLabel",
            background="#292a2d",
            foreground="#f1f3f4",
        )
        style.configure("App.TButton", padding=(12, 7))
        style.configure("App.TMenubutton", padding=(12, 7))
        style.configure("Tile.TFrame", background="#303134")
        style.configure(
            "Placeholder.TLabel",
            background="#000000",
            foreground="#9aa0a6",
        )

    def _build_header(self) -> None:
        header = ttk.Frame(self, style="Toolbar.TFrame", padding=(8, 6))
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(1, weight=1)

        self.open_button = ttk.Button(
            header,
            text="파일 열기",
            style="App.TButton",
            command=self._open_file,
        )
        self.open_button.grid(row=0, column=0, sticky="w")

        title = ttk.Label(
            header,
            text="SplitView",
            style="Toolbar.TLabel",
            font=("Segoe UI", 11, "bold"),
        )
        title.grid(row=0, column=1, padx=(14, 0), sticky="w")

        self._layout_menu = tk.Menu(header, tearoff=False)
        for count in range(1, 5):
            self._layout_menu.add_radiobutton(
                label=f"{count}분할",
                variable=self._split_value,
                value=count,
                command=lambda selected=count: self.set_split_count(selected),
            )

        self.layout_button = ttk.Menubutton(
            header,
            text="분할",
            menu=self._layout_menu,
            style="App.TMenubutton",
        )
        self.layout_button.grid(row=0, column=2, padx=(0, 6), sticky="e")
        self._boundary_menu = tk.Menu(header, tearoff=False)
        self._boundary_menu.add_radiobutton(
            label="명확한 경계",
            variable=self._boundary_style_value,
            value="clear",
            command=lambda: self.set_boundary_style("clear"),
        )
        self._boundary_menu.add_radiobutton(
            label="그라데이션",
            variable=self._boundary_style_value,
            value="gradient",
            command=lambda: self.set_boundary_style("gradient"),
        )
        self.boundary_button = ttk.Menubutton(
            header,
            text="경계",
            menu=self._boundary_menu,
            style="App.TMenubutton",
        )
        self.boundary_button.grid(row=0, column=3, sticky="e")
        self.columnconfigure(0, weight=1)

    def _build_video_area(self) -> None:
        self.video_grid = VideoGrid(
            self,
            split_count=1,
            on_files_dropped=self._handle_file_drop,
            on_drop_error=self._show_drop_error,
            on_mute_changed=self._set_tile_muted,
            on_tile_removed=self._unload_tile,
        )
        self.video_grid.grid(row=1, column=0, sticky="nsew", pady=(8, 8))
        self.rowconfigure(1, weight=1)

    def _build_controls(self) -> None:
        controls = ttk.Frame(self, style="Toolbar.TFrame", padding=(8, 6))
        controls.grid(row=2, column=0, sticky="ew")
        controls.columnconfigure(2, weight=1)

        self.play_button = ttk.Button(
            controls,
            text="재생",
            state="disabled",
            style="App.TButton",
            command=self._toggle_playback,
        )
        self.play_button.grid(row=0, column=0, padx=(0, 4))

        self.stop_button = ttk.Button(
            controls,
            text="정지",
            state="disabled",
            style="App.TButton",
            command=self._stop_playback,
        )
        self.stop_button.grid(row=0, column=1, padx=(0, 8))

        self.timeline = ttk.Scale(
            controls,
            from_=0,
            to=100,
            orient="horizontal",
            state="disabled",
            command=self._seek_timeline,
        )
        self.timeline.grid(row=0, column=2, sticky="ew", padx=8)
        self.timeline.bind(
            "<Button-1>",
            self._seek_timeline_from_click,
            add="+",
        )

        self.time_label = ttk.Label(
            controls,
            text="00:00 / 00:00",
            style="Toolbar.TLabel",
            width=14,
            anchor="e",
        )
        self.time_label.grid(row=0, column=3, padx=(8, 0))

    def _open_file(self) -> None:
        tile = self.video_grid.first_empty_tile()
        if tile is None:
            tile = self.video_grid.tiles[-1]

        selected_file = filedialog.askopenfilename(
            parent=self.master,
            title="영상 파일 열기",
            filetypes=[
                ("MP4 영상", "*.mp4"),
                ("모든 파일", "*.*"),
            ],
        )
        if not selected_file:
            return
        self._assign_file(tile, Path(selected_file))

    def _handle_file_drop(self, tile: VideoTile, paths: list[Path]) -> None:
        if len(paths) != 1:
            self._show_drop_error("한 번에 하나의 영상 파일만 드롭할 수 있습니다.")
            return
        self._assign_file(tile, paths[0])

    def _assign_file(self, tile: VideoTile, path: Path) -> None:
        if path.suffix.lower() not in SUPPORTED_VIDEO_EXTENSIONS:
            messagebox.showerror(
                "지원하지 않는 형식",
                "MP4 파일만 열 수 있습니다.",
                parent=self.master,
            )
            return
        if not path.is_file():
            messagebox.showerror(
                "파일을 열 수 없음",
                f"파일을 찾을 수 없거나 접근할 수 없습니다:\n{path}",
                parent=self.master,
            )
            return
        try:
            self.playback_controller.load(tile, path)
        except (OSError, RuntimeError) as error:
            self._show_playback_error(tile, str(error))

    def _show_drop_error(self, message: str) -> None:
        messagebox.showerror(
            "파일 드롭 오류",
            message,
            parent=self.master,
        )

    def _set_tile_muted(self, tile: VideoTile, muted: bool) -> bool:
        try:
            self.playback_controller.set_muted(tile, muted)
        except OSError as error:
            self._show_playback_error(tile, str(error))
            return False
        return True

    def _unload_tile(self, tile: VideoTile) -> None:
        try:
            self.playback_controller.unload(tile)
        except OSError as error:
            self._show_playback_error(tile, str(error))

    def _toggle_playback(self) -> None:
        try:
            if self.playback_controller.is_playing:
                self.playback_controller.pause()
            else:
                self.playback_controller.play()
        except (OSError, RuntimeError) as error:
            self._show_playback_error(None, str(error))
        self._update_playback_controls()

    def _on_space_key(self, _event: tk.Event) -> str:
        focus = self.master.focus_get()
        if focus is not None and focus.winfo_class() in {
            "Button",
            "TButton",
            "Menubutton",
            "TMenubutton",
        }:
            return "break"
        if self.playback_controller.is_ready:
            self._toggle_playback()
        return "break"

    def _on_backspace_key(self, _event: tk.Event) -> str:
        if not self.playback_controller.is_ready:
            return "break"
        try:
            self.playback_controller.seek(0.0)
        except (OSError, RuntimeError, ValueError) as error:
            self._show_playback_error(None, str(error))
        self._update_timeline()
        return "break"

    def _stop_playback(self) -> None:
        try:
            self.playback_controller.stop()
        except OSError as error:
            self._show_playback_error(None, str(error))
        self._update_playback_controls()
        self._update_timeline()

    def _seek_timeline(self, value: str) -> None:
        if self._updating_timeline or not self.playback_controller.is_ready:
            return
        try:
            self.playback_controller.seek(float(value))
        except (OSError, RuntimeError, ValueError) as error:
            self._show_playback_error(None, str(error))

    def _seek_timeline_from_click(self, event: tk.Event) -> str | None:
        if not self.playback_controller.is_ready:
            return "break"
        if "slider" in str(self.timeline.identify(event.x, event.y)).lower():
            return None

        start = self.timeline.coords(0)[0]
        end = self.timeline.coords(self.playback_controller.timeline.duration)[0]
        if end <= start:
            return "break"
        fraction = min(max((event.x - start) / (end - start), 0.0), 1.0)
        position = self.playback_controller.timeline.duration * fraction
        try:
            self.playback_controller.seek(position)
        except (OSError, RuntimeError, ValueError) as error:
            self._show_playback_error(None, str(error))
        self._update_timeline()
        return "break"

    def _poll_playback(self) -> None:
        if self._closing:
            return
        try:
            self.playback_controller.poll()
        except (OSError, RuntimeError, ValueError) as error:
            self._show_playback_error(None, str(error))
        self._update_playback_controls()
        self._update_timeline()
        self._playback_poll_id = self.master.after(100, self._poll_playback)

    def _refresh_video_frames(self) -> None:
        if self._closing:
            return
        self.playback_controller.refresh_video_frames()
        self._video_refresh_id = self.master.after(33, self._refresh_video_frames)

    def _update_playback_controls(self) -> None:
        ready = self.playback_controller.is_ready
        self.play_button.configure(
            state="normal" if ready else "disabled",
            text="일시정지" if self.playback_controller.is_playing else "재생",
        )
        self.stop_button.configure(
            state="normal" if self.playback_controller.has_media else "disabled"
        )
        self.timeline.configure(state="normal" if ready else "disabled")

    def _update_timeline(self) -> None:
        timeline = self.playback_controller.timeline
        self._updating_timeline = True
        try:
            self.timeline.configure(to=max(timeline.duration, 0.01))
            self.timeline.set(timeline.position)
        finally:
            self._updating_timeline = False
        self.time_label.configure(
            text=(
                f"{format_time(timeline.position)} / "
                f"{format_time(timeline.duration)}"
            )
        )

    def _show_playback_error(
        self,
        tile: VideoTile | None,
        message: str,
    ) -> None:
        prefix = f"영상 {tile.slot_number}: " if tile is not None else ""
        messagebox.showerror(
            "재생 오류",
            f"{prefix}{message}",
            parent=self.master,
        )

    def _close_application(self) -> None:
        if self._closing:
            return
        self._closing = True
        if self._playback_poll_id is not None:
            self.master.after_cancel(self._playback_poll_id)
        if self._video_refresh_id is not None:
            self.master.after_cancel(self._video_refresh_id)
        try:
            self.playback_controller.close()
        except (OSError, RuntimeError) as error:
            self._show_playback_error(None, str(error))
        finally:
            self.master.destroy()