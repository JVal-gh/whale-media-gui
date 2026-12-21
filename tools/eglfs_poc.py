#!/usr/bin/env python3
"""Standalone Qt Quick display test. Does not change Whale settings."""
import argparse
import os
import sys
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickWindow


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=0, help="Exit automatically after this many seconds")
    args = parser.parse_args()
    if args.seconds < 0:
        parser.error("--seconds must be non-negative")
    os.environ.setdefault("QSG_INFO", "1")
    app = QGuiApplication([sys.argv[0]])
    print(f"Qt platform: {app.platformName()}", flush=True)
    engine = QQmlApplicationEngine()
    engine.load(str(Path(__file__).with_suffix(".qml")))
    if not engine.rootObjects():
        return 1
    window = engine.rootObjects()[0]
    if isinstance(window, QQuickWindow):
        def report_backend():
            print(f"Scene graph API: {window.rendererInterface().graphicsApi()}", flush=True)
        window.sceneGraphInitialized.connect(report_backend)
    if args.seconds:
        QTimer.singleShot(args.seconds * 1000, app.quit)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
