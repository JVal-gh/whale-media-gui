"""Unit tests for the shared X11/XTest/XFixes/xprop wrapper layer."""

from __future__ import annotations

import ctypes
from pathlib import Path
import re
import subprocess
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, Mock, patch

from media_center import x11
from media_center.input.cursor import CursorVisibility
from media_center.input.desktop import DesktopInput
from media_center.input.desktop_hotkey import DesktopHotkey
from media_center.services import kiosk
from media_center.services.window_watch import WindowWatch


class _FakeX11Lib:
    def __init__(self, *, open_ok=True, keycodes=None, grab_error=False, events=None):
        self.open_ok = open_ok
        self.keycodes = keycodes or {"Shift_L": 50, "Control_L": 37, "v": 55, "a": 38, "m": 58, "Escape": 9}
        self.grab_error = grab_error
        self.events = list(events or [])
        self.calls = []
        self._error_handler = None

    def XOpenDisplay(self, name):
        self.calls.append(("XOpenDisplay", name))
        return 1234 if self.open_ok else None

    def XCloseDisplay(self, display):
        self.calls.append(("XCloseDisplay", display))

    def XDefaultRootWindow(self, _display):
        return 42

    def XFlush(self, display):
        self.calls.append(("XFlush", display))

    def XSync(self, display, discard):
        self.calls.append(("XSync", display, discard))
        if self.grab_error and self._error_handler:
            handler = ctypes.cast(self._error_handler, ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p))
            handler(None, None)

    def XStringToKeysym(self, name):
        return name.decode()

    def XKeysymToKeycode(self, _display, sym):
        return self.keycodes.get(sym, 0)

    def XGrabKey(self, display, keycode, mod, root, owner, pointer_mode, keyboard_mode):
        self.calls.append(("XGrabKey", keycode, mod, root))

    def XUngrabKey(self, display, keycode, mod, root):
        self.calls.append(("XUngrabKey", keycode, mod, root))

    def XPending(self, _display):
        return len(self.events)

    def XNextEvent(self, _display, event_ptr):
        keycode = self.events.pop(0)
        event = ctypes.cast(event_ptr, ctypes.POINTER(x11.XEvent)).contents
        event.key.type = 2
        event.key.keycode = keycode

    def XQueryKeymap(self, _display, buf):
        buf.raw = b"\x00" * 32

    def XQueryPointer(self, _display, _root, r, c, rx, ry, wx, wy, mask):
        mask._obj.value = 0x1F00

    def XSetErrorHandler(self, handler):
        previous = self._error_handler
        self._error_handler = handler
        return previous

    def XInternAtom(self, _display, name, _only_if_exists):
        return 100 if name == b"WM_PROTOCOLS" else 200

    def XSendEvent(self, _display, window, _propagate, _mask, event_ptr):
        event = ctypes.cast(event_ptr, ctypes.POINTER(x11.XEvent)).contents
        self.calls.append(("XSendEvent", window, event.client.message_type, event.client.data.l[0]))


class _FakeXTestLib:
    def __init__(self):
        self.calls = []

    def XTestFakeKeyEvent(self, _display, code, pressed, delay):
        self.calls.append(("key", code, pressed, delay))

    def XTestFakeButtonEvent(self, _display, button, pressed, delay):
        self.calls.append(("button", button, pressed, delay))

    def XTestFakeRelativeMotionEvent(self, _display, dx, dy, delay):
        self.calls.append(("motion", dx, dy, delay))


class _FakeXFixesLib:
    def __init__(self):
        self.calls = []

    def XFixesHideCursor(self, display, root):
        self.calls.append(("hide", display, root))

    def XFixesShowCursor(self, display, root):
        self.calls.append(("show", display, root))


class X11DisplayTests(unittest.TestCase):
    def test_xtest_and_xfixes_operations(self):
        fake_x = _FakeX11Lib()
        fake_xt = _FakeXTestLib()
        fake_xf = _FakeXFixesLib()
        with (patch.object(x11, "load_libx11", return_value=fake_x),
              patch.object(x11, "load_libxtst", return_value=fake_xt),
              patch.object(x11, "load_libxfixes", return_value=fake_xf)):
            with x11.X11Display(require_xtst=True, require_xfixes=True) as disp:
                self.assertTrue(disp.tap_key("a", shift=True))
                self.assertFalse(disp.tap_key("unknown"))
                self.assertTrue(disp.key_chord(["Control_L", "v"]))
                self.assertFalse(disp.key_chord(["Control_L", "missing"]))
                disp.click_button(1)
                disp.set_button(3, True)
                disp.move_pointer_relative(0, 0)
                disp.move_pointer_relative(5, -3)
                disp.set_cursor_hidden(True)
                disp.set_cursor_hidden(True)  # idempotent
                self.assertTrue(disp.send_wm_delete([0x10]))

        self.assertEqual(
            fake_xt.calls,
            [
                ("key", 50, 1, 0), ("key", 38, 1, 0), ("key", 38, 0, 0), ("key", 50, 0, 0),
                ("key", 37, 1, 0), ("key", 55, 1, 0), ("key", 55, 0, 0), ("key", 37, 0, 0),
                ("button", 1, 1, 0), ("button", 1, 0, 0),
                ("button", 3, 1, 0),
                ("motion", 5, -3, 0),
            ],
        )
        # Hide once, then show automatically on close.
        self.assertEqual(fake_xf.calls, [("hide", 1234, 42), ("show", 1234, 42)])
        self.assertIn(("XSendEvent", 0x10, 100, 200), fake_x.calls)
        self.assertIn(("XCloseDisplay", 1234), fake_x.calls)

    def test_grab_key_error_and_event_iteration(self):
        fake_x = _FakeX11Lib(grab_error=True, events=[9, 58])
        with patch.object(x11, "load_libx11", return_value=fake_x):
            disp = x11.X11Display.open_optional()
            self.assertIsNotNone(disp)
            self.assertFalse(disp.grab_key(58, (12,)))
            self.assertEqual(list(disp.iter_key_presses()), [9, 58])
            keys, buttons = disp.query_input_snapshot()
            self.assertEqual(len(keys), 32)
            self.assertEqual(buttons, 0x1F00)
            disp.close()

    def test_open_optional_handles_missing_display(self):
        fake_x = _FakeX11Lib(open_ok=False)
        with patch.object(x11, "load_libx11", return_value=fake_x):
            self.assertIsNone(x11.X11Display.open_optional())


class XPropHelpersTests(unittest.TestCase):
    def test_xprop_helpers_parse_windows_and_close_pid(self):
        outputs = {
            ("-root", "_NET_ACTIVE_WINDOW"): "_NET_ACTIVE_WINDOW(WINDOW): window id # 0x2a00003\n",
            ("-id", "0x2a00003", "WM_CLASS"): 'WM_CLASS(STRING) = "kitty", "kitty"\n',
            ("-id", "0x2a00003", "_NET_WM_PID", "WM_CLASS"): (
                '_NET_WM_PID(CARDINAL) = 4242\nWM_CLASS(STRING) = "firefox", "Firefox"\n'
            ),
            ("-root", "_NET_CLIENT_LIST"): "_NET_CLIENT_LIST(WINDOW): window id # 0x111, 0x222\n",
            ("-id", "0x111", "_NET_WM_PID", "WM_PROTOCOLS"): "_NET_WM_PID(CARDINAL) = 999\nWM_PROTOCOLS(ATOM): WM_DELETE_WINDOW\n",
            ("-id", "0x222", "_NET_WM_PID", "WM_PROTOCOLS"): "_NET_WM_PID(CARDINAL) = 4242\nWM_PROTOCOLS(ATOM): WM_DELETE_WINDOW\n",
        }

        def fake_run(cmd, **_kwargs):
            return SimpleNamespace(stdout=outputs.get(tuple(cmd[1:]), ""))

        fake_display = MagicMock()
        fake_display.__enter__.return_value = fake_display
        fake_display.send_wm_delete.return_value = True

        with (patch.object(x11.subprocess, "run", side_effect=fake_run),
              patch.object(x11.X11Display, "open_optional", return_value=fake_display)):
            self.assertEqual(x11.active_window_hex(), "0x2a00003")
            self.assertIn("kitty", x11.active_window_wm_class())
            self.assertEqual(x11.window_pid_and_class("0x2a00003")[0], 4242)
            self.assertEqual(x11.process_deletable_windows(4242), [0x222])
            self.assertTrue(kiosk.close_process_windows(4242))
        fake_display.send_wm_delete.assert_called_once_with([0x222])

    def test_run_xprop_returns_empty_on_error(self):
        with patch.object(x11.subprocess, "run", side_effect=subprocess.TimeoutExpired(["xprop"], 0.4)):
            self.assertEqual(x11.run_xprop("-root"), "")


class ConsumerIntegrationTests(unittest.TestCase):
    def test_cursor_visibility_uses_x11_wrapper(self):
        fake_disp = Mock()
        with patch("media_center.input.cursor.X11Display.open_optional", return_value=fake_disp):
            cursor = CursorVisibility(enabled=True)
            cursor.set_hidden(True)
            cursor.set_hidden(True)
            cursor.close()
        fake_disp.set_cursor_hidden.assert_any_call(True)
        fake_disp.set_cursor_hidden.assert_any_call(False)
        fake_disp.close.assert_called_once()

    def test_desktop_input_paste_and_settings_detection(self):
        fake_disp = Mock()
        codes = SimpleNamespace(BTN_SOUTH=304, BTN_EAST=305)
        with (patch("media_center.input.desktop.X11Display", return_value=fake_disp),
              patch("media_center.input.desktop.load_mapping", return_value=[])):
            desktop = DesktopInput(codes)
            with patch("media_center.input.desktop.active_window_wm_class", return_value='wm_class = "xfce4-terminal"'):
                desktop.paste()
            fake_disp.key_chord.assert_called_with(["Control_L", "Shift_L", "v"])
            desktop._paste_target_time = 0.0
            with patch("media_center.input.desktop.active_window_wm_class", return_value='wm_class = "xfce4-settings-manager"'):
                desktop.paste()
                self.assertTrue(desktop.settings_manager_active())
            fake_disp.key_chord.assert_called_with(["Control_L", "v"])
            desktop.tick(0.9, 0.0, 0, 0)
            fake_disp.move_pointer_relative.assert_called_once()
            desktop.close()
        fake_disp.close.assert_called_once()

    def test_desktop_hotkey_uses_x11_wrapper(self):
        fake_disp = Mock()
        fake_disp.keycode.side_effect = lambda name: 58 if name == "m" else 9
        fake_disp.grab_key.return_value = True
        fake_disp.query_input_snapshot.return_value = (bytes(32), 0)
        fake_disp.iter_key_presses.return_value = iter([9, 58])
        with patch("media_center.input.desktop_hotkey.X11Display.open_optional", return_value=fake_disp):
            hotkey = DesktopHotkey()
            self.assertTrue(hotkey.start())
            hotkey.set_escape_active(True)
            escaped = Mock()
            hotkey.escape_requested.connect(escaped)
            hotkey.poll()
            escaped.assert_called_once()
            hotkey.stop()
        fake_disp.ungrab_key.assert_called_once()
        fake_disp.close.assert_called_once()

    def test_window_watch_uses_xprop_helpers(self):
        watch = WindowWatch()
        with (patch("media_center.services.window_watch.root_properties",
                    return_value="_NET_ACTIVE_WINDOW(WINDOW): window id # 0x200\n_NET_CLIENT_LIST(WINDOW): window id # 0x100, 0x200\n"),
              patch("media_center.services.window_watch.window_properties",
                    return_value="_NET_WM_WINDOW_TYPE_NORMAL\n")):
            self.assertFalse(watch.closed(0x100))
            self.assertEqual(watch.window, 0x200)
        with patch("media_center.services.window_watch.root_properties",
                   return_value="_NET_CLIENT_LIST(WINDOW): window id # 0x100\n"):
            self.assertTrue(watch.closed(0x100))

    def test_no_direct_x11_ctypes_or_xprop_outside_wrapper(self):
        src_root = Path(__file__).resolve().parents[1] / "src" / "media_center"
        pattern = re.compile(r'libX11\.so|libXtst\.so|libXfixes\.so|["\']xprop["\']')
        offenders = []
        for path in sorted(src_root.rglob("*.py")):
            if path == src_root / "x11.py":
                continue
            text = path.read_text(encoding="utf-8")
            if pattern.search(text):
                offenders.append(str(path.relative_to(src_root)))
        self.assertEqual(offenders, [], f"Direct X11/xprop usage found outside x11.py: {offenders}")


if __name__ == "__main__":
    unittest.main()
