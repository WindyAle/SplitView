import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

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
        self._configure_style()
        self._build_header()
        self._build_video_area()
        self._build_controls()
        self.pack(fill="both", expand=True)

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
            text="☰",
            menu=self._layout_menu,
            width=4,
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
        )
        self.play_button.grid(row=0, column=0, padx=(0, 4))

        self.stop_button = ttk.Button(
            controls,
            text="정지",
            state="disabled",
            style="App.TButton",
        )
        self.stop_button.grid(row=0, column=1, padx=(0, 8))

        self.timeline = ttk.Scale(
            controls,
            from_=0,
            to=100,
            orient="horizontal",
            state="disabled",
        )
        self.timeline.grid(row=0, column=2, sticky="ew", padx=8)

        self.time_label = ttk.Label(
            controls,
            text="00:00 / 00:00",
            style="Toolbar.TLabel",
            width=14,
            anchor="e",
        )
        self.time_label.grid(row=0, column=3, padx=(8, 0))

    def _open_file(self) -> None:
        if self.video_grid.first_empty_tile() is None:
            self._show_no_empty_slots()
            return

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
        tile = self.video_grid.first_empty_tile()
        if tile is None:
            self._show_no_empty_slots()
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
        tile.set_source(path)

    def _show_no_empty_slots(self) -> None:
        messagebox.showinfo(
            "빈 영상 칸 없음",
            "빈 영상 칸이 없습니다. 영상을 교체하려면 해당 칸에 파일을 드롭하세요.",
            parent=self.master,
        )

    def _show_drop_error(self, message: str) -> None:
        messagebox.showerror(
            "파일 드롭 오류",
            message,
            parent=self.master,
        )