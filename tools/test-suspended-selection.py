"""Prueba de cambio de selección con la interfaz suspendida en modo quick."""
import json
import os
from pathlib import Path
import tempfile
from unittest.mock import patch

from PySide6.QtCore import QEventLoop, QSettings, QTimer
from PySide6.QtWidgets import QApplication


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def main():
    os.environ["WHALE_QUICK_CAROUSEL"] = "1"
    with tempfile.TemporaryDirectory() as home:
        os.environ.update(HOME=home, XDG_CONFIG_HOME=str(Path(home) / ".config"))
        from media_center.config import load_config
        from media_center.ui import main_window as ui

        app = QApplication.instance() or QApplication([])
        app.setStyle("Fusion")
        QSettings("MediaCenter", "MediaCenterUI").setValue("theme", "carousel")

        with patch.object(ui.Controller, "acquire", return_value=False), patch.object(ui.Controller, "poll"):
            window = ui.MainWindow(load_config(None))
            window.setFixedSize(1920, 1080)
            window.showFullScreen()
            app.processEvents()
            wait(250)

            page = window.carousel_page
            root = page.quick_ribbon.rootObject()
            strip = root.findChild(object, "strip") if root else None

            def read_x():
                if strip is not None:
                    return float(strip.property("x"))
                return float(root.property("x")) if root is not None else None

            sel_initial = page.selected
            x_initial = read_x()

            # Suspender la interfaz
            window.suspend_visuals()
            wait(80)
            x_suspended_before = read_x()

            # Cambiar selección mientras está suspendida
            window.move_focus(1, 0)
            app.processEvents()
            wait(120)
            sel_during = page.selected
            x_suspended_after = read_x()

            # Reanudar la interfaz
            window.resume_visuals()
            wait(300)
            sel_resumed = page.selected
            x_resumed = read_x()

            # Primera pulsación tras reanudar
            window.move_focus(1, 0)
            app.processEvents()
            wait(300)
            sel_next = page.selected
            x_next = read_x()

            result = {
                "sel_initial": sel_initial,
                "sel_during": sel_during,
                "sel_resumed": sel_resumed,
                "sel_next": sel_next,
                "x_initial": x_initial,
                "x_suspended_before": x_suspended_before,
                "x_suspended_after": x_suspended_after,
                "x_resumed": x_resumed,
                "x_next": x_next,
                "suspended_flag": window._visuals_suspended,
            }
            window.close()
            app.processEvents()
            print(json.dumps(result))


if __name__ == "__main__":
    main()
