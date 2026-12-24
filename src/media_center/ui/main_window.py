from __future__ import annotations

from datetime import datetime
import json
import logging
import os
from pathlib import Path
import shlex
import shutil
import sys
import time

from PySide6.QtCore import (
    QAbstractAnimation, QEasingCurve, QEvent, QProcess, QProcessEnvironment, QPoint, QPropertyAnimation, QSettings, Qt,
    QTimer, QVariantAnimation, Signal,
)
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (
    QApplication, QDialog, QGraphicsOpacityEffect, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMessageBox,
    QMenu, QStackedWidget, QToolButton, QVBoxLayout, QWidget,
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
from .responsive import compute_scale, responsive_metrics, scale_stylesheet
from ..services.applications import ApplicationService
from ..services.display_sleep import (
    SCREEN_SLEEP_OPTIONS,
    normalize_screen_sleep_minutes,
    screen_sleep_label,
    set_display_dpms,
)
from ..services import tile_catalog as _tile_catalog
from ..services.tile_catalog import (
    DEFAULT_APP_ITEMS,
    DEFAULT_BUILTIN_TILES,
    TileRevisionConflict,
    _check_tile_revision,
    _save_bytes,
    _save_json,
    _save_tile_editor,
    _tile_revision,
    _tile_write_lock,
    carousel_order_path,
    load_carousel_order,
    load_tile_catalog,
    parse_carousel_order,
    save_tile_catalog,
    tile_catalog_path,
    write_carousel_order,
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
from .battery_indicator import BatteryIndicator
from .system_settings import SystemSettings
from .background import BackgroundSurface
from .controller_symbols import controller_chord
from .bluetooth_dialog import BluetoothDialog
from .text_keyboard import KeyboardOverlay
from .shortcut_menu import ShortcutMenu, ExternalTextSender
from .return_hint import ReturnHint
from .transitions import enable_page_fades, fade_in_widget
from .system_layer import (
    RuntimeNoticeBanner,
    SystemCurtainController,
    SystemHeader,
    SystemKeyboardController,
)
from .qml_bridge import (
    CAROUSEL_QML_PATH,
    CLASSIC_QML_PATH,
    TileListModel,
    WhaleController,
    create_quick_view,
)
from .widgets import (
    HeaderToolButton,
    MarqueeLabel,
    SELECTED_TILE_SIZE,
    STANDARD_TILE_SIZE,
    StorageStatus,
    header_container,
    home_breadcrumb,
    load_layout_config,
)
from .dialogs import (
    ColorSwatch,
    FileExplorerDialog,
    PowerConfirmationDialog,
    ResyncPanel,
    ThemeOptionsDialog,
    TileManagerDialog,
)

APP_ITEMS = DEFAULT_APP_ITEMS

class CarouselHomePage(QWidget):
    activateItem = Signal(int)
    optionsRequested = Signal()
    logoutRequested = Signal()

    def __init__(self, catalog: list[dict], storage_status=None, controller: WhaleController | None = None):
        super().__init__()
        self.setObjectName("root")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.scale = 1.0
        self.selected = 0
        self.logout_focused = False
        self.catalog = catalog
        self.controller = controller if controller is not None else WhaleController(self)
        self._owns_controller = controller is None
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
        self.system_header = SystemHeader("MEDIA  /  CARRUSEL", self, self)
        self.system_header.optionsRequested.connect(self.optionsRequested.emit)
        self.system_header.logoutRequested.connect(self.logoutRequested.emit)
        self.system_header.closeRequested.connect(lambda: self.window().request_power_action("close"))
        self.system_header.screenSleepRequested.connect(lambda: self.window().request_screen_sleep())
        self.system_header.rebootRequested.connect(lambda: self.window().request_power_action("reboot"))
        self.system_header.poweroffRequested.connect(lambda: self.window().request_power_action("poweroff"))
        self.settings = self.system_header.settings
        self.close_ui = self.system_header.close_ui
        self.logout = self.system_header.logout
        self.sleep_screen = self.system_header.sleep_screen
        self.reboot = self.system_header.reboot
        self.poweroff = self.system_header.poweroff
        self.clock = self.system_header.clock
        self.header_caption = self.system_header.caption
        self.header_widget = self.system_header.header_widget
        self.header_dropdown = self.system_header.dropdown
        layout.addWidget(self.header_widget)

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

        self.tile_app_indices = list(self.ordered_indices)
        self.controller.set_active_theme("carousel")
        self.controller.set_tiles(self.catalog, self.tile_app_indices)
        self.controller.refresh_theme_colors()
        self.controller.set_selected_index(self.selected)
        self.controller.set_reordering(self.reordering)
        self.controller.set_scale_factor(self.scale)
        self.quick_ribbon = create_quick_view(
            CAROUSEL_QML_PATH,
            self.controller,
            lambda: self.catalog,
            self,
        )
        if self._owns_controller:
            self.controller.tileActivated.connect(lambda index: self.select_app(self.tile_app_indices[index]))
            self.controller.moveRequested.connect(lambda dx, _dy: self.move_selection(dx))
            self.controller.reorderToggled.connect(self.toggle_reorder)
        layout.addWidget(self.quick_ribbon, 0, Qt.AlignmentFlag.AlignTop)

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

    @staticmethod
    def _order_path() -> Path:
        return _tile_catalog.carousel_order_path()

    @classmethod
    def _load_order(cls, catalog: list[dict]) -> list[int]:
        try:
            revision = _tile_revision(cls._order_path())
        except OSError:
            revision = None
        return cls._parse_order(catalog, revision)

    @staticmethod
    def _parse_order(catalog: list[dict], revision: bytes | None) -> list[int]:
        return parse_carousel_order(catalog, revision)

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
        item = self.catalog[app_index]
        self.detail_title.setText(item["name"])
        self.detail_text.setText(item["description"])
        self.hint.setText(
            "◀ ▶ / CAMBIAR POSICIÓN   ·   X / E / TERMINAR   ·   B / GUARDAR"
            if self.reordering else
            "◀ ▶ / MOVER LA CINTA   ·   A / ABRIR   ·   X / E / REORDENAR   ·   B / INICIO"
        )
        self._sync_quick_ribbon()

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

    def _move_selected_tile(self, target: int) -> None:
        previous = self.selected
        app_index = self.tile_app_indices.pop(previous)
        self.tile_app_indices.insert(target, app_index)
        self.selected = target
        self.controller.move_tile(previous, target)

    def _sync_quick_ribbon(self) -> None:
        if self.controller.tiles.ordered_app_indices() != self.tile_app_indices:
            self.controller.set_tiles(self.catalog, self.tile_app_indices)
        self.controller.set_selected_index(self.selected)
        self.controller.set_reordering(self.reordering)
        self.controller.set_scale_factor(self.scale)

    def toggle_reorder(self) -> None:
        self.reordering = not self.reordering
        self._update_selected(animate_sizes=True)

    def select_app(self, app_index: int) -> None:
        target = self.tile_app_indices.index(app_index)
        if target == self.selected:
            if self.reordering:
                self.toggle_reorder()
            else:
                self.activate_selected()
            return
        self.selected = target
        self._update_selected()

    def activate_selected(self) -> None:
        if self.reordering:
            self.toggle_reorder()
            return
        self.activateItem.emit(self.tile_app_indices[self.selected])

    def set_scale(self, scale: float, layout_config: dict | None = None) -> None:
        metrics = responsive_metrics(scale, layout_config)
        self.scale = metrics["scale_factor"]
        self.system_header.set_scale(self.scale, layout_config)
        margins = metrics["margins"]
        self.outer_layout.setContentsMargins(margins["left"], margins["top"], margins["right"], margins["bottom"])
        self.outer_layout.setSpacing(metrics["outer_spacing"])
        self.quick_ribbon.setFixedHeight(metrics["ribbon_height"])
        self._sync_quick_ribbon()

class MainWindow(QMainWindow):
    def __init__(self, config: dict, *, capture_allowed: bool | None = None):
        super().__init__()
        self.native_display = QApplication.platformName() == "eglfs"
        self.cursor_visibility = CursorVisibility(enabled=not self.native_display)
        self._cursor_override_active = False
        self.desktop_hotkey = DesktopHotkey(self)
        self.kiosk_process = None
        self.returning_to_menu = False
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
        self.whale_controller = WhaleController(self)
        self.whale_controller.tileActivated.connect(self._on_qml_tile_activated)
        self.whale_controller.tileSelected.connect(self._on_qml_tile_selected)
        self.whale_controller.moveRequested.connect(self.move_focus)
        self.whale_controller.reorderToggled.connect(self.toggle_carousel_reorder)
        self.focus_index = 0
        self.classic_quick_view = None
        self.system_header: SystemHeader | None = None
        self._build()
        self.notice_banner = RuntimeNoticeBanner(self.centralWidget(), self)
        self.curtain_controller = SystemCurtainController(self)
        self.curtain_controller.visibilityChanged.connect(self._update_quick_view_visibility)
        self.fade_surface = self.curtain_controller.fade_surface
        self.fade_effect = self.curtain_controller.fade_effect
        self.fade_animation = self.curtain_controller.fade_animation
        self.keyboard_controller = SystemKeyboardController(self, self.controller)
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
        self._screen_sleep_overlay = self.curtain_controller.sleep_overlay
        self._screen_sleep_timer = QTimer(self)
        self._screen_sleep_timer.setSingleShot(True)
        self._screen_sleep_timer.timeout.connect(self._on_screen_sleep_timeout)
        self._reset_screen_sleep_timer()

    @property
    def fade_callback(self):
        return self.curtain_controller.fade_callback

    @fade_callback.setter
    def fade_callback(self, value):
        self.curtain_controller.fade_callback = value

    @property
    def _handoff_curtain(self):
        return self.curtain_controller.handoff_curtain

    @_handoff_curtain.setter
    def _handoff_curtain(self, value):
        self.curtain_controller.handoff_curtain = value

    @property
    def keyboard_overlay(self):
        return self.keyboard_controller.overlay

    @keyboard_overlay.setter
    def keyboard_overlay(self, value):
        self.keyboard_controller.overlay = value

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

    def _on_qml_tile_activated(self, index: int) -> None:
        if self.carousel_page is not None:
            if 0 <= index < len(self.carousel_page.tile_app_indices):
                self.carousel_page.select_app(self.carousel_page.tile_app_indices[index])
            return
        if 0 <= index < len(self.tile_catalog):
            self.activate_card(index)

    def _on_qml_tile_selected(self, index: int) -> None:
        if self.carousel_page is not None:
            if 0 <= index < len(self.carousel_page.tile_app_indices):
                self.carousel_page.selected = index
                self.carousel_page._update_selected()
            return
        if 0 <= index < len(self.tile_catalog):
            self.focus_index = index
            self._focus_card()

    def _active_quick_view(self):
        if self.carousel_page is not None:
            return self.carousel_page.quick_ribbon
        return self.classic_quick_view

    def _build_home(self):
        self._home_ready = False
        self.classic_page = self.carousel_page = None
        self.classic_quick_view = None
        self.status = None
        if self.active_theme == "carousel":
            page = self.carousel_page = CarouselHomePage(self.tile_catalog, self.storage_status, self.whale_controller)
            page.optionsRequested.connect(self.open_quick_menu)
            page.logoutRequested.connect(self.logout_to_lightdm)
            page.activateItem.connect(self.activate_card)
            self.system_header = page.system_header
            self.settings_button = page.settings
            self.close_button = page.close_ui
            self.logout_button = page.logout
            self.sleep_button = page.sleep_screen
            self.reboot_button = page.reboot
            self.poweroff_button = page.poweroff
            self.header_dropdown = page.header_dropdown
            self.header_caption = page.header_caption
            self.clock = page.clock
            self.header_widget = page.header_widget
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
        self.system_header = SystemHeader("MEDIA  /  HOME", root, self)
        self.system_header.optionsRequested.connect(self.open_quick_menu)
        self.system_header.logoutRequested.connect(self.logout_to_lightdm)
        self.system_header.screenSleepRequested.connect(self.request_screen_sleep)
        self.system_header.closeRequested.connect(lambda: self.request_power_action("close"))
        self.system_header.rebootRequested.connect(lambda: self.request_power_action("reboot"))
        self.system_header.poweroffRequested.connect(lambda: self.request_power_action("poweroff"))
        self.top_layout = self.system_header.layout
        self.clock = self.system_header.clock
        self.header_caption = self.system_header.caption
        self.settings_button = self.system_header.settings
        self.logout_button = self.system_header.logout
        self.sleep_button = self.system_header.sleep_screen
        self.close_button = self.system_header.close_ui
        self.reboot_button = self.system_header.reboot
        self.poweroff_button = self.system_header.poweroff
        self.header_widget = self.system_header.header_widget
        self.header_dropdown = self.system_header.dropdown
        outer.addWidget(self.header_widget)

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

        self.whale_controller.set_active_theme("classic")
        self.whale_controller.set_tiles(self.tile_catalog)
        self.whale_controller.set_selected_index(self.focus_index)
        self.whale_controller.set_tiles_focused(True)
        self.whale_controller.set_reordering(False)
        self.whale_controller.refresh_theme_colors()
        self.classic_quick_view = create_quick_view(
            CLASSIC_QML_PATH,
            self.whale_controller,
            lambda: self.tile_catalog,
            root,
        )
        outer.addWidget(self.classic_quick_view, 1)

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
        scale = compute_scale(viewport.width(), viewport.height(), self.layout_config)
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
        if self.carousel_page is not None:
            self.carousel_page.set_scale(scale, self.layout_config)
        else:
            metrics = responsive_metrics(scale, self.layout_config)
            margins = metrics["margins"]
            self.outer_layout.setContentsMargins(margins["left"], margins["top"], margins["right"], margins["bottom"])
            self.outer_layout.setSpacing(metrics["outer_spacing"])
            self.system_header.set_scale(scale, self.layout_config)
            self.top_layout.setSpacing(metrics["header_spacing"])
            self.heading_layout.setSpacing(metrics["heading_spacing"])
            self.whale_controller.set_scale_factor(scale)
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
        if self.system_header is not None:
            self.system_header.update_clock()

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
        self._update_quick_view_visibility()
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
        return self.system_header.buttons()

    def _position_header_dropdown(self) -> None:
        if self.system_header is not None:
            self.system_header.position_dropdown()

    def _focus_card(self) -> None:
        buttons = self._header_buttons()
        page = self.carousel_page
        tile_count = len(self.tile_catalog)
        if page is not None:
            selected = self.carousel_header_index
            self.whale_controller.set_selected_index(page.selected)
        else:
            selected = self.focus_index - tile_count if self.focus_index >= tile_count else None
            if selected is None and 0 <= self.focus_index < tile_count:
                self.last_classic_tile_id = self.tile_catalog[self.focus_index]["id"]
                self.whale_controller.set_selected_index(self.focus_index)
        self.whale_controller.set_tiles_focused(selected is None)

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
            page.setFocus(Qt.FocusReason.OtherFocusReason)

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
        tile_count = len(self.tile_catalog)
        if dx < 0 and self.focus_index >= tile_count:
            self.focus_index = 0
        elif dx:
            count = tile_count + header_count
            if self.focus_index == count:
                self.focus_index = 0 if dx > 0 else count - 1
            else:
                self.focus_index = (self.focus_index + (1 if dx > 0 else -1)) % count
        elif dy:
            if dy < 0:
                self.focus_index = tile_count if self.focus_index < tile_count else max(tile_count, self.focus_index - 1)
            else:
                if self.focus_index == tile_count + header_count - 1:
                    self.focus_index = max(0, tile_count - 1)
                else:
                    self.focus_index = self.focus_index + 1 if self.focus_index >= tile_count else tile_count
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
        tile_count = len(self.tile_catalog)
        if self.focus_index >= tile_count:
            header_index = self.focus_index - tile_count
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
        if self.curtain_controller.handoff_curtain is not None:
            return
        if not self._handoff_pending:
            self._handoff_pending = True
            self.controller.release()

        def close_window():
            self._close_confirmed = True
            if self.close():
                QApplication.instance().exit(status)

        self.curtain_controller.start_handoff_close(close_window, quick_view=self._active_quick_view())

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

    def _controller_text_focus(self, old, focused):
        self.keyboard_controller.handle_controller_focus(
            old,
            focused,
            last_input=self.last_input,
            keyboard_active=self.controller.keyboard_active,
            scale=self._scale or 1.0,
        )

    def _open_focused_text(self, target):
        if (QApplication.focusWidget() is target and target is not self.keyboard_controller._auto_skip
                and self.last_input == "controller" and not self.controller.keyboard_active):
            self.open_text_keyboard(
                target.text(),
                target.placeholderText() or target.accessibleName() or "Escribir",
                target.setText,
            )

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
        self.keyboard_controller.open(value, title, accepted, cancelled, scale=self._scale or 1.0)

    def keyboard_controller_action(self, accept):
        self.keyboard_controller.handle_controller_action(accept, shortcut_menu=self.shortcut_menu)

    def finish_text_keyboard(self, accepted, text=""):
        self.keyboard_controller.finish(accepted, text)

    def open_bluetooth(self):
        if self.bluetooth_dialog is None:
            self.bluetooth_dialog = BluetoothDialog(self)
            self.home_pages.addWidget(self.bluetooth_dialog)
            self.bluetooth_dialog.closed.connect(self.close_bluetooth)
        self.home_pages.setCurrentWidget(self.bluetooth_dialog)
        self._update_quick_view_visibility()
        self.bluetooth_dialog.open_session()

    def close_bluetooth(self):
        self.home_pages.setCurrentWidget(self.carousel_page if self.active_theme == "carousel" else self.classic_page)
        self._update_quick_view_visibility()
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
        if (isinstance(watched, (QDialog, SystemSettings, ResyncPanel)) and self.isAncestorOf(watched)
                and event.type() in (QEvent.Type.Show, QEvent.Type.Hide)):
            QTimer.singleShot(0, self._update_quick_view_visibility)
        if getattr(self, "_home_ready", False) and event.type() in (
                QEvent.Type.Enter, QEvent.Type.Leave, QEvent.Type.KeyPress):
            buttons = self._header_buttons()
            ribbon = self._active_quick_view()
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

    def _update_quick_view_visibility(self):
        view = self._active_quick_view()
        if view is None:
            return
        settings_visible = self.system_settings is not None and self.system_settings.isVisible()
        resync_visible = self.resync_panel is not None and self.resync_panel.isVisible()
        bluetooth_visible = self.bluetooth_dialog is not None and self.bluetooth_dialog.isVisible()
        fade_visible = hasattr(self, "fade_surface") and self.fade_surface.isVisible()
        sleep_visible = getattr(self, "_screen_sleep_overlay", None) is not None and self._screen_sleep_overlay.isVisible()
        dialog_visible = any(dialog.isVisible() for dialog in self.findChildren(QDialog))
        view.setVisible(not (settings_visible or resync_visible or bluetooth_visible or fade_visible or sleep_visible or dialog_visible))

    _update_quick_ribbon_visibility = _update_quick_view_visibility

    def _header_contains_cursor(self, buttons):
        return self.system_header.contains_cursor() if self.system_header is not None else False

    def _set_header_expanded(self, buttons, expanded):
        if self.system_header is not None:
            self.system_header.set_expanded(expanded)

    def _collapse_header_if_left(self, buttons):
        if buttons[0] is not self.settings_button:
            return
        if not self._header_contains_cursor(buttons) and not self._header_keyboard_active:
            self._set_header_caption(buttons, None)
            self._set_header_expanded(buttons, False)
            if self.carousel_page is not None and self.carousel_header_index is not None:
                self.carousel_header_index = None
                self._focus_card()
            elif self.classic_page is not None and self.focus_index >= len(self.tile_catalog):
                self.focus_index = 0
                self._focus_card()
            elif any(button.hasFocus() for button in buttons):
                if self.carousel_page is not None:
                    self.carousel_page.setFocus(Qt.FocusReason.OtherFocusReason)
                elif self.classic_page is not None:
                    self.classic_page.setFocus(Qt.FocusReason.OtherFocusReason)

    def _set_header_caption(self, buttons, index):
        if self.system_header is not None:
            self.system_header.set_caption(index)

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
        self.whale_controller.set_suspended(suspended)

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
        self.curtain_controller._finish_fade()

    def fade_then_launch(self, launch) -> None:
        if self._launch_busy():
            return
        self.controller.release()

        def start():
            if self._try_launch(launch):
                self.suspend_visuals()
                self.lower()

        self.curtain_controller.fade_to_black(start)

    def restore_from_fade(self) -> None:
        def finish():
            self.returning_to_menu = False
            self.controller.acquire()

        self.curtain_controller.fade_from_black(finish)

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
        self.curtain_controller.show_sleep_overlay()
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
        self.curtain_controller.hide_sleep_overlay()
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
        elif self.focus_index >= len(self.tile_catalog):
            self.focus_index = 0
        identity = self.identity_title.text(), self.identity_detail.text()
        self._home_ready = False
        if self.system_header is not None:
            self.system_header.reset_animations()
        self._header_keyboard_active = False
        self.carousel_header_index = None
        self.active_theme = theme_id
        self.classic_quick_view = None
        self._build_home()
        self.home_pages.removeWidget(old)
        old.deleteLater()
        self._set_identity(identity)
        self._render_controller_identity()
        if self.carousel_page is not None:
            page = self.carousel_page
            page.selected = page.tile_app_indices.index(self.focus_index)
            page._update_selected()
        self._update_quick_view_visibility()
        self._scale_home(self._scale or 1.0)
        self._focus_card()

    def activate_card(self, index: int) -> None:
        if self.active_theme == "classic":
            self.focus_index = index
            self._focus_card()
        self._activate_app(index)

    def show_runtime_notice(self, message: str, duration: int = 5000) -> None:
        self.notice_banner.show_message(message, duration, self._scale or 1.0)
        self.runtime_notice = self.notice_banner.label
        self._position_header_dropdown()

    def _position_runtime_notice(self) -> None:
        if hasattr(self, "notice_banner"):
            self.notice_banner.reposition(self._scale or 1.0)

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

