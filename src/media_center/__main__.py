from __future__ import annotations

import argparse
import os
import sys

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont, QFontDatabase

from .config import load_config
from .ui.main_window import MainWindow
from .ui.rounded_controls import RoundedControls
from .ui.graphics import graphics_startup
from .i18n import InterfaceLanguage


def main() -> int:
    parser = argparse.ArgumentParser(description="Interfaz multimedia a pantalla completa")
    parser.add_argument("--config", help="Ruta de configuración TOML")
    parser.add_argument("--platform", choices=("xcb", "eglfs"), help="Seleccionar la plataforma gráfica de Qt")
    args = parser.parse_args()

    if args.platform:
        os.environ["QT_QPA_PLATFORM"] = args.platform
    with graphics_startup() as renderer:
        app, window = create_window(args.config, renderer)
    return app.exec()


def create_window(config, renderer):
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
    window = MainWindow(load_config(config))
    if app.platformName() == "eglfs" or window.config["ui"].get("fullscreen", True):
        window.showFullScreen()
    else:
        window.show()
    return app, window


if __name__ == "__main__":
    raise SystemExit(main())
