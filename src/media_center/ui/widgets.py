"""Shared Qt widgets and layout helpers used by MainWindow and dialogs."""

from __future__ import annotations

import json
import os
from pathlib import Path
import time
import tomllib

from PySide6.QtCore import QProcess, QRect, QRectF, QSettings, QSize, QTimer, Qt, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QStyle,
    QStyleOptionToolButton,
    QStylePainter,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..handoff import X11_FAILSAFE_ENV, X11_RECOVERY_ENV
from .card_icon import card_icon


STANDARD_TILE_SIZE = (260, 190)
SELECTED_TILE_SIZE = (420, 300)


class HeaderToolButton(QToolButton):
    """Keep the layout stable while enlarging the active button face."""

    def paintEvent(self, event):
        option = QStyleOptionToolButton()
        self.initStyleOption(option)
        if not (self.hasFocus() or self.underMouse() or self.property("focused") is True):
            option.rect = option.rect.adjusted(3, 3, -3, -3)
        painter = QStylePainter(self)
        painter.drawComplexControl(QStyle.ComplexControl.CC_ToolButton, option)


class StorageStatus(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        self.capacity = QLabel()
        self.capacity.setObjectName("identityTitle")
        self.path = QLabel()
        self.path.setObjectName("identityDetail")
        layout.addWidget(self.capacity)
        layout.addWidget(self.path)
        self.worker = None

    def refresh(self):
        settings = QSettings("MediaCenter", "MediaCenterUI")
        path = str(settings.value("storage/path", ""))
        visible = settings.value("storage/visible", False, type=bool)
        self.setVisible(bool(visible and path))
        if not visible or not path:
            return
        self.path.setText(path)
        if self.worker is not None:
            return
        self.capacity.setText("Consultando espacio…")
        worker = QProcess(self)
        self.worker = worker
        timeout = QTimer(worker)
        timeout.setSingleShot(True)
        timeout.timeout.connect(worker.kill)
        script = (
            "import os,sys,json; p=sys.argv[1]; "
            "assert os.path.ismount(p), 'not mounted'; "
            "s=os.statvfs(p); print(json.dumps([s.f_blocks*s.f_frsize, s.f_bavail*s.f_frsize]))"
        )

        def finish(*_):
            timeout.stop()
            try:
                total, available = json.loads(bytes(worker.readAllStandardOutput()).decode())
                if total <= 0:
                    raise ValueError()
                self.capacity.setText(f"{(total - available) / 10**9:.1f} GB / {total / 10**9:.1f} GB")
            except (ValueError, TypeError):
                self.capacity.setText("Volumen no disponible")
            self.worker = None
            worker.deleteLater()

        worker.finished.connect(finish)
        worker.errorOccurred.connect(lambda error: finish() if error == QProcess.ProcessError.FailedToStart else None)
        worker.start("/usr/bin/python3", ["-c", script, path])
        timeout.start(3000)


def load_layout_config() -> dict:
    path = Path(__file__).with_name("layout.toml")
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return {}


def header_container(layout: QHBoxLayout, height: int) -> QWidget:
    widget = QWidget()
    layout.setContentsMargins(0, 0, 0, 0)
    widget.setLayout(layout)
    widget.setFixedHeight(height)
    return widget


def home_breadcrumb(text: str) -> QWidget:
    breadcrumb = QLabel(text)
    breadcrumb.setObjectName("eyebrow")
    if QApplication.platformName() != "xcb" or not any(
        os.environ.get(name) == "1" for name in (X11_RECOVERY_ENV, X11_FAILSAFE_ENV)
    ):
        return breadcrumb

    section = QWidget()
    layout = QGridLayout(section)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(0)
    status = QLabel("X11-Fallback")
    status.setObjectName("x11Fallback")
    layout.addWidget(status, 0, 0, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom)
    layout.addWidget(breadcrumb, 1, 0)
    layout.setRowStretch(0, 1)
    layout.setRowStretch(2, 1)
    return section


class MarqueeLabel(QLabel):
    """Keep normal wrapping until text exceeds the space available on a tile."""

    def __init__(self, text: str, wrap: bool = False):
        super().__init__(text)
        self.setWordWrap(wrap)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._started = None
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self.update)

    def minimumSizeHint(self):
        return QSize(0, self.fontMetrics().height())

    def sizeHint(self):
        hint = super().sizeHint()
        return QSize(0, min(hint.height(), self.fontMetrics().height() * (2 if self.wordWrap() else 1)))

    def setText(self, text):
        self._started = None
        super().setText(text)

    def hideEvent(self, event):
        self._timer.stop()
        self._started = None
        super().hideEvent(event)

    def paintEvent(self, event):
        metrics = self.fontMetrics()
        width = self.contentsRect().width()
        text = self.text()
        if self.wordWrap():
            height = metrics.boundingRect(
                QRect(0, 0, max(1, width), 100000),
                int(Qt.TextFlag.TextWordWrap),
                text,
            ).height()
            overflow = height > self.contentsRect().height()
        else:
            overflow = metrics.horizontalAdvance(text) > width
        if not overflow or width <= 0:
            self._timer.stop()
            self._started = None
            super().paintEvent(event)
            return
        # Scroll the full line in both directions, pausing at each end.
        distance = max(1, metrics.horizontalAdvance(text) - width)
        if self._started is None:
            self._started = time.monotonic()
        if not self._timer.isActive():
            self._timer.start()
        travel = distance / 32.0
        phase = (time.monotonic() - self._started) % (2 * travel + 2.4)
        if phase < 1.2:
            offset = 0
        elif phase < 1.2 + travel:
            offset = (phase - 1.2) * 32
        elif phase < 2.4 + travel:
            offset = distance
        else:
            offset = max(0, distance - (phase - 2.4 - travel) * 32)
        painter = QPainter(self)
        painter.setClipRect(self.contentsRect())
        painter.setFont(self.font())
        painter.setPen(self.palette().color(self.foregroundRole()))
        rect = QRectF(self.contentsRect())
        rect.translate(-offset, 0)
        rect.setWidth(max(width, metrics.horizontalAdvance(text) + 2))
        painter.drawText(
            rect,
            int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            | int(Qt.TextFlag.TextSingleLine),
            text,
        )
        painter.end()


class OptionCard(QFrame):
    """Transitional option card widget for QWidget dialogs (removed in 0.0.14.1)."""

    clicked = Signal()

    def __init__(self, icon: str, title: str, description: str, hero: bool = False):
        super().__init__()
        self.setObjectName("card")
        self.setProperty("hero", hero)
        self.setProperty("focused", False)
        self.hero = hero
        layout = QVBoxLayout(self)
        self.content_layout = layout
        layout.setContentsMargins(26, 22, 26, 22)
        layout.setSpacing(10)
        mark = card_icon(icon, name=title)
        name = MarqueeLabel(title)
        name.setObjectName("cardTitle")
        detail = MarqueeLabel(description, wrap=True)
        detail.setObjectName("cardDescription")
        detail.setWordWrap(True)
        for label in (mark, name, detail):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(mark)
        layout.addStretch(1)
        layout.addWidget(name)
        layout.addWidget(detail)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumHeight(190 if not hero else 300)

    def set_responsive_scale(self, scale: float) -> None:
        px = lambda value: max(1, round(value * scale))
        self.content_layout.setContentsMargins(px(26), px(22), px(26), px(22))
        self.content_layout.setSpacing(px(10))
        self.setMinimumHeight(px(300 if self.hero else 190))

    def set_focused(self, focused: bool) -> None:
        self.setProperty("focused", focused)
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)
