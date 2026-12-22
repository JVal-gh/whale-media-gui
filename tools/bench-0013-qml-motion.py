"""0.0.13: mide la propiedad x de la cinta QML (Row#ribbon) durante suspend_visuals().

Uso (en VNC :2, perfil aislado, modo quick):
    QT_QPA_PLATFORM=xcb DISPLAY=:2 python3 tools/bench-0013-qml-motion.py [ciclos]

Cada ciclo: pulsa Derecha, espera dos posiciones x distintas (movimiento confirmado),
llama a suspend_visuals() antes de que acabe el desplazamiento (240 ms), muestrea x
mientras esta suspendido, reanuda, comprueba posicion final e ID del tile, y mide la
respuesta a la primera pulsacion (Izquierda).
"""
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QEvent, QEventLoop, QSettings, Qt, QTimer
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))
NOW = time.perf_counter


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def find_ribbon(root):
    for child in root.childItems():
        if child.metaObject().className().startswith("QQuickRow"):
            return child
    raise RuntimeError("no se encontro la Row de la cinta")


def main(cycles):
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
            window.activateWindow()
            app.processEvents()
            wait(400)
            page = window.carousel_page
            root = page.quick_ribbon.rootObject()
            qwin = page.quick_ribbon.quickWindow()
            ribbon = find_ribbon(root)
            scale = root.property("scaleFactor")
            swaps = [0]
            qwin.frameSwapped.connect(lambda: swaps.__setitem__(0, swaps[0] + 1))

            def target_x():
                return 12 * scale - root.property("selected") * 278 * scale

            def tile_id():
                return window.tile_catalog[page.tile_app_indices[page.selected]]["id"]

            def key(k):
                for kind in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
                    QApplication.sendEvent(window, QKeyEvent(kind, k, Qt.KeyboardModifier.NoModifier))

            def sample_for(ms, out, t0):
                """Muestrea x cada ~4 ms durante ms; anade (t_ms, x) a out."""
                end = NOW() + ms / 1000
                while NOW() < end:
                    out.append((round((NOW() - t0) * 1000, 1), round(ribbon.x(), 2)))
                    wait(4)

            report = {
                "platform": app.platformName(),
                "quick_backend": os.environ.get("QT_QUICK_BACKEND", ""),
                "graphics_api": str(qwin.rendererInterface().graphicsApi()),
                "scale": scale, "cycles": [],
            }
            for n in range(1, cycles + 1):
                wait(500)
                x_rest = ribbon.x()
                id_before, sel_before = tile_id(), page.selected
                moves = [] if False else []
                # --- movimiento + suspension a mitad del desplazamiento
                t0 = NOW()
                key(Qt.Key.Key_Right)
                pre = []
                while NOW() - t0 < 0.5:
                    pre.append((round((NOW() - t0) * 1000, 1), round(ribbon.x(), 2)))
                    distinct = {x for _, x in pre}
                    if len(distinct) >= 3 and (NOW() - t0) * 1000 >= 60:
                        break
                    wait(4)
                t_susp = (NOW() - t0) * 1000
                x_susp = ribbon.x()
                swaps_before = swaps[0]
                window.suspend_visuals()
                during = []
                sample_for(450, during, t0)
                x_end_during = ribbon.x()
                swaps_during = swaps[0] - swaps_before
                t_res = (NOW() - t0) * 1000
                window.resume_visuals()
                post = []
                sample_for(450, post, t0)
                x_final = ribbon.x()
                tgt = target_x()
                id_after, sel_after = tile_id(), page.selected
                # --- primera pulsacion tras reanudar
                t1 = NOW()
                key(Qt.Key.Key_Left)
                first = []
                while NOW() - t1 < 0.4:
                    first.append((round((NOW() - t1) * 1000, 1), round(ribbon.x(), 2), page.selected))
                    if page.selected != sel_after and ribbon.x() != x_final:
                        break
                    wait(2)
                dx_during = [x for _, x in during]
                report["cycles"].append({
                    "cycle": n,
                    "tile_id_before": id_before, "selected_before": sel_before,
                    "x_rest": round(x_rest, 2),
                    "pre_samples_distinct": sorted({x for _, x in pre}, reverse=True),
                    "t_suspend_ms": round(t_susp, 1), "x_at_suspend": round(x_susp, 2),
                    "x_during_first": dx_during[0], "x_during_last": dx_during[-1],
                    "x_during_distinct": len(set(dx_during)),
                    "x_during_advanced_after_suspend": round(x_end_during - x_susp, 2),
                    "t_resume_ms": round(t_res, 1),
                    "frames_swapped_during": swaps_during,
                    "x_final": round(x_final, 2), "x_target": round(tgt, 2),
                    "final_ok": abs(x_final - tgt) < 0.5,
                    "tile_id_after": id_after, "selected_after": sel_after,
                    "first_key_response_ms": first[-1][0] if first else None,
                    "first_key_selected": page.selected,
                    "first_key_x_first_change": first[-1][1] if first else None,
                    "during_trace": during[:: max(1, len(during) // 12)],
                })
            window.close()
            app.processEvents()
            return report


if __name__ == "__main__":
    print(json.dumps(main(int(sys.argv[1]) if len(sys.argv) > 1 else 5), indent=1))
