"""Read-only discovery of Whale URL and kiosk tiles for WPE/Cog auditing."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
from pathlib import Path
import shlex
import tomllib
from urllib.parse import urlparse


@dataclass(frozen=True)
class UrlTile:
    """A URL-bearing tile discovered from Whale's catalog or defaults."""

    id: str
    name: str
    url: str
    kiosk: bool
    source: str
    raw_command: str

    def to_dict(self) -> dict:
        return asdict(self)


def default_tiles_path() -> Path:
    return Path.home() / ".config" / "media-center-ui" / "tiles.json"


def is_valid_http_url(value: str) -> bool:
    if not isinstance(value, str):
        return False
    parsed = urlparse(value.strip())
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def extract_url_from_command(command: str) -> str | None:
    """Extract the first valid http(s) URL from a shell-style tile command."""
    if not isinstance(command, str) or not command.strip():
        return None
    if is_valid_http_url(command):
        return command.strip()
    try:
        argv = shlex.split(command)
    except ValueError:
        return None
    for token in argv:
        if is_valid_http_url(token):
            return token.strip()
    return None


def _load_jellyfin_url(config_path: Path | None) -> str | None:
    if config_path is None or not config_path.is_file():
        return None
    try:
        data = tomllib.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return None
    apps = data.get("apps")
    if isinstance(apps, dict):
        url = apps.get("jellyfin_url")
        if is_valid_http_url(url):
            return url.strip()
    return None


def discover_url_tiles(
    *,
    tiles_path: Path | None = None,
    config_path: Path | None = None,
) -> list[UrlTile]:
    """Read Whale's tile catalog (read-only) and return all URL-bearing tiles."""
    path = default_tiles_path() if tiles_path is None else Path(tiles_path)
    jellyfin_url = _load_jellyfin_url(config_path)
    discovered: list[UrlTile] = []
    seen_ids: set[str] = set()

    if path.is_file():
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            payload = None
        if isinstance(payload, dict) and isinstance(payload.get("tiles"), list):
            for item in payload["tiles"]:
                if not isinstance(item, dict):
                    continue
                tile_id = item.get("id")
                name = item.get("name")
                kind = item.get("type")
                value = item.get("value")
                if not all(isinstance(v, str) and v.strip() for v in (tile_id, name, kind, value)):
                    continue
                if tile_id in seen_ids:
                    continue
                kiosk = bool(item.get("kiosk", False))
                url: str | None = None
                if kind == "builtin" and value == "jellyfin":
                    url = jellyfin_url
                elif kind == "command":
                    url = extract_url_from_command(value)
                if url:
                    seen_ids.add(tile_id)
                    discovered.append(
                        UrlTile(
                            id=tile_id,
                            name=name,
                            url=url,
                            kiosk=kiosk,
                            source=str(path),
                            raw_command=value,
                        )
                    )

    if not discovered and jellyfin_url:
        discovered.append(
            UrlTile(
                id="jellyfin",
                name="Jellyfin",
                url=jellyfin_url,
                kiosk=False,
                source=str(config_path),
                raw_command=f"xdg-open {jellyfin_url}",
            )
        )
    return discovered


def resolve_audit_target(
    *,
    url: str | None = None,
    tile_id: str | None = None,
    tiles_path: Path | None = None,
    config_path: Path | None = None,
) -> tuple[str, UrlTile | None]:
    """Resolve the URL to audit from an explicit URL or a Whale tile ID."""
    if url:
        if not is_valid_http_url(url):
            raise ValueError(f"URL no válida (se esperaba http:// o https://): {url}")
        return url.strip(), None
    if tile_id:
        tiles = discover_url_tiles(tiles_path=tiles_path, config_path=config_path)
        for tile in tiles:
            if tile.id == tile_id:
                return tile.url, tile
        raise ValueError(f"No se encontró ningún tile URL con id '{tile_id}'.")
    raise ValueError("Debes indicar --url, --tile-id o --harness.")
