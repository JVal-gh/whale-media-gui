"""Isolated profiles and launch command builders for WPE/Cog (+Cage) and Firefox."""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import shutil
from typing import Mapping


DEFAULT_AUDIT_ROOT = Path.home() / ".local" / "share" / "media-center-ui" / "wpe-audit"

_CAGE_STRIP_ENV_KEYS = (
    "DISPLAY",
    "WAYLAND_DISPLAY",
    "WLR_BACKENDS",
    "QT_QPA_PLATFORM",
    "QT_QPA_EGLFS_INTEGRATION",
    "WHALE_SESSION_ACTIONS",
    "WHALE_CONTROLLER_POLICY",
    "WHALE_SESSION_REQUEST",
    "WHALE_SESSION_FAILED",
    "WHALE_RETURN_TILE_ID",
)


@dataclass(frozen=True)
class AuditProfilePaths:
    root: Path
    cog_data: Path
    cog_cache: Path
    cog_config: Path
    cog_cookies: Path
    firefox_profile: Path
    reports_dir: Path


def prepare_profile_paths(
    root: Path | None = None,
    *,
    profile_name: str = "default",
    create: bool = True,
) -> AuditProfilePaths:
    """Return isolated audit directories that never touch Whale's production Firefox kiosk."""
    base = (DEFAULT_AUDIT_ROOT if root is None else Path(root)).expanduser()
    safe_name = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in profile_name) or "default"
    cog_data = base / "cog" / safe_name / "data"
    paths = AuditProfilePaths(
        root=base,
        cog_data=cog_data,
        cog_cache=base / "cog" / safe_name / "cache",
        cog_config=base / "cog" / safe_name / "config",
        cog_cookies=cog_data / "cookies.sqlite",
        firefox_profile=base / "firefox" / safe_name,
        reports_dir=base / "reports",
    )
    if create:
        for directory in (
            paths.cog_data,
            paths.cog_cache,
            paths.cog_config,
            paths.firefox_profile,
            paths.reports_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)
    return paths


def _sanitized_cage_env(base_env: Mapping[str, str], *, nested: bool, headless: bool = False) -> dict[str, str]:
    env = dict(base_env)
    for key in _CAGE_STRIP_ENV_KEYS:
        if nested and key in ("DISPLAY", "WAYLAND_DISPLAY"):
            continue
        env.pop(key, None)
    if headless:
        env["WLR_BACKENDS"] = "headless"
        env["WLR_LIBINPUT_NO_DEVICES"] = "1"
    elif not nested:
        env.setdefault("LIBSEAT_BACKEND", "logind")
    return env


def build_cog_command(
    url: str,
    *,
    profiles: AuditProfilePaths,
    platform: str = "wl",
    use_cage: bool = True,
    nested: bool = False,
    headless: bool = False,
    cog_bin: str | None = None,
    cage_bin: str | None = None,
    extra_args: list[str] | None = None,
    base_env: Mapping[str, str] | None = None,
) -> tuple[list[str], dict[str, str]]:
    """Build an isolated WPE/Cog launch command (optionally inside Cage)."""
    resolved_cog = cog_bin or shutil.which("cog") or "cog"
    resolved_cage = cage_bin or shutil.which("cage") or "cage"

    cog_cmd = [
        resolved_cog,
        f"--platform={platform}",
        "--enable-media-capabilities=true",
        "--webprocess-failure=exit",
        f"--cookie-jar=sqlite:{profiles.cog_cookies}",
    ]
    if extra_args:
        cog_cmd.extend(extra_args)
    cog_cmd.append(url)

    env = _sanitized_cage_env(
        os.environ if base_env is None else base_env,
        nested=nested or not use_cage,
        headless=headless and use_cage,
    )
    # Isolate WPE/Cog cookies, localStorage, IndexedDB and disk cache cleanly.
    env["XDG_DATA_HOME"] = str(profiles.cog_data)
    env["XDG_CACHE_HOME"] = str(profiles.cog_cache)
    env["XDG_CONFIG_HOME"] = str(profiles.cog_config)
    # Prefer modern GStreamer VA decoders when available on Intel iGPU.
    env.setdefault("GST_VAAPI_ALL_DRIVERS", "1")
    env.setdefault("WEBKIT_GST_ENABLE_HLS_SUPPORT", "1")

    if use_cage:
        return [resolved_cage, "--", *cog_cmd], env
    return cog_cmd, env


def build_firefox_command(
    url: str,
    *,
    profiles: AuditProfilePaths,
    use_cage: bool = False,
    nested: bool = False,
    firefox_bin: str | None = None,
    cage_bin: str | None = None,
    extra_args: list[str] | None = None,
    base_env: Mapping[str, str] | None = None,
) -> tuple[list[str], dict[str, str]]:
    """Build an isolated Firefox kiosk command mirroring Whale's launch_web_kiosk()."""
    resolved_ff = firefox_bin or shutil.which("firefox") or shutil.which("firefox-esr") or "firefox-esr"
    resolved_cage = cage_bin or shutil.which("cage") or "cage"

    ff_cmd = [
        resolved_ff,
        "--no-remote",
        "--profile",
        str(profiles.firefox_profile),
        "--kiosk",
    ]
    if extra_args:
        ff_cmd.extend(extra_args)
    ff_cmd.append(url)

    if use_cage:
        env = _sanitized_cage_env(os.environ if base_env is None else base_env, nested=nested)
        env["MOZ_ENABLE_WAYLAND"] = "1"
        return [resolved_cage, "--", *ff_cmd], env

    env = dict(os.environ if base_env is None else base_env)
    return ff_cmd, env
