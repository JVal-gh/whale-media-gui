"""Unit tests for the decoupled system UI layer (M3-B)."""

from __future__ import annotations

import os
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QApplication, QLineEdit, QVBoxLayout, QWidget

from media_center.ui.qml_bridge import TileIconProvider
from media_center.ui.system_layer import (
    RuntimeNoticeBanner,
    SystemCurtainController,
    SystemHeader,
    SystemKeyboardController,
)


class SystemHeaderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_header_buttons_signals_expand_caption_and_scale(self):
        host = QWidget()
        host.resize(1280, 720)
        layout = QVBoxLayout(host)
        header = SystemHeader("MEDIA  /  HOME", host, host)
        layout.addWidget(header.header_widget)
        self.assertEqual(header.button_count(), 6)
        self.assertTrue(bool(header.clock.text()))

        emitted = []
        header.optionsRequested.connect(lambda: emitted.append("options"))
        header.closeRequested.connect(lambda: emitted.append("close"))
        header.logoutRequested.connect(lambda: emitted.append("logout"))
        header.screenSleepRequested.connect(lambda: emitted.append("sleep"))
        header.rebootRequested.connect(lambda: emitted.append("reboot"))
        header.poweroffRequested.connect(lambda: emitted.append("poweroff"))
        for button in header.buttons():
            button.click()
        self.assertEqual(emitted, ["options", "close", "logout", "sleep", "reboot", "poweroff"])

        header.set_scale(1.5, {"header_height": 114})
        self.assertEqual(header.settings.width(), 90)
        self.assertEqual(header.settings.height(), 81)
        header.set_expanded(True)
        self.assertFalse(header.dropdown.isHidden())
        header.set_caption(4)
        self.assertEqual(header.caption.text(), "Reiniciar")
        header.set_focused_index(0)
        self.assertTrue(header.settings.property("focused"))
        header.reset_animations()
        host.close()
        host.deleteLater()


class RuntimeNoticeBannerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_show_reposition_and_hide(self):
        host = QWidget()
        host.resize(1920, 1080)
        banner = RuntimeNoticeBanner(host, host)
        self.assertFalse(banner.is_visible())
        banner.show_message("Aviso de prueba", duration=2000, scale=1.0)
        self.assertIsNotNone(banner.label)
        self.assertEqual(banner.label.text(), "Aviso de prueba")
        self.assertFalse(banner.label.isHidden())
        banner.reposition(scale=2.0)
        self.assertGreater(banner.label.height(), 0)
        banner.hide()
        self.assertTrue(banner.label.isHidden())
        host.close()
        host.deleteLater()


class SystemCurtainControllerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_curtain_handoff_fade_and_sleep_overlay(self):
        host = QWidget()
        host.resize(1280, 720)
        curtains = SystemCurtainController(host)
        events = []
        curtains.visibilityChanged.connect(lambda: events.append("vis"))

        curtains.show_sleep_overlay()
        self.assertFalse(curtains.sleep_overlay.isHidden())
        curtains.hide_sleep_overlay()
        self.assertTrue(curtains.sleep_overlay.isHidden())

        done = Mock()
        # Host is hidden -> fast-path calls on_finished immediately.
        self.assertTrue(curtains.start_handoff_close(done))
        done.assert_called_once()

        called = Mock()
        curtains.fade_to_black(called)
        self.assertTrue(curtains.is_fading())
        self.assertFalse(curtains.fade_surface.isHidden())
        curtains._finish_fade()
        called.assert_called_once()
        self.assertFalse(curtains.is_fading())

        curtains.fade_from_black(None)
        curtains._finish_fade()
        self.assertTrue(curtains.fade_surface.isHidden())
        self.assertGreaterEqual(len(events), 4)
        host.close()
        host.deleteLater()


class SystemKeyboardControllerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_open_accept_cancel_and_controller_actions(self):
        host = QWidget()
        host.resize(1280, 720)
        line = QLineEdit(host)
        fake_controller = SimpleNamespace(keyboard_active=False)
        kbd = SystemKeyboardController(host, fake_controller)

        accepted_values = []
        cancelled_calls = []
        kbd.open("hola", "Nombre", accepted=accepted_values.append, cancelled=lambda: cancelled_calls.append(True), scale=1.0)
        self.assertTrue(fake_controller.keyboard_active)
        self.assertIsNotNone(kbd.overlay)
        kbd.move_focus(1, 0)
        kbd.finish(True, "hola!")
        self.assertFalse(fake_controller.keyboard_active)
        self.assertEqual(accepted_values, ["hola!"])

        kbd.open("x", "Test", cancelled=lambda: cancelled_calls.append(True))
        kbd.handle_controller_action(False)
        kbd.finish(False)
        self.assertEqual(cancelled_calls, [True])
        self.assertIs(line.parentWidget(), host)
        host.close()
        host.deleteLater()


class TileIconProvider4KTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_requested_size_scales_icon_output(self):
        catalog = [
            {"id": "builtin-0", "name": "Moonlight", "description": "", "icon": "◉", "type": "command", "value": "moonlight"},
            {"id": "builtin-1", "name": "Bluetooth", "description": "", "icon": "⌁", "type": "builtin", "value": "bluetooth"},
        ]
        provider = TileIconProvider(lambda: catalog)
        for icon_id in ("0?v=1", "1?v=1", "99?v=1"):
            out_size = QSize()
            image = provider.requestImage(icon_id, out_size, QSize(80, 80))
            self.assertFalse(image.isNull())
            self.assertEqual(image.width(), 80)
            self.assertEqual(image.height(), 80)
            self.assertEqual(out_size, QSize(80, 80))


if __name__ == "__main__":
    unittest.main()
