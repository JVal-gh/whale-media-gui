import ctypes
from PySide6.QtCore import QObject, QTimer, Signal


class XKeyEvent(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_int), ("serial", ctypes.c_ulong),
        ("send_event", ctypes.c_int), ("display", ctypes.c_void_p),
        ("window", ctypes.c_ulong), ("root", ctypes.c_ulong),
        ("subwindow", ctypes.c_ulong), ("time", ctypes.c_ulong),
        ("x", ctypes.c_int), ("y", ctypes.c_int),
        ("x_root", ctypes.c_int), ("y_root", ctypes.c_int),
        ("state", ctypes.c_uint), ("keycode", ctypes.c_uint),
        ("same_screen", ctypes.c_int),
    ]


class XEvent(ctypes.Union):
    _fields_ = [("key", XKeyEvent), ("padding", ctypes.c_long * 24)]


class DesktopHotkey(QObject):
    activated = Signal()
    keyboard_mouse = Signal()
    escape_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.display = None
        self.timer = QTimer(self)
        self.timer.setInterval(20)
        self.timer.timeout.connect(self.poll)
        self.previous_keys = bytes(32)
        self.previous_buttons = 0
        self.escape_grabbed = False
        self.pending_activation = False

    def start(self):
        if self.display:
            return True
        x = self.x = ctypes.CDLL("libX11.so.6")
        p, w = ctypes.c_void_p, ctypes.c_ulong
        x.XOpenDisplay.argtypes = [ctypes.c_char_p]
        x.XOpenDisplay.restype = p
        x.XDefaultRootWindow.argtypes = [p]
        x.XDefaultRootWindow.restype = w
        x.XStringToKeysym.argtypes = [ctypes.c_char_p]
        x.XStringToKeysym.restype = w
        x.XKeysymToKeycode.argtypes = [p, w]
        x.XKeysymToKeycode.restype = ctypes.c_ubyte
        x.XGrabKey.argtypes = [p, ctypes.c_int, ctypes.c_uint, w, ctypes.c_int, ctypes.c_int, ctypes.c_int]
        x.XUngrabKey.argtypes = [p, ctypes.c_int, ctypes.c_uint, w]
        x.XPending.argtypes = [p]
        x.XNextEvent.argtypes = [p, p]
        x.XSync.argtypes = [p, ctypes.c_int]
        x.XCloseDisplay.argtypes = [p]
        x.XQueryKeymap.argtypes = [p, p]
        x.XQueryPointer.argtypes = [p, w, ctypes.POINTER(w), ctypes.POINTER(w),
                                   ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
                                   ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
                                   ctypes.POINTER(ctypes.c_uint)]
        self.display = x.XOpenDisplay(None)
        if not self.display:
            return False
        self.root = x.XDefaultRootWindow(self.display)
        self.code = x.XKeysymToKeycode(self.display, x.XStringToKeysym(b"m"))
        self.escape_code = x.XKeysymToKeycode(self.display, x.XStringToKeysym(b"Escape"))
        if not self.code:
            self.stop()
            return False
        # Control + Alt, with Caps Lock and Num Lock variants.
        self.mods = [4 | 8 | extra for extra in (0, 2, 16, 18)]
        errors = []
        handler_type = ctypes.CFUNCTYPE(ctypes.c_int, p, p)
        handler = handler_type(lambda display, event: errors.append(True) or 0)
        x.XSetErrorHandler.argtypes = [p]
        x.XSetErrorHandler.restype = p
        previous = x.XSetErrorHandler(ctypes.cast(handler, p))
        try:
            for mod in self.mods:
                x.XGrabKey(self.display, self.code, mod, self.root, 0, 1, 1)
            x.XSync(self.display, 0)
        finally:
            x.XSetErrorHandler(previous)
        if errors:
            self.stop()
            return False
        self.timer.start()
        self.snapshot()
        return True

    def set_escape_active(self, active):
        if not self.display or self.escape_grabbed == active:
            return
        for mod in (0, 2, 16, 18):
            if active:
                self.x.XGrabKey(self.display, self.escape_code, mod, self.root, 0, 1, 1)
            else:
                self.x.XUngrabKey(self.display, self.escape_code, mod, self.root)
        self.x.XSync(self.display, 0)
        self.escape_grabbed = active

    def snapshot(self):
        if not self.display:
            return bytes(32), 0
        keys = ctypes.create_string_buffer(32)
        self.x.XQueryKeymap(self.display, keys)
        root, child = ctypes.c_ulong(), ctypes.c_ulong()
        rx, ry, wx, wy = (ctypes.c_int() for _ in range(4))
        mask = ctypes.c_uint()
        self.x.XQueryPointer(self.display, self.root, ctypes.byref(root), ctypes.byref(child),
                            ctypes.byref(rx), ctypes.byref(ry), ctypes.byref(wx), ctypes.byref(wy), ctypes.byref(mask))
        return keys.raw, mask.value & 0x1f00

    def poll(self):
        if not self.display:
            return
        keys, buttons = self.snapshot()
        if any(a & ~b for a, b in zip(keys, self.previous_keys)) or buttons & ~self.previous_buttons:
            self.keyboard_mouse.emit()
        self.previous_keys, self.previous_buttons = keys, buttons
        event = XEvent()
        while self.x.XPending(self.display):
            self.x.XNextEvent(self.display, ctypes.byref(event))
            if event.key.type == 2:
                keycode = event.key.keycode
                if self.escape_grabbed and keycode == self.escape_code:
                    self.escape_requested.emit()
                    return
                elif keycode == self.code:
                    self.pending_activation = True
        # X11 keeps the passive grab active until its triggering key is released.
        if self.pending_activation and not keys[self.code // 8] & (1 << (self.code % 8)):
            self.pending_activation = False
            self.activated.emit()

    def stop(self):
        self.timer.stop()
        self.pending_activation = False
        if self.display:
            self.set_escape_active(False)
            self.x.XCloseDisplay(self.display)
            self.display = None
