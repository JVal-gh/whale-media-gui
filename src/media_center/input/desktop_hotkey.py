from PySide6.QtCore import QObject, QTimer, Signal

from ..x11 import X11Display


class DesktopHotkey(QObject):
    activated = Signal()
    keyboard_mouse = Signal()
    escape_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.x11 = None
        self.timer = QTimer(self)
        self.timer.setInterval(20)
        self.timer.timeout.connect(self.poll)
        self.previous_keys = bytes(32)
        self.previous_buttons = 0
        self.escape_grabbed = False
        self.pending_activation = False

    @property
    def display(self):
        return self.x11

    def start(self):
        if self.x11:
            return True
        x11 = X11Display.open_optional()
        if x11 is None:
            return False
        self.x11 = x11
        self.code = x11.keycode("m")
        self.escape_code = x11.keycode("Escape")
        if not self.code:
            self.stop()
            return False
        # Control + Alt, with Caps Lock and Num Lock variants.
        self.mods = [4 | 8 | extra for extra in (0, 2, 16, 18)]
        if not x11.grab_key(self.code, self.mods):
            self.stop()
            return False
        self.timer.start()
        self.snapshot()
        return True

    def set_escape_active(self, active):
        if not self.x11 or self.escape_grabbed == active:
            return
        if active:
            self.x11.grab_key(self.escape_code, (0, 2, 16, 18))
        else:
            self.x11.ungrab_key(self.escape_code, (0, 2, 16, 18))
        self.escape_grabbed = active

    def snapshot(self):
        if not self.x11:
            return bytes(32), 0
        return self.x11.query_input_snapshot()

    def poll(self):
        if not self.x11:
            return
        keys, buttons = self.snapshot()
        if any(a & ~b for a, b in zip(keys, self.previous_keys)) or buttons & ~self.previous_buttons:
            self.keyboard_mouse.emit()
        self.previous_keys, self.previous_buttons = keys, buttons
        for keycode in self.x11.iter_key_presses():
            if self.escape_grabbed and keycode == self.escape_code:
                self.escape_requested.emit()
                return
            if keycode == self.code:
                self.pending_activation = True
        # X11 keeps the passive grab active until its triggering key is released.
        if self.pending_activation and not keys[self.code // 8] & (1 << (self.code % 8)):
            self.pending_activation = False
            self.activated.emit()

    def stop(self):
        self.timer.stop()
        self.pending_activation = False
        if self.x11:
            self.set_escape_active(False)
            self.x11.close()
            self.x11 = None
