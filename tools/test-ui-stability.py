"""Run with PYTHONPATH=src on an isolated X11 display, or offscreen by default."""
import os
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import Mock, patch

from PySide6.QtCore import QEventLoop, QSettings, Qt, QTimer
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def check_handoff(window, status):
    app = QApplication.instance()
    close = window.close
    events = []

    def observe_close():
        if app.platformName() == "xcb":
            screenshot = window.screen().grabWindow(window.winId())
            assert not screenshot.isNull()
            image = screenshot.toImage().convertToFormat(QImage.Format.Format_RGB32)
            black = QImage(image.size(), image.format())
            black.fill(Qt.GlobalColor.black)
            assert image == black, "Handoff closed before the window was fully black"
        events.append("close")
        return close()

    app.setQuitOnLastWindowClosed(False)
    with patch.object(window, "close", side_effect=observe_close), patch.object(app, "exit") as exit_app:
        window._finish_session_handoff(status)
        assert not events
        window._finish_session_handoff(status)
        wait(350)
        assert events == ["close"]
        exit_app.assert_called_once_with(status)


def parse_resolution(value: str) -> tuple[int, int]:
    parts = value.lower().split("x", 1)
    if len(parts) != 2:
        raise SystemExit(f"Invalid resolution: {value} (expected WxH)")
    try:
        width, height = int(parts[0]), int(parts[1])
    except ValueError as exc:
        raise SystemExit(f"Invalid resolution: {value} (expected WxH)") from exc
    if width <= 0 or height <= 0:
        raise SystemExit(f"Invalid resolution: {value} (expected positive dimensions)")
    return width, height


def check_window(window, ui, status, size=(1920, 1080)):
    width, height = size
    expected_scale = ui.compute_scale(width, height, window.layout_config)
    window.setFixedSize(width, height)
    window.showFullScreen()
    wait(550)
    assert window._scale == expected_scale, f"Expected scale {expected_scale}, got {window._scale}"
    assert abs(window.whale_controller.scaleFactor - window._scale) < 0.001, (
        f"Controller scale {window.whale_controller.scaleFactor} != window scale {window._scale}"
    )
    errors = []
    window.show_error = errors.append
    window.controller.timer.stop()
    window.controller.enter_desktop = Mock()
    window.enable_return_hint = Mock()
    window.move_focus(0, -1)
    assert window.settings_button.property("focused")
    window.move_focus(-1, 0)
    assert not window.settings_button.property("focused")
    window.open_options()
    wait(100)
    window.options_dialog.close()
    wait(100)
    window.apply_theme("carousel")
    page = window.carousel_page
    assert page.quick_ribbon is not None
    assert page.quick_ribbon.isVisible()
    page.selected = 0
    page.toggle_reorder()
    item = page.tile_app_indices[0]
    page.move_selection(1)
    page.toggle_reorder()
    assert page.tile_app_indices[1] == item
    for _ in range(20):
        window.apply_theme("classic")
        wait(40)
        assert window.focus_index == item and window.carousel_page is None
        assert window.classic_quick_view is not None and window.classic_quick_view.isVisible()
        window.apply_theme("carousel")
        wait(40)
        assert window.carousel_page.selected == 1
        assert window.carousel_page.quick_ribbon is not None and window.carousel_page.quick_ribbon.isVisible()
        assert window.home_pages.count() == 1
        assert len(window.findChildren(ui.StorageStatus)) == 1
        assert len(window.findChildren(ui.CarouselHomePage)) == 1

    beats = []
    timer = QTimer()
    timer.timeout.connect(lambda: beats.append(1))
    timer.start(20)

    def slow():
        time.sleep(0.35)
        return ("test", "network")

    with patch.object(ui, "network_identity", slow):
        window.update_identity()
        wait(240)
        assert len(beats) >= 6
        wait(250)
        assert window.identity_title.text() == "test"
    timer.stop()
    with patch.object(ui, "xbox_battery", lambda: time.sleep(0.1) or 54):
        window.on_controller_connected("Xbox")
        window.on_controller_unavailable("offline")
        wait(200)
        assert window.controller_battery is None

    window.open_desktop_application(lambda: False)
    assert not window._launch_busy()
    fail = Mock(side_effect=OSError("test"))
    window.open_desktop_application(fail)
    assert len(errors) == 1 and not window._launch_busy()
    window.fade_then_launch(fail)
    window.fade_then_launch(fail)
    wait(1150)
    assert len(errors) == 2 and not window.fade_surface.isVisible()
    assert not window._launch_busy()
    window.launch_configured_tile(["/bin/false"], False)
    wait(400)
    assert len(errors) == 3 and not window._launch_busy()
    assert window.service.last_process.returncode == 1
    # A slow check from a previous desktop session must not close a new one.
    old = ui.WindowWatch()
    current = window.window_watch = ui.WindowWatch()
    window._window_checked((old, True))
    assert window.window_watch is current
    window.window_watch = None
    with patch.object(ui.WindowWatch, "closed", return_value=True):
        for _ in range(20):
            window.launch_configured_tile(["/bin/true"], False)
            assert window._visuals_suspended
            wait(250)
            assert not window._launch_busy()
            assert window.service.last_process.poll() == 0
            assert not window.watch_timer.isActive()
    check_handoff(window, status)


def main():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("QT_QUICK_BACKEND", "software")
    if os.environ["QT_QPA_PLATFORM"] not in ("xcb", "offscreen"):
        raise SystemExit("Use an isolated X11 display or offscreen")
    with tempfile.TemporaryDirectory() as home:
        os.environ.update(HOME=home, XDG_CONFIG_HOME=str(Path(home) / ".config"))
        from media_center.ui import main_window as ui
        from media_center.config import load_config
        from media_center.handoff import HANDOFF_EXIT_STATUS, RESTART_EXIT_STATUS, RETURN_FROM_FAILSAFE_STATUS

        app = QApplication([])
        app.setStyle("Fusion")
        mode = sys.argv[1] if len(sys.argv) > 1 else "quick"
        if mode not in ("classic", "quick", "carousel"):
            raise SystemExit(f"Unsupported mode: {mode} (use classic, quick, or carousel)")
        resolution_arg = sys.argv[2] if len(sys.argv) > 2 else os.environ.get("WHALE_TEST_RESOLUTION", "1920x1080")
        width, height = parse_resolution(resolution_arg)
        theme = "classic" if mode == "classic" else "carousel"
        QSettings("MediaCenter", "MediaCenterUI").setValue("theme", theme)
        with patch.object(ui.Controller, "acquire", return_value=False), patch.object(ui.Controller, "poll"):
            status = {"classic": HANDOFF_EXIT_STATUS, "carousel": RETURN_FROM_FAILSAFE_STATUS,
                      "quick": RESTART_EXIT_STATUS}[mode]
            window = ui.MainWindow(load_config(None))
            expected_scale = ui.compute_scale(width, height, window.layout_config)
            check_window(window, ui, status, size=(width, height))
        print(mode, f"{width}x{height}", f"scale={expected_scale}", "OK")


if __name__ == "__main__":
    main()
