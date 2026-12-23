"""Display sleep (DPMS) helpers and idle-timeout options for Whale Media GUI."""

from __future__ import annotations

import ctypes
import logging
import os
from pathlib import Path
import shutil
import subprocess
from typing import Iterable

from ..drm_hotplug import DRM_MODE_DPMS_OFF, _load_libdrm


LOG = logging.getLogger("whale-display-sleep")
DRM_MODE_DPMS_ON = 0

SCREEN_SLEEP_OPTIONS: tuple[tuple[int, str], ...] = (
    (0, "Sin apagado"),
    (5, "5 min"),
    (15, "15 min"),
    (30, "30 min"),
    (60, "1 h"),
    (120, "2 h"),
)
VALID_SCREEN_SLEEP_MINUTES: frozenset[int] = frozenset(minutes for minutes, _ in SCREEN_SLEEP_OPTIONS)


def normalize_screen_sleep_minutes(value: object) -> int:
    """Return a valid screen sleep timeout in minutes (0 disables auto-sleep)."""
    try:
        minutes = int(value)
    except (TypeError, ValueError):
        return 0
    return minutes if minutes in VALID_SCREEN_SLEEP_MINUTES else 0


def screen_sleep_label(minutes: object) -> str:
    """Return the human-readable Spanish label for a screen sleep timeout."""
    normalized = normalize_screen_sleep_minutes(minutes)
    for option_minutes, label in SCREEN_SLEEP_OPTIONS:
        if option_minutes == normalized:
            return label
    return SCREEN_SLEEP_OPTIONS[0][1]


def set_drm_dpms(on: bool, card_paths: Iterable[Path] | None = None) -> bool:
    """Set DRM connector DPMS property to ON (0) or OFF (3) without tearing down CRTCs."""
    try:
        lib = _load_libdrm()
    except OSError as error:
        LOG.debug("Cannot toggle DRM DPMS (libdrm.so.2 unavailable): %s", error)
        return False

    target = DRM_MODE_DPMS_ON if on else DRM_MODE_DPMS_OFF
    paths = list(card_paths) if card_paths is not None else sorted(Path("/dev/dri").glob("card*"))
    updated_any = False

    for path in paths:
        if not path.exists():
            continue
        try:
            fd = os.open(path, os.O_RDWR | os.O_CLOEXEC)
        except OSError as error:
            LOG.debug("Cannot open %s for DRM DPMS: %s", path, error)
            continue
        try:
            res_ptr = lib.drmModeGetResources(fd)
            if not res_ptr:
                continue
            try:
                res = res_ptr.contents
                for index in range(res.count_connectors):
                    conn_id = int(res.connectors[index])
                    conn_ptr = lib.drmModeGetConnector(fd, conn_id)
                    if not conn_ptr:
                        continue
                    try:
                        conn = conn_ptr.contents
                        for prop_idx in range(conn.count_props):
                            prop_id = int(conn.props[prop_idx])
                            prop_ptr = lib.drmModeGetProperty(fd, prop_id)
                            if not prop_ptr:
                                continue
                            try:
                                prop_name = bytes(prop_ptr.contents.name).split(b"\x00", 1)[0]
                            finally:
                                lib.drmModeFreeProperty(prop_ptr)
                            if prop_name == b"DPMS":
                                rc = lib.drmModeConnectorSetProperty(fd, conn_id, prop_id, target)
                                if rc == 0:
                                    updated_any = True
                                break
                    finally:
                        lib.drmModeFreeConnector(conn_ptr)
            finally:
                lib.drmModeFreeResources(res_ptr)
        finally:
            os.close(fd)

    return updated_any


def set_x11_dpms(on: bool) -> bool:
    """Toggle X11 DPMS state via xset when available."""
    xset = shutil.which("xset")
    if not xset:
        return False
    mode = "on" if on else "off"
    try:
        completed = subprocess.run(
            [xset, "dpms", "force", mode],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=3,
        )
        return completed.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def set_display_dpms(on: bool, *, native_display: bool) -> bool:
    """Set display power state for the active backend (EGLFS/DRM or X11)."""
    if native_display:
        return set_drm_dpms(on)
    return set_x11_dpms(on)
