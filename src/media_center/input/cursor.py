from ..x11 import X11Display


class CursorVisibility:
    def __init__(self, enabled=True):
        self.display = X11Display.open_optional(require_xfixes=True) if enabled else None
        self.hidden = False

    def set_hidden(self, hidden):
        if not self.display or hidden == self.hidden:
            return
        self.display.set_cursor_hidden(hidden)
        self.hidden = hidden

    def close(self):
        if self.display:
            self.set_hidden(False)
            self.display.close()
            self.display = None
