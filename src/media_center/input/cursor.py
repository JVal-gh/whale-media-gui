import ctypes


class CursorVisibility:
    def __init__(self, enabled=True):
        self.display = None
        self.hidden = False
        if not enabled:
            return
        try:
            self.x = ctypes.CDLL("libX11.so.6")
            self.f = ctypes.CDLL("libXfixes.so.3")
            p, w = ctypes.c_void_p, ctypes.c_ulong
            self.x.XOpenDisplay.argtypes = [ctypes.c_char_p]
            self.x.XOpenDisplay.restype = p
            self.x.XDefaultRootWindow.argtypes = [p]
            self.x.XDefaultRootWindow.restype = w
            self.x.XFlush.argtypes = [p]
            self.x.XCloseDisplay.argtypes = [p]
            self.f.XFixesHideCursor.argtypes = [p, w]
            self.f.XFixesShowCursor.argtypes = [p, w]
            self.display = self.x.XOpenDisplay(None)
            if self.display:
                self.root = self.x.XDefaultRootWindow(self.display)
        except OSError:
            pass

    def set_hidden(self, hidden):
        if not self.display or hidden == self.hidden:
            return
        (self.f.XFixesHideCursor if hidden else self.f.XFixesShowCursor)(self.display, self.root)
        self.x.XFlush(self.display)
        self.hidden = hidden

    def close(self):
        if self.display:
            self.set_hidden(False)
            self.x.XCloseDisplay(self.display)
            self.display = None
