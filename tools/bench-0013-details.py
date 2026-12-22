"""Pruebas detalladas 0.0.13:
1. Desglose de coste por subpágina de ThemeOptionsDialog (classic, widget, quick).
2. Verificación de suspensión QML durante 5 ciclos en modo quick.
"""
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch

from PySide6.QtCore import QEventLoop, QSettings, QTimer
from PySide6.QtWidgets import QApplication, QStackedWidget


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def bench_options_subpages(mode):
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

            page_names = [
                "options_page",
                "theme_page",
                "language_page",
                "interface_page",
                "color_page",
                "about_page",
                "storage_page",
                "mapping_page",
                "background_page",
            ]
            marks = []
            orig_add = QStackedWidget.addWidget
            t_last = [None]
            inside_dialog = [False]

            def wrapped_add(self, widget):
                if inside_dialog[0]:
                    now = time.perf_counter()
                    if t_last[0] is not None:
                        marks.append((now - t_last[0]) * 1000.0)
                    t_last[0] = now
                return orig_add(self, widget)

            with patch.object(QStackedWidget, "addWidget", wrapped_add):
                inside_dialog[0] = True
                t_init_start = time.perf_counter()
                t_last[0] = t_init_start
                window.open_options()
                t_after_init_and_show = time.perf_counter()
                inside_dialog[0] = False
                app.processEvents()
                t_after_paint = time.perf_counter()

            total_ms = (t_after_paint - t_init_start) * 1000.0
            first_paint_ms = (t_after_paint - t_after_init_and_show) * 1000.0

            subpages_build = {}
            for idx, name in enumerate(page_names):
                subpages_build[name] = round(marks[idx], 2) if idx < len(marks) else None
            # Time after last addWidget until show() returned
            accounted = sum(v for v in subpages_build.values() if v is not None)
            tail_ms = ((t_after_init_and_show - t_init_start) * 1000.0) - accounted

            # First visit cost per subpage
            first_visits = {}
            dlg = window.options_dialog
            for name in page_names:
                widget = getattr(dlg, name, None)
                if widget is None:
                    first_visits[name] = None
                    continue
                t0 = time.perf_counter()
                dlg.pages.setCurrentWidget(widget)
                app.processEvents()
                first_visits[name] = round((time.perf_counter() - t0) * 1000.0, 2)

            dlg.close()
            window.close()
            app.processEvents()

            return {
                "mode": mode,
                "total_open_ms": round(total_ms, 2),
                "build_ms": subpages_build,
                "tail_overhead_ms": round(tail_ms, 2),
                "first_paint_ms": round(first_paint_ms, 2),
                "first_visit_ms": first_visits,
            }


def bench_qml_suspension():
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

            ribbon = window.carousel_page.quick_ribbon
            root = ribbon.rootObject()
            qwin = ribbon.quickWindow()
            prop_names = [
                root.metaObject().property(i).name()
                for i in range(root.metaObject().propertyCount())
            ]
            # Find likely animated property (contentX / selectedIndex / offset / scrollX)
            interesting = [
                p for p in prop_names
                if any(k in p.lower() for k in ("content", "offset", "scroll", "select", "index", "anim"))
            ]

            cycles = []
            for cycle in range(5):
                samples = {"before": [], "during": [], "after": []}
                swaps = {"before": 0, "during": 0, "after": 0}
                phase = ["before"]

                def on_swap():
                    swaps[phase[0]] += 1

                def sample():
                    snap = {p: root.property(p) for p in interesting[:6]}
                    samples[phase[0]].append(snap)

                timer = QTimer()
                timer.setInterval(16)
                timer.timeout.connect(sample)
                qwin.frameSwapped.connect(on_swap)

                sel_before = window.carousel_page.selected
                dx = 1 if cycle % 2 == 0 else -1
                window.move_focus(dx, 0)
                timer.start()
                wait(120)

                phase[0] = "during"
                if hasattr(window, "set_visuals_suspended"):
                    window.set_visuals_suspended(True)
                elif hasattr(window, "_visuals_suspended"):
                    window._visuals_suspended = True
                wait(250)

                phase[0] = "after"
                if hasattr(window, "set_visuals_suspended"):
                    window.set_visuals_suspended(False)
                elif hasattr(window, "_visuals_suspended"):
                    window._visuals_suspended = False
                wait(300)

                timer.stop()
                qwin.frameSwapped.disconnect(on_swap)

                sel_after = window.carousel_page.selected
                cycles.append({
                    "cycle": cycle + 1,
                    "selected_before": sel_before,
                    "selected_after": sel_after,
                    "frame_swapped": swaps,
                    "samples_count": {k: len(v) for k, v in samples.items()},
                    "first_sample_before": samples["before"][0] if samples["before"] else None,
                    "last_sample_during": samples["during"][-1] if samples["during"] else None,
                    "last_sample_after": samples["after"][-1] if samples["after"] else None,
                })

            window.close()
            app.processEvents()
            return {
                "quick_backend": os.environ.get("QT_QUICK_BACKEND", ""),
                "platform": app.platformName(),
                "tracked_properties": interesting[:6],
                "cycles": cycles,
            }


if __name__ == "__main__":
    task = sys.argv[1]
    if task == "options":
        print(json.dumps(bench_options_subpages(sys.argv[2])))
    elif task == "qml":
        print(json.dumps(bench_qml_suspension()))
