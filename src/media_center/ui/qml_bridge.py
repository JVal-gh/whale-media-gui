"""Single PySide6 -> QML bridge contract for Whale home views."""

from __future__ import annotations

from collections.abc import Callable
import os
from pathlib import Path

from PySide6.QtCore import (
    QAbstractListModel,
    QModelIndex,
    QObject,
    Property,
    QUrl,
    Qt,
    Signal,
    Slot,
)
from PySide6.QtGui import QColor, QIcon, QImage
from PySide6.QtQuick import QQuickImageProvider, QQuickWindow, QSGRendererInterface

from .accent import accent_color, accent_tint, tile_icon, tint_icon


QML_DIR = Path(__file__).with_name("qml")
OVERLAYS_QML_DIR = QML_DIR / "overlays"
BACKGROUND_QML_PATH = QML_DIR / "BackgroundLayer.qml"
CAROUSEL_QML_PATH = QML_DIR / "CarouselView.qml"
CLASSIC_QML_PATH = QML_DIR / "ClassicGridView.qml"
POWER_CONFIRMATION_OVERLAY_QML_PATH = OVERLAYS_QML_DIR / "PowerConfirmationOverlay.qml"
RESYNC_OVERLAY_QML_PATH = OVERLAYS_QML_DIR / "ResyncOverlay.qml"
TEXT_KEYBOARD_OVERLAY_QML_PATH = OVERLAYS_QML_DIR / "TextKeyboardOverlay.qml"
THEME_OPTIONS_OVERLAY_QML_PATH = OVERLAYS_QML_DIR / "ThemeOptionsOverlay.qml"
ICON_PICKER_OVERLAY_QML_PATH = OVERLAYS_QML_DIR / "IconPickerOverlay.qml"
TILE_MANAGER_OVERLAY_QML_PATH = OVERLAYS_QML_DIR / "TileManagerOverlay.qml"
BLUETOOTH_OVERLAY_QML_PATH = OVERLAYS_QML_DIR / "BluetoothOverlay.qml"


class TileListModel(QAbstractListModel):
    """List model exposing the ordered tile catalog to QML views."""

    countChanged = Signal()

    TileIdRole = Qt.ItemDataRole.UserRole + 1
    AppIndexRole = Qt.ItemDataRole.UserRole + 2
    NameRole = Qt.ItemDataRole.UserRole + 3
    DescriptionRole = Qt.ItemDataRole.UserRole + 4
    IconRole = Qt.ItemDataRole.UserRole + 5
    IconSourceRole = Qt.ItemDataRole.UserRole + 6
    IsHeroRole = Qt.ItemDataRole.UserRole + 7
    TileTypeRole = Qt.ItemDataRole.UserRole + 8
    TileValueRole = Qt.ItemDataRole.UserRole + 9

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._items: list[tuple[int, dict]] = []
        self._icon_revision = 0

    def roleNames(self) -> dict[int, bytes]:
        return {
            self.TileIdRole: b"tileId",
            self.AppIndexRole: b"appIndex",
            self.NameRole: b"name",
            self.DescriptionRole: b"description",
            self.IconRole: b"icon",
            self.IconSourceRole: b"iconSource",
            self.IsHeroRole: b"isHero",
            self.TileTypeRole: b"tileType",
            self.TileValueRole: b"tileValue",
        }

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return len(self._items)

    @Property(int, notify=countChanged)
    def count(self) -> int:
        return len(self._items)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or not (0 <= index.row() < len(self._items)):
            return None
        row = index.row()
        app_index, item = self._items[row]
        if role == self.TileIdRole:
            return item.get("id", "")
        if role == self.AppIndexRole:
            return app_index
        if role == self.NameRole:
            return item.get("name", "")
        if role == self.DescriptionRole:
            return item.get("description", "")
        if role == self.IconRole:
            return item.get("icon", "")
        if role == self.IconSourceRole:
            return f"image://tileicons/{app_index}?v={self._icon_revision}"
        if role == self.IsHeroRole:
            return row == 0 or item.get("value") == "moonlight"
        if role == self.TileTypeRole:
            return item.get("type", "")
        if role == self.TileValueRole:
            return item.get("value", "")
        return None

    def set_tiles(
        self,
        catalog: list[dict],
        ordered_indices: list[int] | None = None,
        *,
        icon_revision: int | None = None,
    ) -> None:
        indices = list(range(len(catalog))) if ordered_indices is None else list(ordered_indices)
        new_items = [(idx, dict(catalog[idx])) for idx in indices if 0 <= idx < len(catalog)]
        previous_count = len(self._items)
        self.beginResetModel()
        self._items = new_items
        if icon_revision is not None:
            self._icon_revision = icon_revision
        self.endResetModel()
        if len(self._items) != previous_count:
            self.countChanged.emit()

    def move_tile(self, from_index: int, to_index: int) -> bool:
        count = len(self._items)
        if (
            from_index == to_index
            or not (0 <= from_index < count)
            or not (0 <= to_index < count)
        ):
            return False
        destination = to_index + 1 if to_index > from_index else to_index
        if not self.beginMoveRows(QModelIndex(), from_index, from_index, QModelIndex(), destination):
            return False
        entry = self._items.pop(from_index)
        self._items.insert(to_index, entry)
        self.endMoveRows()
        if from_index == 0 or to_index == 0:
            self.dataChanged.emit(self.index(0, 0), self.index(0, 0), [self.IsHeroRole])
            other = max(from_index, to_index)
            self.dataChanged.emit(self.index(other, 0), self.index(other, 0), [self.IsHeroRole])
        return True

    def bump_icon_revision(self) -> int:
        self._icon_revision += 1
        if self._items:
            top_left = self.index(0, 0)
            bottom_right = self.index(len(self._items) - 1, 0)
            self.dataChanged.emit(top_left, bottom_right, [self.IconSourceRole])
        return self._icon_revision

    def tile_at(self, row: int) -> dict | None:
        if 0 <= row < len(self._items):
            return self._items[row][1]
        return None

    def app_index_at(self, row: int) -> int | None:
        if 0 <= row < len(self._items):
            return self._items[row][0]
        return None

    def row_for_app_index(self, app_index: int) -> int:
        for row, (idx, _) in enumerate(self._items):
            if idx == app_index:
                return row
        return -1

    def row_for_tile_id(self, tile_id: str) -> int:
        for row, (_, item) in enumerate(self._items):
            if item.get("id") == tile_id:
                return row
        return -1

    def ordered_app_indices(self) -> list[int]:
        return [idx for idx, _ in self._items]


class WhaleController(QObject):
    """Unified state/command contract exposed as `whale` to QML views."""

    activeThemeChanged = Signal()
    selectedIndexChanged = Signal()
    tilesFocusedChanged = Signal()
    reorderingChanged = Signal()
    scaleFactorChanged = Signal()
    suspendedChanged = Signal()
    themeColorsChanged = Signal()
    iconRevisionChanged = Signal()
    selectedTileChanged = Signal()
    controllerStatusChanged = Signal()

    tileActivated = Signal(int)
    tileSelected = Signal(int)
    moveRequested = Signal(int, int)
    reorderToggled = Signal()
    networkIdentityChanged = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._tiles = TileListModel(self)
        self._active_theme = "classic"
        self._selected_index = 0
        self._tiles_focused = True
        self._reordering = False
        self._scale_factor = 1.0
        self._suspended = False
        self._icon_revision = 0
        self._controller_connected = False
        self._controller_battery: int | None = None
        self._controller_name = ""
        self._show_network_identity = False
        self._host_identity_text = ""
        self._network_address_text = ""
        accent = QColor(accent_color())
        self._accent_color = accent
        fill = accent_tint("#344968", accent)
        fill.setAlpha(210)
        self._active_fill_color = fill

    @Property(QObject, constant=True)
    def tiles(self) -> TileListModel:
        return self._tiles

    @Property(str, notify=activeThemeChanged)
    def activeTheme(self) -> str:
        return self._active_theme

    @Property(int, notify=selectedIndexChanged)
    def selectedIndex(self) -> int:
        return self._selected_index

    @Property(bool, notify=tilesFocusedChanged)
    def tilesFocused(self) -> bool:
        return self._tiles_focused

    @Property(bool, notify=reorderingChanged)
    def reordering(self) -> bool:
        return self._reordering

    @Property(float, notify=scaleFactorChanged)
    def scaleFactor(self) -> float:
        return self._scale_factor

    @Property(bool, notify=suspendedChanged)
    def suspended(self) -> bool:
        return self._suspended

    @Property(QColor, notify=themeColorsChanged)
    def accentColor(self) -> QColor:
        return self._accent_color

    @Property(QColor, notify=themeColorsChanged)
    def activeFillColor(self) -> QColor:
        return self._active_fill_color

    @Property(int, notify=iconRevisionChanged)
    def iconRevision(self) -> int:
        return self._icon_revision

    @Property(str, notify=selectedTileChanged)
    def selectedTitle(self) -> str:
        tile = self._tiles.tile_at(self._selected_index)
        return tile.get("name", "") if tile else ""

    @Property(str, notify=selectedTileChanged)
    def selectedDescription(self) -> str:
        tile = self._tiles.tile_at(self._selected_index)
        return tile.get("description", "") if tile else ""

    @Property(bool, notify=controllerStatusChanged)
    def controllerConnected(self) -> bool:
        return self._controller_connected

    @Property(int, notify=controllerStatusChanged)
    def controllerBattery(self) -> int:
        return -1 if self._controller_battery is None else self._controller_battery

    @Property(str, notify=controllerStatusChanged)
    def controllerStatusText(self) -> str:
        return "Mando Xbox conectado" if self._controller_connected else "Mando Xbox desconectado"

    @Property(bool, notify=networkIdentityChanged)
    def showNetworkIdentity(self) -> bool:
        return self._show_network_identity

    @Property(str, notify=networkIdentityChanged)
    def hostIdentityText(self) -> str:
        return self._host_identity_text

    @Property(str, notify=networkIdentityChanged)
    def networkAddressText(self) -> str:
        return self._network_address_text

    # --- Slots callable from QML ---

    @Slot(int)
    def activateTile(self, index: int) -> None:
        self.tileActivated.emit(index)

    @Slot(int)
    def selectTile(self, index: int) -> None:
        self.tileSelected.emit(index)

    @Slot(int, int)
    def move(self, dx: int, dy: int) -> None:
        self.moveRequested.emit(dx, dy)

    @Slot()
    def toggleReorder(self) -> None:
        self.reorderToggled.emit()

    # --- Python-side state mutators ---

    def set_tiles(self, catalog: list[dict], ordered_indices: list[int] | None = None) -> None:
        self._icon_revision += 1
        self._tiles.set_tiles(catalog, ordered_indices, icon_revision=self._icon_revision)
        self.iconRevisionChanged.emit()
        count = self._tiles.rowCount()
        if count and self._selected_index >= count:
            self._selected_index = count - 1
            self.selectedIndexChanged.emit()
        elif not count and self._selected_index != 0:
            self._selected_index = 0
            self.selectedIndexChanged.emit()
        self.selectedTileChanged.emit()

    def move_tile(self, from_index: int, to_index: int) -> bool:
        moved = self._tiles.move_tile(from_index, to_index)
        if moved:
            if self._selected_index != to_index:
                self._selected_index = to_index
                self.selectedIndexChanged.emit()
            self.selectedTileChanged.emit()
        return moved

    def set_active_theme(self, theme: str) -> None:
        if theme != self._active_theme:
            self._active_theme = theme
            self.activeThemeChanged.emit()

    def set_selected_index(self, index: int) -> None:
        count = self._tiles.rowCount()
        clamped = max(0, min(count - 1, index)) if count else 0
        if clamped != self._selected_index:
            self._selected_index = clamped
            self.selectedIndexChanged.emit()
            self.selectedTileChanged.emit()

    def set_tiles_focused(self, focused: bool) -> None:
        focused = bool(focused)
        if focused != self._tiles_focused:
            self._tiles_focused = focused
            self.tilesFocusedChanged.emit()

    def set_reordering(self, reordering: bool) -> None:
        reordering = bool(reordering)
        if reordering != self._reordering:
            self._reordering = reordering
            self.reorderingChanged.emit()

    def set_scale_factor(self, scale: float) -> None:
        clamped = max(0.75, min(2.0, float(scale)))
        if abs(clamped - self._scale_factor) >= 0.001:
            self._scale_factor = clamped
            self.scaleFactorChanged.emit()

    def set_suspended(self, suspended: bool) -> None:
        suspended = bool(suspended)
        if suspended != self._suspended:
            self._suspended = suspended
            self.suspendedChanged.emit()

    def set_controller_status(
        self,
        connected: bool,
        battery: int | None = None,
        name: str = "",
    ) -> None:
        connected = bool(connected)
        clamped_battery = (
            None if (not connected or battery is None) else max(0, min(100, int(battery)))
        )
        name = str(name) if connected else ""
        changed = (
            connected != self._controller_connected
            or clamped_battery != self._controller_battery
            or name != self._controller_name
        )
        self._controller_connected = connected
        self._controller_battery = clamped_battery
        self._controller_name = name
        if changed:
            self.controllerStatusChanged.emit()

    def set_network_identity(
        self,
        visible: bool,
        host_text: str | None = None,
        network_text: str | None = None,
    ) -> None:
        visible = bool(visible)
        new_host = self._host_identity_text if host_text is None else str(host_text)
        new_net = self._network_address_text if network_text is None else str(network_text)
        changed = (
            visible != self._show_network_identity
            or new_host != self._host_identity_text
            or new_net != self._network_address_text
        )
        self._show_network_identity = visible
        self._host_identity_text = new_host
        self._network_address_text = new_net
        if changed:
            self.networkIdentityChanged.emit()

    def refresh_theme_colors(self, accent: str | QColor | None = None) -> None:
        chosen = QColor(accent if accent is not None else accent_color())
        if not chosen.isValid():
            chosen = QColor(accent_color())
        fill = accent_tint("#344968", chosen)
        fill.setAlpha(210)
        changed = chosen != self._accent_color or fill != self._active_fill_color
        self._accent_color = chosen
        self._active_fill_color = fill
        self._icon_revision = self._tiles.bump_icon_revision()
        self.iconRevisionChanged.emit()
        if changed:
            self.themeColorsChanged.emit()


class TileIconProvider(QQuickImageProvider):
    """Provides tinted tile icons to QML without referencing global APP_ITEMS."""

    def __init__(self, catalog_getter: Callable[[], list[dict]]) -> None:
        super().__init__(QQuickImageProvider.ImageType.Image)
        self._catalog_getter = catalog_getter

    def requestImage(self, icon_id, size, requested_size):
        catalog = self._catalog_getter()
        pixel_size = (
            max(40, min(160, requested_size.width()))
            if requested_size is not None and requested_size.width() > 0
            else 40
        )
        try:
            index = int(icon_id.split("?")[0])
        except (TypeError, ValueError):
            index = -1
        if not (0 <= index < len(catalog)):
            empty = QImage(pixel_size, pixel_size, QImage.Format.Format_ARGB32_Premultiplied)
            empty.fill(Qt.GlobalColor.transparent)
            if size is not None:
                size.setWidth(empty.width())
                size.setHeight(empty.height())
            return empty
        item = catalog[index]
        icon = item.get("icon", "")
        name = item.get("name", "")
        if name.casefold() == "bluetooth":
            svg_path = Path(__file__).resolve().parents[1] / "assets/bluetooth.svg"
            image = tint_icon(QIcon(str(svg_path)), size=pixel_size).pixmap(pixel_size, pixel_size).toImage()
        else:
            brand = icon if icon.startswith("brand:") else None
            symbol = "" if brand else icon
            glyph_size = 36 if name.casefold() == "ver escritorio" and icon == "▣" else None
            image = tile_icon(symbol, brand, glyph_size, size=pixel_size).pixmap(pixel_size, pixel_size).toImage()
        if size is not None:
            size.setWidth(image.width())
            size.setHeight(image.height())
        return image


def _build_quick_widget(
    qml_path: Path,
    controller: WhaleController,
    catalog_getter: Callable[[], list[dict]],
    parent=None,
):
    from PySide6.QtQuickWidgets import QQuickWidget
    from .qml_background import register_background_qml_types
    from .qml_overlays import register_overlay_qml_types

    register_background_qml_types()
    register_overlay_qml_types()
    view = QQuickWidget(parent)
    engine = view.engine()
    engine.addImageProvider("tileicons", TileIconProvider(catalog_getter))
    context = view.rootContext()
    context.setContextProperty("whale", controller)
    context.setContextProperty("tileModel", controller.tiles)
    view.setProperty("_whale_refs", (controller, controller.tiles))
    view.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    view.setAttribute(Qt.WidgetAttribute.WA_AlwaysStackOnTop)
    view.setClearColor(Qt.GlobalColor.transparent)
    view.setResizeMode(QQuickWidget.ResizeMode.SizeRootObjectToView)
    view.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    view.setSource(QUrl.fromLocalFile(str(qml_path)))
    return view


def create_quick_view(
    qml_path: Path,
    controller: WhaleController,
    catalog_getter: Callable[[], list[dict]],
    parent=None,
):
    """Create a QQuickWidget bound to `whale` and `tileModel` with software fallback."""
    from PySide6.QtQuickWidgets import QQuickWidget

    view = _build_quick_widget(qml_path, controller, catalog_getter, parent)
    if view.status() == QQuickWidget.Status.Ready:
        return view
    first_errors = "; ".join(map(str, view.errors()))
    view.deleteLater()

    # Fallback once to the Qt Quick software backend.
    os.environ["QT_QUICK_BACKEND"] = "software"
    try:
        QQuickWindow.setGraphicsApi(QSGRendererInterface.GraphicsApi.Software)
    except RuntimeError:
        pass
    retry = _build_quick_widget(qml_path, controller, catalog_getter, parent)
    if retry.status() == QQuickWidget.Status.Ready:
        return retry
    retry_errors = "; ".join(map(str, retry.errors()))
    retry.deleteLater()
    raise RuntimeError(f"QML view failed ({qml_path.name}): {first_errors} | software retry: {retry_errors}")
