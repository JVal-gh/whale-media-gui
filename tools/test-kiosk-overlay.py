"""Unit tests for kiosk_bar CLI flags, OSK layout, and wtype key injection."""

from __future__ import annotations

import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from pathlib import Path
from unittest.mock import patch

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from media_center.input.wayland_controller import WaylandControllerBridge
from media_center.services import kiosk
from media_center.ui import kiosk_bar
from media_center.ui.keyboard_backend import KeyboardBackend


class KioskOverlayCliTests(unittest.TestCase):
    def test_no_menu_defaults_to_false(self):
        args = kiosk_bar.build_parser().parse_args([])
        self.assertFalse(args.no_menu)
        self.assertEqual(args.title, "Web")

    def test_no_menu_flag_sets_true(self):
        args = kiosk_bar.build_parser().parse_args(["--title", "YouTube", "--no-menu"])
        self.assertTrue(args.no_menu)
        self.assertEqual(args.title, "YouTube")

    def test_main_forwards_no_menu_to_run_bar(self):
        with patch.object(kiosk_bar, "run_bar", return_value=0) as mock_run:
            rc = kiosk_bar.main(["--title", "Web", "--no-menu"])
        self.assertEqual(rc, 0)
        mock_run.assert_called_once_with(
            title="Web",
            accent="#88a9ff",
            exit_command="labwc --exit",
            scale=None,
            no_menu=True,
            close_on_accept=False,
        )

    def test_close_on_accept_flag(self):
        args = kiosk_bar.build_parser().parse_args(["--close-on-accept"])
        self.assertTrue(args.close_on_accept)
        with patch.object(kiosk_bar, "run_bar", return_value=0) as mock_run:
            rc = kiosk_bar.main(["--title", "Web", "--close-on-accept"])
        self.assertEqual(rc, 0)
        mock_run.assert_called_once_with(
            title="Web",
            accent="#88a9ff",
            exit_command="labwc --exit",
            scale=None,
            no_menu=False,
            close_on_accept=True,
        )

    def test_wpe_kiosk_launch_forwards_close_on_accept(self):
        with tempfile.TemporaryDirectory() as directory:
            profile_root = Path(directory)
            _cmd, _env = kiosk.wpe_kiosk_launch(
                "https://example.com",
                title="Test",
                use_labwc=True,
                nested=True,
                profile_root=profile_root,
                keyboard_close_on_accept=True,
            )
            session = (profile_root / "labwc" / "session.sh").read_text(encoding="utf-8")
            self.assertIn("--close-on-accept", session)
            self.assertIn("WHALE_CONTROLLER_POLICY=disabled", session)

    def test_wpe_kiosk_launch_scopes_controller_policy_to_kiosk_bar(self):
        with tempfile.TemporaryDirectory() as directory:
            profile_root = Path(directory)
            _cmd, env = kiosk.wpe_kiosk_launch(
                "https://example.com",
                title="Test",
                use_labwc=True,
                nested=False,
                profile_root=profile_root,
                controller_policy="enabled",
                base_env={"PATH": "/usr/bin", "WHALE_CONTROLLER_POLICY": "enabled"},
            )
            self.assertNotIn("WHALE_CONTROLLER_POLICY", env)
            session = (profile_root / "labwc" / "session.sh").read_text(encoding="utf-8")
            self.assertIn("WHALE_CONTROLLER_POLICY=enabled", session)


class KioskOskLayoutTests(unittest.TestCase):
    def test_letters_lowercase_and_uppercase(self):
        lower = kiosk_bar.keyboard_rows(upper=False, symbols=False)
        self.assertEqual(len(lower), 4)
        self.assertIn("qwertyuiop/", lower)
        self.assertIn("asdfghjklñ:", lower)

        upper = kiosk_bar.keyboard_rows(upper=True, symbols=False)
        self.assertEqual(upper, [row.upper() for row in lower])
        self.assertIn("ASDFGHJKLÑ:", upper)

    def test_symbols_pages_include_spanish_accents(self):
        page1 = kiosk_bar.keyboard_rows(symbols=True, symbol_page=1)
        joined1 = "".join(page1)
        for ch in "áéíóúñüÁÉÍÓÚÑÜ":
            self.assertIn(ch, joined1)

        page2 = kiosk_bar.keyboard_rows(symbols=True, symbol_page=2)
        joined2 = "".join(page2)
        for ch in "¡¿…«»":
            self.assertIn(ch, joined2)

    def test_controls_for_letters_and_symbol_pages(self):
        self.assertEqual(
            kiosk_bar.keyboard_controls(symbols=False),
            [("Mayús", 4), ("Símbolos", 4), ("Espacio", 14)],
        )
        self.assertEqual(
            kiosk_bar.keyboard_controls(symbols=True, symbol_page=1),
            [("Letras", 4), ("Más", 4), ("Espacio", 14)],
        )
        self.assertEqual(
            kiosk_bar.keyboard_controls(symbols=True, symbol_page=2),
            [("Letras", 4), ("Anterior", 4), ("Espacio", 14)],
        )


class KioskWtypeInjectionTests(unittest.TestCase):
    def test_build_wtype_command_special_and_text_keys(self):
        self.assertEqual(kiosk_bar.build_wtype_command("Borrar"), ["wtype", "-k", "BackSpace"])
        self.assertEqual(kiosk_bar.build_wtype_command("BackSpace"), ["wtype", "-k", "BackSpace"])
        self.assertEqual(kiosk_bar.build_wtype_command("Intro"), ["wtype", "-k", "Return"])
        self.assertEqual(kiosk_bar.build_wtype_command("Return"), ["wtype", "-k", "Return"])
        self.assertEqual(kiosk_bar.build_wtype_command("Aceptar"), ["wtype", "-k", "Return"])
        self.assertEqual(kiosk_bar.build_wtype_command("Tab"), ["wtype", "-k", "Tab"])
        self.assertEqual(kiosk_bar.build_wtype_command("Shift+Tab"), ["wtype", "-M", "shift", "-k", "Tab", "-m", "shift"])
        self.assertEqual(kiosk_bar.build_wtype_command("Up"), ["wtype", "-k", "Up"])
        self.assertEqual(kiosk_bar.build_wtype_command("Down"), ["wtype", "-k", "Down"])
        self.assertEqual(kiosk_bar.build_wtype_command("Left"), ["wtype", "-k", "Left"])
        self.assertEqual(kiosk_bar.build_wtype_command("Right"), ["wtype", "-k", "Right"])
        self.assertEqual(kiosk_bar.build_wtype_command("Espacio"), ["wtype", "--", " "])
        self.assertEqual(kiosk_bar.build_wtype_command("ñ"), ["wtype", "--", "ñ"])
        self.assertEqual(kiosk_bar.build_wtype_command("-"), ["wtype", "--", "-"])
        self.assertEqual(kiosk_bar.build_wtype_command(""), [])

    def test_inject_key_invokes_popen(self):
        with patch.object(kiosk_bar.subprocess, "Popen") as mock_popen:
            self.assertTrue(kiosk_bar.inject_key("á"))
        mock_popen.assert_called_once_with(
            ["wtype", "--", "á"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    def test_inject_key_handles_missing_binary_and_oserror(self):
        with patch.object(kiosk_bar.subprocess, "Popen", side_effect=FileNotFoundError):
            self.assertFalse(kiosk_bar.inject_key("a"))
        with patch.object(kiosk_bar.subprocess, "Popen", side_effect=OSError("boom")):
            self.assertFalse(kiosk_bar.inject_key("Intro"))
        with patch.object(kiosk_bar.subprocess, "Popen") as mock_popen:
            self.assertFalse(kiosk_bar.inject_key(""))
            mock_popen.assert_not_called()


class KeyboardBackendTests(unittest.TestCase):
    def test_navigation_and_actions(self):
        backend = KeyboardBackend()
        self.assertEqual(backend.focused_spec().key, "1")
        backend.move_focus(1, 0)
        self.assertEqual(backend.focused_spec().key, "2")
        backend.move_focus(0, 1)
        self.assertEqual(backend.focused_spec().key, "w")

        # Move to the action column on row 0 ("Borrar").
        backend.row = 0
        backend.column = len(backend.focus_rows[0]) - 1
        self.assertEqual(backend.focused_spec().key, "Borrar")
        self.assertEqual(backend.activate_focused().kind, "backspace")

        backend.move_focus(0, 1)
        self.assertEqual(backend.focused_spec().key, "Cancelar")
        self.assertEqual(backend.activate_focused().kind, "cancel")

        backend.move_focus(0, 1)
        backend.move_focus(0, 1)
        self.assertEqual(backend.focused_spec().key, "Aceptar")
        self.assertEqual(backend.activate_focused().kind, "accept")

    def test_shift_and_symbol_layers(self):
        backend = KeyboardBackend()
        self.assertTrue(backend.press_key("Mayús").rebuild)
        self.assertTrue(backend.upper)
        event = backend.press_key("Q")
        self.assertEqual(event.kind, "text")
        self.assertEqual(event.text, "Q")
        self.assertTrue(event.rebuild)
        self.assertFalse(backend.upper)

        self.assertTrue(backend.press_key("Símbolos").rebuild)
        self.assertTrue(backend.symbols)
        self.assertEqual(backend.symbol_page, 1)
        self.assertTrue(backend.press_key("Más").rebuild)
        self.assertEqual(backend.symbol_page, 2)
        self.assertTrue(backend.press_key("Anterior").rebuild)
        self.assertEqual(backend.symbol_page, 1)
        self.assertTrue(backend.press_key("Letras").rebuild)
        self.assertFalse(backend.symbols)


class _FakePointer:
    def __init__(self):
        self.moves = []
        self.scrolls = []
        self.buttons = []
        self.released = 0

    def move(self, dx, dy):
        self.moves.append((dx, dy))

    def scroll(self, delta):
        self.scrolls.append(delta)

    def button(self, name, pressed):
        self.buttons.append((name, pressed))

    def release_buttons(self):
        self.released += 1


class _FakeEcodes:
    EV_KEY = 1
    EV_ABS = 3
    ABS_X = 0
    ABS_Y = 1
    ABS_RY = 4
    ABS_HAT0X = 16
    ABS_HAT0Y = 17
    BTN_SOUTH = 304
    BTN_EAST = 305
    BTN_NORTH = 307
    BTN_WEST = 308
    BTN_TL = 310
    BTN_TR = 311
    BTN_SELECT = 314
    BTN_START = 315
    BTN_THUMBL = 317
    BTN_DPAD_UP = 544
    BTN_DPAD_DOWN = 545
    BTN_DPAD_LEFT = 546
    BTN_DPAD_RIGHT = 547


class WaylandControllerBridgeTests(unittest.TestCase):
    def _make_bridge(self, state):
        pointer = _FakePointer()
        events = []
        fake_evdev = SimpleNamespace(ecodes=_FakeEcodes)
        now = [10.0]
        bridge = WaylandControllerBridge(
            capture_allowed=True,
            is_menu_open=lambda: state["menu"],
            is_keyboard_open=lambda: state["keyboard"],
            on_shortcut=lambda: events.append("shortcut"),
            on_move=lambda dx, dy: events.append(("move", dx, dy)),
            on_activate=lambda: events.append("activate"),
            on_back=lambda: events.append("back"),
            on_toggle_keyboard=lambda: events.append("toggle_keyboard"),
            on_key=lambda key: events.append(("key", key)),
            pointer=pointer,
            evdev_mod=fake_evdev,
            clock=lambda: now[0],
        )
        return bridge, pointer, events, now

    @staticmethod
    def _ev(etype, code, value):
        return SimpleNamespace(type=etype, code=code, value=value)

    def test_web_mode_pointer_scroll_clicks_and_shortcuts(self):
        ec = _FakeEcodes
        state = {"menu": False, "keyboard": False}
        bridge, pointer, events, now = self._make_bridge(state)

        bridge.handle_event(self._ev(ec.EV_ABS, ec.ABS_X, 1.0))
        bridge.handle_event(self._ev(ec.EV_ABS, ec.ABS_RY, 0.8))
        bridge.tick(now[0])
        self.assertEqual(pointer.moves, [(12, 0)])
        self.assertEqual(pointer.scrolls, [-1])

        bridge.handle_event(self._ev(ec.EV_KEY, ec.BTN_SOUTH, 1))
        bridge.handle_event(self._ev(ec.EV_KEY, ec.BTN_SOUTH, 0))
        bridge.handle_event(self._ev(ec.EV_KEY, ec.BTN_EAST, 1))
        bridge.handle_event(self._ev(ec.EV_KEY, ec.BTN_EAST, 0))
        self.assertEqual(pointer.buttons, [("left", True), ("left", False), ("right", True), ("right", False)])

        bridge.handle_event(self._ev(ec.EV_KEY, ec.BTN_WEST, 1))
        bridge.handle_event(self._ev(ec.EV_KEY, ec.BTN_WEST, 0))
        bridge.handle_event(self._ev(ec.EV_KEY, ec.BTN_DPAD_DOWN, 1))
        bridge.tick(now[0])
        bridge.handle_event(self._ev(ec.EV_KEY, ec.BTN_DPAD_DOWN, 0))
        self.assertIn("toggle_keyboard", events)
        self.assertIn(("key", "Down"), events)

        bridge.handle_event(self._ev(ec.EV_KEY, ec.BTN_SELECT, 1))
        bridge.handle_event(self._ev(ec.EV_KEY, ec.BTN_START, 1))
        self.assertIn("shortcut", events)
        self.assertGreaterEqual(pointer.released, 1)

    def test_menu_mode_routes_dpad_and_a_b_without_clicking_web(self):
        ec = _FakeEcodes
        state = {"menu": True, "keyboard": False}
        bridge, pointer, events, now = self._make_bridge(state)

        bridge.handle_event(self._ev(ec.EV_ABS, ec.ABS_HAT0Y, 1))
        bridge.tick(now[0])
        bridge.handle_event(self._ev(ec.EV_KEY, ec.BTN_SOUTH, 1))
        bridge.handle_event(self._ev(ec.EV_KEY, ec.BTN_EAST, 1))
        self.assertEqual(pointer.buttons, [])
        self.assertEqual(events, [("move", 0, 1), "activate", "back"])

    def test_keyboard_mode_keeps_analog_pointer_and_routes_dpad_and_actions(self):
        ec = _FakeEcodes
        state = {"menu": False, "keyboard": True}
        bridge, pointer, events, now = self._make_bridge(state)

        bridge.handle_event(self._ev(ec.EV_ABS, ec.ABS_X, -1.0))
        bridge.tick(now[0])
        self.assertEqual(pointer.moves, [(-12, 0)])

        bridge.handle_event(self._ev(ec.EV_KEY, ec.BTN_THUMBL, 1))
        bridge.handle_event(self._ev(ec.EV_KEY, ec.BTN_THUMBL, 0))
        self.assertEqual(pointer.buttons, [("left", True), ("left", False)])

        bridge.handle_event(self._ev(ec.EV_KEY, ec.BTN_HAT0X if hasattr(ec, "BTN_HAT0X") else ec.BTN_DPAD_RIGHT, 1))
        bridge.tick(now[0])
        bridge.handle_event(self._ev(ec.EV_KEY, ec.BTN_SOUTH, 1))
        bridge.handle_event(self._ev(ec.EV_KEY, ec.BTN_SOUTH, 0))
        bridge.handle_event(self._ev(ec.EV_KEY, ec.BTN_SELECT, 1))
        bridge.handle_event(self._ev(ec.EV_KEY, ec.BTN_SELECT, 0))
        bridge.handle_event(self._ev(ec.EV_KEY, ec.BTN_START, 1))
        bridge.handle_event(self._ev(ec.EV_KEY, ec.BTN_START, 0))
        bridge.handle_event(self._ev(ec.EV_KEY, ec.BTN_TL, 1))
        bridge.handle_event(self._ev(ec.EV_KEY, ec.BTN_TR, 1))
        bridge.handle_event(self._ev(ec.EV_KEY, ec.BTN_EAST, 1))
        self.assertEqual(
            events,
            [
                ("move", 1, 0),
                "activate",
                ("key", "BackSpace"),
                ("key", "Aceptar"),
                ("key", "Shift+Tab"),
                ("key", "Tab"),
                "back",
            ],
        )


if __name__ == "__main__":
    unittest.main()
