"""QtWidgets-free Python controllers for management QML overlays (M4-D)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import re
import shlex
import string
import unicodedata
from uuid import uuid4

from PySide6.QtCore import Property, QObject, Signal, Slot
from PySide6.QtQml import qmlRegisterType

from .brand_icons import BRANDS


ASSETS = Path(__file__).resolve().parents[1] / "assets"
OVERLAYS_QML_DIR = Path(__file__).with_name("qml") / "overlays"
ICON_PICKER_OVERLAY_QML_PATH = OVERLAYS_QML_DIR / "IconPickerOverlay.qml"
TILE_MANAGER_OVERLAY_QML_PATH = OVERLAYS_QML_DIR / "TileManagerOverlay.qml"
BLUETOOTH_OVERLAY_QML_PATH = OVERLAYS_QML_DIR / "BluetoothOverlay.qml"

_REGISTERED = False

_EMOJI_GROUPS = {
    "Smileys & Emotion": "Caras y emociones",
    "People & Body": "Personas",
    "Component": "Componentes",
    "Animals & Nature": "Animales y naturaleza",
    "Food & Drink": "Comida y bebida",
    "Travel & Places": "Viajes y lugares",
    "Activities": "Actividades",
    "Objects": "Objetos",
    "Symbols": "Símbolos emoji",
    "Flags": "Banderas",
}

_ALIASES = {
    "🎮": "mando juego videojuegos game controller",
    "🎬": "cine película peliculas",
    "📺": "televisión tele tv",
    "🐱": "gato",
    "🐶": "perro",
    "❤️": "corazón amor",
    "⚙️": "ajustes configuración engranaje",
    "🔊": "sonido volumen altavoz",
    "📁": "carpeta archivo",
    "💻": "ordenador computadora pc",
    "🎵": "música",
}


def _normalize(text: str) -> str:
    return "".join(
        ch for ch in unicodedata.normalize("NFD", str(text or "").casefold())
        if unicodedata.category(ch) != "Mn"
    )


@lru_cache(maxsize=1)
def _load_icon_catalog() -> dict[str, list[dict]]:
    catalog: dict[str, list[dict]] = {
        "Marcas": [
            {
                "value": key,
                "label": name,
                "search": _normalize(f"{name} marca logotipo brand"),
                "isBrand": True,
            }
            for key, name in BRANDS.items()
        ],
    }

    symbols = list("◉▶⌁▣◈✥⚙★☆♥♦♣♠✓✕↻⏻☀☾♫♪") + list(string.punctuation)
    catalog["Símbolos"] = [
        {
            "value": ch,
            "label": ch,
            "search": _normalize(f"simbolo {unicodedata.name(ch, '')}"),
            "isBrand": False,
        }
        for ch in dict.fromkeys(symbols)
    ]

    # Load a lightweight subset of emoji-test.txt (single-codepoint fully-qualified entries)
    emoji_path = ASSETS / "emoji-test.txt"
    group_name: str | None = None
    per_group_limit = 64
    if emoji_path.is_file():
        try:
            for line in emoji_path.read_text(encoding="utf-8", errors="ignore").splitlines():
                if line.startswith("# group: "):
                    raw_group = line[9:].strip()
                    group_name = _EMOJI_GROUPS.get(raw_group, raw_group)
                    catalog.setdefault(group_name, [])
                elif group_name and "; fully-qualified" in line:
                    if len(catalog[group_name]) >= per_group_limit:
                        continue
                    codes = line.split(";", 1)[0].strip().split()
                    if len(codes) > 2:
                        continue
                    icon = "".join(chr(int(code, 16)) for code in codes)
                    match = re.search(r" E[\d.]+ (.+)$", line)
                    desc = match.group(1) if match else ""
                    alias = _ALIASES.get(icon, "")
                    catalog[group_name].append({
                        "value": icon,
                        "label": icon,
                        "search": _normalize(f"{group_name} {desc} {alias}"),
                        "isBrand": False,
                    })
        except OSError:
            pass

    # Ensure common aliased icons are always searchable even if emoji-test.txt is absent.
    existing_values = {entry["value"] for entries in catalog.values() for entry in entries}
    for icon, words in _ALIASES.items():
        if icon not in existing_values:
            catalog["Símbolos"].append({
                "value": icon,
                "label": icon,
                "search": _normalize(f"simbolo {words}"),
                "isBrand": False,
            })

    return {name: items for name, items in catalog.items() if items}


def _is_locked_tile(item: dict) -> bool:
    return item.get("type") == "builtin" and item.get("value") in ("bluetooth", "desktop")


class QmlIconPickerController(QObject):
    """Lightweight icon catalog and search controller for IconPickerOverlay.qml."""

    queryChanged = Signal()
    selectedCategoryChanged = Signal()
    iconsChanged = Signal()
    iconSelected = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._catalog = _load_icon_catalog()
        self._categories = ["Todos", *self._catalog.keys()]
        self._selected_category = "Todos"
        self._query = ""
        self._icons: list[dict] = []
        self._rebuild_icons()

    @Property(str, notify=queryChanged)
    def query(self) -> str:
        return self._query

    @Property("QStringList", constant=True)
    def categories(self) -> list[str]:
        return list(self._categories)

    @Property(str, notify=selectedCategoryChanged)
    def selectedCategory(self) -> str:
        return self._selected_category

    @Property("QVariantList", notify=iconsChanged)
    def icons(self) -> list[dict]:
        return list(self._icons)

    @Slot(str)
    def setQuery(self, text: str) -> None:
        new_query = str(text or "")
        if new_query != self._query:
            self._query = new_query
            self.queryChanged.emit()
            self._rebuild_icons()

    @Slot(str)
    def selectCategory(self, name: str) -> None:
        category = str(name or "Todos")
        if category not in self._categories:
            category = "Todos"
        if category != self._selected_category:
            self._selected_category = category
            self.selectedCategoryChanged.emit()
            self._rebuild_icons()

    @Slot(str)
    def selectIcon(self, value: str) -> None:
        self.iconSelected.emit(str(value or ""))

    def _rebuild_icons(self) -> None:
        needle = _normalize(self._query.strip())
        if self._selected_category == "Todos" or needle:
            pool = [entry for entries in self._catalog.values() for entry in entries]
        else:
            pool = self._catalog.get(self._selected_category, [])
        if needle:
            filtered = [entry for entry in pool if needle in entry["search"] or needle in entry["label"].casefold()]
        else:
            filtered = pool
        self._icons = [
            {
                "value": entry["value"],
                "label": entry["label"],
                "isBrand": entry["isBrand"],
            }
            for entry in filtered
        ]
        self.iconsChanged.emit()


class QmlTileManagerController(QObject):
    """State and validation controller for TileManagerOverlay.qml."""

    tilesChanged = Signal()
    draftChanged = Signal()
    commandErrorChanged = Signal()
    browserChanged = Signal()
    saveProblemChanged = Signal()
    saveRequested = Signal("QVariantList")
    reloadRequested = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._tiles: list[dict] = []
        self._draft: dict = {}
        self._edit_index = -1
        self._command_error = ""
        self._current_directory = str(Path.home())
        self._file_entries: list[dict] = []
        self._problem_title = ""
        self._problem_detail = ""
        self._can_reload_on_problem = False

    @Property("QVariantList", notify=tilesChanged)
    def tiles(self) -> list[dict]:
        return [
            {
                **item,
                "locked": _is_locked_tile(item),
                "iconLabel": BRANDS.get(item.get("icon", ""), item.get("icon", "▣")),
            }
            for item in self._tiles
        ]

    @Property("QVariantMap", notify=draftChanged)
    def draft(self) -> dict:
        return dict(self._draft)

    @Property(int, notify=draftChanged)
    def editIndex(self) -> int:
        return self._edit_index

    @Property(str, notify=commandErrorChanged)
    def commandError(self) -> str:
        return self._command_error

    @Property(str, notify=browserChanged)
    def currentDirectory(self) -> str:
        return self._current_directory

    @Property("QVariantList", notify=browserChanged)
    def fileEntries(self) -> list[dict]:
        return list(self._file_entries)

    @Property(str, notify=saveProblemChanged)
    def problemTitle(self) -> str:
        return self._problem_title

    @Property(str, notify=saveProblemChanged)
    def problemDetail(self) -> str:
        return self._problem_detail

    @Property(bool, notify=saveProblemChanged)
    def canReloadOnProblem(self) -> bool:
        return self._can_reload_on_problem

    def _set_command_error(self, message: str) -> None:
        text = str(message or "")
        if text != self._command_error:
            self._command_error = text
            self.commandErrorChanged.emit()

    @Slot("QVariantList")
    def loadTiles(self, items) -> None:
        self._tiles = [dict(item) for item in (items or [])]
        self.tilesChanged.emit()

    @Slot(int, result=bool)
    def isLocked(self, index: int) -> bool:
        idx = int(index)
        if 0 <= idx < len(self._tiles):
            return _is_locked_tile(self._tiles[idx])
        return False

    @Slot()
    def startAdd(self) -> None:
        self._edit_index = -1
        self._draft = {
            "id": f"custom-{uuid4().hex}",
            "name": "",
            "description": "",
            "icon": "▣",
            "type": "command",
            "value": "",
            "background": False,
            "kiosk": False,
        }
        self._set_command_error("")
        self.draftChanged.emit()

    @Slot(int, result=bool)
    def startEdit(self, index: int) -> bool:
        idx = int(index)
        if not (0 <= idx < len(self._tiles)) or self.isLocked(idx):
            return False
        self._edit_index = idx
        item = dict(self._tiles[idx])
        item.setdefault("background", item.get("value") == "moonlight")
        item.setdefault("kiosk", False)
        self._draft = item
        self._set_command_error("")
        self.draftChanged.emit()
        return True

    @Slot(str, "QVariant")
    def setDraftField(self, key: str, value) -> None:
        field = str(key)
        self._draft[field] = value
        if field == "value":
            self._set_command_error("")
        self.draftChanged.emit()

    @Slot()
    def toggleDraftType(self) -> None:
        if self._draft.get("type") == "builtin":
            return
        self._draft["type"] = "executable" if self._draft.get("type", "command") == "command" else "command"
        self._set_command_error("")
        self.draftChanged.emit()

    @Slot(str, bool)
    def setDraftFlag(self, key: str, value: bool) -> None:
        self._draft[str(key)] = bool(value)
        if key == "kiosk":
            self._set_command_error("")
        self.draftChanged.emit()

    @Slot(result=bool)
    def saveDraft(self) -> bool:
        value = str(self._draft.get("value", "") or "")
        name = str(self._draft.get("name", "") or "")
        self._set_command_error("")

        if self._draft.get("type") == "command" and not bool(self._draft.get("kiosk", False)):
            try:
                argv = shlex.split(value)
            except ValueError:
                self._set_command_error("Comando inválido. Revisa las comillas y las barras invertidas.")
                return False
            if not argv or not argv[0] or "\0" in value:
                self._set_command_error("Introduce un comando válido.")
                return False

        if not name.strip() or not value.strip():
            self._set_command_error("Nombre y comando/ejecutable son obligatorios.")
            return False

        item = dict(self._draft)
        item["name"] = name.strip()
        item["value"] = value.strip()
        item["background"] = bool(item.get("background", False))
        item["kiosk"] = bool(item.get("kiosk", False))

        if self._edit_index < 0:
            self._tiles.append(item)
            self._edit_index = len(self._tiles) - 1
        elif 0 <= self._edit_index < len(self._tiles):
            self._tiles[self._edit_index] = item
        self.tilesChanged.emit()
        self.draftChanged.emit()
        return True

    @Slot(int, result=bool)
    def deleteTile(self, index: int) -> bool:
        idx = int(index)
        if not (0 <= idx < len(self._tiles)) or self.isLocked(idx) or len(self._tiles) <= 1:
            return False
        self._tiles.pop(idx)
        self.tilesChanged.emit()
        return True

    @Slot()
    @Slot(str)
    def openBrowser(self, start_dir: str = "") -> None:
        target = Path(start_dir) if start_dir else Path.home()
        if not target.is_dir():
            target = Path.home()
        self._load_directory(target)

    def _load_directory(self, directory: Path) -> None:
        self._current_directory = str(directory)
        entries: list[dict] = []
        if directory.parent != directory:
            entries.append({"name": "..", "path": str(directory.parent), "isDir": True})
        try:
            for path in sorted(directory.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
                if path.name.startswith("."):
                    continue
                entries.append({"name": path.name, "path": str(path), "isDir": path.is_dir()})
        except OSError:
            pass
        self._file_entries = entries
        self.browserChanged.emit()

    @Slot(int, result=bool)
    def openBrowserEntry(self, index: int) -> bool:
        idx = int(index)
        if not (0 <= idx < len(self._file_entries)):
            return False
        entry = self._file_entries[idx]
        if entry["isDir"]:
            self._load_directory(Path(entry["path"]))
            return False
        return self.chooseBrowserFile(idx)

    @Slot(int, result=bool)
    def chooseBrowserFile(self, index: int) -> bool:
        idx = int(index)
        if not (0 <= idx < len(self._file_entries)):
            return False
        entry = self._file_entries[idx]
        if entry["isDir"]:
            return False
        self._draft["type"] = "executable"
        self._draft["value"] = entry["path"]
        self._set_command_error("")
        self.draftChanged.emit()
        return True

    @Slot()
    def requestSave(self) -> None:
        self.saveRequested.emit([dict(item) for item in self._tiles])

    @Slot(str, str)
    @Slot(str, str, bool)
    def showSaveProblem(self, title: str, detail: str, can_reload: bool = False) -> None:
        self._problem_title = str(title or "")
        self._problem_detail = str(detail or "")
        self._can_reload_on_problem = bool(can_reload)
        self.saveProblemChanged.emit()

    @Slot()
    def requestReload(self) -> None:
        self.reloadRequested.emit()


class QmlBluetoothController(QObject):
    """Bluetooth management controller for BluetoothOverlay.qml (lazy dbus import)."""

    statusChanged = Signal()
    devicesChanged = Signal()
    infoChanged = Signal()
    promptChanged = Signal()
    errorOccurred = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._service = None
        self._status_text = "Bluetooth no iniciado"
        self._devices: list[dict] = []
        self._scanning = False
        self._powered = False
        self._discoverable = False
        self._info_title = ""
        self._info_lines: list[str] = []
        self._prompt_title = ""
        self._prompt_options: list[str] = []
        self._prompt_reply = None
        self._prompt_error = None

    def set_service(self, service) -> None:
        self._service = service
        if hasattr(service, "changed"):
            service.changed.connect(self.refresh)
        if hasattr(service, "error"):
            service.error.connect(self._on_error)
        if hasattr(service, "prompt"):
            service.prompt.connect(self._on_prompt)
        self.refresh()

    @Property(str, notify=statusChanged)
    def statusText(self) -> str:
        return self._status_text

    @Property("QVariantList", notify=devicesChanged)
    def devices(self) -> list[dict]:
        return list(self._devices)

    @Property(bool, notify=statusChanged)
    def scanning(self) -> bool:
        return self._scanning

    @Property(bool, notify=statusChanged)
    def powered(self) -> bool:
        return self._powered

    @Property(bool, notify=statusChanged)
    def discoverable(self) -> bool:
        return self._discoverable

    @Property(str, notify=infoChanged)
    def infoTitle(self) -> str:
        return self._info_title

    @Property("QStringList", notify=infoChanged)
    def infoLines(self) -> list[str]:
        return list(self._info_lines)

    @Property(str, notify=promptChanged)
    def promptTitle(self) -> str:
        return self._prompt_title

    @Property("QStringList", notify=promptChanged)
    def promptOptions(self) -> list[str]:
        return list(self._prompt_options)

    def _on_error(self, message: str) -> None:
        self._status_text = str(message or "")
        self.statusChanged.emit()
        self.errorOccurred.emit(self._status_text)

    def _on_prompt(self, request) -> None:
        title, kind, reply, error = request
        if kind == "display":
            self._info_title = str(title)
            self._info_lines = ["Esperando confirmación del dispositivo"]
            self.infoChanged.emit()
            return
        self._prompt_title = str(title)
        self._prompt_options = ["Rechazar", "Aceptar"] if kind == "confirm" else ["Cancelar", "Confirmar"]
        self._prompt_reply = reply
        self._prompt_error = error
        self.promptChanged.emit()

    @Slot()
    def start(self) -> None:
        if self._service is None:
            try:
                from ..services.bluetooth import BluetoothService

                self.set_service(BluetoothService(self))
            except Exception as exc:
                self._on_error(f"Bluetooth no disponible: {exc}")
                return
        try:
            self._service.start()
        except Exception as exc:
            self._on_error(str(exc))
            return
        self.refresh()

    @Slot()
    def refresh(self) -> None:
        if self._service is None:
            return
        raw_devices = getattr(self._service, "devices", {}) or {}
        entries: list[dict] = []
        for path, data in raw_devices.items():
            flags = [
                label
                for key, label in (
                    ("Connected", "Conectado"),
                    ("Paired", "Emparejado"),
                    ("Trusted", "Fiable"),
                    ("Blocked", "Bloqueado"),
                )
                if data.get(key)
            ]
            entries.append({
                "path": path,
                "name": str(data.get("Alias") or data.get("Address") or path),
                "address": str(data.get("Address", "")),
                "flags": " · ".join(flags),
                "connected": bool(data.get("Connected")),
                "paired": bool(data.get("Paired")),
                "trusted": bool(data.get("Trusted")),
                "blocked": bool(data.get("Blocked")),
            })
        self._devices = entries
        props = getattr(self._service, "properties", {}) or {}
        self._scanning = bool(getattr(self._service, "scanning", props.get("Discovering", False)))
        self._powered = bool(props.get("Powered", False))
        self._discoverable = bool(props.get("Discoverable", False))
        alias = str(props.get("Alias", "Adaptador"))
        power_label = "Encendido" if self._powered else "Apagado"
        scan_label = "Buscando" if self._scanning else "En espera"
        self._status_text = f"{alias} · {power_label} · {scan_label}"
        self.devicesChanged.emit()
        self.statusChanged.emit()

    @Slot(str, int)
    def runAction(self, action_id: str, device_index: int = -1) -> None:
        if self._service is None:
            self._on_error("Bluetooth no iniciado")
            return
        action = str(action_id)
        idx = int(device_index)
        device = self._devices[idx] if 0 <= idx < len(self._devices) else None
        path = device["path"] if device else None

        try:
            if action == "scan":
                self._service.toggle_scan()
            elif action == "power":
                self._service.set_adapter("Powered", not self._powered)
            elif action == "discoverable":
                self._service.set_adapter("Discoverable", not self._discoverable)
            elif path is None:
                return
            elif action == "connect":
                if device["connected"]:
                    self._service.call_device(path, "Disconnect")
                else:
                    self._service.call_device(path, "Connect")
            elif action == "pair":
                if device["paired"]:
                    self._service.remove_device(path)
                else:
                    self._service.call_device(path, "Pair")
            elif action == "trust":
                self._service.set_device(path, "Trusted", not device["trusted"])
            elif action == "block":
                self._service.set_device(path, "Blocked", not device["blocked"])
            elif action == "remove":
                self._service.remove_device(path)
            elif action == "info":
                raw = (getattr(self._service, "devices", {}) or {}).get(path, {})
                self._info_title = device["name"]
                self._info_lines = [
                    f"{k}: {v}"
                    for k, v in raw.items()
                    if isinstance(v, (str, int, bool))
                ] or ["Sin información adicional."]
                self.infoChanged.emit()
        except Exception as exc:
            self._on_error(str(exc))
            return
        self.refresh()

    @Slot(str)
    def acceptPrompt(self, value: str) -> None:
        reply, error = self._prompt_reply, self._prompt_error
        self._prompt_title = ""
        self._prompt_options = []
        self._prompt_reply = None
        self._prompt_error = None
        self.promptChanged.emit()
        if str(value) in ("Aceptar", "Confirmar") and reply is not None:
            reply()
        elif error is not None:
            error(Exception("Solicitud rechazada"))

    @Slot()
    def cancelPrompt(self) -> None:
        error = self._prompt_error
        self._prompt_title = ""
        self._prompt_options = []
        self._prompt_reply = None
        self._prompt_error = None
        self.promptChanged.emit()
        if error is not None:
            error(Exception("Solicitud cancelada"))


def register_management_overlay_qml_types() -> None:
    global _REGISTERED
    if _REGISTERED:
        return
    qmlRegisterType(QmlIconPickerController, "Whale.Overlays", 1, 0, "IconPickerController")
    qmlRegisterType(QmlTileManagerController, "Whale.Overlays", 1, 0, "TileManagerController")
    qmlRegisterType(QmlBluetoothController, "Whale.Overlays", 1, 0, "BluetoothController")
    _REGISTERED = True
