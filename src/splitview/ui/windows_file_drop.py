import ctypes
import logging
import sys
from ctypes import wintypes
from pathlib import Path
from typing import Callable


logger = logging.getLogger(__name__)


if sys.platform == "win32":
    HWND = wintypes.HWND
    UINT = wintypes.UINT
    WPARAM = ctypes.c_size_t
    LPARAM = ctypes.c_ssize_t
    LRESULT = ctypes.c_ssize_t
    UINT_PTR = ctypes.c_size_t
    DWORD_PTR = ctypes.c_size_t
    HDROP = wintypes.HANDLE
    BOOL = wintypes.BOOL
    WM_DROPFILES = 0x0233

    SUBCLASSPROC = ctypes.WINFUNCTYPE(
        LRESULT, HWND, UINT, WPARAM, LPARAM, UINT_PTR, DWORD_PTR
    )


class WindowsFileDropTarget:
    def __init__(
        self,
        hwnd: int,
        on_drop: Callable[[list[Path]], None],
        on_error: Callable[[str], None],
        schedule: Callable[[Callable[[], None]], object],
    ) -> None:
        if sys.platform != "win32":
            raise OSError("Windows file drop is only available on Windows.")

        self._hwnd = HWND(hwnd)
        self._on_drop = on_drop
        self._on_error = on_error
        self._schedule = schedule
        self._subclass_id = UINT_PTR(id(self))
        self._user32 = ctypes.WinDLL("user32", use_last_error=True)
        self._shell32 = ctypes.WinDLL("shell32", use_last_error=True)
        self._comctl32 = ctypes.WinDLL("comctl32", use_last_error=True)
        self._configure_functions()
        self._subclass_proc = SUBCLASSPROC(self._window_proc)

        if not self._comctl32.SetWindowSubclass(
            self._hwnd, self._subclass_proc, self._subclass_id, DWORD_PTR(0)
        ):
            raise ctypes.WinError(ctypes.get_last_error())

        self._attached = True
        self._shell32.DragAcceptFiles(self._hwnd, True)

    def close(self) -> None:
        if not self._attached:
            return

        self._shell32.DragAcceptFiles(self._hwnd, False)
        removed = self._comctl32.RemoveWindowSubclass(
            self._hwnd, self._subclass_proc, self._subclass_id
        )
        self._attached = False
        if not removed:
            raise ctypes.WinError(ctypes.get_last_error())

    def _configure_functions(self) -> None:
        self._comctl32.SetWindowSubclass.argtypes = [
            HWND,
            SUBCLASSPROC,
            UINT_PTR,
            DWORD_PTR,
        ]
        self._comctl32.SetWindowSubclass.restype = BOOL
        self._comctl32.RemoveWindowSubclass.argtypes = [
            HWND,
            SUBCLASSPROC,
            UINT_PTR,
        ]
        self._comctl32.RemoveWindowSubclass.restype = BOOL
        self._comctl32.DefSubclassProc.argtypes = [
            HWND,
            UINT,
            WPARAM,
            LPARAM,
        ]
        self._comctl32.DefSubclassProc.restype = LRESULT

        self._shell32.DragAcceptFiles.argtypes = [HWND, BOOL]
        self._shell32.DragAcceptFiles.restype = None
        self._shell32.DragQueryFileW.argtypes = [
            HDROP,
            UINT,
            wintypes.LPWSTR,
            UINT,
        ]
        self._shell32.DragQueryFileW.restype = UINT
        self._shell32.DragFinish.argtypes = [HDROP]
        self._shell32.DragFinish.restype = None

    def _window_proc(
        self,
        hwnd: int,
        message: int,
        wparam: int,
        lparam: int,
        subclass_id: int,
        ref_data: int,
    ) -> int:
        if message != WM_DROPFILES:
            return self._comctl32.DefSubclassProc(
                hwnd, message, wparam, lparam
            )

        drop_handle = HDROP(wparam)
        try:
            try:
                paths = self._read_paths(drop_handle)
            except Exception as error:
                message = str(error)
                callback = lambda message=message: self._on_error(message)
            else:
                callback = lambda paths=paths: self._on_drop(paths)
            finally:
                self._shell32.DragFinish(drop_handle)
            self._schedule(callback)
        except Exception:
            logger.exception("Could not defer the Windows file-drop callback.")
        return 0

    def _read_paths(self, drop_handle: HDROP) -> list[Path]:
        file_count = self._shell32.DragQueryFileW(
            drop_handle, 0xFFFFFFFF, None, 0
        )
        if file_count == 0:
            raise OSError("드롭된 파일 경로를 읽지 못했습니다.")

        paths = []
        for index in range(file_count):
            char_count = self._shell32.DragQueryFileW(
                drop_handle, index, None, 0
            )
            if char_count == 0:
                raise OSError("드롭된 파일 경로를 읽지 못했습니다.")

            buffer = ctypes.create_unicode_buffer(char_count + 1)
            copied = self._shell32.DragQueryFileW(
                drop_handle, index, buffer, len(buffer)
            )
            if copied == 0:
                raise OSError("드롭된 파일 경로를 읽지 못했습니다.")
            paths.append(Path(buffer.value))

        return paths
