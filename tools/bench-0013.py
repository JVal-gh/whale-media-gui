"""Benchmark de rendimiento 0.0.13 (protocolo TESTING.md) para classic, widget y quick.

Ejecutar en el NUC con:
    DISPLAY=:2 QT_QPA_PLATFORM=xcb QT_QUICK_BACKEND=software \
    PYTHONPATH=~/whale-native/src python3 /tmp/bench-0013.py <mode> [phase]
"""
import json
import os
from pathlib import Path
import statistics
import sys
import tempfile
import time
from unittest.mock import patch

from PySide6.QtCore import QEventLoop, QSettings, QTimer
from PySide6.QtWidgets import QApplication


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def read_pss_kib(pid=None):
    pid = pid or os.getpid()
    try:
        for line in Path(f"/proc/{pid}/smaps_rollup").read_text().splitlines():
            if line.startswith("Pss:"):
                return int(line.split()[1])
    except OSError:
        return None
    return None


def measure_mode(mode, run_idx=0):
    os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
    os.environ.setdefault("QT_QUICK_BACKEND", "software")
    os.environ["WHALE_QUICK_CAROUSEL"] = "1" if mode == "quick" else "0"

    with tempfile.TemporaryDirectory() as home:
        os.environ.update(HOME=home, XDG_CONFIG_HOME=str(Path(home) / ".config"))
        from media_center.config import load_config
        from media_center.services import query as query_mod
        from media_center.ui import main_window as ui

        app = QApplication.instance() or QApplication([])
        app.setStyle("Fusion")
        QSettings("MediaCenter", "MediaCenterUI").setValue(
            "theme", "classic" if mode == "classic" else "carousel"
        )

        # Instrument BackgroundQuery
        q_counts = {"request": 0, "deliver": 0}
        orig_request = query_mod.BackgroundQuery.request
        orig_deliver = query_mod.BackgroundQuery._deliver

        def wrapped_request(self, probe, *, replace=False):
            q_counts["request"] += 1
            return orig_request(self, probe, replace=replace)

        def wrapped_deliver(self, success, result):
            q_counts["deliver"] += 1
            return orig_deliver(self, success, result)

        # Instrument ResyncPanel init
        resync_ms = []
        orig_resync_init = ui.ResyncPanel.__init__

        def wrapped_resync_init(self, *args, **kwargs):
            t0 = time.perf_counter()
            ret = orig_resync_init(self, *args, **kwargs)
            resync_ms.append((time.perf_counter() - t0) * 1000.0)
            return ret

        with (
            patch.object(ui.Controller, "acquire", return_value=False),
            patch.object(ui.Controller, "poll"),
            patch.object(query_mod.BackgroundQuery, "request", wrapped_request),
            patch.object(query_mod.BackgroundQuery, "_deliver", wrapped_deliver),
            patch.object(ui.ResyncPanel, "__init__", wrapped_resync_init),
        ):
            t_start = time.perf_counter()
            window = ui.MainWindow(load_config(None))
            window.setFixedSize(1920, 1080)
            window.showFullScreen()
            app.processEvents()
            t_first_menu = (time.perf_counter() - t_start) * 1000.0
            wait(250)

            result = {
                "mode": mode,
                "run": run_idx,
                "platform": app.platformName(),
                "quick_backend": os.environ.get("QT_QUICK_BACKEND", ""),
                "startup_ms": round(t_first_menu, 2),
                "resync_init_ms": round(resync_ms[0], 2) if resync_ms else None,
            }

            # Only do full multi-block measurements on run_idx == 0 to keep runtime reasonable
            if run_idx == 0:
                pss_before = read_pss_kib()
                # First open of Options
                t0 = time.perf_counter()
                window.open_options()
                app.processEvents()
                options_first_ms = (time.perf_counter() - t0) * 1000.0
                wait(150)
                pss_after_first = read_pss_kib()
                window.options_dialog.close()
                wait(100)

                # Reopen Options
                reopen_times = []
                for _ in range(5):
                    t0 = time.perf_counter()
                    window.open_options()
                    app.processEvents()
                    reopen_times.append((time.perf_counter() - t0) * 1000.0)
                    wait(80)
                    window.options_dialog.close()
                    wait(80)
                pss_after_5 = read_pss_kib()

                result["options_first_ms"] = round(options_first_ms, 2)
                result["options_reopen_median_ms"] = round(statistics.median(reopen_times), 2)
                result["pss_before_kib"] = pss_before
                result["pss_after_1_kib"] = pss_after_first
                result["pss_after_5_kib"] = pss_after_5

                # Block 2: BackgroundQuery counts (5 s closed, 2 s open, 2 s suspended)
                q_counts["request"] = q_counts["deliver"] = 0
                wait(2000)
                q_closed = dict(q_counts)

                q_counts["request"] = q_counts["deliver"] = 0
                window.open_options()
                wait(2000)
                q_open = dict(q_counts)
                window.options_dialog.close()
                wait(100)

                q_counts["request"] = q_counts["deliver"] = 0
                if hasattr(window, "set_visuals_suspended"):
                    window.set_visuals_suspended(True)
                wait(2000)
                q_suspended = dict(q_counts)
                if hasattr(window, "set_visuals_suspended"):
                    window.set_visuals_suspended(False)
                wait(100)

                result["queries"] = {
                    "closed_2s": q_closed,
                    "options_open_2s": q_open,
                    "suspended_2s": q_suspended,
                }

                # Block 3: Marquee timers
                marquees = window.findChildren(ui.MarqueeLabel)
                marquee_active = sum(
                    1
                    for m in marquees
                    if hasattr(m, "timer") and m.timer.isActive()
                )
                result["marquee"] = {
                    "count": len(marquees),
                    "active_timers": marquee_active,
                }

                # Block 4: Idle CPU (5 s sample) + movement CPU
                cpu0 = time.process_time()
                wall0 = time.perf_counter()
                wait(5000)
                idle_cpu_pct = ((time.process_time() - cpu0) / (time.perf_counter() - wall0)) * 100.0
                result["idle_cpu_pct_5s"] = round(idle_cpu_pct, 2)

                # Movement test
                frame_times = []
                last_t = time.perf_counter()
                cpu0 = time.process_time()
                wall0 = time.perf_counter()
                for i in range(10):
                    dx = 1 if i % 2 == 0 else -1
                    window.move_focus(dx, 0)
                    app.processEvents()
                    now = time.perf_counter()
                    frame_times.append((now - last_t) * 1000.0)
                    last_t = now
                    wait(30)
                move_cpu_pct = ((time.process_time() - cpu0) / (time.perf_counter() - wall0)) * 100.0
                frame_times_sorted = sorted(frame_times)
                p95_idx = min(len(frame_times_sorted) - 1, int(len(frame_times_sorted) * 0.95))
                result["move_cpu_pct"] = round(move_cpu_pct, 2)
                result["move_frame_median_ms"] = round(statistics.median(frame_times), 2)
                result["move_frame_p95_ms"] = round(frame_times_sorted[p95_idx], 2)

                # Block 5: QML suspension (only quick)
                if mode == "quick" and window.carousel_page and window.carousel_page.quick_ribbon:
                    qwin = window.carousel_page.quick_ribbon.quickWindow()
                    frames = {"before": 0, "during": 0, "after": 0}
                    state = {"phase": "before"}

                    def on_swap():
                        frames[state["phase"]] += 1

                    qwin.frameSwapped.connect(on_swap)
                    window.move_focus(1, 0)
                    wait(200)
                    state["phase"] = "during"
                    if hasattr(window, "set_visuals_suspended"):
                        window.set_visuals_suspended(True)
                    wait(300)
                    state["phase"] = "after"
                    if hasattr(window, "set_visuals_suspended"):
                        window.set_visuals_suspended(False)
                    wait(250)
                    qwin.frameSwapped.disconnect(on_swap)
                    result["qml_suspension_frames"] = frames

            window.close()
            app.processEvents()
            return result


if __name__ == "__main__":
    mode = sys.argv[1]
    run_idx = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    print(json.dumps(measure_mode(mode, run_idx)))
