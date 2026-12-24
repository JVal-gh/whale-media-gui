"""Tile catalog persistence, locking, revision checks, and carousel order."""

from __future__ import annotations

from collections import defaultdict, deque
from contextlib import contextmanager
import json
import logging
from pathlib import Path
import shlex

from PySide6.QtCore import QIODevice, QLockFile, QSaveFile

from .kiosk import extract_kiosk_url, is_firefox_web_command


LOG = logging.getLogger(__name__)

DEFAULT_BUILTIN_TILES = (
    ("builtin-0", "moonlight", "◉", "Moonlight", "Conéctate a tu PC gaming"),
    ("builtin-1", "bluetooth", "⌁", "Bluetooth", "Mando y dispositivos"),
    ("builtin-2", "desktop", "▣", "Ver escritorio", "Ver el escritorio de XFCE"),
)
DEFAULT_APP_ITEMS = tuple(
    (icon, name, desc, value == "moonlight")
    for _, value, icon, name, desc in DEFAULT_BUILTIN_TILES
)


def tile_catalog_path() -> Path:
    return Path.home() / ".config" / "media-center-ui" / "tiles.json"


def carousel_order_path() -> Path:
    return Path.home() / ".config" / "media-center-ui" / "carousel-order.json"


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


def load_tile_catalog(config, *, migrate_on_load: bool = True) -> list[dict]:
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
        return normalize([
            {
                "id": tile_id,
                "icon": icon,
                "name": name,
                "description": desc,
                "type": "builtin",
                "value": value,
            }
            for tile_id, value, icon, name, desc in DEFAULT_BUILTIN_TILES
        ])

    path = tile_catalog_path()
    try:
        original = path.read_bytes()
        data = json.loads(original.decode("utf-8"))
    except FileNotFoundError:
        return defaults()
    except (OSError, ValueError, RecursionError) as error:
        LOG.warning("Could not read the tile catalog: %s", error)
        return defaults()

    # Catalogs predating the version field use the same fields as version 1.
    version = data.get("version", 1) if isinstance(data, dict) else None
    if type(version) is not int or version != 1 or not isinstance(data.get("tiles"), list):
        LOG.warning("Unsupported tile catalog schema")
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
        LOG.warning("Skipped %d invalid or duplicate tiles", len(items) - len(valid))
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
            with tile_write_lock():
                check_tile_revision(path, original)
                save_tile_catalog(valid)
        except OSError as error:
            LOG.warning("Could not save the tile catalog migration: %s", error)
    return valid


def save_tile_catalog(items: list[dict]) -> None:
    _save_json(tile_catalog_path(), {"version": 1, "tiles": items})


class TileRevisionConflict(OSError):
    pass


@contextmanager
def tile_write_lock():
    path = tile_catalog_path().with_name("tiles.lock")
    path.parent.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(path))
    if not lock.tryLock(0):
        raise OSError("Otra sesión está guardando los tiles o no se pudo abrir el bloqueo.")
    try:
        yield
    finally:
        lock.unlock()


def tile_revision(path: Path) -> bytes | None:
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def check_tile_revision(path: Path, expected: bytes | None) -> None:
    if tile_revision(path) != expected:
        raise TileRevisionConflict(path.name)


def parse_carousel_order(catalog: list[dict], revision: bytes | None) -> list[int]:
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


def load_carousel_order(catalog: list[dict]) -> list[int]:
    try:
        revision = tile_revision(carousel_order_path())
    except OSError:
        revision = None
    return parse_carousel_order(catalog, revision)


def write_carousel_order(ids: list[str]) -> bytes:
    return _save_json(carousel_order_path(), {"version": 2, "order": ids})


def save_carousel_order(ids: list[str], expected_revision: bytes | None) -> bytes:
    with tile_write_lock():
        check_tile_revision(carousel_order_path(), expected_revision)
        return write_carousel_order(ids)


def save_tile_editor(items: list[dict], revisions: tuple[bytes | None, bytes | None]) -> None:
    catalog_path = tile_catalog_path()
    order_path = carousel_order_path()
    catalog_revision, order_revision = revisions
    with tile_write_lock():
        check_tile_revision(catalog_path, catalog_revision)
        check_tile_revision(order_path, order_revision)
        save_tile_catalog(items)
        try:
            write_carousel_order([item["id"] for item in items])
        except OSError:
            if catalog_revision is None:
                catalog_path.unlink(missing_ok=True)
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


# Backward-compatible aliases used during incremental refactor.
_tile_write_lock = tile_write_lock
_tile_revision = tile_revision
_check_tile_revision = check_tile_revision
_save_tile_editor = save_tile_editor
