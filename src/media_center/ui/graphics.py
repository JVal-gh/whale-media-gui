"""Choose the Qt Widgets compositor before the first window is created."""
import os
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path

from PySide6.QtCore import QSettings, qVersion


def requested():
    return QSettings("MediaCenter", "MediaCenterUI").value("graphics/accelerated", True, type=bool)


@contextmanager
def graphics_startup():
    # Qt caches the compositor on first show. Don't pass our override to tiles.
    previous = {
        key: os.environ.get(key)
        for key in ("QT_WIDGETS_RHI", "QT_WIDGETS_RHI_BACKEND", "QT_QUICK_BACKEND", "QSG_RENDER_LOOP")
    }
    try:
        yield configure()
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def opengl_widget():
    try:
        from PySide6.QtOpenGLWidgets import QOpenGLWidget
    except ModuleNotFoundError:
        # Optional app-local Debian modules on installations without root access.
        import ctypes
        import PySide6
        local = Path(__file__).parent / "_qt_gl" / f"{PySide6.__version__}-{qVersion()}"
        if not local.is_dir():
            raise
        ctypes.CDLL(str(local / "libQt6OpenGLWidgets.so.6"))
        PySide6.__path__.append(str(local))
        from PySide6.QtOpenGLWidgets import QOpenGLWidget
    return QOpenGLWidget


def configure():
    # A broken GL driver can abort Qt. Probe outside the GUI process.
    os.environ["QT_WIDGETS_RHI"] = "0"
    os.environ.pop("QT_WIDGETS_RHI_BACKEND", None)
    if not requested() or os.environ.get("WHALE_DISABLE_GPU") == "1":
        os.environ.setdefault("QT_QUICK_BACKEND", "software")
        return "CPU"
    try:
        result = subprocess.run(
            [sys.executable, str(Path(__file__).resolve())],
            capture_output=True, timeout=5, text=True,
        )
    except (OSError, subprocess.TimeoutExpired):
        os.environ.setdefault("QT_QUICK_BACKEND", "software")
        return "CPU (OpenGL no disponible)"
    if result.returncode or not result.stdout.strip():
        os.environ.setdefault("QT_QUICK_BACKEND", "software")
        return "CPU (OpenGL no disponible)"
    # PySide6 Python overrides (QQuickView.event / QQuickPaintedItem) deadlock
    # with Qt Quick's threaded render loop over the Python GIL on OpenGL.
    os.environ.setdefault("QSG_RENDER_LOOP", "basic")
    os.environ["QT_WIDGETS_RHI"] = "1"
    os.environ["QT_WIDGETS_RHI_BACKEND"] = "opengl"
    return "OpenGL · " + result.stdout.strip()


def probe():
    from PySide6.QtGui import QGuiApplication, QOffscreenSurface, QOpenGLContext
    app = QGuiApplication([])
    context = QOpenGLContext()
    if not context.create():
        return
    surface = QOffscreenSurface()
    surface.setFormat(context.format())
    surface.create()
    if not surface.isValid() or not context.makeCurrent(surface):
        return
    renderer = context.functions().glGetString(0x1F01)  # GL_RENDERER
    context.doneCurrent()
    software = ("llvmpipe", "softpipe", "swrast", "swiftshader", "software", "gdi generic")
    if renderer and not any(token in renderer.lower() for token in software):
        print(renderer)


if __name__ == "__main__":
    probe()
