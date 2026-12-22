"""Validación de «Acerca de» bajo demanda (0.0.13) en classic, widget y quick.

Ejecutar en el NUC con:
    DISPLAY=:2 XAUTHORITY=/home/user/.Xauthority QT_QPA_PLATFORM=xcb QT_QUICK_BACKEND=software \
    PYTHONPATH=/tmp/whale-src-0013 python3 /tmp/bench-0013-about.py <mode>
"""
import json
import os
from pathlib import Path
import statistics
import sys
import tempfile
import time
from unittest.mock import patch

from PySide6.QtCore import QEventLoop, QSettings, Qt, QTimer
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def validate_mode(mode):
    os.environ["WHALE_QUICK_CAROUSEL"] = "1" if mode == "quick" else "0"
    with tempfile.TemporaryDirectory() as home:
        os.environ.update(HOME=home, XDG_CONFIG_HOME=str(Path(home) / ".config"))
        from media_center.config import load_config
        from media_center.ui import main_window as ui

        app = QApplication.instance() or QApplication([])
        app.setStyle("Fusion")
        QSettings("MediaCenter", "MediaCenterUI").setValue(
            "theme", "classic" if mode == "classic" else "carousel"
        )

        with patch.object(ui.Controller, "acquire", return_value=False), patch.object(ui.Controller, "poll"):
            window = ui.MainWindow(load_config(None))
            window.setFixedSize(1920, 1080)
            window.showFullScreen()
            app.processEvents()
            wait(200)

            # 1. Primera apertura de Opciones (sin construir about_page)
            t0 = time.perf_counter()
            window.open_options()
            app.processEvents()
            options_first_ms = (time.perf_counter() - t0) * 1000.0
            dlg = window.options_dialog
            lazy_before = getattr(dlg, "about_page", None) is None

            # 2. Primera visita a «Acerca de» con activate_option(6)
            t0 = time.perf_counter()
            dlg.activate_option(6)
            app.processEvents()
            about_first_ms = (time.perf_counter() - t0) * 1000.0
            about_inst = getattr(dlg, "about_page", None)
            created_on_visit = about_inst is not None and dlg.pages.currentWidget() is about_inst
            valid_geometry = about_inst is not None and about_inst.width() > 0 and about_inst.height() > 0

            # 3. Retorno con Escape (teclado) y 4 reaperturas comprobando reutilización
            reopen_ms = []
            reused_ok = True
            focus_return_ok = True
            for _ in range(4):
                ev = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier)
                app.sendEvent(dlg, ev)
                app.processEvents()
                if dlg.pages.currentWidget() is not dlg.options_page:
                    focus_return_ok = False
                t0 = time.perf_counter()
                dlg.activate_option(6)
                app.processEvents()
                reopen_ms.append((time.perf_counter() - t0) * 1000.0)
                if getattr(dlg, "about_page", None) is not about_inst:
                    reused_ok = False

            # 4. Cierre de Opciones (Escape desde options_page)
            ev = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier)
            app.sendEvent(dlg, ev)
            app.processEvents()
            ev = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier)
            app.sendEvent(dlg, ev)
            app.processEvents()
            closed_ok = not dlg.isVisible()

            # 5. Reaperturas de Opciones (5 ciclos)
            options_reopen_ms = []
            for _ in range(5):
                t0 = time.perf_counter()
                window.open_options()
                app.processEvents()
                options_reopen_ms.append((time.perf_counter() - t0) * 1000.0)
                dlg.close()
                app.processEvents()

            window.close()
            app.processEvents()
            return {
                "mode": mode,
                "lazy_before_visit": lazy_before,
                "created_on_visit": created_on_visit,
                "reused_same_instance": reused_ok,
                "valid_geometry": valid_geometry,
                "focus_return_to_options": focus_return_ok,
                "closed_ok": closed_ok,
                "options_first_ms": round(options_first_ms, 2),
                "options_reopen_median_ms": round(statistics.median(options_reopen_ms), 2),
                "about_first_visit_ms": round(about_first_ms, 2),
                "about_reopen_median_ms": round(statistics.median(reopen_ms), 2),
            }


if __name__ == "__main__":
    print(json.dumps(validate_mode(sys.argv[1])))
