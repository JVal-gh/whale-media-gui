"""Unit and offscreen QML tests for lightweight overlays (M4-C)."""

from __future__ import annotations

import ast
import os
from pathlib import Path
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")

from PySide6.QtCore import QEventLoop, QSettings, QTimer, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickView
from unittest.mock import patch

from media_center.ui.qml_overlays import (
    POWER_CONFIRMATION_OVERLAY_QML_PATH,
    QmlOptionsController,
    RESYNC_OVERLAY_QML_PATH,
    TEXT_KEYBOARD_OVERLAY_QML_PATH,
    THEME_OPTIONS_OVERLAY_QML_PATH,
    register_overlay_qml_types,
)


def wait(ms: int) -> None:
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


class QmlOverlaysTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QGuiApplication.instance() or QGuiApplication([])
        register_overlay_qml_types()

    def _load_view(self, path: Path, width: int = 1280, height: int = 720) -> QQuickView:
        view = QQuickView()
        view.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
        view.setSource(QUrl.fromLocalFile(str(path)))
        self.assertEqual(view.status(), QQuickView.Status.Ready, f"{path.name}: {view.errors()}")
        self.assertEqual(view.errors(), [], f"{path.name}: {view.errors()}")
        view.resize(width, height)
        view.show()
        wait(30)
        self.addCleanup(view.deleteLater)
        self.addCleanup(view.close)
        return view

    def test_no_qtwidgets_import(self):
        path = Path(__file__).resolve().parents[1] / "src" / "media_center" / "ui" / "qml_overlays.py"
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        offenders = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if "QtWidgets" in alias.name:
                        offenders.append(alias.name)
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                if "QtWidgets" in module:
                    offenders.append(module)
        self.assertEqual(offenders, [], f"QtWidgets import found in qml_overlays.py: {offenders}")

    def test_power_confirmation_overlay(self):
        view = self._load_view(POWER_CONFIRMATION_OVERLAY_QML_PATH)
        root = view.rootObject()
        confirmed = []
        cancelled = []
        root.confirmed.connect(confirmed.append)
        root.cancelled.connect(lambda: cancelled.append(True))

        for action in ("reboot", "poweroff", "close", "logout"):
            root.setProperty("action", action)
            root.setProperty("selectedIndex", 0)
            root.moveFocus(1, 0)
            self.assertEqual(int(root.property("selectedIndex")), 1)
            root.activateFocused()

        self.assertEqual(confirmed, ["reboot", "poweroff", "close", "logout"])
        root.goBack()
        self.assertEqual(len(cancelled), 1)
        self.assertEqual(view.errors(), [])

    def test_resync_overlay(self):
        view = self._load_view(RESYNC_OVERLAY_QML_PATH)
        root = view.rootObject()
        requested = []
        cancelled = []
        finished = []
        root.resyncRequested.connect(lambda: requested.append(True))
        root.cancelled.connect(lambda: cancelled.append(True))
        root.finished.connect(finished.append)

        root.showConfirm()
        self.assertEqual(str(root.property("stage")), "confirm")
        root.moveFocus(1, 0)
        root.activateFocused()
        self.assertEqual(len(requested), 1)
        self.assertEqual(str(root.property("stage")), "running")

        # Cannot cancel while running.
        root.goBack()
        self.assertEqual(len(cancelled), 0)
        self.assertEqual(len(finished), 0)

        root.showComplete(True, "Conectado")
        self.assertEqual(str(root.property("stage")), "done")
        self.assertTrue(bool(root.property("succeeded")))
        root.activateFocused()
        self.assertEqual(finished, [True])

        root.showConfirm()
        root.goBack()
        self.assertEqual(len(cancelled), 1)
        self.assertEqual(view.errors(), [])

    def test_text_keyboard_overlay(self):
        view = self._load_view(TEXT_KEYBOARD_OVERLAY_QML_PATH)
        root = view.rootObject()
        kb = root.findChild(object, "keyboardController")
        self.assertIsNotNone(kb)

        accepted = []
        cancelled = []
        root.accepted.connect(accepted.append)
        root.cancelled.connect(lambda: cancelled.append(True))

        root.open("hola", "Ruta")
        self.assertEqual(str(root.property("text")), "hola")
        self.assertEqual(str(root.property("title")), "Ruta")

        kb.pressKey("Mayús")
        self.assertTrue(bool(kb.property("upper")))
        kb.pressKey("A")
        self.assertEqual(str(root.property("text")), "holaA")
        self.assertFalse(bool(kb.property("upper")))

        kb.pressKey("Símbolos")
        self.assertTrue(bool(kb.property("symbols")))
        kb.pressKey("Borrar")
        self.assertEqual(str(root.property("text")), "hola")

        kb.pressKey("Aceptar")
        self.assertEqual(accepted, ["hola"])

        kb.pressKey("Cancelar")
        self.assertEqual(len(cancelled), 1)
        self.assertEqual(view.errors(), [])

    def test_theme_options_overlay(self):
        for width, height in ((1280, 720), (1920, 1080)):
            with self.subTest(size=(width, height)):
                view = self._load_view(THEME_OPTIONS_OVERLAY_QML_PATH, width, height)
                root = view.rootObject()
                closed = []
                themes = []
                languages = []
                accents = []
                backgrounds = []
                root.closed.connect(lambda: closed.append(True))
                root.themeApplied.connect(themes.append)
                root.languageApplied.connect(languages.append)
                root.accentApplied.connect(accents.append)
                root.backgroundApplied.connect(lambda m, p: backgrounds.append((m, p)))

                root.openPage("interface")
                self.assertEqual(str(root.property("page")), "interface")
                root.openPage("themes")
                root.setProperty("listIndex", 1)
                root.activateFocused()
                self.assertEqual(themes, ["carousel"])
                root.goBack()
                self.assertEqual(str(root.property("page")), "interface")

                root.openPage("accent")
                root.activateFocused()  # enter palette block
                root.moveFocus(1, 0)
                root.activateFocused()  # confirm swatch (applies immediately)
                self.assertGreaterEqual(len(accents), 1)
                selected_accent = accents[-1]
                root.moveFocus(1, 0)    # block 1 (RGB)
                root.moveFocus(0, 1)    # block 3 (Aceptar)
                root.activateFocused()
                self.assertEqual(accents[-1], selected_accent)

                root.openPage("background")
                root.setProperty("listIndex", 1)
                root.activateFocused()
                self.assertEqual(backgrounds, [("particles", "")])

                root.openPage("language")
                root.setProperty("listIndex", 1)
                root.activateFocused()
                self.assertEqual(languages, ["en"])

                for subpage in ("screen_sleep", "keyboard", "mapping", "storage", "about"):
                    root.openPage(subpage)
                    self.assertEqual(str(root.property("page")), subpage)
                    root.goBack()
                    self.assertEqual(str(root.property("page")), "options")

                root.goBack()
                self.assertEqual(len(closed), 1)
                self.assertEqual(view.errors(), [])


    def test_theme_options_continuous_color_picker(self):
        view = self._load_view(THEME_OPTIONS_OVERLAY_QML_PATH, 1280, 720)
        root = view.rootObject()
        opts = root.findChild(object, "optionsController")
        self.assertIsNotNone(opts)

        swatches = list(opts.property("accentSwatches"))
        self.assertEqual(int(opts.property("accentColumns")), 24)
        self.assertEqual(int(opts.property("accentRows")), 17)
        self.assertEqual(len(swatches), 24 * 17)
        self.assertEqual(swatches[0].lower(), "#ffffff")
        self.assertEqual(swatches[23].lower(), "#000000")
        self.assertTrue(bool(opts.isValidHexColor("#1a2b3c")))
        self.assertFalse(bool(opts.isValidHexColor("1a2b3c")))
        self.assertEqual(list(opts.hexToRgb("#FF8000")), [255, 128, 0])
        self.assertEqual(str(opts.rgbToHex("255", "128", "0")), "#FF8000")
        self.assertEqual(str(opts.rgbToHex("300", "0", "0")), "")

        accents = []
        root.accentApplied.connect(accents.append)

        root.openPage("accent")
        self.assertEqual(int(root.property("colorBlock")), 0)
        self.assertFalse(bool(root.property("colorEditing")))

        # Enter palette, move 2D, and verify exiting without "Aceptar" keeps the selected color
        initial_hex = str(root.property("draftHex"))
        root.activateFocused()
        self.assertTrue(bool(root.property("colorEditing")))
        root.setProperty("colorFocus", 23)  # black swatch
        root.moveFocus(-1, 0)  # col 22
        self.assertEqual(int(root.property("colorFocus")), 22)
        chosen_hex = str(root.property("draftHex"))
        self.assertNotEqual(chosen_hex, initial_hex)
        root.goBack()  # exit palette without pressing Aceptar
        self.assertFalse(bool(root.property("colorEditing")))
        self.assertEqual(str(root.property("draftHex")), chosen_hex)
        self.assertEqual(str(opts.property("accentColor")).upper(), chosen_hex.upper())
        self.assertEqual(accents[-1].upper(), chosen_hex.upper())

        # RGB preview & validation (valid value applies immediately)
        root.setProperty("draftR", "18")
        root.setProperty("draftG", "52")
        root.setProperty("draftB", "86")
        root.previewRgbColor()
        self.assertEqual(str(root.property("draftHex")), "#123456")
        self.assertEqual(str(opts.property("accentColor")).upper(), "#123456")
        self.assertTrue(bool(root.syncRgbColor()))
        self.assertEqual(str(root.property("colorError")), "")

        root.setProperty("draftR", "999")
        self.assertFalse(bool(root.syncRgbColor()))
        self.assertNotEqual(str(root.property("colorError")), "")

        # HEX preview & validation (valid value applies immediately)
        root.previewHexColor("#00ffaa")
        self.assertEqual(str(root.property("draftR")), "0")
        self.assertEqual(str(root.property("draftG")), "255")
        self.assertEqual(str(root.property("draftB")), "170")
        self.assertEqual(str(opts.property("accentColor")).upper(), "#00FFAA")
        self.assertTrue(bool(root.syncHexColor()))
        self.assertEqual(str(root.property("draftHex")), "#00FFAA")
        self.assertEqual(str(root.property("colorError")), "")

        root.setProperty("draftHex", "bad")
        self.assertFalse(bool(root.syncHexColor()))
        self.assertNotEqual(str(root.property("colorError")), "")

        # Block navigation: 0 -> 1 -> 2 -> 5 -> 4 -> 3 -> 0
        root.moveFocus(1, 0)
        self.assertEqual(int(root.property("colorBlock")), 1)
        root.moveFocus(1, 0)
        self.assertEqual(int(root.property("colorBlock")), 2)
        root.moveFocus(0, 1)
        self.assertEqual(int(root.property("colorBlock")), 5)
        root.moveFocus(-1, 0)
        self.assertEqual(int(root.property("colorBlock")), 4)
        root.moveFocus(-1, 0)
        self.assertEqual(int(root.property("colorBlock")), 3)
        root.moveFocus(-1, 0)
        self.assertEqual(int(root.property("colorBlock")), 0)

        # Apply valid color and reset to default
        root.setColorFields("#33AAFF")
        self.assertTrue(bool(root.applyDraftColor()))
        self.assertEqual(accents[-1].lower(), "#33aaff")

        root.resetDraftColor()
        self.assertEqual(accents[-1].lower(), "#91adff")
        self.assertEqual(str(root.property("draftHex")), "#91ADFF")
        self.assertEqual(view.errors(), [])

    def test_theme_selection_and_accent_persistence(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ini_path = str(Path(tmpdir) / "MediaCenterUI.ini")

            def make_settings(_self):
                return QSettings(ini_path, QSettings.Format.IniFormat)

            with patch.object(QmlOptionsController, "_settings", make_settings):
                view1 = self._load_view(THEME_OPTIONS_OVERLAY_QML_PATH, 1280, 720)
                root1 = view1.rootObject()
                opts1 = root1.findChild(object, "optionsController")
                opts1.setProperty("persistSettings", True)

                # Apply carousel theme and confirm it persists to disk
                root1.openPage("themes")
                root1.setProperty("listIndex", 1)
                root1.activateFocused()

                # Select a swatch without clicking "Aceptar" and confirm it persists immediately
                root1.openPage("accent")
                swatches = list(opts1.property("accentSwatches"))
                expected_hex = swatches[42].lower()
                root1.confirmSwatch(42)
                root1.goBack()

                # Open a fresh overlay instance and verify both theme and accent are restored
                view2 = self._load_view(THEME_OPTIONS_OVERLAY_QML_PATH, 1280, 720)
                root2 = view2.rootObject()
                opts2 = root2.findChild(object, "optionsController")
                opts2.loadFromSettings()

                root2.openPage("themes")
                self.assertEqual(str(opts2.property("activeTheme")), "carousel")
                self.assertEqual(int(root2.property("listIndex")), 1)

                root2.openPage("accent")
                self.assertEqual(str(opts2.property("accentColor")).lower(), expected_hex)
                self.assertEqual(str(root2.property("draftHex")).lower(), expected_hex)

    def test_redesign_multi_option_menus_navigation_and_scaling(self):
        for width, height in ((1280, 720), (1920, 1080), (3840, 2160)):
            with self.subTest(size=(width, height)):
                view = self._load_view(THEME_OPTIONS_OVERLAY_QML_PATH, width, height)
                root = view.rootObject()
                root.setProperty("scaleFactor", max(0.75, min(2.0, min(width / 1920.0, height / 1080.0))))
                opts = root.findChild(object, "optionsController")
                self.assertIsNotNone(opts)

                # Verify redesigned containers exist
                for obj_name in ("interfaceList", "screenSleepGrid", "screenSleepDrmToggle", "keyboardToggle"):
                    self.assertIsNotNone(root.findChild(object, obj_name), f"Missing {obj_name}")

                # Screen sleep 3x2 grid 2D navigation + DRM toggle
                root.openPage("screen_sleep")
                self.assertEqual(int(root.property("listIndex")), 0)
                root.moveFocus(1, 0)  # row 0, col 1
                self.assertEqual(int(root.property("listIndex")), 1)
                root.moveFocus(1, 0)  # row 0, col 2
                self.assertEqual(int(root.property("listIndex")), 2)
                root.moveFocus(0, 1)  # row 1, col 2 (index 5)
                self.assertEqual(int(root.property("listIndex")), 5)
                root.moveFocus(0, 1)  # DRM toggle (index 6)
                self.assertEqual(int(root.property("listIndex")), 6)
                initial_drm = bool(opts.property("drmWakeReset"))
                root.activateFocused()
                self.assertNotEqual(bool(opts.property("drmWakeReset")), initial_drm)

                # Go back up to grid, select 30 min (index 3) and apply
                root.moveFocus(0, -1)
                self.assertEqual(int(root.property("listIndex")), 3)
                root.activateFocused()
                self.assertEqual(int(opts.property("screenSleepMinutes")), 30)

                # Verify Themes / Language / Background / Keyboard pages load cleanly
                for target_page in ("interface", "themes", "language", "background", "keyboard"):
                    root.openPage(target_page)
                    self.assertEqual(str(root.property("page")), target_page)

                self.assertEqual(view.errors(), [])

    def test_particle_scale_control_confirmation_and_progress(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ini_path = str(Path(tmpdir) / "MediaCenterUI.ini")

            def make_settings(_self):
                return QSettings(ini_path, QSettings.Format.IniFormat)

            with patch.object(QmlOptionsController, "_settings", make_settings):
                view = self._load_view(THEME_OPTIONS_OVERLAY_QML_PATH, 1280, 720)
                root = view.rootObject()
                opts = root.findChild(object, "optionsController")
                self.assertIsNotNone(opts)
                opts.setProperty("persistSettings", True)

                control = root.findChild(object, "particleScaleControl")
                confirm_dlg = root.findChild(object, "prerenderConfirmDialog")
                prog_overlay = root.findChild(object, "prerenderProgressOverlay")
                self.assertIsNotNone(control)
                self.assertIsNotNone(confirm_dlg)
                self.assertIsNotNone(prog_overlay)

                applied = []
                root.particleScaleApplied.connect(applied.append)

                root.openPage("background")

                # Hidden for non-particle modes
                for mode in ("none", "image", "system"):
                    opts.applyBackground(mode, "")
                    self.assertFalse(bool(control.property("visible")), f"Should hide in {mode}")

                # Visible for live particles and applies immediately
                opts.applyBackground("particles", "")
                self.assertTrue(bool(control.property("visible")))
                opts.stepParticleScale(0.25)
                self.assertAlmostEqual(float(opts.property("particleScale")), 1.25, places=2)
                self.assertEqual(len(applied), 1)
                self.assertAlmostEqual(applied[-1], 1.25, places=2)
                self.assertAlmostEqual(
                    float(QSettings(ini_path, QSettings.Format.IniFormat).value("background/particle_scale")),
                    1.25,
                    places=2,
                )

                # Snapshot directory contents to confirm no extra files are created
                files_before = sorted(p.name for p in Path(tmpdir).iterdir())

                # Prerender mode: opens confirmation dialog, cancel leaves value unchanged
                opts.applyBackground("particles_prerender", "")
                self.assertTrue(bool(control.property("visible")))
                opts.stepParticleScale(0.25)
                self.assertTrue(bool(opts.property("prerenderConfirmVisible")))
                self.assertAlmostEqual(float(opts.property("pendingParticleScale")), 1.5, places=2)
                self.assertAlmostEqual(float(opts.property("particleScale")), 1.25, places=2)
                root.goBack()  # cancel confirmation
                self.assertFalse(bool(opts.property("prerenderConfirmVisible")))
                self.assertAlmostEqual(float(opts.property("particleScale")), 1.25, places=2)

                # Confirm prerender and wait for progress to reach 1.0
                opts.stepParticleScale(0.25)
                self.assertTrue(bool(opts.property("prerenderConfirmVisible")))
                root.setProperty("prerenderConfirmIndex", 1)
                root.activateFocused()
                self.assertTrue(bool(opts.property("prerendering")))

                # Wait until finished (stepped QTimer @ 15ms)
                for _ in range(30):
                    if not bool(opts.property("prerendering")):
                        break
                    wait(25)

                self.assertFalse(bool(opts.property("prerendering")))
                self.assertAlmostEqual(float(opts.property("prerenderProgress")), 1.0, places=2)
                self.assertAlmostEqual(float(opts.property("particleScale")), 1.5, places=2)
                self.assertAlmostEqual(applied[-1], 1.5, places=2)
                self.assertAlmostEqual(
                    float(QSettings(ini_path, QSettings.Format.IniFormat).value("background/particle_scale")),
                    1.5,
                    places=2,
                )
                files_after = sorted(p.name for p in Path(tmpdir).iterdir())
                self.assertEqual(files_before, files_after)

                # Test hold-to-repeat draft stepping (no confirmation until release) and 500% max clamp
                scale_label = root.findChild(object, "particleScaleLabel")
                self.assertIsNotNone(scale_label)
                opts.stepParticleScaleDraft(0.25)
                opts.stepParticleScaleDraft(0.25)
                opts.stepParticleScaleDraft(0.25)
                self.assertTrue(bool(opts.property("particleDraftActive")))
                self.assertFalse(bool(opts.property("prerenderConfirmVisible")))
                self.assertAlmostEqual(float(opts.property("pendingParticleScale")), 2.25, places=2)
                self.assertAlmostEqual(float(opts.property("particleScale")), 1.5, places=2)
                self.assertEqual(str(scale_label.property("text")), "225%")

                # Release -> single confirmation dialog for 225%
                opts.commitPendingParticleScale()
                self.assertFalse(bool(opts.property("particleDraftActive")))
                self.assertTrue(bool(opts.property("prerenderConfirmVisible")))
                self.assertAlmostEqual(float(opts.property("pendingParticleScale")), 2.25, places=2)
                opts.cancelParticlePrerender()

                # Verify 500% (5.0) max scale and clamping above 5.0
                opts.applyBackground("particles", "")
                opts.requestParticleScale(6.0)
                self.assertAlmostEqual(float(opts.property("particleScale")), 5.0, places=2)
                self.assertEqual(str(scale_label.property("text")), "500%")
                self.assertEqual(view.errors(), [])


if __name__ == "__main__":
    unittest.main()
