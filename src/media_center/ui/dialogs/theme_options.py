"""Theme options dialog and accent color swatch extracted from main_window.py."""

from __future__ import annotations

from datetime import datetime
import os
from pathlib import Path
import re

from PySide6.QtCore import QEvent, QSettings, QTimer, Qt
from PySide6.QtGui import QColor, QIntValidator, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QCheckBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ...handoff import X11_FAILSAFE_ENV
from ...input.mapping import load_mapping
from ...services.display_sleep import SCREEN_SLEEP_OPTIONS, normalize_screen_sleep_minutes
from ..accent import COLORS, accent_color, themed_stylesheet
from ..background import BackgroundSettings
from ..graphics import requested
from ..responsive import scale_stylesheet
from ..transitions import enable_page_fades
from ..widgets import STANDARD_TILE_SIZE, OptionCard, header_container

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



class ThemeOptionsDialog(QDialog):
    THEMES = (
        ("classic", "Classic", "La interfaz de inicio actual"),
        ("carousel", "Carrusel", "Navegación por una cinta horizontal"),
    )

    def __init__(self, parent):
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
        self.themes_option = OptionCard("◈", "Interfaz", "Temas y color de acento")
        self.controller_option = OptionCard("⌁", "Mando XBOX", "Resincronizar o cambiar mando")
        self.storage_option = OptionCard("▣", "Discos", "Configura el indicador de espacio")
        self.mapping_option = OptionCard("✥", "Mapeo", "Consultar controles de escritorio")
        self.volume_option = OptionCard("▣", "Volumen de automontaje", "Configura el montaje automático")
        self.volume_option.clicked.connect(lambda: self.activate_option(4))
        self.language_option = OptionCard("◎", "Idioma", "Selecciona el idioma de la interfaz")
        self.language_option.clicked.connect(lambda: self.activate_option(5))
        self.about_option = OptionCard("?", "Acerca de", "Información de Whale Media GUI")
        self.about_option.clicked.connect(lambda: self.activate_option(6))
        if os.environ.get(X11_FAILSAFE_ENV) == "1":
            self.failsafe_option = OptionCard("↻", "Volver a Whale", "Volver al modo original")
        else:
            self.failsafe_option = OptionCard("↻", "Modo seguro X11", "Forzar el modo X11-Fallback")
        self.failsafe_option.clicked.connect(lambda: self.activate_option(7))
        self.screen_sleep_option = OptionCard("☽", "Pantalla", "Apagado automático de pantalla")
        self.screen_sleep_option.clicked.connect(lambda: self.activate_option(8))
        self.keyboard_option = OptionCard("⌨", "Teclado", "Comportamiento del teclado en pantalla")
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
        self.interface_tiles = [OptionCard("◈", "Temas", "Selecciona el tema de la interfaz"),
                                OptionCard("◉", "Color de acento", "Personaliza el color de la interfaz"),
                                OptionCard("◉", "Fondo", "Personaliza el fondo de la interfaz")]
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
        logo.setPixmap(QPixmap(str(Path(__file__).resolve().parents[2] / "assets/whale-logo.png")).scaled(
            180, 180, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        about_layout.addWidget(logo)
        about_title = QLabel("Whale Media GUI")
        about_title.setObjectName("title")
        about_layout.addWidget(about_title)
        for line in ("Versión: 0.0.14", "Creador: JVal-gh · Colaboración: Codex, Claude y Gemini/Antigravity", "Licencia: GPLv3",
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
            elif dy > 0 and self.interface_index < len(self.interface_tiles) + 1:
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
        self.kiosk_overlay_check.setProperty("chosen", self.interface_index == len(self.interface_tiles) + 1)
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

    def toggle_kiosk_overlay_controls(self, enabled):
        settings = QSettings("MediaCenter", "MediaCenterUI")
        settings.setValue("kiosk/overlay_controls", bool(enabled))
        settings.sync()
        self.interface_index = len(self.interface_tiles) + 1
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
        if index == len(self.interface_tiles) + 1:
            self.kiosk_overlay_check.click()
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
