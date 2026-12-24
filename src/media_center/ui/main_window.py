from __future__ import annotations

from collections import defaultdict, deque
from contextlib import contextmanager
from datetime import datetime
import json
import logging
import os
from pathlib import Path
import shlex
import tomllib
import re
import shutil
import sys
import time

from PySide6.QtCore import (
    QAbstractAnimation, QEasingCurve, QEvent, QProcess, QProcessEnvironment, QPoint, QRectF, QPropertyAnimation, QSaveFile, QSettings, Qt, QIODevice,
    QTimer, QVariantAnimation, Signal, QRect, QSize, QLockFile,
)
from PySide6.QtGui import QColor, QPainter, QPen, QPalette, QPixmap
from PySide6.QtGui import QIntValidator, QCursor
from PySide6.QtWidgets import (
    QStyle, QStyleOptionToolButton, QStylePainter,
    QAbstractButton, QApplication, QCheckBox, QDialog, QFrame, QGridLayout, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QMainWindow, QMessageBox,
    QListWidget, QMenu, QPushButton, QScrollArea, QSizePolicy, QStackedWidget,
    QToolButton, QVBoxLayout, QWidget, QListWidgetItem, QLineEdit,
)

from ..input.controller import Controller
from ..handoff import (
    ACTIONS_ENV, CONTROLLER_POLICY_ENV, DRM_HOTPLUG_RESTART_STATUS, HANDOFF_EXIT_STATUS, MOONLIGHT_COMMAND, REQUEST_PATH_ENV, RESTART_EXIT_STATUS, RESTART_FOCUS_PATH_ENV, RETURN_ERROR_ENV,
    RETURN_FROM_FAILSAFE_STATUS, RETURN_TILE_ENV,
    X11_FAILSAFE_ENV, X11_RECOVERY_ENV,
)
from ..i18n import EN
from ..volume_launch import VOLUME_ARGS, VOLUME_OPTION_ID
from ..input.resync import ControllerResync
from ..input.cursor import CursorVisibility
from ..input.desktop_hotkey import DesktopHotkey
from .accent import COLORS, accent_color, accent_tint, themed_stylesheet
from .responsive import scale_stylesheet
from ..input.mapping import load_mapping
from ..services.applications import ApplicationService
from ..services.display_sleep import (
    SCREEN_SLEEP_OPTIONS,
    normalize_screen_sleep_minutes,
    screen_sleep_label,
    set_display_dpms,
)
from ..services.window_watch import WindowWatch
from ..services.identity import network_identity, xbox_battery
from ..services.query import BackgroundQuery
from ..services.kiosk import (
    close_process_windows,
    extract_kiosk_url,
    is_firefox_web_command,
    terminate_kiosk_process,
    wpe_kiosk_launch,
)
from .tile_manager import TileManager
from .card_icon import card_icon
from .battery_indicator import BatteryIndicator
from .system_settings import SystemSettings
from .background import BackgroundSurface, BackgroundSettings
from .graphics import requested
from .controller_symbols import controller_chord
from .bluetooth_dialog import BluetoothDialog
from .text_keyboard import KeyboardOverlay
from .shortcut_menu import ShortcutMenu, ExternalTextSender
from .return_hint import ReturnHint
from .transitions import FadeCurtain, fade_in_widget, enable_page_fades


class HeaderToolButton(QToolButton):
    """Keep the layout stable while enlarging the active button face."""
    def paintEvent(self, event):
        option = QStyleOptionToolButton()
        self.initStyleOption(option)
        if not (self.hasFocus() or self.underMouse() or self.property("focused") is True):
            option.rect = option.rect.adjusted(3, 3, -3, -3)
        painter = QStylePainter(self)
        painter.drawComplexControl(QStyle.ComplexControl.CC_ToolButton, option)


class ColorSwatch(QAbstractButton):
    """Paint the sample directly so the platform button style cannot round it."""
    def __init__(self, color: str):
        super().__init__()
        self.sample_color = QColor(color)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(color.upper())

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), self.sample_color)
        if self.hasFocus() or self.property("selected") is True:
            thickness = 3 if self.hasFocus() else 1
            painter.setPen(QPen(QColor("#263449"), thickness))
            painter.drawRect(self.rect().adjusted(2, 2, -2, -2))
            if self.hasFocus():
                painter.setPen(QPen(QColor("#ffffff"), 1))
                painter.drawRect(self.rect().adjusted(4, 4, -4, -4))
        painter.end()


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
                self.capacity.setText(f"{(total-available)/10**9:.1f} GB / {total/10**9:.1f} GB")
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
            height = metrics.boundingRect(QRect(0, 0, max(1, width), 100000),
                                           int(Qt.TextFlag.TextWordWrap), text).height()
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
        painter.drawText(rect, int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
                         | int(Qt.TextFlag.TextSingleLine), text)
        painter.end()


class MediaCard(QFrame):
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


class ThemeTile(QFrame):
    clicked = Signal()

    def __init__(self, icon: str, title: str, description: str, available: bool):
        super().__init__()
        self.setObjectName("themeTile")
        self.setProperty("available", available)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 22, 26, 22)
        self.icon_label = QLabel(icon)
        self.icon_label.setObjectName("cardIcon")
        self.title_label = MarqueeLabel(title)
        self.title_label.setObjectName("cardTitle")
        self.description_label = MarqueeLabel(description, wrap=True)
        self.description_label.setObjectName("cardDescription")
        self.description_label.setWordWrap(True)
        for label in (self.icon_label, self.title_label, self.description_label):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(self.icon_label)
        layout.addStretch(1)
        layout.addWidget(self.title_label)
        layout.addWidget(self.description_label)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


DEFAULT_BUILTIN_TILES = (
    ("builtin-0", "moonlight", "◉", "Moonlight", "Conéctate a tu PC gaming"),
    ("builtin-1", "bluetooth", "⌁", "Bluetooth", "Mando y dispositivos"),
    ("builtin-2", "desktop", "▣", "Ver escritorio", "Ver el escritorio de XFCE"),
)
DEFAULT_APP_ITEMS = tuple((icon, name, desc, value == "moonlight")
                          for _, value, icon, name, desc in DEFAULT_BUILTIN_TILES)

APP_ITEMS = DEFAULT_APP_ITEMS

def tile_catalog_path() -> Path:
    return Path.home() / ".config" / "media-center-ui" / "tiles.json"


def _valid_tile(item) -> bool:
    if not isinstance(item, dict):
        return False
    if not all(isinstance(item.get(key), str) for key in ("id", "name", "description", "icon", "type", "value")):
        return False
    if not all(item[key].strip() for key in ("id", "name", "value")):
        return False
    kind = item["type"]
    if kind == "builtin":
        if item["value"] not in ("moonlight", "jellyfin", "bluetooth", "desktop"):
            return False
    elif kind not in ("command", "executable"):
        return False
    return all(key not in item or isinstance(item[key], bool) for key in ("background", "kiosk"))


def load_tile_catalog(config, *, migrate_on_load=True) -> list[dict]:
    def normalize(items):
        for item in items:
            if item["type"] == "builtin" and item["value"] in ("moonlight", "jellyfin"):
                name = item["value"]
                argv = config["apps"]["moonlight"] if name == "moonlight" else ["xdg-open", config["apps"]["jellyfin_url"]]
                item.update(type="command", value=shlex.join(argv))
                if name == "jellyfin":
                    item.setdefault("kiosk", True)
                item.setdefault("background", True)
            elif item["type"] == "command" and is_firefox_web_command(item["value"]):
                url = extract_kiosk_url(item["value"])
                if url:
                    item.update(value=shlex.join(["xdg-open", url]), kiosk=True)
                    item.setdefault("background", True)
            if item["type"] == "builtin" and item["value"] == "desktop" and item["name"] == "Salir al escritorio":
                item["name"] = "Ver escritorio"
        return items

    def defaults():
        return normalize([{"id": tile_id, "icon": icon, "name": name, "description": desc,
                           "type": "builtin", "value": value}
                          for tile_id, value, icon, name, desc in DEFAULT_BUILTIN_TILES])

    path = tile_catalog_path()
    try:
        original = path.read_bytes()
        data = json.loads(original.decode("utf-8"))
    except FileNotFoundError:
        return defaults()
    except (OSError, ValueError, RecursionError) as error:
        logging.getLogger(__name__).warning("Could not read the tile catalog: %s", error)
        return defaults()

    # Catalogs predating the version field use the same fields as version 1.
    version = data.get("version", 1) if isinstance(data, dict) else None
    if type(version) is not int or version != 1 or not isinstance(data.get("tiles"), list):
        logging.getLogger(__name__).warning("Unsupported tile catalog schema")
        return defaults()

    items = data["tiles"]
    valid = []
    ids = set()
    for item in items:
        if _valid_tile(item) and item["id"] not in ids:
            ids.add(item["id"])
            valid.append(item)
    complete = len(valid) == len(items)
    if not complete:
        logging.getLogger(__name__).warning("Skipped %d invalid or duplicate tiles", len(items) - len(valid))
    if not valid:
        return defaults()

    migrate = any(
        (item["type"] == "builtin" and item["value"] in ("moonlight", "jellyfin"))
        or (item["type"] == "command" and is_firefox_web_command(item["value"]))
        for item in valid
    )
    normalize(valid)
    if migrate and complete and migrate_on_load:
        try:
            with _tile_write_lock():
                _check_tile_revision(path, original)
                save_tile_catalog(valid)
        except OSError as error:
            logging.getLogger(__name__).warning("Could not save the tile catalog migration: %s", error)
    return valid


def save_tile_catalog(items: list[dict]) -> None:
    _save_json(tile_catalog_path(), {"version": 1, "tiles": items})


class TileRevisionConflict(OSError):
    pass


@contextmanager
def _tile_write_lock():
    path = tile_catalog_path().with_name("tiles.lock")
    path.parent.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(path))
    if not lock.tryLock(0):
        raise OSError("Otra sesión está guardando los tiles o no se pudo abrir el bloqueo.")
    try:
        yield
    finally:
        lock.unlock()


def _tile_revision(path: Path) -> bytes | None:
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def _check_tile_revision(path: Path, expected: bytes | None) -> None:
    if _tile_revision(path) != expected:
        raise TileRevisionConflict(path.name)


def _save_tile_editor(items: list[dict], revisions: tuple[bytes | None, bytes | None]) -> None:
    catalog_path = tile_catalog_path()
    order_path = CarouselHomePage._order_path()
    catalog_revision, order_revision = revisions
    with _tile_write_lock():
        _check_tile_revision(catalog_path, catalog_revision)
        _check_tile_revision(order_path, order_revision)
        save_tile_catalog(items)
        try:
            CarouselHomePage._write_order([item["id"] for item in items])
        except OSError:
            if catalog_revision is None:
                catalog_path.unlink()
            else:
                _save_bytes(catalog_path, catalog_revision)
            raise


def _save_json(path: Path, payload: dict) -> bytes:
    data = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    _save_bytes(path, data)
    return data


def _save_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    output = QSaveFile(str(path))
    if not output.open(QIODevice.OpenModeFlag.WriteOnly):
        raise OSError(output.errorString())
    if output.write(data) != len(data):
        output.cancelWriting()
        raise OSError(output.errorString())
    if not output.commit():
        raise OSError(output.errorString())

STANDARD_TILE_SIZE = (260, 190)
SELECTED_TILE_SIZE = (420, 300)


class CarouselScrollArea(QScrollArea):
    horizontalMove = Signal(int)
    reorderRequested = Signal()
    dragStarted = Signal()
    dragFinished = Signal(int)
    tileClicked = Signal(int)

    def __init__(self):
        super().__init__()
        self._press_point = None
        self._press_scroll = 0
        self._dragging = False
        self._drag_tile = None
        self.viewport().installEventFilter(self)

    def watch_tile(self, tile: QWidget) -> None:
        tile.installEventFilter(self)

    def _mouse_x_in_viewport(self, event) -> int:
        return self.viewport().mapFromGlobal(event.globalPosition().toPoint()).x()

    def eventFilter(self, watched, event) -> bool:
        if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            self._press_point = self._mouse_x_in_viewport(event)
            self._press_scroll = self.horizontalScrollBar().value()
            self._dragging = False
            self._drag_tile = watched if getattr(watched, "objectName", lambda: "")() == "card" else None
            self.dragStarted.emit()
            return True
        if event.type() == QEvent.Type.MouseMove and self._press_point is not None:
            delta = self._mouse_x_in_viewport(event) - self._press_point
            if not self._dragging and abs(delta) >= 8:
                self._dragging = True
            if self._dragging:
                self.horizontalScrollBar().setValue(self._press_scroll - delta)
            return True
        if event.type() == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton and self._press_point is not None:
            dragging = self._dragging
            source = self._drag_tile
            self._press_point = None
            self._drag_tile = None
            self._dragging = False
            if dragging:
                self.dragFinished.emit(self.horizontalScrollBar().value())
            elif source is not None:
                self.tileClicked.emit(int(source.property("appIndex")))
            return True
        return super().eventFilter(watched, event)

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            self.horizontalMove.emit(-1 if event.key() == Qt.Key.Key_Left else 1)
            event.accept()
            return
        if event.key() == Qt.Key.Key_E:
            self.reorderRequested.emit()
            event.accept()
            return
        super().keyPressEvent(event)


class CarouselTile(MediaCard):
    """Card with an explicit fill and outline for the Carrusel ribbon."""

    def __init__(self, icon: str, title: str, description: str):
        super().__init__(icon, title, description)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.gold_amount = 0.0
        self.gold_animation = QVariantAnimation(self)
        self.gold_animation.setDuration(300)
        self.gold_animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.gold_animation.valueChanged.connect(self._set_gold)

    def _set_gold(self, value):
        self.gold_amount = float(value)
        self.update()

    def set_reorder_highlight(self, enabled):
        target = 1.0 if enabled else 0.0
        if self.gold_animation.endValue() == target:
            return
        self.gold_animation.stop()
        self.gold_animation.setStartValue(self.gold_amount)
        self.gold_animation.setEndValue(target)
        self.gold_animation.start()

    def paintEvent(self, event) -> None:
        focused = self.property("focused") is True
        fill = accent_tint("#344968") if focused else QColor(57, 68, 84, 163)
        if focused:
            fill.setAlpha(210)
        outline = QColor(accent_color() if focused else "#667389")
        def blend(color, target):
            return QColor(*(round(a + (b-a)*self.gold_amount) for a,b in
                            zip(color.getRgb(), QColor(target).getRgb())))
        fill = blend(fill, "#55401b")
        outline = blend(outline, "#ffd36b")
        width = 4 if focused else 3
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(QPen(outline, width))
        painter.setBrush(fill)
        half = width / 2
        rect = QRectF(self.rect()).adjusted(half, half, -half, -half)
        painter.drawRoundedRect(rect, 22, 22)
        painter.end()


class CarouselHomePage(QWidget):
    activateItem = Signal(int)
    optionsRequested = Signal()
    logoutRequested = Signal()

    def __init__(self, catalog: list[dict], storage_status=None):
        super().__init__()
        self.setObjectName("root")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.scale = 1.0
        self.selected = 0
        self.logout_focused = False
        self.catalog = catalog
        try:
            self.order_revision = _tile_revision(self._order_path())
        except OSError:
            self.order_revision = None
        self.ordered_indices = self._parse_order(catalog, self.order_revision)
        self.reordering = False
        layout = QVBoxLayout(self)
        self.outer_layout = layout
        layout.setContentsMargins(64, 44, 64, 34)
        layout.setSpacing(22)
        header = QHBoxLayout()
        brand = home_breadcrumb("MEDIA  /  CARRUSEL")
        self.clock = QLabel()
        self.clock.setObjectName("clock")
        self.settings = HeaderToolButton()
        self.settings.setFixedSize(60, 54)
        self.settings.setObjectName("settingsButton")
        self.settings.setText("⚙")
        self.settings.setToolTip("Opciones")
        self.settings.clicked.connect(self.optionsRequested.emit)
        self.logout = HeaderToolButton()
        self.logout.setFixedSize(60, 54)
        self.logout.setObjectName("logoutButton")
        self.logout.setText("⇥")
        self.logout.setToolTip("Cerrar sesión y volver a LightDM")
        self.logout.clicked.connect(lambda: self.logoutRequested.emit())
        self.sleep_screen = HeaderToolButton()
        self.sleep_screen.setFixedSize(60, 54)
        self.sleep_screen.setObjectName("logoutButton")
        self.sleep_screen.setText("☽")
        self.sleep_screen.setToolTip("Suspender pantalla")
        self.sleep_screen.clicked.connect(lambda: self.window().request_screen_sleep())
        self.close_ui = HeaderToolButton()
        self.close_ui.setFixedSize(60, 54)
        self.close_ui.setObjectName("logoutButton")
        self.close_ui.setText("×")
        self.close_ui.setToolTip("Cerrar Media Center")
        self.close_ui.clicked.connect(lambda: self.window().request_power_action("close"))
        self.reboot = HeaderToolButton()
        self.reboot.setFixedSize(60, 54)
        self.reboot.setObjectName("logoutButton")
        self.reboot.setText("↻")
        self.reboot.setToolTip("Reiniciar el equipo")
        self.reboot.clicked.connect(lambda: self.window().request_power_action("reboot"))
        self.poweroff = HeaderToolButton()
        self.poweroff.setFixedSize(60, 54)
        self.poweroff.setObjectName("logoutButton")
        self.poweroff.setText("⏻")
        self.poweroff.setToolTip("Apagar el equipo")
        self.poweroff.clicked.connect(lambda: self.window().request_power_action("poweroff"))
        header.addWidget(brand)
        header.addStretch(1)
        self.clock.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        self.clock.setFixedHeight(54)
        self.header_caption = QLabel()
        self.header_caption.setObjectName("subtitle")
        date_group = QVBoxLayout()
        date_group.setContentsMargins(0, 0, 0, 0)
        date_group.setSpacing(2)
        date_group.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.header_caption.setAlignment(Qt.AlignmentFlag.AlignRight)
        date_group.addWidget(self.clock)
        date_group.addWidget(self.header_caption)
        header.addLayout(date_group)
        header.addSpacing(32)
        controls = QVBoxLayout()
        controls.setSpacing(6)
        controls.setAlignment(Qt.AlignmentFlag.AlignTop)
        controls.addWidget(self.settings)
        header.addLayout(controls)
        self.header_widget = header_container(header, 114)
        layout.addWidget(self.header_widget)
        self.header_dropdown = QWidget(self)
        dropdown_layout = QVBoxLayout(self.header_dropdown)
        dropdown_layout.setContentsMargins(0, 0, 0, 0)
        dropdown_layout.setSpacing(6)
        dropdown_layout.addWidget(self.close_ui)
        dropdown_layout.addWidget(self.logout)
        dropdown_layout.addWidget(self.sleep_screen)
        dropdown_layout.addWidget(self.reboot)
        dropdown_layout.addWidget(self.poweroff)
        self.header_dropdown.hide()

        detail = QVBoxLayout()
        detail.setSpacing(8)
        self.detail_title = QLabel()
        self.detail_title.setObjectName("title")
        self.detail_text = QLabel()
        self.detail_text.setObjectName("subtitle")
        self.detail_text.setWordWrap(True)
        detail.addWidget(self.detail_title)
        detail.addWidget(self.detail_text)
        layout.addLayout(detail)

        self.scroll = None
        self.tiles: list[QFrame] = []
        self.tile_app_indices = list(self.ordered_indices)
        self.quick_ribbon = None
        quick_setting = QSettings("MediaCenter", "MediaCenterUI").value("carousel/quick", False, type=bool)
        quick_default = quick_setting and QApplication.platformName() != "eglfs"
        if os.environ.get("WHALE_QUICK_CAROUSEL", "1" if quick_default else "0") == "1":
            view = None
            try:
                from PySide6.QtQuickWidgets import QQuickWidget
                from PySide6.QtCore import QUrl
                from PySide6.QtQuick import QQuickImageProvider
                from .accent import tile_icon, tint_icon
                from PySide6.QtGui import QIcon

                class TileIconProvider(QQuickImageProvider):
                    def __init__(provider_self):
                        super().__init__(QQuickImageProvider.Image)

                    def requestImage(provider_self, icon_id, size, requested_size):
                        index = int(icon_id.split("?")[0])
                        icon, name, *_ = APP_ITEMS[index]
                        if name.casefold() == "bluetooth":
                            image = tint_icon(QIcon(str(Path(__file__).resolve().parents[1] / "assets/bluetooth.svg"))).pixmap(40, 40).toImage()
                        else:
                            image = tile_icon("" if icon.startswith("brand:") else icon,
                                              icon if icon.startswith("brand:") else None,
                                              36 if name.casefold() == "ver escritorio" and icon == "▣" else None).pixmap(40, 40).toImage()
                        size.setWidth(image.width())
                        size.setHeight(image.height())
                        return image
                view = QQuickWidget()
                view.engine().addImageProvider("tileicons", TileIconProvider())
                view.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
                view.setAttribute(Qt.WidgetAttribute.WA_AlwaysStackOnTop)
                view.setClearColor(Qt.GlobalColor.transparent)
                view.setResizeMode(QQuickWidget.ResizeMode.SizeRootObjectToView)
                view.setSource(QUrl.fromLocalFile(str(Path(__file__).with_name("quick_carousel.qml"))))
                if view.status() != QQuickWidget.Status.Ready:
                    raise RuntimeError("; ".join(map(str, view.errors())))
                view.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                view.rootObject().activate.connect(lambda index: self.select_app(self.tile_app_indices[index]))
                view.rootObject().move.connect(self.move_selection)
                view.rootObject().reorder.connect(self.toggle_reorder)
                layout.addWidget(view, 0, Qt.AlignmentFlag.AlignTop)
                self.quick_ribbon = view
            except (ImportError, RuntimeError) as exc:
                if view is not None:
                    view.deleteLater()
                print(f"Qt Quick carousel unavailable: {exc}", flush=True)
        if self.quick_ribbon is None:
            self._build_widget_ribbon(layout)
        layout.addStretch(1)
        self.hint = QLabel()
        self.hint.setObjectName("hint")
        footer = QHBoxLayout()
        footer.addWidget(self.hint)
        footer.addStretch(1)
        self.identity_title = QLabel()
        self.identity_title.setObjectName("identityTitle")
        self.identity_detail = QLabel()
        self.identity_detail.setObjectName("identityDetail")
        self.controller_identity = QLabel("Mando Xbox desconectado")
        self.controller_identity.setObjectName("identityController")
        identity = QVBoxLayout()
        identity.setSpacing(2)
        self.battery_indicator = BatteryIndicator()
        self.battery_indicator.hide()
        controller_row = QHBoxLayout()
        controller_row.setSpacing(6)
        controller_row.addWidget(self.controller_identity)
        controller_row.addWidget(self.battery_indicator)
        controller_row.addStretch(1)
        identity.addLayout(controller_row)
        identity.addWidget(self.identity_title)
        identity.addWidget(self.identity_detail)
        self.storage_status = storage_status if storage_status is not None else StorageStatus()
        footer.addWidget(self.storage_status)
        footer.addSpacing(32)
        footer.addLayout(identity)
        layout.addLayout(footer)
        self._update_selected()

    def _build_widget_ribbon(self, layout):
        self.scroll = CarouselScrollArea()
        self.scroll.setObjectName("appRibbon")
        self.scroll.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.scroll.horizontalMove.connect(self.move_selection)
        self.scroll.reorderRequested.connect(self.toggle_reorder)
        self.scroll.dragFinished.connect(self.select_dragged_item)
        self.scroll.tileClicked.connect(self.select_app)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setWidgetResizable(False)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setAutoFillBackground(False)
        self.scroll.viewport().setObjectName("ribbonViewport")
        self.scroll.viewport().setAutoFillBackground(False)
        self.ribbon = QWidget()
        self.ribbon.setObjectName("appRibbonContent")
        self.scroll.watch_tile(self.ribbon)
        self.ribbon.setAutoFillBackground(False)
        self.ribbon_layout = QHBoxLayout(self.ribbon)
        self.ribbon_layout.setSpacing(18)
        self.ribbon_layout.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom)
        for app_index in self.ordered_indices:
            icon, name, desc, _ = APP_ITEMS[app_index]
            tile = CarouselTile(icon, name, desc)
            tile.setProperty("appIndex", app_index)
            self.scroll.watch_tile(tile)
            self.tiles.append(tile)
            self.ribbon_layout.addWidget(tile, 0, Qt.AlignmentFlag.AlignBottom)
        self.end_spacer = QWidget()
        self.end_spacer.setFixedWidth(0)
        self.ribbon_layout.addWidget(self.end_spacer)
        self.scroll.setWidget(self.ribbon)
        # setWidget() enables autofill on its child; disable it afterwards.
        for layer in (self.scroll, self.scroll.viewport(), self.ribbon):
            layer.setAutoFillBackground(False)
            layer.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, False)
            layer.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.scroll.setStyleSheet(
            "QScrollArea#appRibbon, QWidget#ribbonViewport, QWidget#appRibbonContent "
            "{ background: transparent; border: 0px; }")
        layout.addWidget(self.scroll, 0, Qt.AlignmentFlag.AlignTop)
        self.animation = QPropertyAnimation(self.scroll.horizontalScrollBar(), b"value", self)
        self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.size_animation = QVariantAnimation(self)
        self.size_animation.setDuration(240)
        self.size_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.size_animation.valueChanged.connect(self._apply_animated_tile_sizes)
        self.scroll.dragStarted.connect(self.animation.stop)
        self.scroll.dragStarted.connect(self.size_animation.stop)
        self._size_animation_starts: list[tuple[int, int]] = []

    @staticmethod
    def _order_path() -> Path:
        return Path.home() / ".config" / "media-center-ui" / "carousel-order.json"

    @classmethod
    def _load_order(cls, catalog: list[dict]) -> list[int]:
        try:
            revision = _tile_revision(cls._order_path())
        except OSError:
            revision = None
        return cls._parse_order(catalog, revision)

    @staticmethod
    def _parse_order(catalog: list[dict], revision: bytes | None) -> list[int]:
        default_order = list(range(len(catalog)))
        if revision is None:
            return default_order
        try:
            data = json.loads(revision.decode("utf-8"))
        except (ValueError, RecursionError):
            return default_order
        if not isinstance(data, dict):
            return default_order
        version = data.get("version", 1)
        order = data.get("order")
        if type(version) is not int or version not in (1, 2) or not isinstance(order, list):
            return default_order

        key = "name" if version == 1 else "id"
        remaining = defaultdict(deque)
        for index, item in enumerate(catalog):
            remaining[item[key]].append(index)
        indices = []
        for value in order:
            if isinstance(value, str) and remaining.get(value):
                indices.append(remaining[value].popleft())
        ordered = set(indices)
        return indices + [index for index in default_order if index not in ordered]

    @classmethod
    def _write_order(cls, ids: list[str]) -> bytes:
        return _save_json(cls._order_path(), {"version": 2, "order": ids})

    def _save_order(self) -> None:
        ids = [self.catalog[index]["id"] for index in self.tile_app_indices]
        with _tile_write_lock():
            _check_tile_revision(self._order_path(), self.order_revision)
            self.order_revision = self._write_order(ids)

    def _update_selected(self, animate_sizes: bool = False) -> None:
        app_index = self.tile_app_indices[self.selected]
        _, name, desc, _ = APP_ITEMS[app_index]
        self.detail_title.setText(name)
        self.detail_text.setText(desc)
        if self.quick_ribbon is None:
            for index, tile in enumerate(self.tiles):
                focused = index == self.selected
                tile.setProperty("focused", focused)
                tile.setProperty("hero", focused)
                tile.set_reorder_highlight(focused and self.reordering)
                tile.style().unpolish(tile)
                tile.style().polish(tile)
                tile.update()
        self.hint.setText(
            "◀ ▶ / CAMBIAR POSICIÓN   ·   X / E / TERMINAR   ·   B / GUARDAR"
            if self.reordering else
            "◀ ▶ / MOVER LA CINTA   ·   A / ABRIR   ·   X / E / REORDENAR   ·   B / INICIO"
        )
        self._sync_quick_ribbon()
        if self.quick_ribbon is None:
            if animate_sizes:
                self._animate_tile_sizes()
            else:
                self._size_tiles()

    def move_selection(self, amount: int) -> None:
        if not amount:
            return
        target = self.selected + amount
        if target < 0 or target >= len(self.tile_app_indices):
            return
        if self.reordering:
            previous = self.selected
            self._move_selected_tile(target)
            try:
                self._save_order()
            except OSError as error:
                self._move_selected_tile(previous)
                if isinstance(error, TileRevisionConflict):
                    message = "El orden cambió en otra sesión. Reinicia la interfaz para cargarlo."
                else:
                    message = f"No se pudo guardar el orden: {error}"
                self.window().show_runtime_notice(message)
        else:
            self.selected = target
        self._update_selected(animate_sizes=True)
        if self.quick_ribbon is None:
            self._scroll_to_selected(True)

    def select_dragged_item(self, scroll_value: int) -> None:
        stride = max(1, round(STANDARD_TILE_SIZE[0] * self.scale) + self.ribbon_layout.spacing())
        target = max(0, min(len(self.tiles) - 1, round(scroll_value / stride)))
        self.selected = target
        self._update_selected(animate_sizes=True)
        self._scroll_to_selected(True)

    def _move_selected_tile(self, target: int) -> None:
        app_index = self.tile_app_indices.pop(self.selected)
        self.tile_app_indices.insert(target, app_index)
        if self.quick_ribbon is None:
            tile = self.tiles.pop(self.selected)
            self.tiles.insert(target, tile)
            self.ribbon_layout.removeWidget(self.end_spacer)
            for existing in self.tiles:
                self.ribbon_layout.removeWidget(existing)
            for position, existing in enumerate(self.tiles):
                self.ribbon_layout.insertWidget(position, existing, 0, Qt.AlignmentFlag.AlignBottom)
            self.ribbon_layout.addWidget(self.end_spacer)
        self.selected = target

    def _sync_quick_ribbon(self):
        if self.quick_ribbon is None:
            return
        root = self.quick_ribbon.rootObject()
        cards = [{"icon": APP_ITEMS[i][0], "appIndex": i, "name": APP_ITEMS[i][1],
                  "description": APP_ITEMS[i][2]} for i in self.tile_app_indices]
        accent = accent_color()
        if getattr(self, "_quick_cards", None) != cards or getattr(self, "_quick_accent", None) != accent:
            root.setProperty("cards", cards)
            root.setProperty("iconRevision", root.property("iconRevision") + 1)
            root.setProperty("accent", QColor(accent))
            root.setProperty("activeFill", accent_tint("#344968", accent))
            self._quick_cards, self._quick_accent = cards, accent
        root.setProperty("selected", self.selected)
        root.setProperty("reordering", self.reordering)
        root.setProperty("scaleFactor", self.scale)

    def toggle_reorder(self) -> None:
        self.reordering = not self.reordering
        self._update_selected(animate_sizes=True)

    def select_app(self, app_index: int) -> None:
        target = self.tile_app_indices.index(app_index)
        if target == self.selected:
            if self.reordering:
                self.toggle_reorder()
            else:
                if self.quick_ribbon is None:
                    self._size_tiles()
                self.activate_selected()
            return
        self.selected = target
        self._update_selected()
        if self.quick_ribbon is None:
            self._scroll_to_selected(True)

    def _scroll_to_selected(self, animate: bool) -> None:
        if not self.tiles:
            return
        px = lambda value: max(1, round(value * self.scale))
        right_margin = self.ribbon_layout.contentsMargins().right()
        viewport_width = self.scroll.viewport().width()
        self.end_spacer.setFixedWidth(max(0, viewport_width - px(SELECTED_TILE_SIZE[0]) - right_margin))
        self._sync_ribbon_geometry()
        stride = round(STANDARD_TILE_SIZE[0] * self.scale) + self.ribbon_layout.spacing()
        target = self.selected * stride
        bar = self.scroll.horizontalScrollBar()
        target = max(0, min(bar.maximum(), target))
        self.animation.stop()
        if animate and bar.value() != target:
            self.animation.setDuration(240)
            self.animation.setStartValue(bar.value())
            self.animation.setEndValue(target)
            self.animation.start()
        else:
            bar.setValue(target)

    def activate_selected(self) -> None:
        if self.reordering:
            self.toggle_reorder()
            return
        self.activateItem.emit(self.tile_app_indices[self.selected])

    def set_scale(self, scale: float, layout_config: dict | None = None) -> None:
        self.scale = max(0.75, min(2.0, scale))
        px = lambda value: max(1, round(value * self.scale))
        layout_config = layout_config or {}
        self.header_widget.setFixedHeight(px(max(174, layout_config.get("header_height", 114))))
        for button in (self.settings, self.close_ui, self.logout, self.sleep_screen, self.reboot, self.poweroff):
            button.setFixedSize(px(60), px(54))
        self.header_dropdown.layout().setSpacing(px(6))
        self.clock.setFixedHeight(px(54))
        margins = layout_config.get("margins", {})
        self.outer_layout.setContentsMargins(*(px(margins.get(k, v)) for k, v in zip(("left", "top", "right", "bottom"), (64, 44, 64, 34))))
        self.outer_layout.setSpacing(px(layout_config.get("outer_spacing", 26)))
        if self.quick_ribbon is not None:
            self.quick_ribbon.setFixedHeight(px(330))
            self._sync_quick_ribbon()
            return
        self.ribbon_layout.setSpacing(px(18))
        side_margin = px(12)
        self.ribbon_layout.setContentsMargins(side_margin, side_margin, side_margin, side_margin)
        self.end_spacer.setFixedWidth(max(0, self.scroll.viewport().width() - px(STANDARD_TILE_SIZE[0]) - side_margin))
        self._size_tiles()
        self._sync_ribbon_geometry()
        self.scroll.setFixedHeight(px(330))
        QTimer.singleShot(0, self, lambda: self._scroll_to_selected(False))

    def selected_tile_size(self):
        if self.reordering:
            return tuple(round(value * 0.9) for value in SELECTED_TILE_SIZE)
        return SELECTED_TILE_SIZE

    def _size_tiles(self) -> None:
        px = lambda value: max(1, round(value * self.scale))
        for index, tile in enumerate(self.tiles):
            selected = index == self.selected
            width, height = self.selected_tile_size() if selected else STANDARD_TILE_SIZE
            tile.setFixedSize(px(width), px(height))
            tile.set_responsive_scale(self.scale)
        if hasattr(self, "ribbon"):
            self._sync_ribbon_geometry()

    def _sync_ribbon_geometry(self) -> None:
        px = lambda value: max(1, round(value * self.scale))
        hint = self.ribbon_layout.sizeHint()
        fixed_height = px(SELECTED_TILE_SIZE[1] + 24)
        if self.ribbon.width() != hint.width() or self.ribbon.height() != fixed_height:
            self.ribbon.setFixedSize(hint.width(), fixed_height)

    def _animate_tile_sizes(self) -> None:
        self.size_animation.stop()
        self._size_animation_starts = [(tile.width(), tile.height()) for tile in self.tiles]
        self.size_animation.setStartValue(0.0)
        self.size_animation.setEndValue(1.0)
        self.size_animation.start()

    def _apply_animated_tile_sizes(self, progress: float) -> None:
        px = lambda value: max(1, round(value * self.scale))
        for index, tile in enumerate(self.tiles):
            target_w, target_h = self.selected_tile_size() if index == self.selected else STANDARD_TILE_SIZE
            start_w, start_h = self._size_animation_starts[index]
            width = round(start_w + (px(target_w) - start_w) * progress)
            height = round(start_h + (px(target_h) - start_h) * progress)
            if tile.width() != width or tile.height() != height:
                tile.setFixedSize(width, height)
        self._sync_ribbon_geometry()


class FileExplorerDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Elegir ejecutable")
        self.current = Path.home()
        self.layout = QVBoxLayout(self)
        self.path_label = QLabel()
        self.list = QListWidget()
        self.list.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.layout.addWidget(self.path_label)
        self.layout.addWidget(self.list, 1)
        row = QHBoxLayout()
        for text, callback in (("Abrir", self.open_selected), ("Elegir archivo", self.choose_selected), ("Cancelar", self.reject)):
            button = QPushButton(text); button.clicked.connect(callback); row.addWidget(button)
        self.layout.addLayout(row)
        self.list.itemActivated.connect(lambda _item: self.open_selected())
        self.refresh()
        self.showFullScreen()

    def refresh(self):
        self.path_label.setText(str(self.current)); self.list.clear()
        try:
            entries = sorted(self.current.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))
        except OSError:
            entries = []
        if self.current.parent != self.current: self.list.addItem("📁 ..")
        for path in entries:
            if path.name.startswith("."): continue
            self.list.addItem(("📁 " if path.is_dir() else "▸ ") + path.name)
        self.list.setCurrentRow(0)

    def selected_path(self):
        item = self.list.currentItem()
        if not item: return None
        name = item.text()[2:]
        return self.current.parent if name == ".." else self.current / name

    def open_selected(self):
        path = self.selected_path()
        if path and path.is_dir(): self.current = path; self.refresh()
        elif path: self.accept()

    def choose_selected(self):
        path = self.selected_path()
        if path and path.is_file(): self.accept()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter): self.open_selected()
        elif event.key() == Qt.Key.Key_Backspace:
            self.current = self.current.parent; self.refresh()
        elif event.key() == Qt.Key.Key_Escape: self.reject()
        else: super().keyPressEvent(event)


class TileManagerDialog(QDialog):
    def __init__(self, items, parent=None):
        super().__init__(parent)
        self.items = [dict(x) for x in items]
        self.setWindowTitle("Gestionar tiles")
        self.setStyleSheet(parent.styleSheet())
        self.setWindowModality(Qt.WindowModality.WindowModal)
        layout = QVBoxLayout(self); self.list = QListWidget(); self.list.setFocusPolicy(Qt.FocusPolicy.StrongFocus); layout.addWidget(self.list,1)
        from PySide6.QtWidgets import QCheckBox
        self.background_check = QCheckBox("Mantener Media Center de fondo")
        layout.addWidget(self.background_check)
        self.list.currentRowChanged.connect(self._select_background)
        self.background_check.toggled.connect(self._save_background)
        row = QHBoxLayout(); layout.addLayout(row)
        for text, method in (("Añadir", self.add_tile), ("Editar", self.edit_tile), ("Eliminar", self.delete_tile), ("Guardar", self.accept), ("Cancelar", self.reject)):
            b=QPushButton(text); b.clicked.connect(method); row.addWidget(b)
        self.refresh(); self.showFullScreen()

    def _select_background(self, index):
        self.background_check.blockSignals(True)
        self.background_check.setEnabled(0 <= index < len(self.items))
        item = self.items[index] if 0 <= index < len(self.items) else {}
        self.background_check.setChecked(item.get("background", item.get("value") == "moonlight"))
        self.background_check.blockSignals(False)

    def _save_background(self, checked):
        index = self.list.currentRow()
        if 0 <= index < len(self.items):
            self.items[index]["background"] = checked

    def refresh(self):
        self.list.clear()
        for t in self.items: self.list.addItem(f"{t['icon']}  {t['name']}  ·  {t['type']}")
        if self.items: self.list.setCurrentRow(min(self.list.currentRow(),len(self.items)-1))

    def make_tile(self, existing=None):
        from PySide6.QtWidgets import QInputDialog
        old=existing or {}; name,ok=QInputDialog.getText(self,"Tile","Nombre:",text=old.get("name",""));
        if not ok or not name.strip(): return None
        desc,ok=QInputDialog.getText(self,"Tile","Descripción:",text=old.get("description",""));
        if not ok:return None
        icon,ok=QInputDialog.getText(self,"Tile","Icono o símbolo:",text=old.get("icon","▣"));
        if not ok:return None
        choices=["Comando", "Ejecutable"]
        kind,ok=QInputDialog.getItem(self,"Acción","Definir apertura:",choices,0,False)
        if not ok:return None
        value=old.get("value","")
        if kind=="Ejecutable":
            explorer=FileExplorerDialog(self)
            if explorer.exec()!=QDialog.DialogCode.Accepted:return None
            p=explorer.selected_path()
            if not p or not p.is_file(): return None
            value=str(p); typ="executable"
        else:
            value,ok=QInputDialog.getText(self,"Comando","Comando y argumentos:",text=value)
            if not ok or not value.strip():return None
            typ="command"
        return {"id":old.get("id",f"custom-{__import__('uuid').uuid4().hex}"),"name":name.strip(),"description":desc.strip(),"icon":icon.strip(),"type":typ,"value":value.strip(), "background":old.get("background", False)}

    def add_tile(self):
        item=self.make_tile()
        if item:self.items.append(item); self.refresh()
    def edit_tile(self):
        i=self.list.currentRow()
        if i>=0:
            item=self.make_tile(self.items[i])
            if item:self.items[i]=item; self.refresh()
    def delete_tile(self):
        i=self.list.currentRow()
        if i>=0:self.items.pop(i); self.refresh()

    def move_focus(self, dx, dy):
        i=self.list.currentRow()
        if dx or dy:self.list.setCurrentRow(max(0,min(self.list.count()-1,i+(1 if (dx>0 or dy>0) else -1))))
    def activate_focused(self): self.edit_tile()
    def keyPressEvent(self,event):
        if event.key() in (Qt.Key.Key_Return,Qt.Key.Key_Enter):self.edit_tile()
        elif event.key()==Qt.Key.Key_Escape:self.reject()
        else:super().keyPressEvent(event)


class ThemeOptionsDialog(QDialog):
    THEMES = (
        ("classic", "Classic", "La interfaz de inicio actual"),
        ("carousel", "Carrusel", "Navegación por una cinta horizontal"),
    )

    def __init__(self, parent: "MainWindow"):
        super().__init__(parent)
        self.setWindowTitle("Opciones · Temas")
        self.setObjectName("root")
        self.setWindowFlags(Qt.WindowType.Widget)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAutoFillBackground(False)
        self.base_stylesheet = parent._base_stylesheet + themed_stylesheet("""
            QToolButton#backButton, QToolButton#settingsButton { color: #eef1f7; background: rgba(57,68,84,163); border: 2px solid #30394a; border-radius: 14px; padding: 8px 14px; font-size: 20px; }
            QToolButton#backButton:focus, QToolButton#settingsButton[focused="true"] { border: 3px solid #91adff; background: #252f43; }
            QLabel#themeStatus { color: #aab5c7; font-size: 16px; }
            QLabel#accentChannel { color: #eef2fa; background: transparent; font-size: 18px; }
        """)
        self.setStyleSheet(self.base_stylesheet)
        self.scale = parent._scale or 1.0
        self._applied_scale = None
        self.layout_config = parent.layout_config
        self.outer_layout = QVBoxLayout(self)
        self.outer_layout.setContentsMargins(*(max(1, round(v * self.scale)) for v in (64, 44, 64, 34)))
        self.outer_layout.setSpacing(max(1, round(26 * self.scale)))
        stored = QSettings("MediaCenter", "MediaCenterUI").value("theme", "classic")
        self.theme_index = next((i for i, theme in enumerate(self.THEMES) if theme[0] == stored), 0)
        self.options_index = 0
        self._build()
        self._apply_scale(self.scale)

    def _build(self) -> None:
        self.pages = QStackedWidget()
        self.outer_layout.addWidget(self.pages)

        self.options_page = QWidget()
        options_layout = QVBoxLayout(self.options_page)
        options_layout.setContentsMargins(0, 0, 0, 0)
        options_layout.setSpacing(0)
        options_header = QHBoxLayout()
        brand = QLabel("MEDIA  /  OPCIONES")
        brand.setObjectName("eyebrow")
        self.options_clock = QLabel()
        self.options_clock.setObjectName("clock")
        options_header.addWidget(brand)
        options_header.addStretch(1)
        options_header.addWidget(self.options_clock)
        self.options_header_widget = header_container(options_header, 114)
        options_layout.addWidget(self.options_header_widget)
        heading = QVBoxLayout()
        heading.setSpacing(5)
        title = QLabel("Opciones")
        title.setObjectName("title")
        subtitle = QLabel("Personaliza la apariencia del centro multimedia")
        subtitle.setObjectName("subtitle")
        heading.addWidget(title)
        heading.addWidget(subtitle)
        options_layout.addLayout(heading)
        self.themes_option = MediaCard("◈", "Interfaz", "Temas y color de acento")
        self.controller_option = MediaCard("⌁", "Mando XBOX", "Resincronizar o cambiar mando")
        self.storage_option = MediaCard("▣", "Discos", "Configura el indicador de espacio")
        self.mapping_option = MediaCard("✥", "Mapeo", "Consultar controles de escritorio")
        self.volume_option = MediaCard("▣", "Volumen de automontaje", "Configura el montaje automático")
        self.volume_option.clicked.connect(lambda: self.activate_option(4))
        self.language_option = MediaCard("◎", "Idioma", "Selecciona el idioma de la interfaz")
        self.language_option.clicked.connect(lambda: self.activate_option(5))
        self.about_option = MediaCard("?", "Acerca de", "Información de Whale Media GUI")
        self.about_option.clicked.connect(lambda: self.activate_option(6))
        if os.environ.get(X11_FAILSAFE_ENV) == "1":
            self.failsafe_option = MediaCard("↻", "Volver a Whale", "Volver al modo original")
        else:
            self.failsafe_option = MediaCard("↻", "Modo seguro X11", "Forzar el modo X11-Fallback")
        self.failsafe_option.clicked.connect(lambda: self.activate_option(7))
        self.screen_sleep_option = MediaCard("☽", "Pantalla", "Apagado automático de pantalla")
        self.screen_sleep_option.clicked.connect(lambda: self.activate_option(8))
        self.keyboard_option = MediaCard("⌨", "Teclado", "Comportamiento del teclado en pantalla")
        self.keyboard_option.clicked.connect(lambda: self.activate_option(9))
        self.option_tiles = [self.themes_option, self.controller_option, self.storage_option, self.mapping_option,
                             self.volume_option, self.language_option, self.about_option, self.failsafe_option,
                             self.screen_sleep_option, self.keyboard_option]
        self.mapping_option.clicked.connect(lambda: self.activate_option(3))
        self.themes_option.clicked.connect(lambda: self.activate_option(0))
        self.controller_option.clicked.connect(lambda: self.activate_option(1))
        self.storage_option.clicked.connect(lambda: self.activate_option(2))
        options_row = QGridLayout()
        options_row.setSpacing(18)
        for i, tile in enumerate(self.option_tiles):
            options_row.addWidget(tile, i // 4, i % 4)
        options_row.setColumnStretch(4, 1)
        options_layout.addLayout(options_row)
        self._focus_option()
        self.controller_status = QLabel("Mando Xbox: listo para resincronizar")
        self.controller_status.setObjectName("themeStatus")
        options_layout.addWidget(self.controller_status)
        options_layout.addStretch(1)
        options_hint = QLabel("◀ ▶ / ELEGIR   ·   A / ABRIR   ·   B / VOLVER")
        options_hint.setObjectName("hint")
        options_layout.addWidget(options_hint)
        self.pages.addWidget(self.options_page)

        self.theme_page = QWidget()
        theme_layout = QVBoxLayout(self.theme_page)
        theme_layout.setContentsMargins(0, 0, 0, 0)
        theme_layout.setSpacing(22)
        theme_header = QHBoxLayout()
        theme_brand = QLabel("MEDIA  /  OPCIONES  /  TEMAS")
        theme_brand.setObjectName("eyebrow")
        self.theme_clock = QLabel()
        self.theme_clock.setObjectName("clock")
        theme_header.addWidget(theme_brand)
        theme_header.addStretch(1)
        theme_header.addWidget(self.theme_clock)
        self.theme_header_widget = header_container(theme_header, 114)
        theme_layout.addWidget(self.theme_header_widget)
        theme_heading = QVBoxLayout()
        theme_heading.setSpacing(5)
        theme_title = QLabel("Temas")
        theme_title.setObjectName("title")
        self.theme_description = QLabel()
        self.theme_description.setObjectName("subtitle")
        theme_heading.addWidget(theme_title)
        theme_heading.addWidget(self.theme_description)
        theme_layout.addLayout(theme_heading)

        self.theme_list = QListWidget()
        self.theme_list.setObjectName("themeList")
        self.theme_list.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        for theme_id, name, description in self.THEMES:
            self.theme_list.addItem(f"{name}     ·     {description}")
        self.theme_list.setCurrentRow(self.theme_index)
        self.theme_list.currentRowChanged.connect(self._set_theme_index)
        self.theme_list.itemClicked.connect(lambda item: self.activate_focused())
        theme_layout.addWidget(self.theme_list, 1)
        self.theme_status = QLabel("↑ ↓ / ELEGIR TEMA   ·   A / APLICAR   ·   B / VOLVER")
        self.theme_status.setObjectName("themeStatus")
        theme_layout.addWidget(self.theme_status)
        self.pages.addWidget(self.theme_page)
        self.language_page = QWidget()
        language_layout = QVBoxLayout(self.language_page)
        language_layout.setContentsMargins(0, 0, 0, 0)
        language_title = QLabel("Idioma")
        language_title.setObjectName("title")
        language_layout.addWidget(language_title)
        language_layout.addWidget(QLabel("Selecciona el idioma de la interfaz"))
        self.language_list = QListWidget()
        self.language_list.addItems(["Español", "Inglés"])
        language = QSettings("MediaCenter", "MediaCenterUI").value("language", "es")
        self.language_list.setCurrentRow(1 if language == "en" else 0)
        self.language_list.itemClicked.connect(lambda _: self.apply_language())
        language_layout.addWidget(self.language_list, 1)
        self.pages.addWidget(self.language_page)
        self.screen_sleep_page = QWidget()
        screen_sleep_layout = QVBoxLayout(self.screen_sleep_page)
        screen_sleep_layout.setContentsMargins(0, 0, 0, 0)
        screen_sleep_title = QLabel("Pantalla")
        screen_sleep_title.setObjectName("title")
        screen_sleep_layout.addWidget(screen_sleep_title)
        screen_sleep_layout.addWidget(QLabel("Elige cada cuánto tiempo apagar la pantalla"))
        self.screen_sleep_list = QListWidget()
        self.screen_sleep_list.addItems([label for _, label in SCREEN_SLEEP_OPTIONS])
        stored_sleep = normalize_screen_sleep_minutes(
            QSettings("MediaCenter", "MediaCenterUI").value("screen/sleep_minutes", 0)
        )
        sleep_row = next((i for i, (m, _) in enumerate(SCREEN_SLEEP_OPTIONS) if m == stored_sleep), 0)
        self.screen_sleep_list.setCurrentRow(sleep_row)
        self.screen_sleep_list.itemClicked.connect(lambda _: self.apply_screen_sleep())
        screen_sleep_layout.addWidget(self.screen_sleep_list, 1)
        self.screen_drm_reset_check = QCheckBox("Recuperación DRM (HDMI 2.0) al despertar")
        self.screen_drm_reset_check.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.screen_drm_reset_check.setChecked(
            QSettings("MediaCenter", "MediaCenterUI").value("screen/drm_wake_reset", True, type=bool)
        )
        self.screen_drm_reset_check.clicked.connect(self.toggle_screen_drm_reset)
        screen_sleep_layout.addWidget(self.screen_drm_reset_check, 0, Qt.AlignmentFlag.AlignLeft)
        self._screen_sleep_focus_drm = False
        self.pages.addWidget(self.screen_sleep_page)
        self.keyboard_page = QWidget()
        keyboard_layout = QVBoxLayout(self.keyboard_page)
        keyboard_layout.setContentsMargins(0, 0, 0, 0)
        keyboard_layout.setSpacing(14)
        keyboard_title = QLabel("Teclado")
        keyboard_title.setObjectName("title")
        keyboard_layout.addWidget(keyboard_title)
        keyboard_layout.addWidget(QLabel("Configura el comportamiento del teclado en pantalla"))
        self.keyboard_close_on_accept_check = QCheckBox("Cerrar el teclado automáticamente al pulsar Aceptar")
        self.keyboard_close_on_accept_check.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.keyboard_close_on_accept_check.setChecked(
            QSettings("MediaCenter", "MediaCenterUI").value("keyboard/close_on_accept", False, type=bool)
        )
        self.keyboard_close_on_accept_check.clicked.connect(self.toggle_keyboard_close_on_accept)
        keyboard_layout.addWidget(self.keyboard_close_on_accept_check, 0, Qt.AlignmentFlag.AlignLeft)
        keyboard_layout.addStretch(1)
        self.pages.addWidget(self.keyboard_page)
        self.interface_page = QWidget()
        interface_layout = QVBoxLayout(self.interface_page)
        interface_layout.setContentsMargins(0, 0, 0, 0)
        interface_header = QHBoxLayout()
        interface_path = QLabel("MEDIA  /  OPCIONES  /  INTERFAZ")
        interface_path.setObjectName("eyebrow")
        interface_header.addWidget(interface_path)
        interface_header.addStretch(1)
        self.interface_clock = QLabel()
        self.interface_clock.setObjectName("clock")
        interface_header.addWidget(self.interface_clock)
        self.interface_header = header_container(interface_header, 114)
        interface_layout.addWidget(self.interface_header)
        interface_title = QLabel("Interfaz")
        interface_title.setObjectName("title")
        interface_layout.addWidget(interface_title)
        self.interface_index = 0
        self.interface_tiles = [MediaCard("◈", "Temas", "Selecciona el tema de la interfaz"),
                                MediaCard("◉", "Color de acento", "Personaliza el color de la interfaz"),
                                MediaCard("◉", "Fondo", "Personaliza el fondo de la interfaz")]
        interface_row = QHBoxLayout()
        interface_row.setSpacing(18)
        for index, tile in enumerate(self.interface_tiles):
            tile.clicked.connect(lambda checked=False, i=index: self.open_interface_choice(i))
            interface_row.addWidget(tile)
        interface_row.addStretch(1)
        interface_layout.addLayout(interface_row)
        self.graphics_check = QCheckBox("Aceleración por hardware")
        self.graphics_check.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.graphics_check.setChecked(requested())
        self.graphics_check.clicked.connect(self.toggle_graphics)
        interface_layout.addWidget(self.graphics_check, 0, Qt.AlignmentFlag.AlignLeft)
        self.quick_check = QCheckBox("Carrusel Qt Quick experimental")
        self.quick_check.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.quick_check.setChecked(QSettings("MediaCenter", "MediaCenterUI").value("carousel/quick", False, type=bool))
        self.quick_check.clicked.connect(self.toggle_quick_carousel)
        interface_layout.addWidget(self.quick_check, 0, Qt.AlignmentFlag.AlignLeft)
        self.kiosk_overlay_check = QCheckBox("Menú flotante y teclado en pantalla en WebKit/Cog")
        self.kiosk_overlay_check.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.kiosk_overlay_check.setChecked(
            QSettings("MediaCenter", "MediaCenterUI").value("kiosk/overlay_controls", True, type=bool)
        )
        self.kiosk_overlay_check.clicked.connect(self.toggle_kiosk_overlay_controls)
        interface_layout.addWidget(self.kiosk_overlay_check, 0, Qt.AlignmentFlag.AlignLeft)
        self.graphics_status = QLabel(QApplication.instance().property("renderer") or "CPU")
        self.graphics_status.setObjectName("subtitle")
        interface_layout.addWidget(self.graphics_status)
        self.graphics_hint = QLabel("Los cambios se aplicarán al reiniciar Whale.")
        self.graphics_hint.setObjectName("hint")
        interface_layout.addWidget(self.graphics_hint)
        self.interface_column = 0
        interface_layout.addStretch(1)
        self._focus_interface()
        self.pages.addWidget(self.interface_page)
        self.color_page = QWidget()
        color_layout = QVBoxLayout(self.color_page)
        color_layout.setContentsMargins(0, 0, 0, 0)
        color_header = QHBoxLayout()
        color_path = QLabel("MEDIA  /  OPCIONES  /  INTERFAZ  /  COLOR DE ACENTO")
        color_path.setObjectName("eyebrow")
        color_header.addWidget(color_path)
        color_header.addStretch(1)
        self.color_clock = QLabel()
        self.color_clock.setObjectName("clock")
        color_header.addWidget(self.color_clock)
        self.color_header = header_container(color_header, 114)
        color_layout.addWidget(self.color_header)
        color_title = QLabel("Color de acento")
        color_title.setObjectName("title")
        color_layout.addWidget(color_title)
        color_body = QHBoxLayout()
        color_body.setSpacing(14)
        self.palette_frame = QFrame()
        self.palette_frame.setObjectName("accentPaletteFrame")
        self.palette_frame.setStyleSheet("QFrame#accentPaletteFrame { background: white; border: 0px; }")
        self.palette_grid = QGridLayout(self.palette_frame)
        self.palette_grid.setContentsMargins(3, 3, 3, 3)
        self.palette_grid.setSpacing(2)
        self.swatches = []
        from PySide6.QtGui import QColor
        self.color_columns = 24
        self.color_rows = 17
        hues = [195 + 15 * col for col in range(self.color_columns)]
        self.swatch_colors = [QColor.fromHsv(0, 0, round(255 * (23 - col) / 23)).name()
                              for col in range(self.color_columns)]
        self.swatch_colors.extend(
            QColor.fromHsv(hue % 360, round(255 * (1 - max(0, row - 7) / 9)),
                           round(55 + 200 * min(row, 7) / 7) if row <= 7 else 255).name()
            for row in range(self.color_rows - 1) for hue in hues)
        palette_block, palette_layout = self.make_color_block()
        palette_layout.addWidget(self.palette_frame)
        color_body.addWidget(palette_block, 0, Qt.AlignmentFlag.AlignTop)
        fields = QHBoxLayout()
        fields.setSpacing(8)
        hex_column = QVBoxLayout()
        rgb_column = QVBoxLayout()
        hex_column.setSpacing(4)
        rgb_column.setSpacing(4)
        def field_label(text):
            label = QLabel(text)
            label.setObjectName("accentChannel")
            return label
        self.hex_color = QLineEdit()
        self.hex_color.setPlaceholderText("#RRGGBB")
        self.hex_color.setFixedWidth(max(110, round(150 * self.scale)))
        hex_column.addWidget(field_label("HEX"))
        hex_column.addWidget(self.hex_color)
        hex_column.addStretch(1)
        rgb_column.addWidget(field_label("RGB"))
        self.rgb_colors = []
        for channel in ("R", "G", "B"):
            field = QLineEdit()
            field.setPlaceholderText(channel)
            field.setAccessibleName(channel)
            field.setValidator(QIntValidator(0, 255, field))
            field.setFixedWidth(max(55, round(78 * self.scale)))
            self.rgb_colors.append(field)
            channel_row = QHBoxLayout()
            channel_row.setSpacing(4)
            channel_row.addWidget(field_label(channel))
            channel_row.addWidget(field)
            rgb_column.addLayout(channel_row)
        rgb_column.addStretch(1)
        rgb_block, rgb_layout = self.make_color_block()
        rgb_layout.addLayout(rgb_column)
        hex_block, hex_layout = self.make_color_block()
        hex_layout.addLayout(hex_column)
        fields.addWidget(rgb_block, 0, Qt.AlignmentFlag.AlignTop)
        fields.addWidget(hex_block, 0, Qt.AlignmentFlag.AlignTop)
        fields.addStretch(1)
        color_side = QVBoxLayout()
        color_side.setSpacing(12)
        color_side.addLayout(fields)
        color_body.addLayout(color_side)
        color_body.addStretch(1)
        color_layout.addLayout(color_body)
        self.color_error = QLabel()
        color_layout.addWidget(self.color_error)
        self.hex_color.editingFinished.connect(self.sync_hex_color)
        self.hex_color.textEdited.connect(self.preview_hex_color)
        for field in self.rgb_colors:
            field.editingFinished.connect(self.sync_rgb_color)
            field.textEdited.connect(self.preview_rgb_color)
        for field in (self.hex_color, *self.rgb_colors):
            field.installEventFilter(self)
        self.color_apply = QPushButton("Aceptar")
        self.color_reset = QPushButton("Restablecer color original")
        self.color_apply.clicked.connect(self.apply_color)
        self.color_reset.clicked.connect(self.reset_color)
        self.color_back = QPushButton("Volver")
        self.color_back.clicked.connect(self.go_back)
        actions = QHBoxLayout()
        actions.setSpacing(10)
        for button in (self.color_apply, self.color_reset, self.color_back):
            actions.addWidget(button)
        actions.addStretch(1)
        actions_widget = QWidget()
        actions_widget.setLayout(actions)
        color_side.addStretch(1)
        color_side.addWidget(actions_widget)
        self.color_blocks = [palette_block, rgb_block, hex_block]
        for control in (self.color_apply, self.color_reset, self.color_back):
            control.installEventFilter(self)
        self.color_focus = 0
        self.last_palette_row = 0
        self.palette_selected = -1
        self.color_block = 0
        self.color_editing = False
        self.color_snapshot = ""
        self._focus_color_block()
        self.set_color_fields(accent_color())
        color_hint = QLabel("◀ ▶ ▲ ▼ / ELEGIR BLOQUE    ·    A / ENTRAR O FIJAR    ·    B / VOLVER")
        color_hint.setObjectName("hint")
        color_layout.addWidget(color_hint)
        color_layout.addStretch(1)
        self.pages.addWidget(self.color_page)
        self.about_page = None
        self.build_storage_page()
        self.build_mapping_page()
        self.clock_timer = QTimer(self)
        self.clock_timer.timeout.connect(self._update_clocks)
        self.clock_timer.start(1000)
        self._update_clocks()
        self._update_theme_description()
        self.pages.setCurrentWidget(self.options_page)

    def _build_about_page(self) -> None:
        self.about_page = QWidget()
        self.about_page.setStyleSheet("QLabel { color: #ffffff; background: transparent; }")
        about_layout = QVBoxLayout(self.about_page)
        about_header = QHBoxLayout()
        about_header.addStretch(1)
        about_close = self.about_close = QPushButton("×")
        about_close.setStyleSheet("QPushButton { color: white; background: #394454; border: 2px solid #536176; border-radius: 12px; } "
                                 "QPushButton:focus { border: 3px solid #91adff; background: #303e54; }")
        about_close.setToolTip("Cerrar")
        size = round(48 * self.scale)
        about_close.setFixedSize(size, size)
        about_close.clicked.connect(self.go_back)
        about_header.addWidget(about_close)
        about_layout.addLayout(about_header)
        logo = QLabel()
        logo.setPixmap(QPixmap(str(Path(__file__).resolve().parents[1] / "assets/whale-logo.png")).scaled(
            180, 180, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        about_layout.addWidget(logo)
        about_title = QLabel("Whale Media GUI")
        about_title.setObjectName("title")
        about_layout.addWidget(about_title)
        for line in ("Versión: 0.0.13.2", "Creador: JVal-gh · Colaboración: Codex, Claude y Gemini/Antigravity", "Licencia: GPLv3",
                     "Dependencias: Python 3.11+, PySide6, evdev, XFCE, BlueZ, systemd"):
            about_layout.addWidget(QLabel(line))
        about_layout.addStretch(1)
        self.pages.addWidget(self.about_page)

    def _update_clocks(self) -> None:
        now = datetime.now()
        weekdays = ("LUN", "MAR", "MIÉ", "JUE", "VIE", "SÁB", "DOM")
        months = ("ENE", "FEB", "MAR", "ABR", "MAY", "JUN", "JUL", "AGO", "SEP", "OCT", "NOV", "DIC")
        value = f"{now:%H:%M}   ·   {weekdays[now.weekday()]} {now.day:02d} {months[now.month - 1]}"
        self.options_clock.setText(value)
        self.theme_clock.setText(value)
        self.color_clock.setText(value)
        self.interface_clock.setText(value)

    def build_storage_page(self) -> None:
        self.storage_page = QWidget()
        layout = QVBoxLayout(self.storage_page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(round(26 * self.scale))
        header = QHBoxLayout()
        brand = QLabel("MEDIA  /  OPCIONES  /  ALMACENAMIENTO")
        brand.setObjectName("eyebrow")
        header.addWidget(brand)
        header.addStretch(1)
        self.storage_header = header_container(header, round(114 * self.scale))
        layout.addWidget(self.storage_header)
        title = QLabel("Almacenamiento")
        title.setObjectName("title")
        detail = QLabel("Selecciona el punto de montaje que quieres mostrar")
        detail.setObjectName("subtitle")
        layout.addWidget(title)
        layout.addWidget(detail)
        self.mount_list = QListWidget()
        layout.addWidget(self.mount_list, 1)
        self.storage_visible = QCheckBox("Visible en menú")
        layout.addWidget(self.storage_visible)
        self.storage_save = QPushButton("Guardar")
        self.storage_save.clicked.connect(self.save_storage)
        layout.addWidget(self.storage_save, 0, Qt.AlignmentFlag.AlignLeft)
        self.pages.addWidget(self.storage_page)
        self.storage_focus = 0

    def build_mapping_page(self):
        self.mapping_page = QWidget()
        layout = QVBoxLayout(self.mapping_page)
        layout.setContentsMargins(0, 0, 0, 0)
        header = QHBoxLayout()
        brand = QLabel("MEDIA  /  OPCIONES  /  MAPEO")
        brand.setObjectName("eyebrow")
        header.addWidget(brand)
        header.addStretch(1)
        self.mapping_header = header_container(header, round(114 * self.scale))
        layout.addWidget(self.mapping_header)
        title = QLabel("Mapeo del mando")
        title.setObjectName("title")
        layout.addWidget(title)
        detail = QLabel("Controles de escritorio y aplicaciones externas")
        detail.setObjectName("subtitle")
        layout.addWidget(detail)
        self.mapping_list = QListWidget()
        self.mapping_list.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.mapping_list, 1)
        hint = QLabel("B / VOLVER")
        hint.setObjectName("hint")
        layout.addWidget(hint)
        self.pages.addWidget(self.mapping_page)
        self.background_page = BackgroundSettings(self.parent(), self.parent().background_surface)
        self.pages.addWidget(self.background_page)
        enable_page_fades(self.pages)

    def open_mapping(self):
        self.mapping_list.clear()
        for entry in load_mapping():
            self.mapping_list.addItem(f'{entry["control"]}   ·   {entry["description"]}')
        self.pages.setCurrentWidget(self.mapping_page)

    def open_storage(self) -> None:
        paths = set()
        def decode(value):
            return re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), value)
        try:
            for line in Path("/proc/self/mountinfo").read_text().splitlines():
                fields = line.split()
                separator = fields.index("-")
                filesystem = fields[separator + 1]
                if filesystem not in {"proc", "sysfs", "devtmpfs", "devpts", "tmpfs",
                                      "cgroup", "cgroup2", "securityfs", "debugfs",
                                      "tracefs", "pstore", "mqueue", "hugetlbfs",
                                      "fusectl", "configfs", "autofs", "binfmt_misc"}:
                    paths.add(decode(fields[4]))
        except (OSError, ValueError, IndexError):
            pass
        try:
            for line in Path("/etc/fstab").read_text().splitlines():
                fields = line.split()
                if len(fields) >= 3 and not line.lstrip().startswith("#") and fields[1].startswith("/"):
                    paths.add(decode(fields[1]))
        except OSError:
            pass
        settings = QSettings("MediaCenter", "MediaCenterUI")
        self.mount_list.clear()
        self.mount_list.addItems(sorted(paths))
        current = settings.value("storage/path", "")
        self.mount_list.setCurrentRow(sorted(paths).index(current) if current in paths else 0)
        self.storage_visible.setChecked(settings.value("storage/visible", False, type=bool))
        self.storage_focus = 0
        self.pages.setCurrentWidget(self.storage_page)
        self.focus_storage()

    def focus_storage(self) -> None:
        (self.mount_list, self.storage_visible, self.storage_save)[self.storage_focus].setFocus()

    def save_storage(self) -> None:
        item = self.mount_list.currentItem()
        if item is None:
            return
        settings = QSettings("MediaCenter", "MediaCenterUI")
        settings.setValue("storage/path", item.text())
        settings.setValue("storage/visible", self.storage_visible.isChecked())
        self.parent().storage_status.refresh()
        self.pages.setCurrentWidget(self.options_page)

    def _update_theme_description(self) -> None:
        theme = self.THEMES[self.theme_index]
        self.theme_description.setText(f"{theme[1]}  ·  {theme[2]}")

    def _apply_scale(self, scale: float) -> None:
        scale = max(0.75, min(2.0, scale))
        if self._applied_scale is not None and abs(scale - self._applied_scale) < 0.001:
            return
        self.scale = scale
        self._applied_scale = scale
        px = lambda value: max(1, round(value * self.scale))
        self.setStyleSheet(scale_stylesheet(self.base_stylesheet, scale, menu_text=True))
        if self.about_page is not None:
            self.about_close.setFixedSize(px(48), px(48))
        margins = self.layout_config.get("margins", {})
        self.outer_layout.setContentsMargins(*(px(margins.get(k, v)) for k, v in zip(("left", "top", "right", "bottom"), (64, 44, 64, 34))))
        self.outer_layout.setSpacing(px(self.layout_config.get("outer_spacing", 26)))
        for header in (self.options_header_widget, self.theme_header_widget, self.interface_header, self.color_header, self.storage_header, self.mapping_header):
            header.setFixedHeight(px(self.layout_config.get("header_height", 114)))
        for page in (self.options_page, self.theme_page):
            layout = page.layout()
            layout.setSpacing(px(self.layout_config.get("section_spacing", 22)))
        self.options_page.layout().setSpacing(px(self.layout_config.get("outer_spacing", 26)))
        for tile in self.option_tiles:
            tile.set_responsive_scale(self.scale)
            tile.setFixedSize(px(STANDARD_TILE_SIZE[0]), px(STANDARD_TILE_SIZE[1]))
        for tile in self.interface_tiles:
            tile.set_responsive_scale(self.scale)
            tile.setFixedSize(px(STANDARD_TILE_SIZE[0]), px(STANDARD_TILE_SIZE[1]))
        self.theme_list.setMinimumHeight(px(180))
        for swatch in getattr(self, "swatches", []):
            swatch.setFixedSize(px(26), px(26))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        screen = self.screen()
        if screen is not None:
            geometry = screen.geometry()
            self._apply_scale(self.parent()._scale or min(geometry.width() / 1920, geometry.height() / 1080))

    def open_themes(self) -> None:
        self.pages.setCurrentWidget(self.theme_page)
        self._update_theme_description()
        self.theme_list.setCurrentRow(self.theme_index)
        self.theme_list.setFocus()
        self._apply_scale(self.scale)

    def _set_theme_index(self, index: int) -> None:
        if index < 0:
            return
        self.theme_index = max(0, min(len(self.THEMES) - 1, index))
        self._update_theme_description()

    def move_focus(self, dx: int, dy: int) -> None:
        if self.pages.currentWidget() is self.color_page:
            if not self.color_editing:
                neighbors = {
                    0: {"right": 1},
                    1: {"left": 0, "right": 2, "down": 3},
                    2: {"left": 1, "down": 5},
                    3: {"left": 0, "right": 4, "up": 1},
                    4: {"left": 3, "right": 5, "up": 1},
                    5: {"left": 4, "up": 2},
                }
                direction = "right" if dx > 0 else "left" if dx < 0 else "down" if dy > 0 else "up"
                self.color_block = neighbors[self.color_block].get(direction, self.color_block)
                self.setFocus(Qt.FocusReason.OtherFocusReason)
                self._focus_color_block()
                return
            count = len(self.swatches)
            index = self.color_focus
            target = index
            if self.color_block == 0:
                row, col = divmod(self.color_focus, self.color_columns)
                target = (max(0, min(self.color_rows - 1, row + dy)) * self.color_columns
                          + max(0, min(self.color_columns - 1, col + dx)))
            elif self.color_block == 1:
                target = max(count + 1, min(count + 3, index + dy))
            elif self.color_block == 3:
                target = max(count + 4, min(count + 6, index + dx))
            self.color_focus = target
            self.color_controls()[target].setFocus()
            return
        if self.pages.currentWidget() is self.interface_page:
            if dy > 0 and self.interface_index < len(self.interface_tiles):
                self.interface_column = self.interface_index
                self.interface_index = len(self.interface_tiles)
            elif dy > 0 and self.interface_index < len(self.interface_tiles) + 2:
                self.interface_index += 1
            elif dy < 0 and self.interface_index > len(self.interface_tiles):
                self.interface_index -= 1
            elif dy < 0 and self.interface_index == len(self.interface_tiles):
                self.interface_index = self.interface_column
            elif dx and self.interface_index < len(self.interface_tiles):
                self.interface_index = max(0, min(len(self.interface_tiles) - 1, self.interface_index + (1 if dx > 0 else -1)))
            self._focus_interface()
            return
        if self.pages.currentWidget() is self.about_page:
            return
        if self.pages.currentWidget() is self.language_page:
            row = self.language_list.currentRow()
            self.language_list.setCurrentRow(max(0, min(1, row + (dy or dx))))
            return
        if self.pages.currentWidget() is self.screen_sleep_page:
            delta = dy or dx
            if self._screen_sleep_focus_drm:
                if delta < 0:
                    self._screen_sleep_focus_drm = False
                    self._focus_screen_sleep()
                return
            row = self.screen_sleep_list.currentRow()
            if delta > 0 and row >= len(SCREEN_SLEEP_OPTIONS) - 1:
                self._screen_sleep_focus_drm = True
                self._focus_screen_sleep()
                return
            self.screen_sleep_list.setCurrentRow(
                max(0, min(len(SCREEN_SLEEP_OPTIONS) - 1, row + delta))
            )
            return
        if self.pages.currentWidget() is self.keyboard_page:
            self._focus_keyboard_page()
            return
        if self.pages.currentWidget() is self.background_page:
            self.background_page.move_focus(dx, dy)
            return
        if self.pages.currentWidget() is self.mapping_page:
            return
        if self.pages.currentWidget() is self.storage_page:
            if self.storage_focus == 0 and dx > 0:
                self.storage_focus = 1
            elif self.storage_focus == 0 and dy and self.mount_list.count():
                row = self.mount_list.currentRow()
                if dy > 0 and row == self.mount_list.count() - 1:
                    self.storage_focus = 1
                else:
                    self.mount_list.setCurrentRow(max(0, min(self.mount_list.count()-1, row+dy)))
            elif dx or dy:
                self.storage_focus = max(0, min(2, self.storage_focus + (1 if (dx or dy) > 0 else -1)))
            self.focus_storage()
            return
        if self.pages.currentWidget() is self.options_page:
            row, col = divmod(self.options_index, 4)
            max_row = (len(self.option_tiles) - 1) // 4
            if dy:
                row = max(0, min(max_row, row + (1 if dy > 0 else -1)))
            if dx:
                col = max(0, min(3, col + (1 if dx > 0 else -1)))
            self.options_index = min(len(self.option_tiles) - 1, row * 4 + col)
            self._focus_option()
            return
        direction = dy if dy else dx
        if direction:
            row = (self.theme_list.currentRow() + (1 if direction > 0 else -1)) % len(self.THEMES)
            self.theme_list.setCurrentRow(row)

    def activate_focused(self) -> None:
        if self.pages.currentWidget() is self.interface_page:
            self.open_interface_choice(self.interface_index)
            return
        if self.pages.currentWidget() is self.color_page:
            if not self.color_editing:
                if self.color_block >= 3:
                    (self.color_apply, self.color_reset, self.color_back)[self.color_block - 3].click()
                else:
                    self.begin_color_block(self.color_block)
                return
            if self.color_block == 0:
                self.confirm_swatch(self.color_focus)
                return
            control = self.color_controls()[self.color_focus]
            if isinstance(control, QLineEdit):
                self.parent().open_text_keyboard(control.text(), control.placeholderText(),
                                                 accepted=lambda value: self.accept_color_text(control, value))
            else:
                control.click()
            return
        if self.pages.currentWidget() is self.about_page:
            self.go_back()
            return
        if self.pages.currentWidget() is self.language_page:
            self.apply_language()
            return
        if self.pages.currentWidget() is self.screen_sleep_page:
            if self._screen_sleep_focus_drm:
                self.screen_drm_reset_check.toggle()
                self.toggle_screen_drm_reset(self.screen_drm_reset_check.isChecked())
                return
            self.apply_screen_sleep()
            return
        if self.pages.currentWidget() is self.keyboard_page:
            self.keyboard_close_on_accept_check.toggle()
            self.toggle_keyboard_close_on_accept(self.keyboard_close_on_accept_check.isChecked())
            return
        if self.pages.currentWidget() is self.background_page:
            self.background_page.activate()
            return
        if self.pages.currentWidget() is self.mapping_page:
            self.go_back()
            return
        if self.pages.currentWidget() is self.storage_page:
            if self.storage_focus == 1:
                self.storage_visible.toggle()
            elif self.storage_focus == 2:
                self.save_storage()
            else:
                self.storage_focus = 1
                self.focus_storage()
            return
        if self.pages.currentWidget() is self.options_page:
            self.activate_option(self.options_index)
            return
        theme_id, name, _ = self.THEMES[self.theme_list.currentRow()]
        self.parent().apply_theme(theme_id)
        self.close()

    def activate_option(self, index: int) -> None:
        self.options_index = index
        self._focus_option()
        if index == 0:
            self.kiosk_overlay_check.setChecked(
                QSettings("MediaCenter", "MediaCenterUI").value("kiosk/overlay_controls", True, type=bool)
            )
            self.pages.setCurrentWidget(self.interface_page)
            self._focus_interface()
        elif index == 1:
            self.parent().resync_controller()
        elif index == 2:
            self.open_storage()
        elif index == 3:
            self.open_mapping()
        elif index == 4:
            self.close()
            QTimer.singleShot(0, self.parent().open_volume_configurator)
        elif index == 5:
            self.pages.setCurrentWidget(self.language_page)
            self.language_list.setFocus()
        elif index == 6:
            if self.about_page is None:
                self._build_about_page()
            self.pages.setCurrentWidget(self.about_page)
            self.about_close.setFocus(Qt.FocusReason.OtherFocusReason)
        elif index == 7:
            self.parent().open_x11_failsafe()
        elif index == 8:
            settings = QSettings("MediaCenter", "MediaCenterUI")
            stored_sleep = normalize_screen_sleep_minutes(settings.value("screen/sleep_minutes", 0))
            sleep_row = next((i for i, (m, _) in enumerate(SCREEN_SLEEP_OPTIONS) if m == stored_sleep), 0)
            self.screen_sleep_list.setCurrentRow(sleep_row)
            self.screen_drm_reset_check.setChecked(settings.value("screen/drm_wake_reset", True, type=bool))
            self._screen_sleep_focus_drm = False
            self.pages.setCurrentWidget(self.screen_sleep_page)
            self._focus_screen_sleep()
        elif index == 9:
            self.keyboard_close_on_accept_check.setChecked(
                QSettings("MediaCenter", "MediaCenterUI").value("keyboard/close_on_accept", False, type=bool)
            )
            self.pages.setCurrentWidget(self.keyboard_page)
            self._focus_keyboard_page()

    def _focus_option(self) -> None:
        for index, tile in enumerate(self.option_tiles):
            tile.set_focused(index == self.options_index)

    def go_back(self) -> None:
        if self.pages.currentWidget() is self.background_page:
            if self.background_page.cancel_edit():
                return
            self.pages.setCurrentWidget(self.interface_page)
            self._focus_interface()
            return
        if self.pages.currentWidget() is self.color_page and self.color_editing:
            self.finish_color_block(cancel=True)
            return
        if self.pages.currentWidget() in (self.theme_page, self.color_page):
            self.pages.setCurrentWidget(self.interface_page)
            self._focus_interface()
            return
        if self.pages.currentWidget() is self.interface_page:
            self.pages.setCurrentWidget(self.options_page)
            return
        if self.pages.currentWidget() in (self.theme_page, self.storage_page, self.mapping_page, self.background_page, self.language_page, self.screen_sleep_page, self.keyboard_page, self.about_page):
            self.pages.setCurrentWidget(self.options_page)
        else:
            self.close()

    def _focus_interface(self):
        for index, tile in enumerate(self.interface_tiles):
            tile.set_focused(index == self.interface_index)
        self.graphics_check.setProperty("chosen", self.interface_index == len(self.interface_tiles))
        self.graphics_check.style().unpolish(self.graphics_check)
        self.graphics_check.style().polish(self.graphics_check)
        self.graphics_check.update()
        self.quick_check.setProperty("chosen", self.interface_index == len(self.interface_tiles) + 1)
        self.quick_check.style().unpolish(self.quick_check)
        self.quick_check.style().polish(self.quick_check)
        self.quick_check.update()
        self.kiosk_overlay_check.setProperty("chosen", self.interface_index == len(self.interface_tiles) + 2)
        self.kiosk_overlay_check.style().unpolish(self.kiosk_overlay_check)
        self.kiosk_overlay_check.style().polish(self.kiosk_overlay_check)
        self.kiosk_overlay_check.update()
        if self.pages.currentWidget() is self.interface_page:
            self.setFocus(Qt.FocusReason.OtherFocusReason)

    def toggle_graphics(self, enabled):
        settings = QSettings("MediaCenter", "MediaCenterUI")
        settings.setValue("graphics/accelerated", enabled)
        settings.sync()
        self.interface_index = len(self.interface_tiles)
        self._focus_interface()

    def toggle_quick_carousel(self, enabled):
        settings = QSettings("MediaCenter", "MediaCenterUI")
        settings.setValue("carousel/quick", enabled)
        settings.sync()
        self.interface_index = len(self.interface_tiles) + 1
        self._focus_interface()

    def toggle_kiosk_overlay_controls(self, enabled):
        settings = QSettings("MediaCenter", "MediaCenterUI")
        settings.setValue("kiosk/overlay_controls", bool(enabled))
        settings.sync()
        self.interface_index = len(self.interface_tiles) + 2
        self._focus_interface()

    def _focus_keyboard_page(self):
        self.keyboard_close_on_accept_check.setProperty("chosen", True)
        self.keyboard_close_on_accept_check.style().unpolish(self.keyboard_close_on_accept_check)
        self.keyboard_close_on_accept_check.style().polish(self.keyboard_close_on_accept_check)
        self.keyboard_close_on_accept_check.update()
        self.setFocus(Qt.FocusReason.OtherFocusReason)

    def toggle_keyboard_close_on_accept(self, enabled):
        settings = QSettings("MediaCenter", "MediaCenterUI")
        settings.setValue("keyboard/close_on_accept", bool(enabled))
        settings.sync()
        self._focus_keyboard_page()

    def open_interface_choice(self, index):
        if index == len(self.interface_tiles) + 2:
            self.kiosk_overlay_check.click()
            return
        if index == len(self.interface_tiles) + 1:
            self.quick_check.click()
            return
        if index == len(self.interface_tiles):
            self.graphics_check.click()
            return
        self.interface_index = index
        self._focus_interface()
        if index == 0:
            self.open_themes()
        elif index == 2:
            self.background_page.open_settings()
            self.pages.setCurrentWidget(self.background_page)
            self.background_page.setFocus(Qt.FocusReason.OtherFocusReason)
        else:
            self._ensure_color_swatches()
            self.pages.setCurrentWidget(self.color_page)
            self.color_block = 0
            self.color_editing = False
            self._focus_color_block()
            self.setFocus(Qt.FocusReason.OtherFocusReason)

    def _ensure_color_swatches(self):
        if self.swatches:
            return
        px = max(1, round(26 * self.scale))
        for i, color in enumerate(self.swatch_colors):
            button = ColorSwatch(color)
            button.setFixedSize(px, px)
            button.setToolTip(color.upper())
            button.pressed.connect(lambda index=i: setattr(self, "color_focus", index))
            button.installEventFilter(self)
            button.clicked.connect(lambda checked=False, index=i: self.confirm_swatch(index))
            self.palette_grid.addWidget(button, i // self.color_columns, i % self.color_columns)
            self.swatches.append(button)

    def make_color_block(self, horizontal=False):
        frame = QFrame()
        frame.setObjectName("accentBlock")
        accent = QColor(accent_color()).name()
        frame.setStyleSheet(
            'QFrame#accentBlock { background: transparent; border: 3px solid transparent; border-radius: 6px; }'
            f'QFrame#accentBlock[selected="true"] {{ border: 3px solid {accent}; }}'
            f'QFrame#accentBlock[editing="true"] {{ border: 1px solid {accent}; }}'
        )
        layout = QHBoxLayout(frame) if horizontal else QVBoxLayout(frame)
        layout.setContentsMargins(5, 5, 5, 5)
        layout.setSpacing(4)
        return frame, layout

    def _focus_color_block(self):
        for index, frame in enumerate(self.color_blocks):
            frame.setProperty("selected", index == self.color_block and not self.color_editing)
            frame.setProperty("editing", index == self.color_block and self.color_editing)
            frame.style().unpolish(frame)
            frame.style().polish(frame)
            frame.update()
        for index, button in enumerate((self.color_apply, self.color_reset, self.color_back), 3):
            button.setProperty("chosen", index == self.color_block and not self.color_editing)
            button.style().unpolish(button)
            button.style().polish(button)
            button.update()

    def begin_color_block(self, block, focus=True):
        self.color_block = block
        self.color_editing = True
        self.color_snapshot = self.hex_color.text()
        self.snapshot_palette = self.palette_selected
        self._focus_color_block()
        if not focus:
            return
        count = len(self.swatches)
        if block == 0:
            current = QColor(self.color_snapshot)
            def distance(index):
                sample = QColor(self.swatch_colors[index])
                return ((sample.red() - current.red()) ** 2 + (sample.green() - current.green()) ** 2
                        + (sample.blue() - current.blue()) ** 2)
            self.color_focus = min(range(count), key=distance) if current.isValid() else 0
        else:
            self.color_focus = {1: count + 1, 2: count, 3: count + 4}[block]
        self.color_controls()[self.color_focus].setFocus(Qt.FocusReason.OtherFocusReason)

    def finish_color_block(self, cancel=False):
        self.color_editing = False
        self.setFocus(Qt.FocusReason.OtherFocusReason)
        if cancel:
            self.set_color_fields(self.color_snapshot)
            if self.palette_selected >= 0:
                self.swatches[self.palette_selected].setProperty("selected", False)
                self.swatches[self.palette_selected].update()
            self.palette_selected = self.snapshot_palette
            if self.palette_selected >= 0:
                self.swatches[self.palette_selected].setProperty("selected", True)
                self.swatches[self.palette_selected].update()
        self._focus_color_block()

    def confirm_swatch(self, index):
        self.color_block = 0
        self.set_color_fields(self.swatch_colors[index])
        self.finish_color_block()

    def color_controls(self):
        return [*self.swatches, self.hex_color, *self.rgb_colors, self.color_apply, self.color_reset, self.color_back]

    def eventFilter(self, watched, event):
        if hasattr(self, "color_back") and self.pages.currentWidget() is self.color_page:
            controls = self.color_controls()
            if watched in controls:
                if event.type() == QEvent.Type.FocusIn:
                    index = controls.index(watched)
                    count = len(self.swatches)
                    if index >= count + 4:
                        self.color_block = 3 + index - (count + 4)
                        self.color_editing = False
                        self._focus_color_block()
                        self.color_focus = index
                        return super().eventFilter(watched, event)
                    block = 0 if index < count else 2 if index == count else 1
                    if not self.color_editing or self.color_block != block:
                        self.begin_color_block(block, focus=False)
                    self.color_focus = index
                    if self.color_focus < len(self.swatches):
                        self.last_palette_row = self.color_focus // self.color_columns
                        for index in (self.palette_selected, self.color_focus):
                            if index >= 0:
                                button = self.swatches[index]
                                button.setProperty("selected", index == self.color_focus)
                                button.style().unpolish(button)
                                button.style().polish(button)
                                button.update()
                        self.palette_selected = self.color_focus
                        self.set_color_fields(self.swatch_colors[self.color_focus])
                if event.type() == QEvent.Type.KeyPress:
                    directions = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0),
                                  Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}
                    if event.key() in directions:
                        self.move_focus(*directions[event.key()])
                        return True
                    if event.key() == Qt.Key.Key_Escape:
                        self.go_back()
                        return True
                    if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                        if isinstance(watched, QLineEdit):
                            if watched is self.hex_color:
                                self.sync_hex_color()
                            else:
                                self.sync_rgb_color()
                            if not self.color_error.text():
                                self.finish_color_block()
                        else:
                            self.activate_focused()
                        return True
        return super().eventFilter(watched, event)

    def set_color_fields(self, value):
        color = QColor(value)
        if color.isValid():
            self.color_error.clear()
            self.hex_color.setText(color.name().upper())
            for field, channel in zip(self.rgb_colors, (color.red(), color.green(), color.blue())):
                field.setText(str(channel))

    def preview_hex_color(self, value):
        if re.fullmatch(r"#[0-9a-fA-F]{6}", value.strip()):
            color = QColor(value.strip())
            self.color_error.clear()
            for field, channel in zip(self.rgb_colors, (color.red(), color.green(), color.blue())):
                field.setText(str(channel))

    def preview_rgb_color(self, _=None):
        values = [field.text() for field in self.rgb_colors]
        if all(value.isdigit() and 0 <= int(value) <= 255 for value in values):
            self.color_error.clear()
            self.hex_color.setText("#%02X%02X%02X" % tuple(map(int, values)))

    def sync_hex_color(self):
        import re
        value = self.hex_color.text().strip()
        if re.fullmatch(r"#[0-9a-fA-F]{6}", value):
            self.set_color_fields(value)
        else:
            self.color_error.setText("HEX inválido. Usa #RRGGBB.")

    def sync_rgb_color(self):
        values = [field.text() for field in self.rgb_colors]
        if all(value.isdigit() and 0 <= int(value) <= 255 for value in values):
            self.preview_rgb_color()
        else:
            self.color_error.setText("RGB inválido. Usa valores de 0 a 255.")

    def accept_color_text(self, control, value):
        control.setText(value)
        if control is self.hex_color:
            self.sync_hex_color()
        else:
            self.sync_rgb_color()

    def reset_color(self):
        self.set_color_fields(COLORS["Azul"])
        self.apply_color()

    def apply_color(self):
        color = self.hex_color.text().strip()
        if self.color_error.text() or not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
            return
        settings = QSettings("MediaCenter", "MediaCenterUI")
        settings.setValue("accent", color)
        settings.sync()
        self.parent().restart_interface()

    def _focus_screen_sleep(self) -> None:
        self.screen_drm_reset_check.setProperty("chosen", self._screen_sleep_focus_drm)
        self.screen_drm_reset_check.style().unpolish(self.screen_drm_reset_check)
        self.screen_drm_reset_check.style().polish(self.screen_drm_reset_check)
        self.screen_drm_reset_check.update()
        if self._screen_sleep_focus_drm:
            self.setFocus(Qt.FocusReason.OtherFocusReason)
        else:
            self.screen_sleep_list.setFocus()

    def toggle_screen_drm_reset(self, enabled: bool) -> None:
        settings = QSettings("MediaCenter", "MediaCenterUI")
        settings.setValue("screen/drm_wake_reset", bool(enabled))
        settings.sync()
        self.parent().apply_screen_drm_wake_reset(bool(enabled))
        self._screen_sleep_focus_drm = True
        self._focus_screen_sleep()

    def apply_screen_sleep(self) -> None:
        row = max(0, min(len(SCREEN_SLEEP_OPTIONS) - 1, self.screen_sleep_list.currentRow()))
        minutes, label = SCREEN_SLEEP_OPTIONS[row]
        settings = QSettings("MediaCenter", "MediaCenterUI")
        settings.setValue("screen/sleep_minutes", minutes)
        settings.sync()
        self.parent().apply_screen_sleep_timeout(minutes)
        self.pages.setCurrentWidget(self.options_page)
        self._focus_option()
        self.parent().show_runtime_notice(f"Pantalla: {label}")

    def apply_language(self) -> None:
        language = "en" if self.language_list.currentRow() == 1 else "es"
        settings = QSettings("MediaCenter", "MediaCenterUI")
        settings.setValue("language", language)
        settings.sync()
        self.parent().restart_interface()

    def keyPressEvent(self, event) -> None:
        keymap = {
            Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0),
            Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1),
        }
        if event.key() in keymap:
            self.move_focus(*keymap[event.key()])
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.activate_focused()
        elif event.key() == Qt.Key.Key_Escape:
            self.go_back()
        else:
            super().keyPressEvent(event)


class ResyncPanel(QWidget):
    """Full-window confirmation and progress for controller reconnection."""
    def __init__(self, parent):
        super().__init__(parent)
        self.host = parent
        self.stage = "confirm"
        self.selected = 0
        self.setObjectName("root")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAutoFillBackground(True)
        self.base_stylesheet = themed_stylesheet("""
            QLabel#resyncTitle { color: #f7f8fc; font-size: 44px; font-weight: 700; }
            QLabel#resyncDetail { color: #b7c1d0; font-size: 22px; }
            QLabel#resyncCheck { color: #49d783; font-size: 64px; font-weight: 700; }
            QPushButton#resyncChoice { color: white; background: #394454; border: 2px solid #536176; border-radius: 14px; padding: 16px 30px; font-size: 22px; }
            QPushButton#resyncChoice[selected="true"] { border: 3px solid #91adff; background: #303e54; }
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(80, 60, 80, 60)
        layout.addStretch(1)
        self.check = QLabel()
        self.check.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.check.setObjectName("resyncCheck")
        layout.addWidget(self.check)
        self.check_animation = QPropertyAnimation(self.check, b"maximumHeight", self)
        self.check_animation.setDuration(450)
        self.check_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.title = QLabel()
        self.title.setObjectName("resyncTitle")
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.title)
        self.detail = QLabel()
        self.detail.setObjectName("resyncDetail")
        self.detail.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.detail.setWordWrap(True)
        layout.addWidget(self.detail)
        layout.addSpacing(30)
        row = QHBoxLayout()
        row.addStretch(1)
        self.buttons = []
        for _ in range(2):
            button = QPushButton()
            button.setObjectName("resyncChoice")
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            row.addWidget(button)
            self.buttons.append(button)
        row.addStretch(1)
        layout.addLayout(row)
        layout.addStretch(1)
        self.buttons[0].clicked.connect(lambda: self.choose(0))
        self.buttons[1].clicked.connect(lambda: self.choose(1))
        self.hide()

    def confirm_page(self):
        self.stage = "confirm"
        self.selected = 0
        self.check.hide()
        self.title.setText("¿Resincronizar el mando Xbox?")
        self.detail.setText("Pon el otro mando Xbox en modo de sincronización. Si falla el cambio, se intentará recuperar el mando anterior.")
        self.buttons[0].setText("Cancelar")
        self.buttons[1].setText("Continuar")
        for button in self.buttons:
            button.show()
        self.refresh_choices()

    def progress(self, message):
        self.stage = "running"
        self.check.hide()
        self.title.setText("Resincronizando mando Xbox")
        self.detail.setText(message)
        for button in self.buttons:
            button.hide()

    def complete(self, success, message):
        self.stage = "done"
        self.selected = 0
        self.title.setText("Resincronización completada" if success else "No se pudo resincronizar")
        self.detail.setText(message)
        self.check.setText("✓" if success else "")
        self.check.setVisible(success)
        if success:
            self.check_animation.stop()
            self.check_animation.setStartValue(0)
            self.check_animation.setEndValue(round(90 * (self.host._scale or 1)))
            self.check_animation.start()
        self.buttons[0].setText("Finalizado" if success else "Volver")
        self.buttons[0].show()
        self.buttons[1].hide()
        self.refresh_choices()

    def refresh_choices(self):
        for i, button in enumerate(self.buttons):
            button.setProperty("selected", i == self.selected)
            button.style().unpolish(button)
            button.style().polish(button)

    def move_focus(self, dx, dy):
        if self.stage == "confirm" and (dx or dy):
            self.selected = 1 if (dx or dy) > 0 else 0
            self.refresh_choices()

    def choose(self, index):
        if self.stage == "confirm":
            if index == 1:
                self.progress("Comprobando el dispositivo Bluetooth…")
                self.host.start_controller_resync()
            else:
                self.hide()
        elif self.stage == "done":
            self.hide()
            self.host.open_options()

    def activate_focused(self):
        self.choose(self.selected)

    def go_back(self):
        if self.stage != "running":
            self.choose(0)


class PowerConfirmationDialog(QDialog):
    confirmed = Signal(str)

    def __init__(self, action: str, parent: "MainWindow"):
        super().__init__(parent)
        self.action = action
        self.setObjectName("root")
        self.setWindowFlags(Qt.WindowType.Widget)
        self.setStyleSheet(scale_stylesheet(themed_stylesheet("""
            QPushButton#powerChoice { color: #e8ecf5; background: rgba(57,68,84,163); border: 3px solid #3a4353; border-radius: 16px; padding: 18px 34px; font-size: 22px; font-weight: 650; min-width: 220px; }
            QPushButton#powerChoice[selected="true"] { color: #ffffff; background: #252f43; border: 4px solid #91adff; }
            QLabel#powerQuestion { font-size: 48px; font-weight: 700; color: #f7f8fc; }
            QLabel#powerDetail { font-size: 22px; color: #a3adbd; }
        """), parent._scale or 1))
        self.choices: list[QPushButton] = []
        self.selected = 0
        outer = QVBoxLayout(self)
        outer.setContentsMargins(80, 60, 80, 60)
        outer.addStretch(1)
        questions = {"reboot": "¿Quieres reiniciar el equipo?", "poweroff": "¿Quieres apagar el equipo?",
                     "close": "¿Quieres cerrar Media Center?", "logout": "¿Quieres cerrar la sesión?"}
        title = QLabel(questions[action])
        title.setObjectName("powerQuestion")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        detail = QLabel("Se cerrará la sesión actual.")
        detail.setObjectName("powerDetail")
        detail.setAlignment(Qt.AlignmentFlag.AlignCenter)
        outer.addWidget(title)
        outer.addWidget(detail)
        outer.addStretch(1)
        row = QHBoxLayout()
        row.addStretch(1)
        cancel = QPushButton("Cancelar")
        confirm = QPushButton({"reboot": "Reiniciar", "poweroff": "Apagar",
                               "close": "Cerrar", "logout": "Cerrar sesión"}[action])
        for button in (cancel, confirm):
            button.setObjectName("powerChoice")
            self.choices.append(button)
            row.addWidget(button)
        row.addStretch(1)
        outer.addLayout(row)
        hint = QLabel("◀ ▶ / ELEGIR   ·   A / CONFIRMAR   ·   B / CANCELAR")
        hint.setObjectName("hint")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        outer.addSpacing(28)
        outer.addWidget(hint)
        cancel.clicked.connect(self.reject)
        confirm.clicked.connect(self._confirm)
        self._focus_choice()

    def _focus_choice(self) -> None:
        for index, button in enumerate(self.choices):
            button.setProperty("selected", index == self.selected)
            button.style().unpolish(button)
            button.style().polish(button)

    def move_focus(self, dx: int, dy: int) -> None:
        direction = dx if dx else dy
        if direction:
            self.selected = 1 - self.selected
            self._focus_choice()

    def activate_focused(self) -> None:
        if self.selected == 0:
            self.reject()
        else:
            self._confirm()

    def _confirm(self) -> None:
        self.confirmed.emit(self.action)
        self.accept()

    def go_back(self) -> None:
        self.reject()

    def keyPressEvent(self, event) -> None:
        keymap = {
            Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0),
            Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1),
        }
        if event.key() in keymap:
            self.move_focus(*keymap[event.key()])
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.activate_focused()
        elif event.key() == Qt.Key.Key_Escape:
            self.go_back()
        else:
            super().keyPressEvent(event)


class MainWindow(QMainWindow):
    def __init__(self, config: dict, *, capture_allowed: bool | None = None):
        super().__init__()
        self.native_display = QApplication.platformName() == "eglfs"
        self.cursor_visibility = CursorVisibility(enabled=not self.native_display)
        self._cursor_override_active = False
        self.desktop_hotkey = DesktopHotkey(self)
        self.kiosk_process = None
        self.returning_to_menu = False
        self.keyboard_overlay = None
        self.keyboard_callbacks = None
        self.keyboard_previous_focus = None
        self.keyboard_auto_skip = None
        self.shortcut_menu = None
        self.desktop_hotkey.activated.connect(self.open_shortcut_menu)
        self.desktop_hotkey.escape_requested.connect(self._close_external_keyboard)
        self.last_input = "controller"
        self.hint_collapsed = False
        self.desktop_hotkey.keyboard_mouse.connect(lambda: self.set_input_mode("keyboard"))
        self._set_cursor_hidden(True)
        self.desktop_hint = ReturnHint(controller_chord() + "   ·   Volver al Media Center")
        self.desktop_hint.set_display_scale(1)
        self.hint_timer = QTimer(self)
        self.hint_timer.setSingleShot(True)
        self.hint_timer.timeout.connect(self.collapse_desktop_hint)
        self.hint_animation = QPropertyAnimation(self.desktop_hint, b"geometry", self)
        self.hint_animation.setDuration(450)
        self.hint_animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.hint_animation.finished.connect(self.finish_collapse_hint)
        self.hint_fade = QPropertyAnimation(self.desktop_hint, b"windowOpacity", self)
        self.hint_fade.setDuration(450)
        self.hint_fade.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.config = config
        self.layout_config = load_layout_config()
        global APP_ITEMS
        self.restart_focus_path = os.environ.pop(RESTART_FOCUS_PATH_ENV, None)
        self.tile_catalog = load_tile_catalog(config)
        self.last_classic_tile_id = self.tile_catalog[0]["id"]
        APP_ITEMS = tuple((t["icon"], t["name"], t["description"], t["value"] == "moonlight") for t in self.tile_catalog)
        self.setWindowTitle("Media Center")
        self.setMinimumSize(800, 600)
        self._base_stylesheet = themed_stylesheet(Path(__file__).with_name("theme").joinpath("style.qss").read_text(encoding="utf-8"))
        self._scale = None
        self._scale_timer = QTimer(self)
        self._scale_timer.setSingleShot(True)
        self._scale_timer.setInterval(90)
        self._scale_timer.timeout.connect(self._apply_responsive_scale)
        self.options_dialog: ThemeOptionsDialog | None = None
        self.system_settings: SystemSettings | None = None
        self.tile_manager: TileManager | None = None
        self.power_dialog: PowerConfirmationDialog | None = None
        self.resync_panel = ResyncPanel(self)
        self.bluetooth_dialog = None
        self.active_theme = str(QSettings("MediaCenter", "MediaCenterUI").value("theme", "classic"))
        self.carousel_header_index: int | None = None
        self._header_keyboard_active = False
        self._header_animations = {}
        self._caption_animations = {}
        self._visuals_suspended = False
        self._paused_visual_animations = []
        self._paused_visual_timers = []
        self._frozen_widgets = []
        self.service = ApplicationService(config, self)
        self.service.failed.connect(self.show_error)
        self.service.returned.connect(self.on_moonlight_return)
        self.controller = Controller(self, capture_allowed=capture_allowed)
        self.controller.fast_repeat = lambda: (
            self.options_dialog is not None and self.options_dialog.isVisible()
            and self.options_dialog.pages.currentWidget() is self.options_dialog.color_page
            and self.options_dialog.color_editing and self.options_dialog.color_block == 0
        )
        self.controller.keyboard_delete.connect(lambda: self.keyboard_controller_action(False))
        self.controller.keyboard_accept.connect(lambda: self.keyboard_controller_action(True))
        self.desktop_seen_external = False
        self.window_watch = None
        self._network_query = BackgroundQuery(self)
        self._network_query.ready.connect(self._set_identity)
        self._battery_query = BackgroundQuery(self)
        self._battery_query.ready.connect(self._set_battery)
        self._window_query = BackgroundQuery(self)
        self._window_query.ready.connect(self._window_checked)
        self._kiosk_close = BackgroundQuery(self)
        self._launching = False
        self._handoff_pending = False
        self._handoff_curtain = None
        self._external_process = None
        self.watch_timer = QTimer(self)
        self.watch_timer.setInterval(150)
        self.watch_timer.timeout.connect(self._check_external_window)
        self.controller.shortcut_requested.connect(self.open_shortcut_menu)
        self.external_text = ExternalTextSender(lambda: self.controller.desktop, self)
        self.controller.activity.connect(self._on_controller_activity)
        QApplication.instance().focusChanged.connect(self._controller_text_focus)
        self.controller.desktop_activity.connect(self.desktop_controller_activity)
        self.controller.desktop_clicked.connect(self._check_text_click)
        self._text_probe = None
        QApplication.instance().installEventFilter(self)
        QApplication.instance().applicationStateChanged.connect(lambda _: QTimer.singleShot(120, self._sync_controller_grab))
        QApplication.instance().focusWindowChanged.connect(lambda _: QTimer.singleShot(120, self._sync_controller_grab))
        self.controller_connected = False
        self.controller_name = ""
        self.controller_battery: int | None = None
        self.controller.move.connect(self.move_focus)
        self.controller.activate.connect(self.activate_focused)
        self.controller.back.connect(self.go_back)
        self.controller.reorder.connect(self.toggle_carousel_reorder)
        self.focus_index = 0
        self.cards: list[MediaCard] = []
        self._build()
        self.fade_surface = QWidget(self)
        self.fade_surface.setStyleSheet("background-color: #0b0e14;")
        self.fade_effect = QGraphicsOpacityEffect(self.fade_surface)
        self.fade_surface.setGraphicsEffect(self.fade_effect)
        self.fade_animation = QPropertyAnimation(self.fade_effect, b"opacity", self)
        self.fade_animation.setDuration(450)
        self.fade_animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.fade_surface.hide()
        self.fade_callback = None
        self.fade_animation.finished.connect(self._finish_fade)
        self.controller.connected.connect(self.on_controller_connected)
        self.controller.unavailable.connect(self.on_controller_unavailable)
        self._focus_card()
        self._scale_timer.start(0)
        self.identity_timer = QTimer(self)
        self.identity_timer.setInterval(30000)
        self.identity_timer.timeout.connect(self.update_identity)
        self.identity_timer.start()
        self._render_controller_identity()
        self.update_identity()
        self.clock_timer = QTimer(self)
        self.clock_timer.timeout.connect(self.update_clock)
        self.clock_timer.start(1000)
        self._screen_sleeping = False
        self._screen_sleep_minutes = normalize_screen_sleep_minutes(
            QSettings("MediaCenter", "MediaCenterUI").value("screen/sleep_minutes", 0)
        )
        self._screen_drm_wake_reset = QSettings("MediaCenter", "MediaCenterUI").value(
            "screen/drm_wake_reset", True, type=bool
        )
        self._screen_sleep_overlay = QWidget(self)
        self._screen_sleep_overlay.setStyleSheet("background-color: #000000;")
        self._screen_sleep_overlay.hide()
        self._screen_sleep_timer = QTimer(self)
        self._screen_sleep_timer.setSingleShot(True)
        self._screen_sleep_timer.timeout.connect(self._on_screen_sleep_timeout)
        self._reset_screen_sleep_timer()

    def _build(self) -> None:
        self.home_pages = QStackedWidget()
        enable_page_fades(self.home_pages)
        self.background_surface = BackgroundSurface(self)
        surface_layout = QVBoxLayout(self.background_surface)
        surface_layout.setContentsMargins(0, 0, 0, 0)
        surface_layout.setSpacing(0)
        surface_layout.addWidget(self.home_pages)
        self.setCentralWidget(self.background_surface)
        self.storage_status = StorageStatus()
        self._build_home()

    def _build_home(self):
        self._home_ready = False
        self.classic_page = self.carousel_page = None
        self.status = None
        self.cards.clear()
        if self.active_theme == "carousel":
            page = self.carousel_page = CarouselHomePage(self.tile_catalog, self.storage_status)
            page.optionsRequested.connect(self.open_quick_menu)
            page.logoutRequested.connect(self.logout_to_lightdm)
            page.activateItem.connect(self.activate_card)
            self.settings_button = page.settings
            self.close_button = page.close_ui
            self.logout_button = page.logout
            self.sleep_button = page.sleep_screen
            self.reboot_button = page.reboot
            self.poweroff_button = page.poweroff
            self.header_dropdown = page.header_dropdown
            self.header_caption = page.header_caption
            self.clock = page.clock
            self.identity_title = page.identity_title
            self.identity_detail = page.identity_detail
            self.controller_identity = page.controller_identity
            self.battery_indicator = page.battery_indicator
        else:
            self.active_theme = "classic"
            page = self.classic_page = self._build_classic()
        self.home_pages.addWidget(page)
        self.home_pages.setCurrentWidget(page)
        self.update_clock()
        self._home_ready = True
        QTimer.singleShot(0, self._position_header_dropdown)

    def _build_classic(self):
        root = QWidget()
        root.setObjectName("root")
        outer = QVBoxLayout(root)
        self.outer_layout = outer
        outer.setContentsMargins(64, 44, 64, 34)
        outer.setSpacing(26)
        top = QHBoxLayout()
        self.top_layout = top
        brand = home_breadcrumb("MEDIA  /  HOME")
        self.clock = QLabel()
        self.clock.setObjectName("clock")
        top.addWidget(brand)
        top.addStretch(1)
        self.clock.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        self.clock.setFixedHeight(54)
        self.header_caption = QLabel()
        self.header_caption.setObjectName("subtitle")
        date_group = QVBoxLayout()
        date_group.setContentsMargins(0, 0, 0, 0)
        date_group.setSpacing(2)
        date_group.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.header_caption.setAlignment(Qt.AlignmentFlag.AlignRight)
        date_group.addWidget(self.clock)
        date_group.addWidget(self.header_caption)
        top.addLayout(date_group)
        top.addSpacing(32)
        self.settings_button = HeaderToolButton()
        self.settings_button.setText("⚙")
        self.settings_button.setObjectName("settingsButton")
        self.settings_button.setToolTip("Opciones")
        self.settings_button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.settings_button.clicked.connect(self.open_quick_menu)
        self.logout_button = HeaderToolButton()
        self.logout_button.setFixedSize(60, 54)
        self.logout_button.setText("⇥")
        self.logout_button.setObjectName("logoutButton")
        self.logout_button.setToolTip("Cerrar sesión y volver a LightDM")
        self.logout_button.clicked.connect(self.logout_to_lightdm)
        self.sleep_button = HeaderToolButton()
        self.sleep_button.setFixedSize(60, 54)
        self.sleep_button.setText("☽")
        self.sleep_button.setObjectName("logoutButton")
        self.sleep_button.setToolTip("Suspender pantalla")
        self.sleep_button.clicked.connect(self.request_screen_sleep)
        self.close_button = HeaderToolButton()
        self.close_button.setFixedSize(60, 54)
        self.close_button.setText("×")
        self.close_button.setObjectName("logoutButton")
        self.close_button.setToolTip("Cerrar Media Center")
        self.close_button.clicked.connect(lambda: self.request_power_action("close"))
        self.reboot_button = HeaderToolButton()
        self.reboot_button.setFixedSize(60, 54)
        self.reboot_button.setText("↻")
        self.reboot_button.setObjectName("logoutButton")
        self.reboot_button.setToolTip("Reiniciar el equipo")
        self.reboot_button.clicked.connect(lambda: self.request_power_action("reboot"))
        self.poweroff_button = HeaderToolButton()
        self.poweroff_button.setFixedSize(60, 54)
        self.poweroff_button.setText("⏻")
        self.poweroff_button.setObjectName("logoutButton")
        self.poweroff_button.setToolTip("Apagar el equipo")
        self.poweroff_button.clicked.connect(lambda: self.request_power_action("poweroff"))
        controls = QVBoxLayout()
        controls.setSpacing(6)
        controls.setAlignment(Qt.AlignmentFlag.AlignTop)
        controls.addWidget(self.settings_button)
        top.addLayout(controls)
        self.header_widget = header_container(top, 114)
        outer.addWidget(self.header_widget)
        self.header_dropdown = QWidget(root)
        dropdown_layout = QVBoxLayout(self.header_dropdown)
        dropdown_layout.setContentsMargins(0, 0, 0, 0)
        dropdown_layout.setSpacing(6)
        dropdown_layout.addWidget(self.close_button)
        dropdown_layout.addWidget(self.logout_button)
        dropdown_layout.addWidget(self.sleep_button)
        dropdown_layout.addWidget(self.reboot_button)
        dropdown_layout.addWidget(self.poweroff_button)
        self.header_dropdown.hide()

        heading = QVBoxLayout()
        self.heading_layout = heading
        heading.setSpacing(5)
        title = QLabel("Tu espacio de entretenimiento")
        title.setObjectName("title")
        subtitle = QLabel("Elige algo para ver o jugar")
        subtitle.setObjectName("subtitle")
        heading.addWidget(title)
        heading.addWidget(subtitle)
        outer.addLayout(heading)

        grid = QGridLayout()
        self.grid_layout = grid
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(18)
        specs = list(APP_ITEMS)
        for i, (icon, name, desc, hero) in enumerate(specs):
            card = MediaCard(icon, name, desc, hero)
            card.clicked.connect(lambda index=i: self.activate_card(index))
            self.cards.append(card)
            if i == 0:
                grid.addWidget(card, 0, 0, 2, 1)
            else:
                grid.addWidget(card, (i - 1) // 3, (i - 1) % 3 + 1)
        for col in range(4):
            grid.setColumnStretch(col, 2 if col == 0 else 1)
        grid.setRowStretch(0, 1)
        grid.setRowStretch(1, 1)
        outer.addLayout(grid, 1)

        bottom = QHBoxLayout()
        hint = QLabel("A / ENTRAR   ·   B / ATRÁS   ·   F11 / PANTALLA COMPLETA")
        hint.setObjectName("hint")
        self.status = QLabel("Mando: esperando conexión")
        self.status.setObjectName("status")
        bottom.addWidget(hint)
        bottom.addStretch(1)
        bottom.addWidget(self.status)
        self.identity_title = QLabel()
        self.identity_title.setObjectName("identityTitle")
        self.identity_detail = QLabel()
        self.identity_detail.setObjectName("identityDetail")
        self.controller_identity = QLabel("Mando Xbox desconectado")
        self.controller_identity.setObjectName("identityController")
        identity = QVBoxLayout()
        identity.setSpacing(2)
        self.battery_indicator = BatteryIndicator()
        self.battery_indicator.hide()
        controller_row = QHBoxLayout()
        controller_row.setSpacing(6)
        controller_row.addWidget(self.controller_identity)
        controller_row.addWidget(self.battery_indicator)
        controller_row.addStretch(1)
        identity.addLayout(controller_row)
        identity.addWidget(self.identity_title)
        identity.addWidget(self.identity_detail)
        bottom.addSpacing(24)
        bottom.addWidget(self.storage_status)
        bottom.addSpacing(32)
        bottom.addLayout(identity)
        outer.addLayout(bottom)
        if self.controller_connected:
            self.status.setText(f"Mando conectado: {self.controller_name}")
        return root

    def _apply_responsive_scale(self) -> None:
        viewport = self.centralWidget().size()
        if viewport.width() <= 0 or viewport.height() <= 0:
            return
        # 1920×1080 is the design baseline. Qt reports logical pixels, so any
        # desktop-level HiDPI scaling remains naturally respected.
        base = self.layout_config.get("scale_base", {})
        scale = max(0.75, min(2.0, min(viewport.width() / base.get("width", 1920), viewport.height() / base.get("height", 1080))))
        scale = round(scale, 2)
        if self._scale == scale:
            return
        self._scale = scale
        self.desktop_hint.set_display_scale(scale)

        self.setStyleSheet(scale_stylesheet(self._base_stylesheet, scale))
        self.resync_panel.setStyleSheet(scale_stylesheet(self.resync_panel.base_stylesheet, scale))
        self._scale_home(scale)
        self._position_runtime_notice()
        self._position_header_dropdown()

    def _scale_home(self, scale: float) -> None:
        def px(value: float) -> int:
            return max(1, round(value * scale))

        if self.carousel_page is not None:
            self.carousel_page.set_scale(scale, self.layout_config)
        else:
            margins = self.layout_config.get("margins", {})
            self.outer_layout.setContentsMargins(*(px(margins.get(k, v)) for k, v in zip(("left", "top", "right", "bottom"), (64, 44, 64, 34))))
            self.outer_layout.setSpacing(px(self.layout_config.get("outer_spacing", 26)))
            self.header_widget.setFixedHeight(px(max(174, self.layout_config.get("header_height", 114))))
            self.top_layout.setSpacing(px(12))
            self.heading_layout.setSpacing(px(5))
            self.grid_layout.setHorizontalSpacing(px(18))
            self.grid_layout.setVerticalSpacing(px(18))
            for card in self.cards:
                card.set_responsive_scale(scale)
            self.clock.setFixedHeight(px(54))
            for button in self._header_buttons():
                button.setFixedSize(px(60), px(54))
            self.header_dropdown.layout().setSpacing(px(6))
        self._position_header_dropdown()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        for panel in (getattr(self, "options_dialog", None), getattr(self, "power_dialog", None), getattr(self, "resync_panel", None), getattr(self, "tile_manager", None), getattr(self, "system_settings", None)):
            if panel is not None:
                panel.setGeometry(self.centralWidget().geometry())
        if hasattr(self, "fade_surface"):
            self.fade_surface.setGeometry(self.centralWidget().geometry())
        if hasattr(self, "_scale_timer"):
            self._scale_timer.start()
        self._position_runtime_notice()
        self._position_header_dropdown()

    def update_clock(self) -> None:
        now = datetime.now()
        weekdays = ("LUN", "MAR", "MIÉ", "JUE", "VIE", "SÁB", "DOM")
        months = ("ENE", "FEB", "MAR", "ABR", "MAY", "JUN", "JUL", "AGO", "SEP", "OCT", "NOV", "DIC")
        value = f"{now:%H:%M}   ·   {weekdays[now.weekday()]} {now.day:02d} {months[now.month - 1]}"
        if self.clock.text() != value:
            self.clock.setText(value)

    def update_identity(self) -> None:
        self._network_query.request(network_identity)
        self.storage_status.refresh()
        if self.controller_connected:
            self._battery_query.request(xbox_battery)

    def _set_identity(self, result) -> None:
        self.identity_title.setText(result[0])
        self.identity_detail.setText(result[1])

    def _set_battery(self, level) -> None:
        if self.controller_connected:
            self.controller_battery = level
            self._render_controller_identity()

    def on_controller_connected(self, name: str) -> None:
        if self.status is not None:
            self.status.setText(f"Mando conectado: {name}")
        self.controller_connected = True
        self.controller_name = name
        self.controller_battery = None
        self._battery_query.request(xbox_battery, replace=True)
        self._render_controller_identity()
        if self.options_dialog is not None:
            self.options_dialog.controller_status.setText("Mando Xbox conectado; udev aplicado")

    def on_controller_unavailable(self, message: str) -> None:
        if self.status is not None:
            self.status.setText(message)
        self.controller_connected = False
        self.controller_name = ""
        self.controller_battery = None
        self._render_controller_identity()

    def resync_controller(self) -> None:
        if not self.controller.capture_allowed:
            self.show_runtime_notice("El mando está desactivado en esta sesión.")
            return
        self.resync_panel.confirm_page()
        self.resync_panel.setGeometry(self.centralWidget().geometry())
        self.resync_panel.show()
        self.resync_panel.raise_()
        fade_in_widget(self.resync_panel)
        self.resync_panel.setFocus()

    def start_controller_resync(self) -> None:
        if not self.controller.capture_allowed or self._handoff_pending:
            return
        if not hasattr(self, "controller_resync"):
            self.controller_resync = ControllerResync(self)
            self.controller_resync.progress.connect(self.resync_panel.progress)
            self.controller_resync.finished.connect(self._controller_resync_finished)
        if self.controller_resync.running:
            return
        address = getattr(self.controller.device, "uniq", "") or ""
        self.controller.suspend_for_resync()
        self.resync_panel.progress("Buscando otro mando Xbox…")
        self.controller_resync.start(address)

    def _controller_resync_finished(self, success, message, address):
        if self._handoff_pending:
            return
        if success:
            QSettings("MediaCenter", "MediaCenterUI").setValue("controller/address", address)
        self.controller.resume_after_resync()
        if success:
            if self.controller.acquire():
                message = "Mando conectado y entrada de Media Center verificada."
            else:
                success = False
                message = "Bluetooth conectó el mando, pero Media Center no pudo capturar su entrada."
        else:
            self._sync_controller_grab()
        self.resync_panel.complete(success, message)

    def _render_controller_identity(self) -> None:
        label = "Mando Xbox conectado" if self.controller_connected else "Mando Xbox desconectado"
        item = self.controller_identity
        if item.property("connected") != self.controller_connected:
            item.setText(label)
            item.setProperty("connected", self.controller_connected)
            item.style().unpolish(item)
            item.style().polish(item)
        self.battery_indicator.set_level(self.controller_battery)
        self.battery_indicator.setVisible(self.controller_connected)
        if self.shortcut_menu is not None:
            self.shortcut_menu.battery.set_level(self.controller_battery if self.controller_connected else None)

    def _header_buttons(self):
        return (self.settings_button, self.close_button, self.logout_button,
                self.sleep_button, self.reboot_button, self.poweroff_button)

    def _position_header_dropdown(self) -> None:
        dropdown = getattr(self, "header_dropdown", None)
        settings = getattr(self, "settings_button", None)
        if dropdown is None or settings is None:
            return
        parent = dropdown.parentWidget()
        if parent is None:
            return
        spacing = dropdown.layout().spacing() if dropdown.layout() is not None else 6
        origin = settings.mapTo(parent, QPoint(0, settings.height() + spacing))
        dropdown.adjustSize()
        dropdown.setGeometry(origin.x(), origin.y(), settings.width(), dropdown.sizeHint().height())
        dropdown.raise_()

    def _focus_card(self) -> None:
        buttons = self._header_buttons()
        page = self.carousel_page
        if page is not None:
            selected = self.carousel_header_index
        else:
            selected = self.focus_index - len(self.cards) if self.focus_index >= len(self.cards) else None
            if selected is None:
                self.last_classic_tile_id = self.tile_catalog[self.focus_index]["id"]
            for i, card in enumerate(self.cards):
                card.set_focused(i == self.focus_index)

        keyboard = selected is not None and self._header_keyboard_active
        self._set_header_expanded(buttons, keyboard or self._header_contains_cursor(buttons))
        hovered = next((i for i, button in enumerate(buttons)
                        if button.isVisible() and button.rect().contains(button.mapFromGlobal(QCursor.pos()))), None)
        self._set_header_caption(buttons, selected if keyboard else hovered)
        for i, button in enumerate(buttons):
            if button.property("focused") != (i == selected):
                button.setProperty("focused", i == selected)
                button.style().unpolish(button)
                button.style().polish(button)
        if selected is not None:
            buttons[selected].setFocus(Qt.FocusReason.OtherFocusReason)
        elif page is not None:
            (page.scroll or page).setFocus(Qt.FocusReason.OtherFocusReason)

    def move_focus(self, dx: int, dy: int) -> None:
        if self.resync_panel.isVisible():
            self.resync_panel.move_focus(dx, dy)
            return
        if self.system_settings is not None and self.system_settings.isVisible():
            self.system_settings.move_focus(dx, dy)
            return
        if self.shortcut_menu is not None and self.shortcut_menu.is_open():
            self.shortcut_menu.move_focus(dx, dy)
            return
        if self.keyboard_overlay is not None and self.keyboard_overlay.isVisible():
            self.keyboard_overlay.keyboard.move_focus(dx, dy)
            return
        if self.bluetooth_dialog is not None and self.bluetooth_dialog.isVisible():
            self.bluetooth_dialog.move_focus(dx, dy)
            return
        if self.tile_manager is not None and self.tile_manager.isVisible():
            self.tile_manager.move_focus(dx, dy)
            return
        if self.power_dialog is not None and self.power_dialog.isVisible():
            self.power_dialog.move_focus(dx, dy)
            return
        if hasattr(self, "quick_menu") and self.quick_menu.isVisible():
            actions = self.quick_menu.actions()
            if actions and (dx or dy):
                current = actions.index(self.quick_menu.activeAction()) if self.quick_menu.activeAction() in actions else 0
                step = 1 if (dy > 0 or dx > 0) else -1
                self.quick_menu.setActiveAction(actions[(current + step) % len(actions)])
            return
        if self.options_dialog is not None and self.options_dialog.isVisible():
            self.options_dialog.move_focus(dx, dy)
            return
        self._header_keyboard_active = True
        header_count = len(self._header_buttons())
        if self.active_theme == "carousel":
            if dx < 0 and self.carousel_header_index is not None:
                self.carousel_header_index = None
                self._focus_card()
                return
            if dy < 0:
                if self.carousel_header_index is None:
                    self.carousel_header_index = 0
                elif self.carousel_header_index > 0:
                    self.carousel_header_index -= 1
            elif dy > 0:
                if self.carousel_header_index is not None:
                    if self.carousel_header_index < header_count - 1:
                        self.carousel_header_index += 1
                    else:
                        self.carousel_header_index = None
            elif dx and self.carousel_header_index is None:
                self.carousel_page.move_selection(dx)
            self._focus_card()
            return
        if dx < 0 and self.focus_index >= len(self.cards):
            self.focus_index = 0
        elif dx:
            count = len(self.cards) + header_count
            if self.focus_index == count:
                self.focus_index = 0 if dx > 0 else count - 1
            else:
                self.focus_index = (self.focus_index + (1 if dx > 0 else -1)) % count
        elif dy:
            if dy < 0:
                self.focus_index = len(self.cards) if self.focus_index < len(self.cards) else max(len(self.cards), self.focus_index - 1)
            else:
                if self.focus_index == len(self.cards) + header_count - 1:
                    self.focus_index = max(0, len(self.cards) - 1)
                else:
                    self.focus_index = self.focus_index + 1 if self.focus_index >= len(self.cards) else len(self.cards)
        self._focus_card()

    def activate_focused(self) -> None:
        if self.resync_panel.isVisible():
            self.resync_panel.activate_focused()
            return
        if self.system_settings is not None and self.system_settings.isVisible():
            self.system_settings.activate_focused()
            return
        if self.shortcut_menu is not None and self.shortcut_menu.is_open():
            self.shortcut_menu.activate_focused()
            return
        if self.keyboard_overlay is not None and self.keyboard_overlay.isVisible():
            self.keyboard_overlay.keyboard.activate_focused()
            return
        if self.bluetooth_dialog is not None and self.bluetooth_dialog.isVisible():
            self.bluetooth_dialog.activate_focused()
            return
        if self.tile_manager is not None and self.tile_manager.isVisible():
            self.tile_manager.activate_focused()
            return
        if self.power_dialog is not None and self.power_dialog.isVisible():
            self.power_dialog.activate_focused()
            return
        if hasattr(self, "quick_menu") and self.quick_menu.isVisible():
            action = self.quick_menu.activeAction()
            if action is not None:
                self.quick_menu.close()
                action.trigger()
            return
        if self.options_dialog is not None and self.options_dialog.isVisible():
            self.options_dialog.activate_focused()
            return
        header_actions = (
            self.open_quick_menu,
            lambda: self.request_power_action("close"),
            self.logout_to_lightdm,
            self.request_screen_sleep,
            lambda: self.request_power_action("reboot"),
            lambda: self.request_power_action("poweroff"),
        )
        if self.active_theme == "carousel":
            if self.carousel_header_index is not None:
                header_actions[self.carousel_header_index]()
            else:
                self.carousel_page.activate_selected()
            return
        if self.focus_index >= len(self.cards):
            header_index = self.focus_index - len(self.cards)
            if 0 <= header_index < len(header_actions):
                header_actions[header_index]()
            return
        self._activate_app(self.focus_index)

    def toggle_carousel_reorder(self) -> None:
        if self.active_theme != "carousel":
            return
        if hasattr(self, "quick_menu") and self.quick_menu.isVisible():
            return
        if self.options_dialog is not None and self.options_dialog.isVisible():
            return
        self.carousel_page.toggle_reorder()

    def _activate_app(self, index: int) -> None:
        if self._launch_busy():
            return
        item = self.tile_catalog[index]
        kind, value = item["type"], item["value"]
        if self._request_session_handoff(item):
            return
        if self.native_display and (kind != "builtin" or value == "desktop"):
            self.show_runtime_notice("Esta opción requiere iniciar Whale en X11.")
            return
        if kind == "builtin" and value == "bluetooth":
            self.open_bluetooth()
            return
        if kind == "builtin":
            if value == "desktop":
                self.enter_desktop()
        elif kind == "command":
            try:
                argv = shlex.split(value)
            except ValueError as exc:
                self.show_error(f"Comando no válido: {exc}")
                return
            if item.get("kiosk", False) or is_firefox_web_command(argv):
                self.launch_web_kiosk(argv, title=item.get("name", "Web"))
            elif argv == self.config["apps"]["moonlight"]:
                self.start_moonlight(item.get("background", True))
            else:
                self.launch_configured_tile(argv, item.get("background", False))
        elif kind == "executable":
            self.launch_configured_tile([value], item.get("background", False))

    def _request_session_handoff(self, item: dict) -> bool:
        actions = os.environ.get(ACTIONS_ENV, "").split(",")
        extra = None
        if "xfce" in actions and item["type"] == "builtin" and item["value"] == "desktop":
            action = "xfce"
        elif self.native_display and "web" in actions and item["type"] == "command" and (
            item.get("kiosk", False) or is_firefox_web_command(item["value"])
        ):
            url = extract_kiosk_url(item["value"])
            if not url:
                return False
            action = "web"
            extra = {"url": url, "title": item.get("name", "Web"), "accent": self.config["ui"]["accent"]}
        elif self.native_display and "moonlight" in actions and item["type"] == "command" and not item.get("kiosk"):
            try:
                if tuple(shlex.split(item["value"])) != MOONLIGHT_COMMAND:
                    return False
            except ValueError:
                return False
            action = "moonlight"
        else:
            return False
        return self._queue_session_handoff(action, item["id"], extra=extra)

    def _queue_session_handoff(self, action: str, tile_id: str, *, extra: dict | None = None) -> bool:
        if self._handoff_pending:
            return True
        destination = os.environ.get(REQUEST_PATH_ENV)
        if not destination:
            return False
        target = Path(destination)
        payload = {"action": action, "tile_id": tile_id}
        if extra:
            payload.update(extra)
        try:
            temp = target.with_suffix(".tmp")
            temp.write_text(json.dumps(payload), encoding="utf-8")
            temp.replace(target)
        except OSError as error:
            print(f"No se pudo solicitar {action}: {error}", file=sys.stderr, flush=True)
            notices = {
                "volumes": "No se pudo abrir Volumen de automontaje.",
                "xfce": "No se pudo abrir el escritorio XFCE.",
                "moonlight": "No se pudo solicitar la apertura de Moonlight.",
                "web": "No se pudo abrir la aplicación web en WPE/Cog.",
                "failsafe": "No se pudo iniciar el modo X11-Fallback.",
            }
            self.show_runtime_notice(notices[action])
            return True
        self._handoff_pending = True
        self.controller.release()
        QTimer.singleShot(0, self._finish_session_handoff)
        return True

    def restart_interface(self, exit_status: int = RESTART_EXIT_STATUS) -> None:
        if self._handoff_pending:
            return
        if self.restart_focus_path:
            tile_id = self.last_classic_tile_id
            page = self.carousel_page
            if page is not None:
                tile_id = self.tile_catalog[page.tile_app_indices[page.selected]]["id"]
            try:
                _save_json(Path(self.restart_focus_path), {"tile_id": tile_id})
            except OSError as error:
                logging.getLogger(__name__).warning("Could not save focus for restart: %s", error)
        self._handoff_pending = True
        self.controller.release()
        QTimer.singleShot(0, lambda: self._finish_session_handoff(exit_status))

    def _finish_session_handoff(self, status: int = HANDOFF_EXIT_STATUS) -> None:
        if self._handoff_curtain is not None:
            return
        if not self._handoff_pending:
            self._handoff_pending = True
            self.controller.release()

        def close_window():
            self._close_confirmed = True
            if self.close():
                QApplication.instance().exit(status)

        handle = self.windowHandle()
        if not self.isVisible() or handle is None or not handle.isExposed():
            close_window()
            return

        page = self.carousel_page
        if page is not None and page.quick_ribbon is not None:
            page.quick_ribbon.setAttribute(Qt.WidgetAttribute.WA_AlwaysStackOnTop, False)
        self._handoff_curtain = FadeCurtain(self, closing=True)
        self._handoff_curtain.finished.connect(close_window)
        self._handoff_curtain.start()

    def restore_supervised_tile(self) -> None:
        tile_id = os.environ.get(RETURN_TILE_ENV)
        recovering_x11 = os.environ.get(X11_RECOVERY_ENV) == "1"
        failed_action = os.environ.get(RETURN_ERROR_ENV)
        if recovering_x11:
            self.show_runtime_notice("EGLFS no pudo iniciar. Whale está en modo X11.", 8000)
        elif os.environ.get(REQUEST_PATH_ENV) and tile_id and failed_action == "moonlight":
            self.show_runtime_notice("Moonlight se cerró por un error. Puedes volver a abrirlo.", 8000)
        elif os.environ.get(REQUEST_PATH_ENV) and tile_id and failed_action == "web":
            self.show_runtime_notice("La aplicación web se cerró por un error. Puedes volver a abrirla.", 8000)
        elif os.environ.get(REQUEST_PATH_ENV) and tile_id and failed_action == "xfce":
            self.show_runtime_notice("XFCE se cerró por un error. Puedes volver a abrirlo.", 8000)
        elif os.environ.get(REQUEST_PATH_ENV) and tile_id and failed_action == "volumes":
            self.show_runtime_notice("No se pudo abrir Volumen de automontaje.", 8000)
        elif failed_action == "invalid-handoff":
            self.show_runtime_notice("No se pudo cambiar de sesión. Puedes volver a intentarlo.", 8000)
        elif failed_action == "failsafe":
            self.show_runtime_notice("No se pudo iniciar el modo X11-Fallback.", 8000)
            self.open_options()
            options = self.options_dialog
            options.options_index = options.option_tiles.index(options.failsafe_option)
            options._focus_option()
        if self.restart_focus_path:
            path = Path(self.restart_focus_path)
            try:
                focus = json.loads(path.read_text(encoding="utf-8"))
                path.unlink()
            except FileNotFoundError:
                pass
            except (OSError, ValueError) as error:
                logging.getLogger(__name__).warning("Could not restore focus after restart: %s", error)
            else:
                if isinstance(focus, dict) and isinstance(focus.get("tile_id"), str):
                    self._focus_tile_by_id(focus["tile_id"])
                    return

        if not tile_id or not (os.environ.get(REQUEST_PATH_ENV) or recovering_x11):
            return
        if tile_id == VOLUME_OPTION_ID:
            self.focus_volume_option()
            return
        self._focus_tile_by_id(tile_id)

    def _focus_tile_by_id(self, tile_id: str) -> None:
        for index, item in enumerate(self.tile_catalog):
            if item["id"] == tile_id:
                self.focus_index = index
                page = self.carousel_page
                if page is not None and index in page.tile_app_indices:
                    page.selected = page.tile_app_indices.index(index)
                    page._update_selected()
                    if page.quick_ribbon is None:
                        page._scroll_to_selected(False)
                self._focus_card()
                return

    def launch_web_kiosk(self, argv, *, title: str = "Web"):
        url = extract_kiosk_url(argv)
        if not url:
            self.show_error("El kiosco web necesita una URL en el comando del tile.")
            return

        def launch():
            use_labwc = shutil.which("labwc") is not None
            settings = QSettings("MediaCenter", "MediaCenterUI")
            overlay_controls = settings.value("kiosk/overlay_controls", True, type=bool)
            keyboard_close_on_accept = settings.value("keyboard/close_on_accept", False, type=bool)
            command, env = wpe_kiosk_launch(
                url,
                title=title,
                accent=self.config["ui"]["accent"],
                use_labwc=use_labwc,
                nested=True,
                scale=self._scale,
                overlay_controls=overlay_controls,
                keyboard_close_on_accept=keyboard_close_on_accept,
            )
            return self.service.launch(command, env=env)

        self.open_desktop_application(launch, background=True, kiosk=True)

    def _check_text_click(self, x, y):
        import sys
        if self._text_probe is not None:
            self._text_probe.kill()
        desktop = self.controller.desktop
        probe = QProcess(self)
        self._text_probe = probe

        def finish(*_):
            probe.deleteLater()
            if self._text_probe is not probe:
                return
            self._text_probe = None
            if (desktop is not None and self.controller.desktop is desktop
                    and not self.controller.shortcut_open and not desktop.held_buttons
                    and bytes(probe.readAllStandardOutput()).strip() == b"editable"):
                self.open_shortcut_menu()
                self.shortcut_menu.open_keyboard()

        probe.finished.connect(finish)
        probe.errorOccurred.connect(lambda error: finish() if error == QProcess.ProcessError.FailedToStart else None)
        timeout = QTimer(probe)
        timeout.setSingleShot(True)
        timeout.timeout.connect(probe.kill)
        timeout.start(1500)
        probe.start(sys.executable, ["-m", "media_center.input.text_target", str(x), str(y)])

    def open_shortcut_menu(self):
        if self.controller.desktop is None:
            return
        if self.shortcut_menu is None:
            self.shortcut_menu = ShortcutMenu(self._scale or 1)
            self.shortcut_menu.return_requested.connect(self.shortcut_return)
            self.shortcut_menu.closed.connect(self.shortcut_closed)
            self.shortcut_menu.typed.connect(self.external_text.send)
            self.external_text.keyboard_panel = self.shortcut_menu
            self.shortcut_menu.keyboard_opened.connect(lambda: setattr(self.controller, 'keyboard_active', True))
            self.shortcut_menu.keyboard_opened.connect(lambda: self.desktop_hotkey.set_escape_active(True))
            self.shortcut_menu.keyboard_closed.connect(lambda: self.desktop_hotkey.set_escape_active(False))
        if self.shortcut_menu.is_open():
            self.shortcut_menu.close_panel()
            return
        self.desktop_hint.hide()
        self.hint_timer.stop()
        self.controller.desktop.release_buttons()
        self.controller.shortcut_open = True
        self.controller.direction = (0, 0)
        self.shortcut_menu.battery.set_level(self.controller_battery)
        self.shortcut_menu.show_menu(self.screen())

    def shortcut_closed(self):
        self.desktop_hotkey.set_escape_active(False)
        self.controller.keyboard_active = False
        self.controller.shortcut_open = False
        self.controller.direction = (0, 0)
        if self.controller.desktop is not None:
            self.hint_collapsed = True
            self.update_collapsed_hint()
            area = self.screen().availableGeometry()
            self.desktop_hint.move(area.right() - self.desktop_hint.width() - 16,
                                   area.bottom() - self.desktop_hint.height() - 16)
            self.desktop_hint.setWindowOpacity(.5)
            self.desktop_hint.show()
            self.raise_return_hint()

    def _close_external_keyboard(self):
        if self.shortcut_menu is not None and self.shortcut_menu.is_open() and self.shortcut_menu.in_keyboard:
            self.shortcut_menu.close_panel()

    def _controller_text_focus(self, _old, focused):
        if focused is not self.keyboard_auto_skip:
            self.keyboard_auto_skip = None
        if not isinstance(focused, QLineEdit) or not self.isAncestorOf(focused):
            return
        if self.last_input != "controller" or self.controller.keyboard_active:
            return
        if self.keyboard_overlay is not None and self.keyboard_overlay.isAncestorOf(focused):
            return
        QTimer.singleShot(0, lambda target=focused: self._open_focused_text(target))

    def _open_focused_text(self, target):
        if (QApplication.focusWidget() is target and target is not self.keyboard_auto_skip
                and self.last_input == "controller" and not self.controller.keyboard_active):
            self.open_text_keyboard(target.text(), target.placeholderText() or target.accessibleName() or "Escribir",
                                    target.setText)

    def shortcut_return(self):
        process = self.kiosk_process
        if not process or process.poll() is not None:
            self.return_from_desktop()
            return
        if not self.watch_timer.isActive():
            return
        self.watch_timer.stop()
        self.window_watch = None
        self.desktop_hint.hide()

        def request_close():
            if process.poll() is not None:
                return False
            return close_process_windows(process.pid) or terminate_kiosk_process(process)

        self._kiosk_close.request(request_close, replace=True)
        attempts = 0

        def finish_close():
            nonlocal attempts
            if process is not self.kiosk_process:
                return
            if process.poll() is not None:
                self.return_from_desktop()
                return
            attempts += 1
            if attempts == 4:
                self._kiosk_close.request(request_close)
            if attempts >= 32:
                print("WPE/Cog no respondió al cierre normal del kiosco.", flush=True)
                self.return_from_desktop()
                QTimer.singleShot(600, lambda: self.show_error(
                    "WPE/Cog no respondió al cierre limpio. Ciérralo antes de abrir otro kiosco."))
                return
            QTimer.singleShot(250, finish_close)

        QTimer.singleShot(250, finish_close)

    def open_text_keyboard(self, value="", title="", accepted=None, cancelled=None):
        if self.keyboard_overlay is None:
            self.keyboard_overlay = KeyboardOverlay(self, self._scale or 1)
            self.keyboard_overlay.accepted.connect(lambda text: self.finish_text_keyboard(True, text))
            self.keyboard_overlay.cancelled.connect(lambda: self.finish_text_keyboard(False))
        self.keyboard_previous_focus = QApplication.focusWidget()
        self.keyboard_callbacks = (accepted, cancelled)
        self.controller.keyboard_active = True
        self.keyboard_overlay.open(value, title)

    def keyboard_controller_action(self, accept):
        if self.shortcut_menu is not None and self.shortcut_menu.is_open() and self.shortcut_menu.in_keyboard:
            keyboard = self.shortcut_menu.keyboard
        elif self.keyboard_overlay is not None and self.keyboard_overlay.isVisible():
            keyboard = self.keyboard_overlay.keyboard
        else:
            return
        keyboard.press_key("Aceptar" if accept else "Borrar")

    def finish_text_keyboard(self, accepted, text=""):
        self.controller.keyboard_active = False
        callbacks, self.keyboard_callbacks = self.keyboard_callbacks, None
        self.keyboard_overlay.close_overlay()
        focus, self.keyboard_previous_focus = self.keyboard_previous_focus, None
        if focus is not None:
            self.keyboard_auto_skip = focus
            focus.setFocus(Qt.FocusReason.OtherFocusReason)
        if callbacks:
            callback = callbacks[0 if accepted else 1]
            if callback:
                callback(text) if accepted else callback()

    def open_bluetooth(self):
        if self.bluetooth_dialog is None:
            self.bluetooth_dialog = BluetoothDialog(self)
            self.home_pages.addWidget(self.bluetooth_dialog)
            self.bluetooth_dialog.closed.connect(self.close_bluetooth)
        self.home_pages.setCurrentWidget(self.bluetooth_dialog)
        self.bluetooth_dialog.open_session()

    def close_bluetooth(self):
        self.home_pages.setCurrentWidget(self.carousel_page if self.active_theme == "carousel" else self.classic_page)
        self._focus_card()

    def launch_configured_tile(self, argv: list[str], background: bool) -> None:
        self.open_desktop_application(lambda: self.service.launch(argv), background=background)

    def _set_cursor_hidden(self, hidden: bool) -> None:
        self.cursor_visibility.set_hidden(hidden)
        if hidden:
            self.setCursor(Qt.CursorShape.BlankCursor)
            if not self._cursor_override_active:
                QApplication.setOverrideCursor(Qt.CursorShape.BlankCursor)
                self._cursor_override_active = True
        else:
            self.unsetCursor()
            if self._cursor_override_active:
                QApplication.restoreOverrideCursor()
                self._cursor_override_active = False

    def enter_desktop(self) -> None:
        self._set_cursor_hidden(False)
        self.desktop_seen_external = False
        self.controller.enter_desktop()
        self.suspend_visuals()
        self.hide()
        self.enable_return_hint()

    def enable_return_hint(self):
        if not self.desktop_hotkey.start():
            print("No se pudo registrar Ctrl + Alt + M; puede estar ocupado.", flush=True)
        self.show_return_hint()

    def show_return_hint(self):
        self.hint_collapsed = False
        self.hint_timer.stop()
        self.hint_animation.stop()
        self.hint_fade.stop()
        self.desktop_hint.setWindowOpacity(0.5)
        self.desktop_hint.setText(self.desktop_hint.controller_chord() + "  /  Ctrl + Alt + M   ·   Volver al Media Center")
        screen = self.screen()
        if screen is None:
            return
        self.desktop_hint.adjustSize()
        area = screen.availableGeometry()
        self.desktop_hint.move(area.right() - self.desktop_hint.width() - 24,
                               area.center().y() - self.desktop_hint.height() // 2)
        self.desktop_hint.show()
        self.desktop_hint.raise_()
        QTimer.singleShot(800, self.raise_return_hint)
        self.hint_timer.start(3000)

    def raise_return_hint(self):
        if self.desktop_hint.isVisible():
            self.desktop_hint.raise_()

    def collapse_desktop_hint(self):
        screen = self.screen()
        if screen is None or not self.desktop_hint.isVisible():
            return
        area = screen.availableGeometry()
        text = self.desktop_hint.controller_chord() if self.last_input == "controller" else "Ctrl + Alt + M"
        end = self.size_for_return_hint(text).width()
        rect = self.desktop_hint.geometry()
        target = rect.__class__(area.right() - end - 16, area.bottom() - rect.height() - 16,
                                end, rect.height())
        self.hint_animation.setStartValue(rect)
        self.hint_animation.setEndValue(target)
        self.hint_fade.setStartValue(0.5)
        self.hint_fade.setEndValue(0.5)
        self.hint_fade.start()
        self.hint_animation.start()

    def finish_collapse_hint(self):
        self.hint_collapsed = True
        self.update_collapsed_hint()

    def desktop_controller_activity(self):
        self.set_input_mode("controller")
        if self.desktop_hotkey.display:
            self.desktop_hotkey.previous_keys, self.desktop_hotkey.previous_buttons = self.desktop_hotkey.snapshot()

    def set_input_mode(self, mode):
        if self.last_input != mode:
            self.last_input = mode
            if self.hint_collapsed:
                self.update_collapsed_hint()

    def update_collapsed_hint(self):
        text = self.desktop_hint.controller_chord() if self.last_input == "controller" else "Ctrl + Alt + M"
        self.desktop_hint.setText(text)
        screen = self.screen()
        if screen is not None:
            area = screen.availableGeometry()
            self.desktop_hint.resize(self.size_for_return_hint(text))
            self.desktop_hint.move(area.right() - self.desktop_hint.width() - 16,
                                   area.bottom() - self.desktop_hint.height() - 16)

    def size_for_return_hint(self, text):
        previous = self.desktop_hint.text()
        self.desktop_hint.setText(text)
        self.desktop_hint.ensurePolished()
        size = self.desktop_hint.sizeHint()
        self.desktop_hint.setText(previous)
        return size

    def eventFilter(self, watched, event):
        if event.type() in (
            QEvent.Type.KeyPress,
            QEvent.Type.MouseButtonPress,
            QEvent.Type.MouseMove,
            QEvent.Type.Wheel,
        ):
            if getattr(self, "_screen_sleeping", False):
                self.wake_screen_sleep()
                return True
            self._reset_screen_sleep_timer()
        if (isinstance(watched, (QDialog, SystemSettings)) and self.isAncestorOf(watched)
                and event.type() in (QEvent.Type.Show, QEvent.Type.Hide)):
            QTimer.singleShot(0, self._update_quick_ribbon_visibility)
        if getattr(self, "_home_ready", False) and event.type() in (
                QEvent.Type.Enter, QEvent.Type.Leave, QEvent.Type.KeyPress):
            buttons = self._header_buttons()
            page = self.carousel_page
            ribbon = (page.scroll or page.quick_ribbon) if page is not None else None
            controls = (*buttons, ribbon)
            if watched in buttons:
                if event.type() == QEvent.Type.Enter:
                    self._header_keyboard_active = False
                    self._set_header_expanded(buttons, True)
                    self._set_header_caption(buttons, buttons.index(watched))
                elif event.type() == QEvent.Type.Leave:
                    QTimer.singleShot(120, lambda b=buttons: self._collapse_header_if_left(b))
            elif watched is ribbon and event.type() == QEvent.Type.Enter:
                self._header_keyboard_active = False
                self.carousel_header_index = None
                self._set_header_expanded(buttons, False)
            if watched in controls and event.type() == QEvent.Type.KeyPress:
                directions = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0),
                              Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}
                if event.key() in directions:
                    self.move_focus(*directions[event.key()])
                    return True
        if event.type() in (QEvent.Type.KeyPress, QEvent.Type.MouseButtonPress) and event.spontaneous():
            if hasattr(self, "last_input"):
                self.set_input_mode("keyboard")
        return super().eventFilter(watched, event)

    def _update_quick_ribbon_visibility(self):
        if getattr(self, "carousel_page", None) is None:
            return
        ribbon = self.carousel_page.quick_ribbon
        if ribbon is None:
            return
        settings_visible = self.system_settings is not None and self.system_settings.isVisible()
        dialog_visible = any(dialog.isVisible() for dialog in self.findChildren(QDialog))
        ribbon.setVisible(not (settings_visible or dialog_visible))

    def _header_contains_cursor(self, buttons):
        pos = QCursor.pos()
        return any(button.isVisible() and button.rect().contains(button.mapFromGlobal(pos)) for button in buttons)

    def _set_header_expanded(self, buttons, expanded):
        key = buttons[0]
        dropdown = getattr(self, "header_dropdown", None)
        if key not in self._header_animations:
            effects = []
            for button in buttons[1:]:
                effect = QGraphicsOpacityEffect(button)
                effect.setOpacity(1 if expanded else 0)
                button.setGraphicsEffect(effect)
                button.setVisible(expanded)
                effects.append(effect)
            if dropdown is not None:
                dropdown.setVisible(expanded)
                if expanded:
                    self._position_header_dropdown()
            animation = QVariantAnimation(self)
            animation.setDuration(300)
            animation.setEasingCurve(QEasingCurve.Type.Linear)
            def update_faces(value, e=effects):
                step = 45 if len(e) > 2 else 90
                span = max(1, 300 - step * max(0, len(e) - 1))
                for index, effect in enumerate(e):
                    progress = max(0.0, min(1.0, (float(value) * 300 - index * step) / span))
                    effect.setOpacity(progress * progress * (3 - 2 * progress))
            animation.valueChanged.connect(update_faces)
            self._header_animations[key] = [animation, effects, expanded]
            def finish(b=buttons, k=key, d=dropdown):
                if not self._header_animations[k][2]:
                    for button in b[1:]:
                        button.hide()
                    if d is not None:
                        d.hide()
            animation.finished.connect(finish)
            return
        animation, effects, previous = self._header_animations[key]
        if previous == expanded:
            return
        self._header_animations[key][2] = expanded
        animation.stop()
        start = animation.currentValue()
        if start is None:
            start = 1.0 if previous else 0.0
        start = float(start)
        if expanded:
            for button in buttons[1:]:
                button.show()
            if dropdown is not None:
                dropdown.show()
                self._position_header_dropdown()
        animation.setStartValue(start)
        animation.setEndValue(1.0 if expanded else 0.0)
        animation.setDuration(max(1, round(300 * abs((1.0 if expanded else 0.0) - start))))
        animation.start()

    def _collapse_header_if_left(self, buttons):
        if buttons[0] is not self.settings_button:
            return
        if not self._header_contains_cursor(buttons) and not self._header_keyboard_active:
            self._set_header_caption(buttons, None)
            self._set_header_expanded(buttons, False)
            if self.carousel_page is not None and self.carousel_header_index is not None:
                self.carousel_header_index = None
                self._focus_card()
            elif self.classic_page is not None and self.focus_index >= len(self.cards):
                self.focus_index = 0
                self._focus_card()
            elif any(button.hasFocus() for button in buttons):
                if self.carousel_page is not None:
                    (self.carousel_page.scroll or self.carousel_page).setFocus(Qt.FocusReason.OtherFocusReason)
                elif self.cards:
                    self.cards[self.focus_index].setFocus(Qt.FocusReason.OtherFocusReason)

    def _set_header_caption(self, buttons, index):
        label = self.header_caption
        texts = ("Opciones", "Cerrar Media Center", "Cerrar sesión", "Suspender pantalla", "Reiniciar", "Apagar")
        text = texts[index] if index is not None and 0 <= index < len(texts) else ""
        if label not in self._caption_animations:
            effect = QGraphicsOpacityEffect(label)
            effect.setOpacity(0)
            label.setGraphicsEffect(effect)
            animation = QVariantAnimation(self)
            animation.setDuration(170)
            animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
            animation.valueChanged.connect(lambda value, e=effect: e.setOpacity(float(value)))
            self._caption_animations[label] = [animation, effect, ""]
        animation, effect, previous = self._caption_animations[label]
        if previous == text:
            return
        self._caption_animations[label][2] = text
        animation.stop()
        start = effect.opacity()
        if text:
            label.setText(text)
            start = 0.0
        animation.setStartValue(start)
        animation.setEndValue(1.0 if text else 0.0)
        animation.start()

    def _try_launch(self, launch) -> bool:
        self._launching = True
        self.service.last_process = None
        try:
            if launch() is not False:
                return True
        except Exception as exc:
            self.show_error(f"No se pudo iniciar la aplicación: {exc}")
        finally:
            self._launching = False
        self.return_from_desktop()
        return False

    def _launch_busy(self) -> bool:
        return (self._handoff_pending or self._launching or self._visuals_suspended or self.fade_callback is not None
                or self.window_watch is not None or self.returning_to_menu)

    def open_desktop_application(self, launch, *, background=False, kiosk=False) -> None:
        if self._launch_busy():
            return

        def start():
            self._set_cursor_hidden(False)
            if launch() is False:
                return False
            if kiosk:
                self.kiosk_process = self.service.last_process
            self.desktop_seen_external = False
            self.controller.enter_desktop()
            self._watch_external_window()
            self.enable_return_hint()
            return True

        if background:
            self.fade_then_launch(start)
            return
        self.controller.release()
        if self._try_launch(start):
            self.suspend_visuals()
            self.lower()

    def _set_quick_suspended(self, suspended: bool) -> None:
        ribbon = getattr(self.carousel_page, "quick_ribbon", None)
        root = ribbon.rootObject() if ribbon is not None else None
        if root is not None:
            root.setProperty("suspended", suspended)

    def suspend_visuals(self):
        """Stop hidden UI work while keeping input, process monitoring and hints alive."""
        if self._visuals_suspended:
            return
        self._visuals_suspended = True
        self.background_surface.suspend_rendering()
        self._set_quick_suspended(True)
        excluded = (self.fade_animation, self.hint_animation, self.hint_fade)
        self._paused_visual_animations = []
        for animation in self.findChildren(QAbstractAnimation):
            if animation not in excluded and animation.state() == QAbstractAnimation.State.Running:
                animation.pause()
                self._paused_visual_animations.append(animation)
        timers = [self.clock_timer, self.identity_timer]
        if self.options_dialog is not None:
            timers.append(self.options_dialog.clock_timer)
        timers.extend(label._timer for label in self.findChildren(MarqueeLabel))
        self._paused_visual_timers = []
        for timer in timers:
            if timer.isActive():
                timer.stop()
                self._paused_visual_timers.append(timer)
        self._frozen_widgets = []
        for widget in (self.background_surface, self.options_dialog, self.system_settings,
                       self.tile_manager, self.power_dialog, self.resync_panel):
            if widget is not None and widget.updatesEnabled():
                widget.setUpdatesEnabled(False)
                self._frozen_widgets.append(widget)

    def resume_visuals(self):
        if not self._visuals_suspended:
            return
        self._visuals_suspended = False
        self._set_quick_suspended(False)
        for widget in self._frozen_widgets:
            try:
                widget.setUpdatesEnabled(True)
            except RuntimeError:
                pass
        self._frozen_widgets.clear()
        self.background_surface.resume_rendering()
        for timer in self._paused_visual_timers:
            try:
                timer.start()
            except RuntimeError:
                pass
        self._paused_visual_timers.clear()
        for animation in self._paused_visual_animations:
            try:
                if animation.state() == QAbstractAnimation.State.Paused:
                    animation.resume()
            except RuntimeError:
                pass
        self._paused_visual_animations.clear()
        self.update_clock()
        self.update_identity()
        if self.options_dialog is not None:
            self.options_dialog._update_clocks()

    def _watch_external_window(self):
        self.window_watch = WindowWatch()
        self._external_process = self.service.last_process
        self.watch_timer.start()

    def _check_external_window(self):
        self.raise_return_hint()
        if self.kiosk_process is not None:
            code = self.kiosk_process.poll()
            if code is not None:
                self.return_from_desktop()
                if code != 0:
                    QTimer.singleShot(600, lambda: self.show_error(
                        f"WPE/Cog se cerró con el código {code}. Revisa el perfil del kiosco."))
                return
        elif self._external_process is not None:
            code = self._external_process.poll()
            if code is not None:
                self._external_process = None
                # A successful launcher may delegate to an existing window.
                if code:
                    self.return_from_desktop()
                    self.show_error(f"La aplicación terminó con código {code}.")
                    return
        watch = self.window_watch
        if watch is not None:
            own_id = int(self.winId())
            self._window_query.request(lambda: (watch, watch.closed(own_id)))

    def _window_checked(self, result):
        watch, closed = result
        if watch is self.window_watch and closed:
            self.return_from_desktop()

    def return_from_desktop(self) -> None:
        self.resume_visuals()
        if self.shortcut_menu is not None and self.shortcut_menu.is_open():
            self.shortcut_menu.close_panel()
        self.kiosk_process = None
        self.desktop_hotkey.stop()
        self.hint_timer.stop()
        self.hint_animation.stop()
        self.hint_fade.stop()
        self.desktop_hint.hide()
        self._set_cursor_hidden(True)
        self.watch_timer.stop()
        self.window_watch = None
        self._external_process = None
        self.controller.leave_desktop()
        self.desktop_seen_external = False
        self.showFullScreen() if self.config["ui"].get("fullscreen", True) else self.show()
        self.raise_()
        self.activateWindow()
        self.returning_to_menu = True
        self.controller.acquire()
        if self.fade_surface.isVisible():
            self.restore_from_fade()
        else:
            self.returning_to_menu = False

    def _finish_fade(self) -> None:
        callback, self.fade_callback = self.fade_callback, None
        if callback:
            callback()

    def fade_then_launch(self, launch) -> None:
        if self._launch_busy():
            return
        self.controller.release()
        self.fade_surface.setGeometry(self.centralWidget().geometry())
        self.fade_effect.setOpacity(0)
        self.fade_surface.show()
        self.fade_surface.raise_()

        def start():
            if self._try_launch(launch):
                self.suspend_visuals()
                self.lower()

        self.fade_callback = start
        self.fade_animation.setStartValue(0.0)
        self.fade_animation.setEndValue(1.0)
        self.fade_animation.start()

    def restore_from_fade(self) -> None:
        def finish():
            self.fade_surface.hide()
            self.returning_to_menu = False
            self.controller.acquire()

        self.fade_callback = finish
        self.fade_animation.setStartValue(1.0)
        self.fade_animation.setEndValue(0.0)
        self.fade_animation.start()

    def start_moonlight(self, background: bool = True) -> None:
        if self._launch_busy():
            return
        self._set_cursor_hidden(True)
        if background:
            self.fade_then_launch(self.service.open_moonlight)
            return
        self.controller.release()
        if self._try_launch(self.service.open_moonlight):
            self.suspend_visuals()
            self.hide()

    def open_system_settings(self) -> None:
        if self.system_settings is None:
            self.system_settings = SystemSettings(self)
        self.system_settings.setGeometry(self.centralWidget().geometry())
        self.system_settings.show()
        self.system_settings.raise_()
        fade_in_widget(self.system_settings)
        self.system_settings.setFocus()

    def open_options(self) -> None:
        if self.options_dialog is None:
            self.options_dialog = ThemeOptionsDialog(self)
            self.options_dialog.finished.connect(self._restore_carousel_focus)
        self.options_dialog.pages.setCurrentWidget(self.options_dialog.options_page)
        self.options_dialog.options_index = 0
        self.options_dialog._focus_option()
        self.options_dialog.setGeometry(self.centralWidget().geometry())
        self.options_dialog.show()
        self.options_dialog.raise_()
        fade_in_widget(self.options_dialog)
        self.options_dialog.setFocus()

    def _restore_carousel_focus(self, _result: int) -> None:
        if self.active_theme == "carousel":
            self.carousel_header_index = None
            self._focus_card()

    def _on_controller_activity(self) -> None:
        self.set_input_mode("controller")
        if getattr(self, "_screen_sleeping", False):
            self.wake_screen_sleep()
            return
        self._reset_screen_sleep_timer()

    def apply_screen_sleep_timeout(self, minutes: int) -> None:
        self._screen_sleep_minutes = normalize_screen_sleep_minutes(minutes)
        self._reset_screen_sleep_timer()

    def apply_screen_drm_wake_reset(self, enabled: bool) -> None:
        self._screen_drm_wake_reset = bool(enabled)

    def _reset_screen_sleep_timer(self) -> None:
        timer = getattr(self, "_screen_sleep_timer", None)
        if timer is None:
            return
        minutes = getattr(self, "_screen_sleep_minutes", 0)
        if minutes <= 0 or getattr(self, "_screen_sleeping", False):
            timer.stop()
            return
        timer.start(minutes * 60 * 1000)

    def _on_screen_sleep_timeout(self) -> None:
        if self._screen_sleeping or not self.isVisible() or self.isMinimized() or self._launch_busy():
            self._reset_screen_sleep_timer()
            return
        self.enter_screen_sleep()

    def request_screen_sleep(self) -> None:
        buttons = self._header_buttons()
        self._header_keyboard_active = False
        self._set_header_caption(buttons, None)
        self._set_header_expanded(buttons, False)
        QTimer.singleShot(150, self.enter_screen_sleep)

    def enter_screen_sleep(self) -> None:
        if self._screen_sleeping:
            return
        self._screen_sleeping = True
        self._screen_sleep_timer.stop()
        self._screen_sleep_overlay.setGeometry(self.rect())
        self._screen_sleep_overlay.show()
        self._screen_sleep_overlay.raise_()
        self.suspend_visuals()
        set_display_dpms(False, native_display=self.native_display)

    def wake_screen_sleep(self) -> None:
        if not self._screen_sleeping:
            return
        self._screen_sleeping = False
        if self.native_display and self._screen_drm_wake_reset and self.restart_focus_path:
            self.restart_interface(DRM_HOTPLUG_RESTART_STATUS)
            return
        set_display_dpms(True, native_display=self.native_display)
        self._screen_sleep_overlay.hide()
        self.resume_visuals()
        self._reset_screen_sleep_timer()

    def logout_to_lightdm(self) -> None:
        if self.native_display:
            self.show_runtime_notice("Usa Cerrar para salir de Whale en EGLFS.")
            return
        self.request_power_action("logout")

    def perform_confirmed_action(self, action: str) -> None:
        if action == "close":
            self._close_confirmed = True
            self.close()
        elif action == "logout":
            self._close_confirmed = True
            self._perform_logout()
        else:
            self.service.system_action(action)

    def _perform_logout(self) -> None:
        self.controller.release()
        self.service.launch(["xfce4-session-logout", "--logout", "--fast"])
        QTimer.singleShot(5000, lambda: setattr(self, "_close_confirmed", False))

    def open_quick_menu(self) -> None:
        if self.native_display:
            self.open_options()
            return
        if self.options_dialog is not None and self.options_dialog.isVisible():
            return
        if not hasattr(self, "quick_menu"):
            self.quick_menu = QMenu(self)
            self.quick_menu.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
            self.quick_menu.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
            self.quick_menu.setObjectName("quickMenu")
            self.quick_menu_base_style = themed_stylesheet("""
                QMenu#quickMenu { background: #394454; color: #eef1f7; border: 2px solid #3a4353; border-radius: 14px; padding: 8px; font-size: 20px; }
                QMenu#quickMenu::item { color: #dce2ed; background: transparent; padding: 16px 36px 16px 18px; margin: 3px; min-width: 280px; border: 2px solid transparent; border-radius: 9px; }
                QMenu#quickMenu::item:selected { color: #ffffff; background: #252f43; border: 2px solid #91adff; }
            """)
            self.quick_menu.setStyleSheet(self.quick_menu_base_style)
            self.quick_menu_fade = QPropertyAnimation(self.quick_menu, b"windowOpacity", self)
            self.quick_menu_fade.setDuration(420)
            self.quick_menu_fade.setEasingCurve(QEasingCurve.Type.InOutCubic)
            self.quick_menu.aboutToHide.connect(self._quick_menu_hidden)
            settings_action = self.quick_menu.addAction("⚙   Opciones")
            settings_action.triggered.connect(lambda checked=False: QTimer.singleShot(80, self.open_options))
            system_action = self.quick_menu.addAction("▣   Ajustes del sistema")
            system_action.triggered.connect(lambda checked=False: QTimer.singleShot(80, self.open_system_settings))
            manage_action = self.quick_menu.addAction("▤   Gestionar tiles")
            manage_action.triggered.connect(lambda checked=False: QTimer.singleShot(80, self.open_tile_manager))
            reboot_action = self.quick_menu.addAction("↻   Reiniciar")
            reboot_action.triggered.connect(lambda checked=False: self.request_power_action("reboot"))
            poweroff_action = self.quick_menu.addAction("⏻   Apagar")
            poweroff_action.triggered.connect(lambda checked=False: self.request_power_action("poweroff"))
        actions = self.quick_menu.actions()
        if actions:
            self.quick_menu.setActiveAction(actions[0])
        scale = self._scale or 1.0
        self.quick_menu.setStyleSheet(scale_stylesheet(self.quick_menu_base_style, scale, menu_text=True))
        button = self.settings_button
        self._quick_menu_button = button
        button.setStyleSheet("QToolButton#settingsButton { color: #ffffff; background: #55401b; "
                             "border: 3px solid #ffd36b; border-radius: 14px; }")
        menu_size = self.quick_menu.sizeHint()
        screen = button.screen().availableGeometry()
        x = max(screen.left(), min(screen.right() - menu_size.width(), button.mapToGlobal(button.rect().center()).x() - menu_size.width() // 2))
        y = max(screen.top(), min(screen.bottom() - menu_size.height(), button.mapToGlobal(button.rect().bottomLeft()).y()))
        self.quick_menu.setWindowOpacity(0.0)
        self.quick_menu.popup(QPoint(x, y))
        self.quick_menu_fade.stop()
        self.quick_menu_fade.setStartValue(0.0)
        self.quick_menu_fade.setEndValue(1.0)
        self.quick_menu_fade.start()
        self.quick_menu.setFocus(Qt.FocusReason.PopupFocusReason)
        if actions:
            self.quick_menu.setActiveAction(actions[0])

    def _quick_menu_hidden(self):
        self.quick_menu_fade.stop()
        if getattr(self, "_quick_menu_button", None) is not None:
            self._quick_menu_button.setStyleSheet("")
            self._quick_menu_button = None

    def open_volume_configurator(self) -> None:
        if "volumes" in os.environ.get(ACTIONS_ENV, "").split(","):
            if self._queue_session_handoff("volumes", VOLUME_OPTION_ID):
                return
        if self.native_display:
            self.show_runtime_notice("La configuración de volúmenes requiere X11.")
            return
        if getattr(self, "volume_process", None) is not None:
            return
        self.volume_backdrop = QWidget()
        self.volume_backdrop.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self.volume_backdrop.setStyleSheet("background: #0b0e14;")
        self.volume_backdrop.showFullScreen()
        self.volume_backdrop.raise_()
        self.controller.release()
        self.volume_process = QProcess(self)
        self.volume_process.finished.connect(self._volume_configurator_finished)
        self.volume_process.errorOccurred.connect(self._volume_configurator_error)
        env = QProcessEnvironment.systemEnvironment()
        env.insert(CONTROLLER_POLICY_ENV, "enabled" if self.controller.capture_allowed else "disabled")
        self.volume_process.setProcessEnvironment(env)
        self.volume_process.start(sys.executable, list(VOLUME_ARGS))

    def open_x11_failsafe(self) -> None:
        if os.environ.get(X11_FAILSAFE_ENV) == "1":
            QTimer.singleShot(0, lambda: self._finish_session_handoff(RETURN_FROM_FAILSAFE_STATUS))
            return
        if "failsafe" in os.environ.get(ACTIONS_ENV, "").split(","):
            if self._queue_session_handoff("failsafe", "options:x11-failsafe"):
                return
        if self.native_display:
            self.show_runtime_notice("El modo X11-Fallback requiere iniciar Whale con el supervisor.")
        else:
            self.show_runtime_notice("Whale ya está en modo X11.")

    def focus_volume_option(self) -> None:
        self.open_options()
        options = self.options_dialog
        options.options_index = options.option_tiles.index(options.volume_option)
        options._focus_option()

    def _volume_configurator_error(self, error) -> None:
        if error == QProcess.ProcessError.FailedToStart:
            self._volume_configurator_finished()
            self.show_error("No se pudo abrir Volumen de automontaje.")

    def _volume_configurator_finished(self, *_args) -> None:
        process = getattr(self, "volume_process", None)
        if process is None:
            return
        self.volume_process = None
        process.deleteLater()
        self.volume_backdrop.close()
        self.volume_backdrop.deleteLater()
        self.volume_backdrop = None
        self.focus_volume_option()
        self.raise_()
        self.activateWindow()
        self.controller.acquire()

    def open_tile_manager(self) -> None:
        if hasattr(self, "quick_menu"):
            self.quick_menu.close()
        try:
            with _tile_write_lock():
                catalog_revision = _tile_revision(tile_catalog_path())
                order_revision = _tile_revision(CarouselHomePage._order_path())
                catalog = load_tile_catalog(self.config, migrate_on_load=False)
        except OSError as error:
            if self.tile_manager is not None and self.tile_manager.isVisible():
                self.tile_manager.show_save_problem("No se pudieron recargar los tiles", str(error))
            else:
                self.show_error(f"No se pudo cargar el editor de tiles: {error}")
            return

        order = CarouselHomePage._parse_order(catalog, order_revision)
        if self.tile_manager is not None:
            self.tile_manager.hide()
            self.tile_manager.deleteLater()
        self.tile_manager = TileManager([catalog[index] for index in order], self)
        self.tile_editor_revisions = (catalog_revision, order_revision)
        self.tile_manager.saveRequested.connect(self.save_managed_tiles)
        self.tile_manager.setGeometry(self.centralWidget().geometry())
        self.tile_manager.show()
        self.tile_manager.raise_()
        fade_in_widget(self.tile_manager)
        self.tile_manager.setFocus()

    def save_managed_tiles(self) -> None:
        editor = self.tile_manager
        if editor is None:
            return
        try:
            _save_tile_editor(editor.items, self.tile_editor_revisions)
        except TileRevisionConflict:
            editor.show_save_problem(
                "Los tiles cambiaron",
                "Otra sesión modificó los tiles o su orden. Recargar descarta tus cambios.",
                self.open_tile_manager,
            )
            return
        except OSError as error:
            editor.show_save_problem("No se pudieron guardar los tiles", str(error))
            return

        editor.accept()
        self.restart_interface()

    def request_power_action(self, action: str) -> None:
        if self.power_dialog is None:
            self.power_dialog = PowerConfirmationDialog(action, self)
            self.power_dialog.confirmed.connect(self.perform_confirmed_action)
        else:
            self.power_dialog.action = action
            self.power_dialog.choices[1].setText({
                "reboot": "Reiniciar", "poweroff": "Apagar",
                "close": "Cerrar", "logout": "Cerrar sesión",
            }[action])
            title = self.power_dialog.findChild(QLabel, "powerQuestion")
            if title is not None:
                title.setText({
                    "reboot": "¿Quieres reiniciar el equipo?", "poweroff": "¿Quieres apagar el equipo?",
                    "close": "¿Quieres cerrar Media Center?", "logout": "¿Quieres cerrar la sesión?",
                }[action])
        self.power_dialog.selected = 0
        self.power_dialog._focus_choice()
        self.power_dialog.setGeometry(self.centralWidget().geometry())
        self.power_dialog.show()
        self.power_dialog.raise_()
        fade_in_widget(self.power_dialog)
        self.power_dialog.setFocus()

    def apply_theme(self, theme_id: str) -> None:
        if theme_id not in ("classic", "carousel"):
            return
        QSettings("MediaCenter", "MediaCenterUI").setValue("theme", theme_id)
        if theme_id == self.active_theme:
            return
        old = self.carousel_page or self.classic_page
        if self.carousel_page is not None:
            self.focus_index = old.tile_app_indices[old.selected]
        elif self.focus_index >= len(self.cards):
            self.focus_index = 0
        identity = self.identity_title.text(), self.identity_detail.text()
        self._home_ready = False
        for animations in (self._header_animations, self._caption_animations):
            for animation, *_ in animations.values():
                animation.stop()
                animation.deleteLater()
            animations.clear()
        self._header_keyboard_active = False
        self.carousel_header_index = None
        self.active_theme = theme_id
        self._build_home()
        self.home_pages.removeWidget(old)
        old.deleteLater()
        self._set_identity(identity)
        self._render_controller_identity()
        if self.carousel_page is not None:
            page = self.carousel_page
            page.selected = page.tile_app_indices.index(self.focus_index)
            page._update_selected()
            self._update_quick_ribbon_visibility()
        self._scale_home(self._scale or 1.0)
        self._focus_card()

    def activate_card(self, index: int) -> None:
        if self.active_theme == "classic":
            self.focus_index = index
            self._focus_card()
        self._activate_app(index)

    def show_runtime_notice(self, message: str, duration: int = 5000) -> None:
        if not hasattr(self, "runtime_notice"):
            self.runtime_notice = QLabel(self.centralWidget())
            self.runtime_notice.setObjectName("runtimeNotice")
            self.runtime_notice.setTextFormat(Qt.TextFormat.PlainText)
            self.runtime_notice.setWordWrap(True)
            self.runtime_notice.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.runtime_notice.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            self.runtime_notice_timer = QTimer(self)
            self.runtime_notice_timer.setSingleShot(True)
            self.runtime_notice_timer.timeout.connect(self.runtime_notice.hide)
        if QSettings("MediaCenter", "MediaCenterUI").value("language", "es") == "en":
            message = EN.get(message, message)
        self.runtime_notice.setText(message)
        self._position_runtime_notice()
        self._position_header_dropdown()
        self.runtime_notice.show()
        self.runtime_notice.raise_()
        self.runtime_notice_timer.start(duration)

    def _position_runtime_notice(self) -> None:
        notice = getattr(self, "runtime_notice", None)
        if notice is None:
            return
        scale = self._scale or 1
        area = self.centralWidget().rect()
        notice.ensurePolished()
        margin = round(24 * scale)
        text_width = notice.fontMetrics().horizontalAdvance(notice.text())
        width = max(1, min(area.width() - 2 * margin, round(900 * scale), text_width + round(42 * scale)))
        height = max(round(48 * scale), notice.heightForWidth(width))
        notice.setGeometry((area.width() - width) // 2, max(0, area.height() - height - round(88 * scale)),
                           width, height)

    def show_error(self, message: str) -> None:
        QMessageBox.warning(self, "No se pudo completar", message)

    def on_moonlight_return(self) -> None:
        self.resume_visuals()
        self.desktop_hint.hide()
        self._set_cursor_hidden(True)
        self.watch_timer.stop()
        self.window_watch = None
        if self.controller.desktop is not None:
            self.controller.leave_desktop()
        self.showNormal() if not self.isFullScreen() else None
        if self.config["ui"].get("fullscreen", True):
            self.showFullScreen()
        self.activateWindow()
        self.raise_()
        if self.fade_surface.isVisible():
            self.restore_from_fade()
        else:
            self.controller.acquire()

    def go_back(self) -> None:
        if self.resync_panel.isVisible():
            self.resync_panel.go_back()
            return
        if self.system_settings is not None and self.system_settings.isVisible():
            self.system_settings.go_back()
            return
        if self.shortcut_menu is not None and self.shortcut_menu.is_open():
            self.shortcut_menu.close_panel()
            return
        if self.keyboard_overlay is not None and self.keyboard_overlay.isVisible():
            self.finish_text_keyboard(False)
            return
        if self.bluetooth_dialog is not None and self.bluetooth_dialog.isVisible():
            self.bluetooth_dialog.go_back()
            return
        if self.tile_manager is not None and self.tile_manager.isVisible():
            self.tile_manager.go_back()
            return
        if self.power_dialog is not None and self.power_dialog.isVisible():
            self.power_dialog.go_back()
            return
        if hasattr(self, "quick_menu") and self.quick_menu.isVisible():
            self.quick_menu.close()
            return
        if self.options_dialog is not None and self.options_dialog.isVisible():
            self.options_dialog.go_back()
            return
        if self.active_theme == "carousel":
            if self.carousel_header_index is not None:
                self.carousel_header_index = None
                self._focus_card()
            elif self.carousel_page.reordering:
                self.carousel_page.toggle_reorder()
            else:
                self.carousel_page.selected = 0
                self.carousel_page._update_selected()
                self.carousel_page._scroll_to_selected(False)
            return
        if self.isFullScreen():
            # B vuelve al inicio visual; no cierra accidentalmente el shell.
            self.focus_index = 0
            self._focus_card()

    def keyPressEvent(self, event) -> None:
        keymap = {
            Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0),
            Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1),
        }
        if event.key() in keymap:
            self.move_focus(*keymap[event.key()])
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.activate_focused()
        elif event.key() == Qt.Key.Key_E:
            self.toggle_carousel_reorder()
        elif event.key() == Qt.Key.Key_Escape:
            self.go_back()
        elif event.key() == Qt.Key.Key_F11:
            if not self.native_display:
                self.showNormal() if self.isFullScreen() else self.showFullScreen()
        else:
            super().keyPressEvent(event)

    def closeEvent(self, event) -> None:
        if not getattr(self, "_close_confirmed", False):
            event.ignore()
            QTimer.singleShot(0, lambda: self.request_power_action("close"))
            return
        if self.shortcut_menu is not None:
            self.shortcut_menu.close()
        self.watch_timer.stop()
        self.window_watch = None
        self.external_text.restore()
        self.desktop_hotkey.stop()
        self.desktop_hint.close()
        self._set_cursor_hidden(False)
        self.cursor_visibility.close()
        self.controller.close()
        super().closeEvent(event)

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.ActivationChange:
            QTimer.singleShot(120, self._sync_controller_grab)

    def _sync_controller_grab(self) -> None:
        if self._launching or self._handoff_pending or getattr(self, "volume_process", None) is not None:
            return
        from PySide6.QtWidgets import QApplication
        active = QApplication.activeWindow()
        popup = QApplication.activePopupWidget()
        own_window = active is self or (active is not None and self.isAncestorOf(active))
        own_popup = popup is not None and self.isAncestorOf(popup)
        if self.controller.desktop is not None:
            if self.shortcut_menu is not None and self.shortcut_menu.is_open():
                return
            if not (own_window or own_popup) or not self.isVisible():
                self.desktop_seen_external = True
                return
            if not self.desktop_seen_external:
                return
            self.return_from_desktop()
            return
        if (not self._visuals_suspended and self.isVisible() and (own_window or own_popup)
                and (self.returning_to_menu or not self.fade_surface.isVisible())):
            self.controller.acquire()
        else:
            self.controller.release()

