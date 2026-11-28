from __future__ import annotations

import ctypes
import math
import re
import sys
import threading
import uuid
from ctypes import wintypes
from pathlib import Path


HRESULT = ctypes.c_long
BOOL = ctypes.c_int
DWORD = wintypes.DWORD
UINT64 = ctypes.c_uint64
VOID_P = ctypes.c_void_p
WINFUNCTYPE = getattr(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE)

MF_VERSION = 0x20070
MFSTARTUP_FULL = 0
CLSCTX_INPROC_SERVER = 1
COINIT_MULTITHREADED = 0x0
RPC_E_CHANGED_MODE = ctypes.c_long(0x80010106).value


class MediaFoundationError(OSError):
    pass


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]

    @classmethod
    def parse(cls, value: str) -> GUID:
        return cls.from_buffer_copy(uuid.UUID(value).bytes_le)


IUnknown_IID = GUID.parse("00000000-0000-0000-C000-000000000046")
MEDIA_ENGINE_NOTIFY_IID = GUID.parse("fee7c112-e776-42b5-9bbf-0048524e2bd5")
MEDIA_ENGINE_FACTORY_IID = GUID.parse("4d645ace-26aa-4688-9be1-df3516990b93")
MEDIA_ENGINE_FACTORY_CLSID = GUID.parse("b44392da-499b-446b-a4cb-005fead0e6d5")
MEDIA_ENGINE_CALLBACK = GUID.parse("c60381b8-83a4-41f8-a3d0-de05076849a9")
MEDIA_ENGINE_PLAYBACK_HWND = GUID.parse("d988879b-67c9-4d92-baa7-6eadd446039d")
MEDIA_ENGINE_EX_IID = GUID.parse("83015ead-b1e6-40d0-a98a-37145ffe1ad1")
MEDIA_ENGINE_EX_UPDATE_VIDEO_STREAM_INDEX = 47
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040

# Media Engine needs Unicode URL characters left literal, not UTF-8 percent-encoded.
_NON_ASCII_URI_ESCAPES = re.compile(r"(?:%[89A-F][0-9A-F])+", re.IGNORECASE)


def _media_engine_file_uri(path: Path) -> str:
    uri = path.resolve().as_uri()
    return _NON_ASCII_URI_ESCAPES.sub(
        lambda match: bytes.fromhex(match.group().replace("%", "")).decode(
            "utf-8"
        ),
        uri,
    )


class _NotifyVTable(ctypes.Structure):
    pass


_QueryInterface = WINFUNCTYPE(
    HRESULT,
    VOID_P,
    ctypes.POINTER(GUID),
    ctypes.POINTER(VOID_P),
)
_AddRef = WINFUNCTYPE(wintypes.ULONG, VOID_P)
_Release = WINFUNCTYPE(wintypes.ULONG, VOID_P)
_EventNotify = WINFUNCTYPE(
    HRESULT,
    VOID_P,
    DWORD,
    ctypes.c_size_t,
    DWORD,
)
_NotifyVTable._fields_ = [
    ("QueryInterface", _QueryInterface),
    ("AddRef", _AddRef),
    ("Release", _Release),
    ("EventNotify", _EventNotify),
]


class _NotifyObject(ctypes.Structure):
    _fields_ = [("lpVtbl", ctypes.POINTER(_NotifyVTable))]


_callback_owners: dict[int, "_MediaEngineCallback"] = {}


def _query_interface(this, iid, result) -> int:
    if not iid or not result:
        return ctypes.c_long(0x80004003).value
    if bytes(iid.contents) not in (
        bytes(IUnknown_IID),
        bytes(MEDIA_ENGINE_NOTIFY_IID),
    ):
        result[0] = None
        return ctypes.c_long(0x80004002).value
    result[0] = this
    _callback_owners[this].add_ref()
    return 0


def _add_ref(this) -> int:
    return _callback_owners[this].add_ref()


def _release(this) -> int:
    return _callback_owners[this].release()


def _event_notify(this, event, param1, param2) -> int:
    _callback_owners[this].events.append((event, param1, param2))
    return 0


_NOTIFY_FUNCTIONS = (
    _QueryInterface(_query_interface),
    _AddRef(_add_ref),
    _Release(_release),
    _EventNotify(_event_notify),
)
_NOTIFY_VTABLE = _NotifyVTable(*_NOTIFY_FUNCTIONS)


class _MediaEngineCallback:
    def __init__(self) -> None:
        self.object = _NotifyObject(ctypes.pointer(_NOTIFY_VTABLE))
        self.address = ctypes.addressof(self.object)
        self.reference_count = 1
        self.events: list[tuple[int, int, int]] = []
        _callback_owners[self.address] = self

    @property
    def pointer(self) -> ctypes.c_void_p:
        return ctypes.cast(ctypes.pointer(self.object), VOID_P)

    def add_ref(self) -> int:
        self.reference_count += 1
        return self.reference_count

    def release(self) -> int:
        self.reference_count -= 1
        if self.reference_count == 0:
            _callback_owners.pop(self.address, None)
        return self.reference_count


def _com_method(
    interface: ctypes.c_void_p,
    index: int,
    return_type,
    argument_types: list,
    *arguments,
):
    vtable = ctypes.cast(
        interface,
        ctypes.POINTER(ctypes.POINTER(VOID_P)),
    ).contents
    method = WINFUNCTYPE(
        return_type,
        VOID_P,
        *argument_types,
    )(vtable[index])
    return method(interface, *arguments)


def _check_hresult(result: int, operation: str) -> None:
    if result < 0:
        code = ctypes.c_uint32(result).value
        raise MediaFoundationError(
            f"{operation} failed with HRESULT 0x{code:08X}"
        )


class WindowsMediaEnginePlayer:
    def __init__(
        self,
        manager: WindowsMediaFoundation,
        hwnd: int,
        path: Path,
    ) -> None:
        self._manager = manager
        self._hwnd = hwnd
        self._engine = VOID_P()
        self._engine_ex = VOID_P()
        self._attributes = VOID_P()
        self._factory = VOID_P()
        self._callback = _MediaEngineCallback()
        self._callback_reference_released = False
        try:
            self._create_engine(hwnd, path)
        except Exception:
            self.close()
            raise

    def _create_engine(self, hwnd: int, path: Path) -> None:
        _check_hresult(
            self._manager._mfplat.MFCreateAttributes(
                ctypes.byref(self._attributes),
                2,
            ),
            "MFCreateAttributes",
        )
        _check_hresult(
            _com_method(
                self._attributes,
                27,
                HRESULT,
                [ctypes.POINTER(GUID), VOID_P],
                ctypes.byref(MEDIA_ENGINE_CALLBACK),
                self._callback.pointer,
            ),
            "IMFAttributes.SetUnknown(callback)",
        )
        _check_hresult(
            _com_method(
                self._attributes,
                22,
                HRESULT,
                [ctypes.POINTER(GUID), UINT64],
                ctypes.byref(MEDIA_ENGINE_PLAYBACK_HWND),
                UINT64(hwnd),
            ),
            "IMFAttributes.SetUINT64(hwnd)",
        )
        _check_hresult(
            self._manager._ole32.CoCreateInstance(
                ctypes.byref(MEDIA_ENGINE_FACTORY_CLSID),
                None,
                CLSCTX_INPROC_SERVER,
                ctypes.byref(MEDIA_ENGINE_FACTORY_IID),
                ctypes.byref(self._factory),
            ),
            "CoCreateInstance(Media Engine factory)",
        )
        _check_hresult(
            _com_method(
                self._factory,
                3,
                HRESULT,
                [DWORD, VOID_P, ctypes.POINTER(VOID_P)],
                DWORD(0),
                self._attributes,
                ctypes.byref(self._engine),
            ),
            "IMFMediaEngineClassFactory.CreateInstance",
        )
        _check_hresult(
            _com_method(
                self._engine,
                0,
                HRESULT,
                [
                    ctypes.POINTER(GUID),
                    ctypes.POINTER(VOID_P),
                ],
                ctypes.byref(MEDIA_ENGINE_EX_IID),
                ctypes.byref(self._engine_ex),
            ),
            "IMFMediaEngine.QueryInterface(IMFMediaEngineEx)",
        )
        self.set_source(path)

    def set_source(self, path: Path) -> None:
        source = self._manager._oleaut32.SysAllocString(
            _media_engine_file_uri(path)
        )
        if not source:
            raise MemoryError("Could not allocate the media source BSTR.")
        try:
            _check_hresult(
                self._call(6, HRESULT, [VOID_P], source),
                "IMFMediaEngine.SetSource",
            )
        finally:
            self._manager._oleaut32.SysFreeString(source)

    def _call(
        self,
        index: int,
        return_type,
        argument_types: tuple | list = (),
        *arguments,
    ):
        return _com_method(
            self._engine,
            index,
            return_type,
            list(argument_types),
            *arguments,
        )

    @property
    def ready_state(self) -> int:
        return self._call(14, wintypes.USHORT)

    @property
    def duration(self) -> float:
        return self._call(19, ctypes.c_double)

    @property
    def current_time(self) -> float:
        return self._call(16, ctypes.c_double)

    @property
    def is_seeking(self) -> bool:
        return bool(self._call(15, BOOL))

    @property
    def has_video(self) -> bool:
        return bool(self._call(38, BOOL))

    @property
    def is_ended(self) -> bool:
        return bool(self._call(27, BOOL))

    @property
    def native_video_size(self) -> tuple[int, int]:
        width = DWORD()
        height = DWORD()
        _check_hresult(
            self._call(
                40,
                HRESULT,
                [ctypes.POINTER(DWORD), ctypes.POINTER(DWORD)],
                ctypes.byref(width),
                ctypes.byref(height),
            ),
            "IMFMediaEngine.GetNativeVideoSize",
        )
        return int(width.value), int(height.value)

    def update_video_stream(self) -> None:
        _check_hresult(
            _com_method(
                self._engine_ex,
                MEDIA_ENGINE_EX_UPDATE_VIDEO_STREAM_INDEX,
                HRESULT,
                [
                    VOID_P,
                    ctypes.POINTER(wintypes.RECT),
                    VOID_P,
                ],
                None,
                None,
                None,
            ),
            "IMFMediaEngineEx.UpdateVideoStream",
        )

    def set_video_window_rect(
        self,
        destination: tuple[int, int, int, int] | None,
    ) -> None:
        if destination is None:
            return
        left, top, right, bottom = destination
        positioned = self._manager._user32.SetWindowPos(
            self._hwnd,
            None,
            left,
            top,
            right - left,
            bottom - top,
            SWP_NOZORDER | SWP_NOACTIVATE | SWP_SHOWWINDOW,
        )
        if not positioned:
            raise MediaFoundationError(
                "SetWindowPos(video output) failed: "
                f"{ctypes.WinError(ctypes.get_last_error())}"
            )

    def play(self) -> None:
        _check_hresult(self._call(32, HRESULT), "IMFMediaEngine.Play")

    def pause(self) -> None:
        _check_hresult(self._call(33, HRESULT), "IMFMediaEngine.Pause")

    def seek(self, seconds: float) -> None:
        _check_hresult(
            self._call(
                17,
                HRESULT,
                [ctypes.c_double],
                ctypes.c_double(seconds),
            ),
            "IMFMediaEngine.SetCurrentTime",
        )

    def set_muted(self, muted: bool) -> None:
        _check_hresult(
            self._call(35, HRESULT, [BOOL], BOOL(muted)),
            "IMFMediaEngine.SetMuted",
        )

    def close(self) -> None:
        first_error: OSError | None = None
        if self._engine:
            try:
                _check_hresult(
                    self._call(42, HRESULT),
                    "IMFMediaEngine.Shutdown",
                )
            except OSError as error:
                first_error = error
            finally:
                if self._engine_ex:
                    self._release(self._engine_ex)
                    self._engine_ex = VOID_P()
                self._release(self._engine)
                self._engine = VOID_P()
        if self._factory:
            self._release(self._factory)
            self._factory = VOID_P()
        if self._attributes:
            self._release(self._attributes)
            self._attributes = VOID_P()
        if not self._callback_reference_released:
            self._callback.release()
            self._callback_reference_released = True
        if first_error is not None:
            raise first_error

    @staticmethod
    def _release(interface: ctypes.c_void_p) -> None:
        _com_method(interface, 2, wintypes.ULONG, [])


class WindowsMediaFoundation:
    def __init__(self) -> None:
        self._mfplat = None
        self._ole32 = None
        self._oleaut32 = None
        self._user32 = None
        self._com_initialized = False
        self._mf_started = False
        self._thread_id: int | None = None

    def create_player(
        self,
        hwnd: int,
        path: Path,
        muted: bool = False,
    ) -> WindowsMediaEnginePlayer:
        self._ensure_started()
        player = WindowsMediaEnginePlayer(self, hwnd, path)
        try:
            player.set_muted(muted)
        except OSError:
            player.close()
            raise
        return player

    def shutdown(self) -> None:
        if self._thread_id is not None and threading.get_ident() != self._thread_id:
            raise RuntimeError("Media Foundation must be shut down on its owner thread.")
        first_error: OSError | None = None
        if self._mf_started:
            try:
                _check_hresult(
                    self._mfplat.MFShutdown(),
                    "MFShutdown",
                )
            except OSError as error:
                first_error = error
            self._mf_started = False
        if self._com_initialized:
            self._ole32.CoUninitialize()
            self._com_initialized = False
        self._thread_id = None
        if first_error is not None:
            raise first_error

    def _ensure_started(self) -> None:
        if sys.platform != "win32":
            raise MediaFoundationError(
                "Windows Media Foundation is only available on Windows."
            )
        current_thread_id = threading.get_ident()
        if self._mf_started:
            if current_thread_id != self._thread_id:
                raise RuntimeError(
                    "Media Foundation players must be created on the owner thread."
                )
            return

        self._mfplat = ctypes.WinDLL("mfplat.dll")
        self._ole32 = ctypes.WinDLL("ole32.dll")
        self._oleaut32 = ctypes.WinDLL("oleaut32.dll")
        self._user32 = ctypes.WinDLL("user32.dll", use_last_error=True)
        self._configure_functions()
        result = self._ole32.CoInitializeEx(None, COINIT_MULTITHREADED)
        if result == RPC_E_CHANGED_MODE:
            # COM is already initialized on this thread; do not uninitialize it.
            self._com_initialized = False
        else:
            _check_hresult(result, "CoInitializeEx")
            self._com_initialized = True
        self._thread_id = current_thread_id
        try:
            _check_hresult(
                self._mfplat.MFStartup(MF_VERSION, MFSTARTUP_FULL),
                "MFStartup",
            )
            self._mf_started = True
        except OSError:
            if self._com_initialized:
                self._ole32.CoUninitialize()
                self._com_initialized = False
            self._thread_id = None
            raise

    def _configure_functions(self) -> None:
        self._ole32.CoInitializeEx.argtypes = [VOID_P, DWORD]
        self._ole32.CoInitializeEx.restype = HRESULT
        self._ole32.CoUninitialize.argtypes = []
        self._ole32.CoUninitialize.restype = None
        self._ole32.CoCreateInstance.argtypes = [
            ctypes.POINTER(GUID),
            VOID_P,
            DWORD,
            ctypes.POINTER(GUID),
            ctypes.POINTER(VOID_P),
        ]
        self._ole32.CoCreateInstance.restype = HRESULT

        self._mfplat.MFStartup.argtypes = [DWORD, DWORD]
        self._mfplat.MFStartup.restype = HRESULT
        self._mfplat.MFShutdown.argtypes = []
        self._mfplat.MFShutdown.restype = HRESULT
        self._mfplat.MFCreateAttributes.argtypes = [
            ctypes.POINTER(VOID_P),
            DWORD,
        ]
        self._mfplat.MFCreateAttributes.restype = HRESULT

        self._oleaut32.SysAllocString.argtypes = [ctypes.c_wchar_p]
        self._oleaut32.SysAllocString.restype = VOID_P
        self._oleaut32.SysFreeString.argtypes = [VOID_P]
        self._oleaut32.SysFreeString.restype = None
        self._user32.SetWindowPos.argtypes = [
            wintypes.HWND,
            wintypes.HWND,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            wintypes.UINT,
        ]
        self._user32.SetWindowPos.restype = wintypes.BOOL