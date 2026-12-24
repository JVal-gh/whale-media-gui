"""Shared X11, XTest, XFixes, and xprop helpers."""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
import ctypes
import re
import subprocess


_HEX_WINDOW_RE = re.compile(r"0x[0-9a-fA-F]+")
_PID_RE = re.compile(r"_NET_WM_PID\(CARDINAL\)\s*=\s*(\d+)")

_LIBX11 = None
_LIBXTST = None
_LIBXFIXES = None

_PTR = ctypes.c_void_p
_ULONG = ctypes.c_ulong
_ERROR_HANDLER_TYPE = ctypes.CFUNCTYPE(ctypes.c_int, _PTR, _PTR)


class XKeyEvent(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_int),
        ("serial", ctypes.c_ulong),
        ("send_event", ctypes.c_int),
        ("display", ctypes.c_void_p),
        ("window", ctypes.c_ulong),
        ("root", ctypes.c_ulong),
        ("subwindow", ctypes.c_ulong),
        ("time", ctypes.c_ulong),
        ("x", ctypes.c_int),
        ("y", ctypes.c_int),
        ("x_root", ctypes.c_int),
        ("y_root", ctypes.c_int),
        ("state", ctypes.c_uint),
        ("keycode", ctypes.c_uint),
        ("same_screen", ctypes.c_int),
    ]


class XClientMessageData(ctypes.Union):
    _fields_ = [
        ("b", ctypes.c_char * 20),
        ("s", ctypes.c_short * 10),
        ("l", ctypes.c_long * 5),
    ]


class XClientMessageEvent(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_int),
        ("serial", _ULONG),
        ("send_event", ctypes.c_int),
        ("display", _PTR),
        ("window", _ULONG),
        ("message_type", _ULONG),
        ("format", ctypes.c_int),
        ("data", XClientMessageData),
    ]


class XEvent(ctypes.Union):
    _fields_ = [
        ("key", XKeyEvent),
        ("client", XClientMessageEvent),
        ("padding", ctypes.c_long * 24),
    ]


def _configure_libx11(lib):
    lib.XOpenDisplay.argtypes = [ctypes.c_char_p]
    lib.XOpenDisplay.restype = _PTR
    lib.XCloseDisplay.argtypes = [_PTR]
    lib.XDefaultRootWindow.argtypes = [_PTR]
    lib.XDefaultRootWindow.restype = _ULONG
    lib.XFlush.argtypes = [_PTR]
    lib.XSync.argtypes = [_PTR, ctypes.c_int]
    lib.XStringToKeysym.argtypes = [ctypes.c_char_p]
    lib.XStringToKeysym.restype = _ULONG
    lib.XKeysymToKeycode.argtypes = [_PTR, _ULONG]
    lib.XKeysymToKeycode.restype = ctypes.c_ubyte
    lib.XGrabKey.argtypes = [
        _PTR,
        ctypes.c_int,
        ctypes.c_uint,
        _ULONG,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
    ]
    lib.XUngrabKey.argtypes = [_PTR, ctypes.c_int, ctypes.c_uint, _ULONG]
    lib.XPending.argtypes = [_PTR]
    lib.XNextEvent.argtypes = [_PTR, _PTR]
    lib.XQueryKeymap.argtypes = [_PTR, _PTR]
    lib.XQueryPointer.argtypes = [
        _PTR,
        _ULONG,
        ctypes.POINTER(_ULONG),
        ctypes.POINTER(_ULONG),
        ctypes.POINTER(ctypes.c_int),
        ctypes.POINTER(ctypes.c_int),
        ctypes.POINTER(ctypes.c_int),
        ctypes.POINTER(ctypes.c_int),
        ctypes.POINTER(ctypes.c_uint),
    ]
    lib.XSetErrorHandler.argtypes = [_PTR]
    lib.XSetErrorHandler.restype = _PTR
    lib.XInternAtom.argtypes = [_PTR, ctypes.c_char_p, ctypes.c_int]
    lib.XInternAtom.restype = _ULONG
    lib.XSendEvent.argtypes = [_PTR, _ULONG, ctypes.c_int, ctypes.c_long, _PTR]
    return lib


def _configure_libxtst(lib):
    lib.XTestFakeRelativeMotionEvent.argtypes = [_PTR, ctypes.c_int, ctypes.c_int, _ULONG]
    lib.XTestFakeButtonEvent.argtypes = [_PTR, ctypes.c_uint, ctypes.c_int, _ULONG]
    lib.XTestFakeKeyEvent.argtypes = [_PTR, ctypes.c_uint, ctypes.c_int, _ULONG]
    return lib


def _configure_libxfixes(lib):
    lib.XFixesHideCursor.argtypes = [_PTR, _ULONG]
    lib.XFixesShowCursor.argtypes = [_PTR, _ULONG]
    return lib


def load_libx11():
    global _LIBX11
    if _LIBX11 is None:
        _LIBX11 = _configure_libx11(ctypes.CDLL("libX11.so.6"))
    return _LIBX11


def load_libxtst():
    global _LIBXTST
    if _LIBXTST is None:
        _LIBXTST = _configure_libxtst(ctypes.CDLL("libXtst.so.6"))
    return _LIBXTST


def load_libxfixes():
    global _LIBXFIXES
    if _LIBXFIXES is None:
        _LIBXFIXES = _configure_libxfixes(ctypes.CDLL("libXfixes.so.3"))
    return _LIBXFIXES


class X11Display:
    """Thin wrapper around a libX11 Display with optional XTest and XFixes."""

    def __init__(
        self,
        display_name: bytes | str | None = None,
        *,
        require_xtst: bool = False,
        require_xfixes: bool = False,
    ) -> None:
        encoded = display_name.encode() if isinstance(display_name, str) else display_name
        self.x = load_libx11()
        self.xt = load_libxtst() if require_xtst else None
        self.xfixes = load_libxfixes() if require_xfixes else None
        self.display = self.x.XOpenDisplay(encoded)
        if not self.display:
            raise RuntimeError("No se pudo abrir la pantalla X11.")
        self.root = self.x.XDefaultRootWindow(self.display)
        self._cursor_hidden = False

    @classmethod
    def open_optional(
        cls,
        display_name: bytes | str | None = None,
        *,
        require_xtst: bool = False,
        require_xfixes: bool = False,
    ) -> "X11Display | None":
        try:
            return cls(
                display_name,
                require_xtst=require_xtst,
                require_xfixes=require_xfixes,
            )
        except (OSError, RuntimeError):
            return None

    def __enter__(self) -> "X11Display":
        return self

    def __exit__(self, *_exc) -> None:
        self.close()

    def close(self) -> None:
        if self.display:
            if self._cursor_hidden and self.xfixes is not None:
                self.set_cursor_hidden(False)
            self.x.XCloseDisplay(self.display)
            self.display = None

    def flush(self) -> None:
        if self.display:
            self.x.XFlush(self.display)

    def sync(self, discard: bool = False) -> None:
        if self.display:
            self.x.XSync(self.display, 1 if discard else 0)

    def keycode(self, keysym_name: str) -> int:
        if not self.display:
            return 0
        sym = self.x.XStringToKeysym(keysym_name.encode())
        return int(self.x.XKeysymToKeycode(self.display, sym))

    def _require_xtst(self):
        if self.xt is None:
            self.xt = load_libxtst()
        return self.xt

    def _require_xfixes(self):
        if self.xfixes is None:
            self.xfixes = load_libxfixes()
        return self.xfixes

    def tap_key(self, keysym_name: str, *, shift: bool = False) -> bool:
        code = self.keycode(keysym_name)
        if not code:
            return False
        xt = self._require_xtst()
        shift_code = self.keycode("Shift_L") if shift else 0
        if shift and shift_code:
            xt.XTestFakeKeyEvent(self.display, shift_code, 1, 0)
        xt.XTestFakeKeyEvent(self.display, code, 1, 0)
        xt.XTestFakeKeyEvent(self.display, code, 0, 0)
        if shift and shift_code:
            xt.XTestFakeKeyEvent(self.display, shift_code, 0, 0)
        self.flush()
        return True

    def key_chord(self, keysym_names: Sequence[str]) -> bool:
        codes = [self.keycode(name) for name in keysym_names]
        if not codes or not all(codes):
            return False
        xt = self._require_xtst()
        for code in codes:
            xt.XTestFakeKeyEvent(self.display, code, 1, 0)
        for code in reversed(codes):
            xt.XTestFakeKeyEvent(self.display, code, 0, 0)
        self.flush()
        return True

    def click_button(self, button: int) -> None:
        xt = self._require_xtst()
        xt.XTestFakeButtonEvent(self.display, button, 1, 0)
        xt.XTestFakeButtonEvent(self.display, button, 0, 0)
        self.flush()

    def set_button(self, button: int, pressed: bool) -> None:
        xt = self._require_xtst()
        xt.XTestFakeButtonEvent(self.display, button, 1 if pressed else 0, 0)
        self.flush()

    def move_pointer_relative(self, dx: int, dy: int) -> None:
        if not dx and not dy:
            return
        xt = self._require_xtst()
        xt.XTestFakeRelativeMotionEvent(self.display, dx, dy, 0)
        self.flush()

    def set_cursor_hidden(self, hidden: bool) -> None:
        if not self.display or hidden == self._cursor_hidden:
            return
        xfixes = self._require_xfixes()
        (xfixes.XFixesHideCursor if hidden else xfixes.XFixesShowCursor)(self.display, self.root)
        self.flush()
        self._cursor_hidden = hidden

    def grab_key(self, keycode: int, modifiers: Iterable[int]) -> bool:
        if not self.display:
            return False
        errors: list[bool] = []
        handler = _ERROR_HANDLER_TYPE(lambda _display, _event: errors.append(True) or 0)
        previous = self.x.XSetErrorHandler(ctypes.cast(handler, _PTR))
        try:
            for mod in modifiers:
                self.x.XGrabKey(self.display, keycode, mod, self.root, 0, 1, 1)
            self.sync(False)
        finally:
            self.x.XSetErrorHandler(previous)
        return not errors

    def ungrab_key(self, keycode: int, modifiers: Iterable[int]) -> None:
        if not self.display:
            return
        for mod in modifiers:
            self.x.XUngrabKey(self.display, keycode, mod, self.root)
        self.sync(False)

    def query_input_snapshot(self) -> tuple[bytes, int]:
        if not self.display:
            return bytes(32), 0
        keys = ctypes.create_string_buffer(32)
        self.x.XQueryKeymap(self.display, keys)
        root, child = _ULONG(), _ULONG()
        rx, ry, wx, wy = (ctypes.c_int() for _ in range(4))
        mask = ctypes.c_uint()
        self.x.XQueryPointer(
            self.display,
            self.root,
            ctypes.byref(root),
            ctypes.byref(child),
            ctypes.byref(rx),
            ctypes.byref(ry),
            ctypes.byref(wx),
            ctypes.byref(wy),
            ctypes.byref(mask),
        )
        return keys.raw, mask.value & 0x1F00

    def iter_key_presses(self) -> Iterator[int]:
        if not self.display:
            return
        event = XEvent()
        while self.x.XPending(self.display):
            self.x.XNextEvent(self.display, ctypes.byref(event))
            if event.key.type == 2:
                yield int(event.key.keycode)

    def send_wm_delete(self, window_ids: Iterable[int]) -> bool:
        targets = list(window_ids)
        if not self.display or not targets:
            return False
        protocols = self.x.XInternAtom(self.display, b"WM_PROTOCOLS", 0)
        delete = self.x.XInternAtom(self.display, b"WM_DELETE_WINDOW", 0)
        for window in targets:
            event = XEvent()
            event.client.type = 33  # ClientMessage
            event.client.display = self.display
            event.client.window = window
            event.client.message_type = protocols
            event.client.format = 32
            event.client.data.l[0] = delete
            self.x.XSendEvent(self.display, window, 0, 0, ctypes.byref(event))
        self.flush()
        return True


def run_xprop(*args: str, timeout: float = 0.4) -> str:
    try:
        return subprocess.run(
            ["xprop", *args],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def root_properties(*names: str, timeout: float = 0.4) -> str:
    return run_xprop("-root", *names, timeout=timeout)


def window_properties(window_hex: str, *names: str, timeout: float = 0.4) -> str:
    return run_xprop("-id", window_hex, *names, timeout=timeout)


def active_window_hex(timeout: float = 0.4) -> str | None:
    match = _HEX_WINDOW_RE.search(root_properties("_NET_ACTIVE_WINDOW", timeout=timeout))
    return match.group() if match else None


def active_window_wm_class(timeout: float = 0.4) -> str:
    window = active_window_hex(timeout=timeout)
    if not window:
        return ""
    return window_properties(window, "WM_CLASS", timeout=timeout).lower()


def client_window_ids(timeout: float = 1.0) -> list[str]:
    return _HEX_WINDOW_RE.findall(root_properties("_NET_CLIENT_LIST", timeout=timeout))


def window_pid_and_class(window_hex: str, timeout: float = 0.4) -> tuple[int | None, str]:
    props = window_properties(window_hex, "_NET_WM_PID", "WM_CLASS", timeout=timeout)
    if not props:
        return None, ""
    pid_match = _PID_RE.search(props)
    if pid_match:
        pid = int(pid_match.group(1))
    else:
        try:
            pid = int(props.splitlines()[0].split()[-1])
        except (IndexError, ValueError):
            pid = None
    return pid, props.lower()


def process_deletable_windows(pid: int, timeout: float = 1.0) -> list[int]:
    targets: list[int] = []
    for window in client_window_ids(timeout=timeout):
        props = window_properties(window, "_NET_WM_PID", "WM_PROTOCOLS", timeout=timeout)
        owner = _PID_RE.search(props)
        if owner and int(owner.group(1)) == pid and "WM_DELETE_WINDOW" in props:
            targets.append(int(window, 16))
    return targets


def close_windows_for_pid(pid: int, *, timeout: float = 1.0) -> bool:
    targets = process_deletable_windows(pid, timeout=timeout)
    if not targets:
        return False
    display = X11Display.open_optional()
    if display is None:
        return False
    with display:
        return display.send_wm_delete(targets)
