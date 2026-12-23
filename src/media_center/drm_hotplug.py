"""DRM hotplug monitoring and output reset for HDMI 2.0 (4K60 SCDC) recovery."""

from __future__ import annotations

import ctypes
import logging
import os
from pathlib import Path
import socket
import time


LOG = logging.getLogger("whale-supervisor")
DRM_MODE_DPMS_OFF = 3
DRM_PROP_NAME_LEN = 32
NETLINK_KOBJECT_UEVENT = getattr(socket, "NETLINK_KOBJECT_UEVENT", 15)
DEFAULT_SYSFS_DRM = Path("/sys/class/drm")
DEFAULT_RESET_DELAY = 0.35
DEFAULT_HOTPLUG_COOLDOWN = 2.0


class _DrmModeRes(ctypes.Structure):
    _fields_ = [
        ("count_fbs", ctypes.c_int),
        ("fbs", ctypes.POINTER(ctypes.c_uint32)),
        ("count_crtcs", ctypes.c_int),
        ("crtcs", ctypes.POINTER(ctypes.c_uint32)),
        ("count_connectors", ctypes.c_int),
        ("connectors", ctypes.POINTER(ctypes.c_uint32)),
        ("count_encoders", ctypes.c_int),
        ("encoders", ctypes.POINTER(ctypes.c_uint32)),
        ("min_width", ctypes.c_uint32),
        ("max_width", ctypes.c_uint32),
        ("min_height", ctypes.c_uint32),
        ("max_height", ctypes.c_uint32),
    ]


class _DrmModeConnector(ctypes.Structure):
    _fields_ = [
        ("connector_id", ctypes.c_uint32),
        ("encoder_id", ctypes.c_uint32),
        ("connector_type", ctypes.c_uint32),
        ("connector_type_id", ctypes.c_uint32),
        ("connection", ctypes.c_uint32),
        ("mmWidth", ctypes.c_uint32),
        ("mmHeight", ctypes.c_uint32),
        ("subpixel", ctypes.c_uint32),
        ("count_modes", ctypes.c_int),
        ("modes", ctypes.c_void_p),
        ("count_props", ctypes.c_int),
        ("props", ctypes.POINTER(ctypes.c_uint32)),
        ("prop_values", ctypes.POINTER(ctypes.c_uint64)),
        ("count_encoders", ctypes.c_int),
        ("encoders", ctypes.POINTER(ctypes.c_uint32)),
    ]


class _DrmModePropertyRes(ctypes.Structure):
    _fields_ = [
        ("prop_id", ctypes.c_uint32),
        ("flags", ctypes.c_uint32),
        ("name", ctypes.c_char * DRM_PROP_NAME_LEN),
        ("count_values", ctypes.c_int),
        ("values", ctypes.POINTER(ctypes.c_uint64)),
        ("count_enums", ctypes.c_int),
        ("enums", ctypes.c_void_p),
        ("count_blobs", ctypes.c_int),
        ("blob_ids", ctypes.POINTER(ctypes.c_uint32)),
    ]


def read_connector_statuses(sysfs_root: Path = DEFAULT_SYSFS_DRM) -> dict[str, str]:
    """Read DRM connector statuses (connected/disconnected) from sysfs."""
    statuses: dict[str, str] = {}
    root = Path(sysfs_root)
    try:
        entries = sorted(root.glob("card*-*/status"))
    except OSError:
        return statuses
    for path in entries:
        try:
            statuses[path.parent.name] = path.read_text(encoding="utf-8").strip()
        except OSError:
            continue
    return statuses


def parse_drm_uevent(payload: bytes) -> dict[str, str]:
    """Parse a NUL-separated Linux kernel uevent datagram."""
    fields: dict[str, str] = {}
    for chunk in payload.split(b"\x00"):
        if b"=" not in chunk:
            continue
        key, _, value = chunk.partition(b"=")
        try:
            fields[key.decode("ascii", errors="ignore")] = value.decode("ascii", errors="ignore")
        except ValueError:
            continue
    return fields


def is_drm_hotplug_event(fields: dict[str, str]) -> bool:
    """Return True when a parsed uevent represents a DRM hotplug notification."""
    return fields.get("SUBSYSTEM") == "drm" and fields.get("HOTPLUG") == "1"


class DrmHotplugMonitor:
    """Watch kernel DRM hotplug uevents and detect disconnected -> connected transitions."""

    def __init__(
        self,
        *,
        sysfs_root: Path = DEFAULT_SYSFS_DRM,
        cooldown: float = DEFAULT_HOTPLUG_COOLDOWN,
        open_socket: bool = True,
    ):
        self.sysfs_root = Path(sysfs_root)
        self.cooldown = cooldown
        self._last_trigger = -cooldown
        self._statuses = read_connector_statuses(self.sysfs_root)
        self._sock: socket.socket | None = None
        if open_socket and hasattr(socket, "AF_NETLINK"):
            sock = None
            try:
                flags = socket.SOCK_RAW | getattr(socket, "SOCK_NONBLOCK", 0) | getattr(socket, "SOCK_CLOEXEC", 0)
                sock = socket.socket(socket.AF_NETLINK, flags, NETLINK_KOBJECT_UEVENT)
                sock.setblocking(False)
                sock.bind((0, 1))
                self._sock = sock
            except OSError as error:
                if sock is not None:
                    sock.close()
                LOG.warning("DRM hotplug monitor unavailable: %s", error)

    def fileno(self) -> int | None:
        return None if self._sock is None else self._sock.fileno()

    def close(self) -> None:
        if self._sock is not None:
            try:
                self._sock.close()
            finally:
                self._sock = None

    def __enter__(self) -> "DrmHotplugMonitor":
        return self

    def __exit__(self, *_exc) -> None:
        self.close()

    def check_statuses(self) -> bool:
        """Compare current sysfs connector statuses and report any reconnect."""
        current = read_connector_statuses(self.sysfs_root)
        reconnected = [
            name for name, state in current.items()
            if state == "connected" and self._statuses.get(name) != "connected"
        ]
        self._statuses = current
        if not reconnected:
            return False
        now = time.monotonic()
        if now - self._last_trigger < self.cooldown:
            LOG.info("Ignoring DRM hotplug reconnect during cooldown: %s", ", ".join(reconnected))
            return False
        self._last_trigger = now
        LOG.info("DRM connector reconnected: %s", ", ".join(reconnected))
        return True

    def handle_event(self) -> bool:
        """Drain pending netlink uevents and return True if a display reconnected."""
        if self._sock is None:
            return False
        saw_hotplug = False
        while True:
            try:
                payload = self._sock.recv(8192)
            except BlockingIOError:
                break
            except OSError:
                break
            if not payload:
                break
            if is_drm_hotplug_event(parse_drm_uevent(payload)):
                saw_hotplug = True
        if not saw_hotplug:
            return False
        return self.check_statuses()


def _load_libdrm():
    lib = ctypes.CDLL("libdrm.so.2")
    lib.drmModeGetResources.argtypes = [ctypes.c_int]
    lib.drmModeGetResources.restype = ctypes.POINTER(_DrmModeRes)
    lib.drmModeFreeResources.argtypes = [ctypes.POINTER(_DrmModeRes)]
    lib.drmModeFreeResources.restype = None

    lib.drmModeGetConnector.argtypes = [ctypes.c_int, ctypes.c_uint32]
    lib.drmModeGetConnector.restype = ctypes.POINTER(_DrmModeConnector)
    lib.drmModeFreeConnector.argtypes = [ctypes.POINTER(_DrmModeConnector)]
    lib.drmModeFreeConnector.restype = None

    lib.drmModeGetProperty.argtypes = [ctypes.c_int, ctypes.c_uint32]
    lib.drmModeGetProperty.restype = ctypes.POINTER(_DrmModePropertyRes)
    lib.drmModeFreeProperty.argtypes = [ctypes.POINTER(_DrmModePropertyRes)]
    lib.drmModeFreeProperty.restype = None

    lib.drmModeConnectorSetProperty.argtypes = [ctypes.c_int, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint64]
    lib.drmModeConnectorSetProperty.restype = ctypes.c_int

    lib.drmModeSetCrtc.argtypes = [
        ctypes.c_int, ctypes.c_uint32, ctypes.c_uint32,
        ctypes.c_uint32, ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_uint32), ctypes.c_int, ctypes.c_void_p,
    ]
    lib.drmModeSetCrtc.restype = ctypes.c_int
    return lib


def reset_drm_outputs(
    card_paths: list[Path] | tuple[Path, ...] | None = None,
    *,
    delay: float = DEFAULT_RESET_DELAY,
) -> bool:
    """Force DPMS OFF and disable active CRTCs so the next EGLFS start performs a full modeset."""
    try:
        lib = _load_libdrm()
    except OSError as error:
        LOG.warning("Cannot reset DRM outputs (libdrm.so.2 unavailable): %s", error)
        return False

    paths = list(card_paths) if card_paths is not None else sorted(Path("/dev/dri").glob("card*"))
    reset_any = False
    for path in paths:
        if not path.exists():
            continue
        try:
            fd = os.open(path, os.O_RDWR | os.O_CLOEXEC)
        except OSError as error:
            LOG.warning("Cannot open %s for DRM reset: %s", path, error)
            continue
        try:
            res_ptr = lib.drmModeGetResources(fd)
            if not res_ptr:
                continue
            try:
                res = res_ptr.contents
                for i in range(res.count_connectors):
                    conn_id = res.connectors[i]
                    conn_ptr = lib.drmModeGetConnector(fd, conn_id)
                    if not conn_ptr:
                        continue
                    try:
                        conn = conn_ptr.contents
                        for p in range(conn.count_props):
                            prop_id = conn.props[p]
                            prop_ptr = lib.drmModeGetProperty(fd, prop_id)
                            if not prop_ptr:
                                continue
                            try:
                                if prop_ptr.contents.name == b"DPMS":
                                    rc = lib.drmModeConnectorSetProperty(fd, conn_id, prop_id, DRM_MODE_DPMS_OFF)
                                    LOG.info("DRM DPMS OFF on %s connector %s: rc=%s", path.name, conn_id, rc)
                                    if rc == 0:
                                        reset_any = True
                                    break
                            finally:
                                lib.drmModeFreeProperty(prop_ptr)
                    finally:
                        lib.drmModeFreeConnector(conn_ptr)

                for i in range(res.count_crtcs):
                    crtc_id = res.crtcs[i]
                    rc = lib.drmModeSetCrtc(fd, crtc_id, 0, 0, 0, None, 0, None)
                    LOG.info("DRM SetCrtc(fb=0) on %s CRTC %s: rc=%s", path.name, crtc_id, rc)
                    if rc == 0:
                        reset_any = True
            finally:
                lib.drmModeFreeResources(res_ptr)
        finally:
            os.close(fd)

    if reset_any and delay > 0:
        time.sleep(delay)
    return reset_any
