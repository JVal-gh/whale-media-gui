from __future__ import annotations

import argparse
from contextlib import nullcontext
import os
import signal
import sys

from PySide6.QtGui import QFont, QFontDatabase, QGuiApplication, QWindow
from PySide6.QtCore import QSocketNotifier, QTimer

from .config import load_config
from .handoff import (
    CONTROLLER_POLICY_ENV, PHYSICAL_OUTPUT_BUSY_STATUS, READY_FD_ENV, SUPERVISED_ENV, take_controller_permission,
)
from .ui.graphics import graphics_startup


def main() -> int:
    parser = argparse.ArgumentParser(description="Interfaz multimedia a pantalla completa")
    parser.add_argument("--config", help="Ruta de configuración TOML")
    parser.add_argument("--quick-window", action="store_true", help="Usar el host QML de 0.0.14.1 (por defecto)")
    parser.add_argument("--legacy-window", action="store_true", help="Usar temporalmente el host legado QMainWindow")
    parser.add_argument("--platform", choices=("xcb", "eglfs"), help="Seleccionar la plataforma gráfica de Qt")
    parser.add_argument("--controller-policy", choices=("enabled", "disabled"),
                        help="Set controller capture policy for a standalone session")
    args = parser.parse_args()

    if os.environ.pop(SUPERVISED_ENV, None) != "1":
        from .supervisor import PhysicalOutputBusy, ShutdownRequested, physical_output_lock, supervise_whale

        env = os.environ.copy()
        if args.controller_policy is not None:
            env[CONTROLLER_POLICY_ENV] = args.controller_policy
        platform = args.platform or env.get("QT_QPA_PLATFORM", "").partition(":")[0]
        try:
            with physical_output_lock() if platform == "eglfs" else nullcontext():
                return supervise_whale([sys.executable, "-m", "media_center", *sys.argv[1:]], "Whale", env=env)
        except PhysicalOutputBusy as error:
            print(error, file=sys.stderr)
            return PHYSICAL_OUTPUT_BUSY_STATUS
        except ShutdownRequested as shutdown:
            return 128 + shutdown.signum

    if args.platform:
        os.environ["QT_QPA_PLATFORM"] = args.platform
    if os.environ.get("QT_QPA_PLATFORM", "").partition(":")[0] == "eglfs":
        os.environ.setdefault("QT_QPA_EGLFS_HIDECURSOR", "1")
    with graphics_startup() as renderer:
        app, window = create_window(args.config, renderer, quick_window=not args.legacy_window)
    return app.exec()


def create_window(config, renderer, *, quick_window=True):
    if os.environ.get("QT_QPA_PLATFORM", "").partition(":")[0] == "eglfs":
        os.environ.setdefault("QT_QPA_EGLFS_HIDECURSOR", "1")
    if quick_window:
        app = QGuiApplication([sys.argv[0]])
        app.setProperty("renderer", renderer)
        app.setApplicationName("Media Center UI")
        from .ui.quick_window import QuickWindow as window_type
    else:
        from PySide6.QtWidgets import QApplication
        from .i18n import InterfaceLanguage
        from .ui.rounded_controls import RoundedControls
        from .ui.main_window import MainWindow as window_type

        app = QApplication([sys.argv[0]])
        app.setProperty("renderer", renderer)
        app.setApplicationName("Media Center UI")
        app.setStyle("Fusion")
        app.interface_language = InterfaceLanguage(app)
        app.rounded_controls = RoundedControls(app)
        app.installEventFilter(app.rounded_controls)
    # One application font, including standalone floating windows.
    family = "DejaVu Sans" if "DejaVu Sans" in QFontDatabase.families() else QFontDatabase.systemFont(QFontDatabase.SystemFont.GeneralFont).family()
    app.setFont(QFont(family))
    window = window_type(load_config(config), capture_allowed=take_controller_permission(os.environ))
    if app.platformName() == "eglfs" or window.config["ui"].get("fullscreen", True):
        window.showFullScreen()
    else:
        window.show()
    QTimer.singleShot(0, window.restore_supervised_tile)
    install_restart_signal(window)
    report_visible_window(window)
    return app, window


def install_restart_signal(window):
    sigusr1 = getattr(signal, "SIGUSR1", None)
    if sigusr1 is None:
        return
    r_fd, w_fd = os.pipe()
    for fd in (r_fd, w_fd):
        os.set_inheritable(fd, False)
        os.set_blocking(fd, False)

    def _on_sigusr1(_signum, _frame):
        try:
            os.write(w_fd, b"1")
        except OSError:
            pass

    previous = signal.signal(sigusr1, _on_sigusr1)
    notifier = QSocketNotifier(r_fd, QSocketNotifier.Type.Read, window)

    def _handle_restart():
        try:
            os.read(r_fd, 64)
        except OSError:
            pass
        window.restart_interface()

    def _cleanup():
        notifier.setEnabled(False)
        signal.signal(sigusr1, previous)
        for fd in (r_fd, w_fd):
            try:
                os.close(fd)
            except OSError:
                pass

    notifier.activated.connect(_handle_restart)
    window.destroyed.connect(_cleanup)


def report_visible_window(window):
    value = os.environ.pop(READY_FD_ENV, None)
    if value is None:
        return
    try:
        fd = int(value)
        if fd < 3:
            return
        os.set_inheritable(fd, False)
        os.set_blocking(fd, False)
    except (ValueError, OSError):
        return

    timer = QTimer(window)
    timer.setInterval(50)
    exposed = False

    def report_liveness():
        nonlocal exposed
        if not exposed:
            handle = window if isinstance(window, QWindow) else window.windowHandle()
            if handle is None or not handle.isExposed():
                return
            exposed = True
            timer.setInterval(1000)
        try:
            os.write(fd, b"1")
        except BlockingIOError:
            pass
        except OSError:
            timer.stop()
            os.close(fd)

    timer.timeout.connect(report_liveness)
    timer.start()


if __name__ == "__main__":
    raise SystemExit(main())
