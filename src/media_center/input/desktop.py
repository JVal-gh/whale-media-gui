import ctypes
import time
import re
import subprocess
from .mapping import load_mapping
from PySide6.QtCore import Qt
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QApplication
from PySide6.QtWidgets import QGridLayout, QPushButton, QWidget
from ..ui.accent import themed_stylesheet


class DesktopInput:
    """Translate a gamepad into input on the current X11 display."""

    def __init__(self, codes):
        self.codes = codes
        self.mapping = load_mapping()
        self.x = ctypes.CDLL("libX11.so.6")
        self.xt = ctypes.CDLL("libXtst.so.6")
        ptr = ctypes.c_void_p
        self.x.XOpenDisplay.argtypes = [ctypes.c_char_p]
        self.x.XOpenDisplay.restype = ptr
        self.x.XCloseDisplay.argtypes = [ptr]
        self.x.XFlush.argtypes = [ptr]
        self.x.XSync.argtypes = [ptr, ctypes.c_int]
        self.x.XStringToKeysym.argtypes = [ctypes.c_char_p]
        self.x.XStringToKeysym.restype = ctypes.c_ulong
        self.x.XKeysymToKeycode.argtypes = [ptr, ctypes.c_ulong]
        self.x.XKeysymToKeycode.restype = ctypes.c_ubyte
        self.xt.XTestFakeRelativeMotionEvent.argtypes = [ptr, ctypes.c_int, ctypes.c_int, ctypes.c_ulong]
        self.xt.XTestFakeButtonEvent.argtypes = [ptr, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]
        self.xt.XTestFakeKeyEvent.argtypes = [ptr, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]
        self.display = self.x.XOpenDisplay(None)
        if not self.display:
            raise RuntimeError("No se pudo abrir la pantalla X11.")
        self.last_scroll = 0.0
        self.last_key = 0.0
        self.dpad_direction = None
        self.dpad_next = 0.0
        self.remainder = [0.0, 0.0]
        self.keyboard = None
        self.shift = False
        self.held_buttons = set()
        self.click_origin = None
        self.settings_buttons = set()
        self._paste_target_time = 0.0
        self._paste_target = "normal"

    def key(self, name, shift=False):
        sym = self.x.XStringToKeysym(name.encode())
        code = self.x.XKeysymToKeycode(self.display, sym)
        if code:
            shift_code = self.x.XKeysymToKeycode(self.display, self.x.XStringToKeysym(b"Shift_L"))
            if shift and shift_code:
                self.xt.XTestFakeKeyEvent(self.display, shift_code, 1, 0)
            self.xt.XTestFakeKeyEvent(self.display, code, 1, 0)
            self.xt.XTestFakeKeyEvent(self.display, code, 0, 0)
            if shift and shift_code:
                self.xt.XTestFakeKeyEvent(self.display, shift_code, 0, 0)
            self.x.XFlush(self.display)

    def sync(self):
        self.x.XSync(self.display, 0)

    def paste(self):
        # Terminal emulators normally reserve Ctrl+Shift+V for clipboard paste.
        now = time.monotonic()
        if now - self._paste_target_time > 0.5:
            self._paste_target = "normal"
            try:
                active = subprocess.run(["xprop", "-root", "_NET_ACTIVE_WINDOW"], capture_output=True,
                                        text=True, timeout=.4).stdout
                match = re.search(r"0x[0-9a-fA-F]+", active)
                if match:
                    cls = subprocess.run(["xprop", "-id", match.group(), "WM_CLASS"],
                                         capture_output=True, text=True, timeout=.4).stdout.lower()
                    if any(name in cls for name in ("xfce4-terminal", "gnome-terminal", "konsole",
                            "alacritty", "kitty", "wezterm", "tilix", "terminator", "mate-terminal",
                            "lxterminal", "foot", "qterminal", "xterm")):
                        self._paste_target = "terminal"
            except (OSError, subprocess.SubprocessError):
                pass
            self._paste_target_time = now
        names = ["Control_L", "Shift_L", "v"] if self._paste_target == "terminal" else ["Control_L", "v"]
        codes = [self.x.XKeysymToKeycode(self.display, self.x.XStringToKeysym(n.encode())) for n in names]
        if all(codes):
            for code in codes:
                self.xt.XTestFakeKeyEvent(self.display, code, 1, 0)
            for code in reversed(codes):
                self.xt.XTestFakeKeyEvent(self.display, code, 0, 0)
            self.x.XFlush(self.display)

    def toggle_keyboard(self):
        if self.keyboard is None:
            self.keyboard = QWidget(None, Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint |
                                    Qt.WindowType.WindowDoesNotAcceptFocus)
            self.keyboard.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
            self.keyboard.setStyleSheet(themed_stylesheet("QWidget { background: #0b0e14; color: white; }"
                "QPushButton { background: #252f43; border: 2px solid #667389; border-radius: 8px;"
                " padding: 10px; font-size: 18px; }"))
            grid = QGridLayout(self.keyboard)
            keys = list("1234567890") + list("qwertyuiop") + list("asdfghjkl") + list("zxcvbnm")
            keys += ["Shift", "Espacio", "Borrar", "Enter", "Esc", "Cerrar"]
            for i, key in enumerate(keys):
                button = QPushButton(key)
                button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                button.clicked.connect(lambda checked=False, k=key: self.keyboard_key(k))
                grid.addWidget(button, i//10, i%10)
        self.keyboard.hide() if self.keyboard.isVisible() else self.keyboard.show()

    def keyboard_key(self, key):
        if key == "Shift":
            self.shift = not self.shift
        elif key == "Cerrar":
            self.keyboard.hide()
        else:
            self.key({"Espacio": "space", "Borrar": "BackSpace", "Enter": "Return",
                      "Esc": "Escape"}.get(key, key), self.shift)
            self.shift = False

    def click(self, button):
        self.xt.XTestFakeButtonEvent(self.display, button, 1, 0)
        self.xt.XTestFakeButtonEvent(self.display, button, 0, 0)
        self.x.XFlush(self.display)

    def settings_manager_active(self):
        try:
            active = subprocess.run(["xprop", "-root", "_NET_ACTIVE_WINDOW"],
                                    capture_output=True, text=True, timeout=.4).stdout
            match = re.search(r"0x[0-9a-fA-F]+", active)
            if not match:
                return False
            cls = subprocess.run(["xprop", "-id", match.group(), "WM_CLASS"],
                                 capture_output=True, text=True, timeout=.4).stdout.lower()
            return "xfce4-settings-manager" in cls
        except (OSError, subprocess.SubprocessError):
            return False

    def button(self, code, value):
        if code in self.settings_buttons:
            if value == 0:
                self.settings_buttons.discard(code)
            return
        if value == 1 and code in (self.codes.BTN_SOUTH, self.codes.BTN_EAST) and self.settings_manager_active():
            self.settings_buttons.add(code)
            self.key("Return" if code == self.codes.BTN_SOUTH else "Escape")
            return
        for entry in self.mapping:
            name = entry.get("code")
            if name and getattr(self.codes, name, None) == code and entry["action"] in {"click", "right_click"}:
                button = 1 if entry["action"] == "click" else 3
                if value in (0, 1):
                    self.xt.XTestFakeButtonEvent(self.display, button, value, 0)
                    self.x.XFlush(self.display)
                    if value:
                        self.held_buttons.add(button)
                        if button == 1:
                            self.click_origin = QCursor.pos()
                    else:
                        self.held_buttons.discard(button)
                        if button == 1 and self.click_origin is not None:
                            origin, self.click_origin = self.click_origin, None
                            if (QCursor.pos() - origin).manhattanLength() < QApplication.startDragDistance():
                                return origin
                return
        if value != 1:
            return
        for entry in self.mapping:
            name = entry.get("code")
            if not name or getattr(self.codes, name, None) != code:
                continue
            action = entry["action"]
            if action == "click":
                self.click(1)
            elif action == "right_click":
                self.click(3)
            elif action == "keyboard":
                self.toggle_keyboard()
            elif action in {"enter", "previous", "next"}:
                self.key({"enter": "Return", "previous": "ISO_Left_Tab", "next": "Tab"}[action])
            break

    def tick(self, x, y, hat_x, hat_y, scroll=0):
        for i, value in enumerate((x, y)):
            speed = 0 if abs(value) < .18 else (abs(value)-.18)/.82 * 12 * (1 if value > 0 else -1)
            self.remainder[i] += speed
        dx, dy = (int(v) for v in self.remainder)
        self.remainder[0] -= dx
        self.remainder[1] -= dy
        if dx or dy:
            self.xt.XTestFakeRelativeMotionEvent(self.display, dx, dy, 0)
            self.x.XFlush(self.display)
        now = time.monotonic()
        if abs(scroll) > .35 and now-self.last_scroll > .12:
            self.click(5 if scroll > 0 else 4)
            self.last_scroll = now
        direction = ("Right" if hat_x > 0 else "Left" if hat_x < 0 else
                     "Down" if hat_y > 0 else "Up" if hat_y < 0 else None)
        if direction != self.dpad_direction:
            self.dpad_direction = direction
            if direction:
                self.key(direction)
                self.dpad_next = now + .45
        elif direction and now >= self.dpad_next:
            self.key(direction)
            self.dpad_next = now + .16

    def release_buttons(self):
        self.click_origin = None
        for button in self.held_buttons:
            self.xt.XTestFakeButtonEvent(self.display, button, 0, 0)
        if self.held_buttons:
            self.x.XFlush(self.display)
        self.held_buttons.clear()

    def close(self):
        self.release_buttons()
        if self.keyboard is not None:
            self.keyboard.close()
            self.keyboard.deleteLater()
            self.keyboard = None
        if self.display:
            self.x.XCloseDisplay(self.display)
            self.display = None
