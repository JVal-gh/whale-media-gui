"""QtWidgets-free Python controllers for lightweight QML overlays."""

from __future__ import annotations

import getpass
import os
from pathlib import Path
import re

from PySide6.QtCore import Property, QObject, QSettings, Qt, QThreadPool, QTimer, Signal, Slot
from PySide6.QtGui import QColor
from PySide6.QtQml import qmlRegisterType

from ..handoff import X11_FAILSAFE_ENV
from ..input.mapping import load_mapping
from ..services.display_sleep import SCREEN_SLEEP_OPTIONS, normalize_screen_sleep_minutes
from ..services.updater import (
    DEFAULT_BRANCH,
    DEFAULT_CHANNEL,
    DEFAULT_REPO,
    VALID_CHANNELS,
    apply_system_updates_with_sudo,
    apply_update,
    check_for_updates,
    clear_pending_system_updates,
    detect_install_layout,
    rollback_to_previous,
)
from .accent import COLORS, accent_color
from .keyboard_backend import KeyboardBackend


OVERLAYS_QML_DIR = Path(__file__).with_name("qml") / "overlays"
POWER_CONFIRMATION_OVERLAY_QML_PATH = OVERLAYS_QML_DIR / "PowerConfirmationOverlay.qml"
RESYNC_OVERLAY_QML_PATH = OVERLAYS_QML_DIR / "ResyncOverlay.qml"
TEXT_KEYBOARD_OVERLAY_QML_PATH = OVERLAYS_QML_DIR / "TextKeyboardOverlay.qml"
THEME_OPTIONS_OVERLAY_QML_PATH = OVERLAYS_QML_DIR / "ThemeOptionsOverlay.qml"

_VALID_BG_MODES = ("none", "particles", "image", "system", "particles_prerender")
MIN_PARTICLE_SCALE = 0.5
MAX_PARTICLE_SCALE = 5.0
DEFAULT_PARTICLE_SCALE = 1.0
PARTICLE_SCALE_STEP = 0.25


def _clamp_particle_scale(value: object) -> float:
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return DEFAULT_PARTICLE_SCALE
    return round(max(MIN_PARTICLE_SCALE, min(MAX_PARTICLE_SCALE, numeric)), 2)


ACCENT_COLOR_COLUMNS = 24
ACCENT_COLOR_ROWS = 17


def _build_accent_swatches() -> tuple[str, ...]:
    """Generate the continuous 24x17 grayscale + HSV accent palette."""
    hues = [195 + 15 * col for col in range(ACCENT_COLOR_COLUMNS)]
    colors = [
        QColor.fromHsv(0, 0, round(255 * (ACCENT_COLOR_COLUMNS - 1 - col) / (ACCENT_COLOR_COLUMNS - 1))).name()
        for col in range(ACCENT_COLOR_COLUMNS)
    ]
    colors.extend(
        QColor.fromHsv(
            hue % 360,
            round(255 * (1 - max(0, row - 7) / 9)),
            round(55 + 200 * min(row, 7) / 7) if row <= 7 else 255,
        ).name()
        for row in range(ACCENT_COLOR_ROWS - 1)
        for hue in hues
    )
    return tuple(colors)


_ACCENT_SWATCHES = _build_accent_swatches()
_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
_REGISTERED = False


def _read_mount_points() -> list[str]:
    paths: set[str] = set()

    def decode(value: str) -> str:
        return re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), value)

    try:
        for line in Path("/proc/self/mountinfo").read_text(encoding="utf-8", errors="ignore").splitlines():
            fields = line.split()
            separator = fields.index("-")
            filesystem = fields[separator + 1]
            if filesystem not in {
                "proc",
                "sysfs",
                "devtmpfs",
                "devpts",
                "tmpfs",
                "cgroup",
                "cgroup2",
                "securityfs",
                "debugfs",
                "tracefs",
                "pstore",
                "mqueue",
                "hugetlbfs",
                "fusectl",
                "configfs",
                "autofs",
                "binfmt_misc",
            }:
                paths.add(decode(fields[4]))
    except (OSError, ValueError, IndexError):
        pass
    try:
        for line in Path("/etc/fstab").read_text(encoding="utf-8", errors="ignore").splitlines():
            fields = line.split()
            if len(fields) >= 3 and not line.lstrip().startswith("#") and fields[1].startswith("/"):
                paths.add(decode(fields[1]))
    except OSError:
        pass
    return sorted(paths)


class QmlKeyboardController(QObject):
    """Exposes KeyboardBackend state and 2D navigation to TextKeyboardOverlay.qml."""

    textChanged = Signal()
    titleChanged = Signal()
    keysChanged = Signal()
    accepted = Signal(str)
    cancelled = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._backend = KeyboardBackend()
        self._text = ""
        self._title = ""

    def _get_text(self) -> str:
        return self._text

    def _set_text(self, value: str) -> None:
        new_text = str(value or "")
        if new_text != self._text:
            self._text = new_text
            self.textChanged.emit()

    text = Property(str, _get_text, _set_text, notify=textChanged)

    def _get_title(self) -> str:
        return self._title

    def _set_title(self, value: str) -> None:
        new_title = str(value or "")
        if new_title != self._title:
            self._title = new_title
            self.titleChanged.emit()

    title = Property(str, _get_title, _set_title, notify=titleChanged)

    @Property("QVariantList", notify=keysChanged)
    def keys(self) -> list[dict]:
        focused = self._backend.focused_spec()
        return [
            {
                "key": spec.key,
                "display": spec.display,
                "row": spec.row,
                "col": spec.col,
                "rowSpan": spec.row_span,
                "colSpan": spec.col_span,
                "kind": spec.kind,
                "focused": focused is not None and spec.key == focused.key and spec.row == focused.row and spec.col == focused.col,
            }
            for spec in self._backend.specs
        ]

    @Property(str, notify=keysChanged)
    def focusedKey(self) -> str:
        spec = self._backend.focused_spec()
        return spec.key if spec is not None else ""

    @Property(bool, notify=keysChanged)
    def upper(self) -> bool:
        return self._backend.upper

    @Property(bool, notify=keysChanged)
    def symbols(self) -> bool:
        return self._backend.symbols

    @Property(int, notify=keysChanged)
    def symbolPage(self) -> int:
        return self._backend.symbol_page

    @Slot()
    @Slot(str)
    @Slot(str, str)
    def open(self, initial_text: str = "", title: str = "") -> None:
        self._backend.reset()
        self._set_text(initial_text)
        self._set_title(title)
        self.keysChanged.emit()

    @Slot(int, int)
    def moveFocus(self, dx: int, dy: int) -> None:
        self._backend.move_focus(int(dx), int(dy))
        self.keysChanged.emit()

    @Slot(str)
    def pressKey(self, key: str) -> None:
        event = self._backend.press_key(str(key))
        self._handle_event(event)

    @Slot()
    def activateFocused(self) -> None:
        event = self._backend.activate_focused()
        self._handle_event(event)

    @Slot()
    def backspace(self) -> None:
        if self._text:
            self._text = self._text[:-1]
            self.textChanged.emit()

    @Slot()
    def accept(self) -> None:
        self.accepted.emit(self._text)

    @Slot()
    def cancel(self) -> None:
        self.cancelled.emit()

    def _handle_event(self, event) -> None:
        if event.kind == "accept":
            self.accepted.emit(self._text)
            return
        if event.kind == "cancel":
            self.cancelled.emit()
            return
        if event.kind == "backspace":
            self.backspace()
            return
        if event.kind == "text":
            self._text += event.text
            self.textChanged.emit()
            if event.rebuild:
                self.keysChanged.emit()
            return
        if event.kind == "state" and event.rebuild:
            self.keysChanged.emit()


class QmlOptionsController(QObject):
    """State and QSettings bridge for ThemeOptionsOverlay.qml without QtWidgets."""

    persistSettingsChanged = Signal()
    activeThemeChanged = Signal()
    languageChanged = Signal()
    screenSleepMinutesChanged = Signal()
    drmWakeResetChanged = Signal()
    keyboardCloseOnAcceptChanged = Signal(bool)
    hardwareAccelerationChanged = Signal()
    kioskOverlayControlsChanged = Signal()
    showNetworkIdentityChanged = Signal()
    backgroundModeChanged = Signal()
    backgroundImageChanged = Signal()
    particleScaleChanged = Signal()
    pendingParticleScaleChanged = Signal()
    particleDraftActiveChanged = Signal()
    prerenderConfirmVisibleChanged = Signal()
    prerenderingChanged = Signal()
    prerenderProgressChanged = Signal()
    accentColorChanged = Signal()
    storagePathChanged = Signal()
    storageVisibleChanged = Signal()
    x11FailsafeChanged = Signal()
    rendererLabelChanged = Signal()
    mappingEntriesChanged = Signal()
    mountPointsChanged = Signal()
    updateStateChanged = Signal()
    _updateTaskFinished = Signal(str, object)

    themeApplied = Signal(str)
    languageApplied = Signal(str)
    accentApplied = Signal(str)
    backgroundApplied = Signal(str, str)
    particleScaleApplied = Signal(float)
    screenSleepApplied = Signal(int, bool)
    graphicsToggled = Signal(bool)
    kioskOverlayToggled = Signal(bool)
    networkIdentityToggled = Signal(bool)
    storageSaved = Signal(str, bool)
    resyncRequested = Signal()
    volumeConfigRequested = Signal()
    failsafeToggled = Signal()
    updateRestartRequested = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._persist_settings = False
        self._active_theme = "classic"
        self._language = "es"
        self._screen_sleep_minutes = 0
        self._drm_wake_reset = True
        self._keyboard_close_on_accept = False
        self._hardware_acceleration = True
        self._kiosk_overlay_controls = True
        self._show_network_identity = False
        self._background_mode = "none"
        self._background_image = ""
        self._particle_scale = DEFAULT_PARTICLE_SCALE
        self._pending_particle_scale = DEFAULT_PARTICLE_SCALE
        self._particle_draft_active = False
        self._prerender_confirm_visible = False
        self._prerendering = False
        self._prerender_progress = 0.0
        self._prerender_step = 0
        self._prerender_total_steps = 8
        self._prerender_iter = None
        self._prerender_timer = QTimer(self)
        self._prerender_timer.setInterval(15)
        self._prerender_timer.timeout.connect(self._step_prerender)
        self._accent_color = accent_color()
        self._storage_path = ""
        self._storage_visible = False
        self._x11_failsafe = os.environ.get(X11_FAILSAFE_ENV) == "1"
        self._renderer_label = "Qt Quick"
        self._mapping_entries = [{"control": e["control"], "description": e["description"]} for e in load_mapping()]
        self._mount_points: list[str] = []
        self._update_repo = DEFAULT_REPO
        self._update_channel = DEFAULT_CHANNEL
        self._update_branch = DEFAULT_BRANCH
        self._installed_version = ""
        self._previous_version = ""
        self._has_rollback = False
        self._can_update = False
        self._update_blocked_reason = ""
        self._update_available = False
        self._available_version = ""
        self._update_system_warning = ""
        self._update_busy = False
        self._update_busy_text = ""
        self._update_status_text = ""
        self._update_error_text = ""
        self._last_update_check = None
        self._sudo_prompt_visible = False
        self._sudo_username = getpass.getuser()
        self._sudo_error_text = ""
        self._sudo_prompt_message = ""
        self._pending_system_dir = ""
        self._updateTaskFinished.connect(self._on_update_task_finished, Qt.ConnectionType.QueuedConnection)
        self.refreshUpdateInfo()

    def _settings(self) -> QSettings:
        return QSettings("MediaCenter", "MediaCenterUI")

    def _save_value(self, key: str, value) -> None:
        if self._persist_settings:
            settings = self._settings()
            settings.setValue(key, value)
            settings.sync()

    # --- Properties ---

    def _get_persist_settings(self) -> bool:
        return self._persist_settings

    def _set_persist_settings(self, value: bool) -> None:
        flag = bool(value)
        if flag != self._persist_settings:
            self._persist_settings = flag
            self.persistSettingsChanged.emit()

    persistSettings = Property(bool, _get_persist_settings, _set_persist_settings, notify=persistSettingsChanged)

    @Property(str, notify=activeThemeChanged)
    def activeTheme(self) -> str:
        return self._active_theme

    @Property(str, notify=languageChanged)
    def language(self) -> str:
        return self._language

    @Property(int, notify=screenSleepMinutesChanged)
    def screenSleepMinutes(self) -> int:
        return self._screen_sleep_minutes

    @Property(bool, notify=drmWakeResetChanged)
    def drmWakeReset(self) -> bool:
        return self._drm_wake_reset

    @Property(bool, notify=keyboardCloseOnAcceptChanged)
    def keyboardCloseOnAccept(self) -> bool:
        return self._keyboard_close_on_accept

    @Property(bool, notify=hardwareAccelerationChanged)
    def hardwareAcceleration(self) -> bool:
        return self._hardware_acceleration

    @Property(bool, notify=kioskOverlayControlsChanged)
    def kioskOverlayControls(self) -> bool:
        return self._kiosk_overlay_controls

    @Property(bool, notify=showNetworkIdentityChanged)
    def showNetworkIdentity(self) -> bool:
        return self._show_network_identity

    @Property(str, notify=backgroundModeChanged)
    def backgroundMode(self) -> str:
        return self._background_mode

    @Property(str, notify=backgroundImageChanged)
    def backgroundImage(self) -> str:
        return self._background_image

    @Property(float, notify=particleScaleChanged)
    def particleScale(self) -> float:
        return self._particle_scale

    @Property(float, notify=pendingParticleScaleChanged)
    def pendingParticleScale(self) -> float:
        return self._pending_particle_scale

    @Property(bool, notify=particleDraftActiveChanged)
    def particleDraftActive(self) -> bool:
        return self._particle_draft_active

    @Property(bool, notify=prerenderConfirmVisibleChanged)
    def prerenderConfirmVisible(self) -> bool:
        return self._prerender_confirm_visible

    @Property(bool, notify=prerenderingChanged)
    def prerendering(self) -> bool:
        return self._prerendering

    @Property(float, notify=prerenderProgressChanged)
    def prerenderProgress(self) -> float:
        return self._prerender_progress

    @Property(str, notify=accentColorChanged)
    def accentColor(self) -> str:
        return self._accent_color

    @Property(str, notify=storagePathChanged)
    def storagePath(self) -> str:
        return self._storage_path

    @Property(bool, notify=storageVisibleChanged)
    def storageVisible(self) -> bool:
        return self._storage_visible

    @Property(bool, notify=x11FailsafeChanged)
    def x11Failsafe(self) -> bool:
        return self._x11_failsafe

    def _get_renderer_label(self) -> str:
        return self._renderer_label

    def _set_renderer_label(self, value: str) -> None:
        text = str(value or "Qt Quick")
        if text != self._renderer_label:
            self._renderer_label = text
            self.rendererLabelChanged.emit()

    rendererLabel = Property(str, _get_renderer_label, _set_renderer_label, notify=rendererLabelChanged)

    @Property("QVariantList", constant=True)
    def screenSleepOptions(self) -> list[dict]:
        return [{"minutes": minutes, "label": label} for minutes, label in SCREEN_SLEEP_OPTIONS]

    @Property("QVariantList", notify=mappingEntriesChanged)
    def mappingEntries(self) -> list[dict]:
        return self._mapping_entries

    @Property("QStringList", notify=mountPointsChanged)
    def mountPoints(self) -> list[str]:
        return self._mount_points

    @Property("QStringList", constant=True)
    def accentSwatches(self) -> list[str]:
        return list(_ACCENT_SWATCHES)

    @Property(int, constant=True)
    def accentColumns(self) -> int:
        return ACCENT_COLOR_COLUMNS

    @Property(int, constant=True)
    def accentRows(self) -> int:
        return ACCENT_COLOR_ROWS

    @Property(str, constant=True)
    def defaultAccentColor(self) -> str:
        return COLORS["Azul"].upper()

    @Slot(str, result=int)
    def nearestAccentSwatch(self, hex_color: str) -> int:
        current = QColor(str(hex_color or "").strip())
        if not current.isValid():
            return 0
        best_index = 0
        best_dist = None
        cr, cg, cb = current.red(), current.green(), current.blue()
        for index, value in enumerate(_ACCENT_SWATCHES):
            sample = QColor(value)
            dist = (sample.red() - cr) ** 2 + (sample.green() - cg) ** 2 + (sample.blue() - cb) ** 2
            if best_dist is None or dist < best_dist:
                best_dist = dist
                best_index = index
        return best_index

    @Slot(str, result=bool)
    def isValidHexColor(self, value: str) -> bool:
        return bool(_HEX_COLOR_RE.fullmatch(str(value or "").strip()))

    @Slot(str, result="QVariantList")
    def hexToRgb(self, hex_color: str) -> list[int]:
        value = str(hex_color or "").strip()
        if not _HEX_COLOR_RE.fullmatch(value):
            return []
        color = QColor(value)
        if not color.isValid():
            return []
        return [color.red(), color.green(), color.blue()]

    @Slot(str, str, str, result=str)
    def rgbToHex(self, r: str, g: str, b: str) -> str:
        values = [str(v).strip() for v in (r, g, b)]
        if not all(v.isdigit() and 0 <= int(v) <= 255 for v in values):
            return ""
        return f"#{int(values[0]):02X}{int(values[1]):02X}{int(values[2]):02X}"

    # --- Slots ---

    @Slot()
    def loadFromSettings(self) -> None:
        settings = self._settings()
        theme = str(settings.value("theme", "classic") or "classic")
        self._active_theme = "carousel" if theme == "carousel" else "classic"
        self.activeThemeChanged.emit()

        lang = str(settings.value("language", "es") or "es")
        self._language = "en" if lang == "en" else "es"
        self.languageChanged.emit()

        self._screen_sleep_minutes = normalize_screen_sleep_minutes(settings.value("screen/sleep_minutes", 0))
        self.screenSleepMinutesChanged.emit()

        self._drm_wake_reset = settings.value("screen/drm_wake_reset", True, type=bool)
        self.drmWakeResetChanged.emit()

        self._keyboard_close_on_accept = settings.value("keyboard/close_on_accept", False, type=bool)
        self.keyboardCloseOnAcceptChanged.emit(self._keyboard_close_on_accept)

        self._hardware_acceleration = settings.value("graphics/accelerated", True, type=bool)
        self.hardwareAccelerationChanged.emit()

        self._kiosk_overlay_controls = settings.value("kiosk/overlay_controls", True, type=bool)
        self.kioskOverlayControlsChanged.emit()

        self._show_network_identity = settings.value("ui/show_network_identity", False, type=bool)
        self.showNetworkIdentityChanged.emit()

        bg_mode = str(settings.value("background/mode", "none") or "none")
        self._background_mode = bg_mode if bg_mode in _VALID_BG_MODES else "none"
        self.backgroundModeChanged.emit()

        self._background_image = str(settings.value("background/image", "") or "")
        self.backgroundImageChanged.emit()

        self._particle_scale = _clamp_particle_scale(settings.value("background/particle_scale", DEFAULT_PARTICLE_SCALE))
        self._pending_particle_scale = self._particle_scale
        self._particle_draft_active = False
        self.particleScaleChanged.emit()
        self.pendingParticleScaleChanged.emit()
        self.particleDraftActiveChanged.emit()

        color = QColor(str(settings.value("accent", COLORS["Azul"]) or COLORS["Azul"]))
        self._accent_color = color.name() if color.isValid() else COLORS["Azul"]
        self.accentColorChanged.emit()

        self._storage_path = str(settings.value("storage/path", "") or "")
        self.storagePathChanged.emit()

        self._storage_visible = settings.value("storage/visible", False, type=bool)
        self.storageVisibleChanged.emit()

        failsafe = os.environ.get(X11_FAILSAFE_ENV) == "1"
        if failsafe != self._x11_failsafe:
            self._x11_failsafe = failsafe
            self.x11FailsafeChanged.emit()

        channel = str(settings.value("updates/channel", DEFAULT_CHANNEL) or DEFAULT_CHANNEL)
        self._update_channel = channel if channel in VALID_CHANNELS else DEFAULT_CHANNEL
        self.refreshUpdateInfo()

    @Slot()
    def refreshMounts(self) -> None:
        self._mount_points = _read_mount_points()
        self.mountPointsChanged.emit()

    @Slot()
    def refreshMapping(self) -> None:
        self._mapping_entries = [{"control": e["control"], "description": e["description"]} for e in load_mapping()]
        self.mappingEntriesChanged.emit()

    @Slot(str)
    def applyTheme(self, theme_id: str) -> None:
        normalized = "carousel" if theme_id == "carousel" else "classic"
        if normalized != self._active_theme:
            self._active_theme = normalized
            self.activeThemeChanged.emit()
        self._save_value("theme", normalized)
        self.themeApplied.emit(normalized)

    @Slot(str)
    def applyLanguage(self, lang: str) -> None:
        normalized = "en" if lang == "en" else "es"
        if normalized != self._language:
            self._language = normalized
            self.languageChanged.emit()
        self._save_value("language", normalized)
        self.languageApplied.emit(normalized)

    @Slot(str)
    def applyAccent(self, hex_color: str) -> None:
        chosen = QColor(str(hex_color or ""))
        if not chosen.isValid():
            return
        name = chosen.name()
        if name != self._accent_color:
            self._accent_color = name
            self.accentColorChanged.emit()
        self._save_value("accent", name)
        self.accentApplied.emit(name)

    @Slot()
    def resetAccent(self) -> None:
        self.applyAccent(COLORS["Azul"])

    @Slot(str)
    @Slot(str, str)
    def applyBackground(self, mode: str, path: str = "") -> None:
        normalized = mode if mode in _VALID_BG_MODES else "none"
        new_path = str(path or "")
        if normalized != self._background_mode:
            self._background_mode = normalized
            self.backgroundModeChanged.emit()
        if new_path != self._background_image:
            self._background_image = new_path
            self.backgroundImageChanged.emit()
        self._save_value("background/mode", normalized)
        self._save_value("background/image", new_path)
        self.backgroundApplied.emit(normalized, new_path)

    @Slot(float)
    def requestParticleScale(self, scale: float) -> None:
        if self._prerendering or self._prerender_confirm_visible:
            return
        clamped = _clamp_particle_scale(scale)
        if abs(clamped - self._particle_scale) < 1e-6:
            return
        if self._background_mode == "particles":
            self._particle_scale = clamped
            self.particleScaleChanged.emit()
            self._save_value("background/particle_scale", clamped)
            self.particleScaleApplied.emit(clamped)
        elif self._background_mode == "particles_prerender":
            self._pending_particle_scale = clamped
            self.pendingParticleScaleChanged.emit()
            self._prerender_confirm_visible = True
            self.prerenderConfirmVisibleChanged.emit()

    @Slot(float)
    def stepParticleScale(self, delta: float) -> None:
        if self._prerendering or self._prerender_confirm_visible:
            return
        stepped = round((self._particle_scale + float(delta)) / PARTICLE_SCALE_STEP) * PARTICLE_SCALE_STEP
        self.requestParticleScale(stepped)

    @Slot(float)
    def stepParticleScaleDraft(self, delta: float) -> None:
        if self._prerendering or self._prerender_confirm_visible:
            return
        base = self._pending_particle_scale if self._particle_draft_active else self._particle_scale
        stepped = _clamp_particle_scale(round((base + float(delta)) / PARTICLE_SCALE_STEP) * PARTICLE_SCALE_STEP)
        if not self._particle_draft_active:
            self._particle_draft_active = True
            self.particleDraftActiveChanged.emit()
        if abs(stepped - self._pending_particle_scale) >= 1e-6:
            self._pending_particle_scale = stepped
            self.pendingParticleScaleChanged.emit()

    @Slot()
    def commitPendingParticleScale(self) -> None:
        if self._prerendering or self._prerender_confirm_visible:
            return
        if not self._particle_draft_active:
            return
        target = self._pending_particle_scale
        self._particle_draft_active = False
        self.particleDraftActiveChanged.emit()
        if abs(target - self._particle_scale) < 1e-6:
            return
        self.requestParticleScale(target)

    @Slot()
    def cancelParticlePrerender(self) -> None:
        if self._prerendering:
            return
        if self._particle_draft_active:
            self._particle_draft_active = False
            self.particleDraftActiveChanged.emit()
        if self._prerender_confirm_visible:
            self._prerender_confirm_visible = False
            self.prerenderConfirmVisibleChanged.emit()
        if abs(self._pending_particle_scale - self._particle_scale) >= 1e-6:
            self._pending_particle_scale = self._particle_scale
            self.pendingParticleScaleChanged.emit()

    @Slot()
    def confirmParticlePrerender(self) -> None:
        if self._prerendering or not self._prerender_confirm_visible:
            return
        self._prerender_confirm_visible = False
        self.prerenderConfirmVisibleChanged.emit()
        self._prerendering = True
        self.prerenderingChanged.emit()
        self._prerender_progress = 0.0
        self.prerenderProgressChanged.emit()
        self._prerender_step = 0
        self._prerender_iter = None
        try:
            from .prerender_particles import PrerenderParticles

            runner = PrerenderParticles([])
            if hasattr(runner, "iter_prepare"):
                self._prerender_iter = runner.iter_prepare(
                    accent=self._accent_color,
                    scale=self._pending_particle_scale,
                )
            else:
                self._prerender_total_steps = 8
        except Exception:
            self._prerender_total_steps = 8
        self._prerender_timer.start()

    def _step_prerender(self) -> None:
        if self._prerender_iter is not None:
            for _ in range(12):
                try:
                    value = next(self._prerender_iter)
                except StopIteration:
                    self._finish_prerender()
                    return
                if isinstance(value, tuple) and len(value) == 2:
                    done, total = value
                    self._prerender_progress = max(0.0, min(1.0, float(done) / max(1.0, float(total))))
                elif isinstance(value, (int, float)):
                    self._prerender_progress = max(0.0, min(1.0, float(value)))
                else:
                    self._prerender_step += 1
                    self._prerender_progress = min(0.95, self._prerender_step / max(1, self._prerender_total_steps))
                if self._prerender_progress >= 1.0:
                    self.prerenderProgressChanged.emit()
                    self._finish_prerender()
                    return
            self.prerenderProgressChanged.emit()
            return
        self._prerender_step += 1
        self._prerender_progress = min(1.0, self._prerender_step / max(1, self._prerender_total_steps))
        self.prerenderProgressChanged.emit()
        if self._prerender_step >= self._prerender_total_steps:
            self._finish_prerender()

    def _finish_prerender(self) -> None:
        self._prerender_timer.stop()
        self._prerender_iter = None
        target = self._pending_particle_scale
        self._particle_scale = target
        self.particleScaleChanged.emit()
        self._save_value("background/particle_scale", target)
        if self._prerender_progress < 1.0:
            self._prerender_progress = 1.0
            self.prerenderProgressChanged.emit()
        self._prerendering = False
        self.prerenderingChanged.emit()
        self.particleScaleApplied.emit(target)

    @Slot(int)
    def applyScreenSleep(self, minutes: int) -> None:
        normalized = normalize_screen_sleep_minutes(minutes)
        if normalized != self._screen_sleep_minutes:
            self._screen_sleep_minutes = normalized
            self.screenSleepMinutesChanged.emit()
        self._save_value("screen/sleep_minutes", normalized)
        self.screenSleepApplied.emit(normalized, self._drm_wake_reset)

    @Slot(bool)
    def setDrmWakeReset(self, enabled: bool) -> None:
        flag = bool(enabled)
        if flag != self._drm_wake_reset:
            self._drm_wake_reset = flag
            self.drmWakeResetChanged.emit()
        self._save_value("screen/drm_wake_reset", flag)
        self.screenSleepApplied.emit(self._screen_sleep_minutes, flag)

    @Slot(bool)
    def setKeyboardCloseOnAccept(self, enabled: bool) -> None:
        flag = bool(enabled)
        if flag != self._keyboard_close_on_accept:
            self._keyboard_close_on_accept = flag
            self.keyboardCloseOnAcceptChanged.emit(flag)
        self._save_value("keyboard/close_on_accept", flag)

    @Slot(bool)
    def setHardwareAcceleration(self, enabled: bool) -> None:
        flag = bool(enabled)
        if flag != self._hardware_acceleration:
            self._hardware_acceleration = flag
            self.hardwareAccelerationChanged.emit()
        self._save_value("graphics/accelerated", flag)
        self.graphicsToggled.emit(flag)

    @Slot(bool)
    def setKioskOverlayControls(self, enabled: bool) -> None:
        flag = bool(enabled)
        if flag != self._kiosk_overlay_controls:
            self._kiosk_overlay_controls = flag
            self.kioskOverlayControlsChanged.emit()
        self._save_value("kiosk/overlay_controls", flag)
        self.kioskOverlayToggled.emit(flag)

    @Slot(bool)
    def setShowNetworkIdentity(self, enabled: bool) -> None:
        flag = bool(enabled)
        if flag != self._show_network_identity:
            self._show_network_identity = flag
            self.showNetworkIdentityChanged.emit()
        self._save_value("ui/show_network_identity", flag)
        self.networkIdentityToggled.emit(flag)

    @Slot(str, bool)
    def saveStorage(self, path: str, visible: bool) -> None:
        new_path = str(path or "")
        flag = bool(visible)
        if new_path != self._storage_path:
            self._storage_path = new_path
            self.storagePathChanged.emit()
        if flag != self._storage_visible:
            self._storage_visible = flag
            self.storageVisibleChanged.emit()
        self._save_value("storage/path", new_path)
        self._save_value("storage/visible", flag)
        self.storageSaved.emit(new_path, flag)

    @Slot()
    def requestResync(self) -> None:
        self.resyncRequested.emit()

    @Slot()
    def requestVolumeConfig(self) -> None:
        self.volumeConfigRequested.emit()

    @Slot()
    def toggleFailsafe(self) -> None:
        self.failsafeToggled.emit()

    # --- Updater / Rollback ---

    @Property(str, notify=updateStateChanged)
    def installedVersion(self) -> str:
        return self._installed_version

    @Property(str, notify=updateStateChanged)
    def previousVersion(self) -> str:
        return self._previous_version

    @Property(bool, notify=updateStateChanged)
    def hasRollback(self) -> bool:
        return self._has_rollback

    @Property(bool, notify=updateStateChanged)
    def canUpdate(self) -> bool:
        return self._can_update

    @Property(str, notify=updateStateChanged)
    def updateBlockedReason(self) -> str:
        return self._update_blocked_reason

    @Property(str, notify=updateStateChanged)
    def updateChannel(self) -> str:
        return self._update_channel

    @Property(str, notify=updateStateChanged)
    def updateBranch(self) -> str:
        return self._update_branch

    @Property(bool, notify=updateStateChanged)
    def updateAvailable(self) -> bool:
        return self._update_available

    @Property(str, notify=updateStateChanged)
    def availableVersion(self) -> str:
        return self._available_version

    @Property(str, notify=updateStateChanged)
    def updateSystemWarning(self) -> str:
        return self._update_system_warning

    @Property(bool, notify=updateStateChanged)
    def updateBusy(self) -> bool:
        return self._update_busy

    @Property(str, notify=updateStateChanged)
    def updateBusyText(self) -> str:
        return self._update_busy_text

    @Property(str, notify=updateStateChanged)
    def updateStatusText(self) -> str:
        return self._update_status_text

    @Property(str, notify=updateStateChanged)
    def updateErrorText(self) -> str:
        return self._update_error_text

    @Property(bool, notify=updateStateChanged)
    def sudoPromptVisible(self) -> bool:
        return self._sudo_prompt_visible

    @Property(str, notify=updateStateChanged)
    def sudoUsername(self) -> str:
        return self._sudo_username

    @Property(str, notify=updateStateChanged)
    def sudoErrorText(self) -> str:
        return self._sudo_error_text

    @Property(str, notify=updateStateChanged)
    def sudoPromptMessage(self) -> str:
        return self._sudo_prompt_message

    @Slot(str, str)
    def submitSudoUpdate(self, username: str, password: str) -> None:
        if not self._sudo_prompt_visible or self._update_busy:
            return
        pending = self._pending_system_dir
        clean_user = str(username or "").strip() or getpass.getuser()
        self._sudo_username = clean_user
        self._sudo_error_text = ""
        if not pending:
            self._sudo_prompt_visible = False
            self.updateStateChanged.emit()
            self.updateRestartRequested.emit()
            return
        self._run_update_task(
            "sudo",
            "Aplicando cambios de sistema con sudo…",
            lambda: apply_system_updates_with_sudo(Path(pending), clean_user, str(password or "")),
        )

    @Slot()
    def skipSudoAndRestart(self) -> None:
        if self._update_busy:
            return
        clear_pending_system_updates()
        self._pending_system_dir = ""
        self._sudo_prompt_visible = False
        self._sudo_error_text = ""
        self._sudo_prompt_message = ""
        self.updateStateChanged.emit()
        self.updateRestartRequested.emit()

    @Slot()
    def refreshUpdateInfo(self) -> None:
        layout = detect_install_layout()
        self._installed_version = layout.installed_version
        self._previous_version = layout.previous_version
        self._has_rollback = layout.has_rollback
        self._can_update = layout.can_update
        self._update_blocked_reason = layout.blocked_reason
        self.updateStateChanged.emit()

    @Slot()
    def toggleUpdateChannel(self) -> None:
        if self._update_busy:
            return
        idx = VALID_CHANNELS.index(self._update_channel) if self._update_channel in VALID_CHANNELS else 0
        self._update_channel = VALID_CHANNELS[(idx + 1) % len(VALID_CHANNELS)]
        self._update_available = False
        self._available_version = ""
        self._last_update_check = None
        self._update_system_warning = ""
        if self._update_channel == "releases":
            self._update_status_text = "Canal cambiado a Releases oficiales."
        elif self._update_channel == "tags":
            self._update_status_text = "Canal cambiado a Tags (v*)."
        else:
            self._update_status_text = f"Canal cambiado a rama {self._update_branch}."
        self._update_error_text = ""
        self._save_value("updates/channel", self._update_channel)
        self.updateStateChanged.emit()

    def _run_update_task(self, kind: str, busy_text: str, worker) -> None:
        if self._update_busy:
            return
        self._update_busy = True
        self._update_busy_text = busy_text
        self._update_error_text = ""
        self.updateStateChanged.emit()

        def run():
            try:
                result = worker()
            except Exception as error:
                result = error
            try:
                self._updateTaskFinished.emit(kind, result)
            except RuntimeError:
                pass

        QThreadPool.globalInstance().start(run)

    @Slot()
    def checkForUpdates(self) -> None:
        repo = self._update_repo
        channel = self._update_channel
        branch = self._update_branch
        self._run_update_task(
            "check",
            "Comprobando actualizaciones…",
            lambda: check_for_updates(repo=repo, channel=channel, branch=branch),
        )

    @Slot()
    def applyUpdate(self) -> None:
        if self._last_update_check is None or not self._update_available:
            self._update_error_text = "Primero busca una actualización disponible."
            self.updateStateChanged.emit()
            return
        check = self._last_update_check
        channel = self._update_channel
        self._run_update_task(
            "apply",
            f"Descargando y validando {check.available_version or check.ref}…",
            lambda: apply_update(check, channel=channel),
        )

    @Slot()
    def rollbackUpdate(self) -> None:
        if not self._has_rollback:
            self._update_error_text = "No hay una versión anterior disponible."
            self.updateStateChanged.emit()
            return
        self._run_update_task(
            "rollback",
            "Restaurando la versión anterior…",
            lambda: rollback_to_previous(auto=False),
        )

    @Slot(str, object)
    def _on_update_task_finished(self, kind: str, result: object) -> None:
        self._update_busy = False
        self._update_busy_text = ""
        if isinstance(result, Exception):
            self._update_error_text = f"Error inesperado: {result}"
            self.updateStateChanged.emit()
            return

        if kind == "check":
            if result.ok:
                self._last_update_check = result
                self._update_available = bool(result.update_available)
                self._available_version = str(result.available_version or "")
                self._update_system_warning = str(result.system_warning or "")
                self._update_status_text = str(result.message or "")
                self._update_error_text = ""
            else:
                self._last_update_check = None
                self._update_available = False
                self._available_version = ""
                self._update_error_text = str(result.message or "No se pudo comprobar actualizaciones.")
            self.refreshUpdateInfo()
            return

        if kind == "sudo":
            ok, msg = result if isinstance(result, tuple) and len(result) == 2 else (False, str(result))
            if ok:
                self._pending_system_dir = ""
                self._sudo_prompt_visible = False
                self._sudo_error_text = ""
                self._sudo_prompt_message = ""
                self._update_status_text = str(msg)
                self._update_error_text = ""
                self.refreshUpdateInfo()
                self.updateRestartRequested.emit()
            else:
                self._sudo_error_text = str(msg or "No se pudo autenticar con sudo.")
                self.updateStateChanged.emit()
            return

        if kind in ("apply", "rollback"):
            if result.ok:
                self._update_available = False
                self._available_version = ""
                self._last_update_check = None
                self._update_system_warning = str(getattr(result, "system_warning", "") or "")
                self._update_status_text = str(result.message or "")
                self._update_error_text = ""
                if kind == "apply" and getattr(result, "needs_sudo", False) and getattr(result, "pending_system_dir", ""):
                    self._pending_system_dir = str(result.pending_system_dir)
                    self._sudo_prompt_visible = True
                    self._sudo_username = getpass.getuser()
                    self._sudo_prompt_message = str(
                        result.system_warning or "Esta actualización incluye cambios de sistema que requieren sudo."
                    )
                    self._sudo_error_text = ""
                    self.refreshUpdateInfo()
                    return
                self.refreshUpdateInfo()
                self.updateRestartRequested.emit()
            else:
                self._update_error_text = str(result.message or "Operación no completada.")
                self.refreshUpdateInfo()


def register_overlay_qml_types() -> None:
    global _REGISTERED
    if not _REGISTERED:
        qmlRegisterType(QmlKeyboardController, "Whale.Overlays", 1, 0, "KeyboardController")
        qmlRegisterType(QmlOptionsController, "Whale.Overlays", 1, 0, "OptionsController")
        _REGISTERED = True
    from .qml_management_overlays import register_management_overlay_qml_types

    register_management_overlay_qml_types()
