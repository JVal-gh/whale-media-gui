"""Run one Whale instance in the current graphical session."""

import argparse
import configparser
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
import fcntl
import json
import logging
import os
from pathlib import Path
import select
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time

from .drm_hotplug import DrmHotplugMonitor, reset_drm_outputs
from .config import DEFAULT_MOONLIGHT_UI_SCALE, load_config, moonlight_ui_scale
from .handoff import (
    ACTIONS_ENV, AUTO_ROLLBACK_NOTICE_ENV, CONTROLLER_POLICY_ENV, DRM_HOTPLUG_RESTART_STATUS, HANDOFF_EXIT_STATUS,
    MOONLIGHT_COMMAND, READY_FD_ENV, REQUEST_PATH_ENV,
    PHYSICAL_OUTPUT_BUSY_STATUS, RESTART_EXIT_STATUS, RESTART_FOCUS_PATH_ENV, RETURN_ERROR_ENV, RETURN_FROM_FAILSAFE_STATUS, RETURN_TILE_ENV,
    SUPERVISED_ENV, UPDATE_RESTART_STATUS, X11_FAILSAFE_ENV, X11_RECOVERY_ENV, controller_policy,
)
from .services.kiosk import extract_kiosk_url, wpe_kiosk_launch
from .services.updater import detect_install_layout, handle_failed_boot
from .session_processes import SessionCleanupFailed, session_descendants
from .xfce_session import XfceSession


LOG = logging.getLogger("whale-supervisor")
STOP_TIMEOUT = 5
HOTPLUG_STOP_TIMEOUT = 2
HEARTBEAT_TIMEOUT = 30
KEYBOARD_MODE_TIMEOUT = 5
RESTART_LOOP_WINDOW = 30.0
RESTART_LOOP_LIMIT = 5
PHYSICAL_LOCK_PATH = Path("/run/lock/whale-eglfs.lock")
SUPERVISOR_LOG_MAX_BYTES = 2 * 1024 * 1024
LIGHTDM_START_TIMEOUT = 20
_WHALE_INTERNAL_ENV = (
    ACTIONS_ENV, AUTO_ROLLBACK_NOTICE_ENV, CONTROLLER_POLICY_ENV, READY_FD_ENV, REQUEST_PATH_ENV,
    RESTART_FOCUS_PATH_ENV, RETURN_ERROR_ENV, RETURN_TILE_ENV,
    SUPERVISED_ENV, X11_FAILSAFE_ENV, X11_RECOVERY_ENV,
)
NATIVE_KEYBOARD_MODE = ("/usr/bin/sudo", "-n", "/usr/bin/kbd_mode", "-f", "-u", "-C", "/dev/tty3")
LIGHTDM_STATUS = ("/usr/bin/systemctl", "is-active", "--quiet", "lightdm.service")
LIGHTDM_START = ("/usr/bin/sudo", "-n", "/usr/bin/systemctl", "--no-ask-password", "start", "lightdm.service")
_NATIVE_TTY_PATH = "/dev/tty3"
_ANSI_HIDE_AND_CLEAR = b"\x1b[?25l\x1b[40m\x1b[2J\x1b[H"
_ANSI_RESTORE_CONSOLE = b"\x1b[0m\x1b[?25h"
_MOONLIGHT_LABWC_RC_XML = """<?xml version="1.0"?>
<labwc_config>
  <core>
    <decoration>client</decoration>
  </core>
  <theme>
    <cornerRadius>0</cornerRadius>
  </theme>
  <windowRules>
    <windowRule identifier="*">
      <action name="Maximize" />
    </windowRule>
  </windowRules>
  <keyboard>
    <default />
    <keybind key="A-F4">
      <action name="Exit" />
    </keybind>
  </keyboard>
</labwc_config>
"""
_CHILD_OUTPUT = None
_NATIVE_LOG_STATE = None
_SILENT_CONSOLE_ACTIVE = False


class ShutdownRequested(Exception):
    def __init__(self, signum: int):
        self.signum = signum


class StartupFailed(Exception):
    pass


class PhysicalOutputBusy(Exception):
    pass


@contextmanager
def physical_output_lock():
    # Keep one host-wide inode for the native seat, including its X11 and Cage handoffs.
    flags = os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK
    try:
        try:
            fd = os.open(PHYSICAL_LOCK_PATH, flags)
        except FileNotFoundError:
            try:
                fd = os.open(PHYSICAL_LOCK_PATH, flags | os.O_CREAT | os.O_EXCL, 0o644)
            except FileExistsError:
                fd = os.open(PHYSICAL_LOCK_PATH, flags)
    except OSError as error:
        raise PhysicalOutputBusy(f"Cannot open the physical output lock: {error}") from error
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise PhysicalOutputBusy("The physical output lock is not a regular file")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise PhysicalOutputBusy("Another Whale supervisor owns the physical output") from error
        except OSError as error:
            raise PhysicalOutputBusy(f"Cannot lock the physical output: {error}") from error
        yield
    finally:
        os.close(fd)


def clear_native_console(tty_path: str = _NATIVE_TTY_PATH) -> None:
    """Clear the native VT to black and hide the cursor."""
    try:
        with open(tty_path, "wb", buffering=0) as console:
            console.write(_ANSI_HIDE_AND_CLEAR)
    except OSError:
        pass


@contextmanager
def silent_boot_console(tty_path: str = _NATIVE_TTY_PATH):
    """Blank the native console while the supervisor owns the output."""
    global _SILENT_CONSOLE_ACTIVE
    with open(tty_path, "wb", buffering=0) as console:
        previous = _SILENT_CONSOLE_ACTIVE
        _SILENT_CONSOLE_ACTIVE = True
        try:
            console.write(_ANSI_HIDE_AND_CLEAR)
            yield
        finally:
            _SILENT_CONSOLE_ACTIVE = previous
            console.write(_ANSI_RESTORE_CONSOLE)


def supervisor_log_path() -> Path:
    return Path.home() / ".local" / "state" / "whale-media-gui" / "supervisor.log"


def rotate_native_output_log() -> bool:
    """Rotate the active native supervisor log if it exceeds the configured cap."""
    global _CHILD_OUTPUT
    state = _NATIVE_LOG_STATE
    if state is None:
        return False
    target = state["target"]
    try:
        if not target.exists() or target.stat().st_size <= SUPERVISOR_LOG_MAX_BYTES:
            return False
    except OSError:
        return False
    old_handler = state["handler"]
    old_stream = state["stream"]
    root_logger = logging.getLogger()
    new_stream = None
    new_handler = None
    try:
        if old_handler is not None:
            if old_handler in root_logger.handlers:
                root_logger.handlers = [h for h in root_logger.handlers if h is not old_handler]
            old_handler.close()
        if old_stream is not None:
            old_stream.close()
        target.replace(target.with_suffix(".log.1"))
        new_stream = open(target, "ab")
        new_handler = logging.FileHandler(target, encoding="utf-8")
        new_handler.setFormatter(logging.Formatter("%(asctime)s %(name)s %(levelname)s %(message)s"))
        root_logger.handlers = [new_handler]
        _CHILD_OUTPUT = new_stream
        state["stream"] = new_stream
        state["handler"] = new_handler
        return True
    except OSError:
        if new_handler is not None:
            new_handler.close()
        if new_stream is not None:
            new_stream.close()
        try:
            fallback_stream = open(target, "ab")
            fallback_handler = logging.FileHandler(target, encoding="utf-8")
            fallback_handler.setFormatter(logging.Formatter("%(asctime)s %(name)s %(levelname)s %(message)s"))
            root_logger.handlers = [fallback_handler]
            _CHILD_OUTPUT = fallback_stream
            state["stream"] = fallback_stream
            state["handler"] = fallback_handler
        except OSError:
            fallback_stream = open(os.devnull, "ab")
            root_logger.handlers = [logging.NullHandler()]
            _CHILD_OUTPUT = fallback_stream
            state["stream"] = fallback_stream
            state["handler"] = None
        return False


@contextmanager
def native_output_log(log_path: Path | None = None):
    """Redirect supervisor logs and child stdout/stderr away from tty3."""
    global _CHILD_OUTPUT, _NATIVE_LOG_STATE
    target = supervisor_log_path() if log_path is None else Path(log_path)
    stream = None
    file_handler = None
    root_logger = logging.getLogger()
    previous_handlers = list(root_logger.handlers)
    previous_output = _CHILD_OUTPUT
    previous_state = _NATIVE_LOG_STATE
    try:
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists() and target.stat().st_size > SUPERVISOR_LOG_MAX_BYTES:
                target.replace(target.with_suffix(".log.1"))
            stream = open(target, "ab")
        except OSError:
            stream = open(os.devnull, "ab")
        _CHILD_OUTPUT = stream
        if stream.name != os.devnull:
            file_handler = logging.FileHandler(target, encoding="utf-8")
            file_handler.setFormatter(logging.Formatter("%(asctime)s %(name)s %(levelname)s %(message)s"))
            root_logger.handlers = [file_handler]
            _NATIVE_LOG_STATE = {"target": target, "stream": stream, "handler": file_handler}
        else:
            root_logger.handlers = [logging.NullHandler()]
            _NATIVE_LOG_STATE = None
        yield target
    finally:
        active_state = _NATIVE_LOG_STATE
        current_handler = active_state["handler"] if active_state is not None else file_handler
        current_stream = active_state["stream"] if active_state is not None else stream
        _CHILD_OUTPUT = previous_output
        _NATIVE_LOG_STATE = previous_state
        root_logger.handlers = previous_handlers
        if current_handler is not None:
            current_handler.close()
        if current_stream is not None:
            current_stream.close()


@contextmanager
def native_keyboard_mode():
    stdio = {"stdout": _CHILD_OUTPUT, "stderr": _CHILD_OUTPUT} if _CHILD_OUTPUT is not None else {}
    subprocess.run(NATIVE_KEYBOARD_MODE, check=True, timeout=KEYBOARD_MODE_TIMEOUT, **stdio)
    try:
        yield
    finally:
        stdio = {"stdout": _CHILD_OUTPUT, "stderr": _CHILD_OUTPUT} if _CHILD_OUTPUT is not None else {}
        try:
            subprocess.run(NATIVE_KEYBOARD_MODE, check=True, timeout=KEYBOARD_MODE_TIMEOUT, **stdio)
        except (OSError, subprocess.SubprocessError) as error:
            LOG.warning("Unable to restore the tty3 keyboard mode: %s", error)


@dataclass(frozen=True)
class X11Recovery:
    command: list[str]
    retries: int
    timeout: int
    recover_lightdm: bool = False


def spawn_child(command, env, watch_startup):
    stdio = {"stdout": _CHILD_OUTPUT, "stderr": _CHILD_OUTPUT} if _CHILD_OUTPUT is not None else {}
    if not watch_startup:
        return subprocess.Popen(command, env=env, **stdio), None
    read_fd, write_fd = os.pipe()
    try:
        child_env = dict(os.environ if env is None else env)
        child_env[READY_FD_ENV] = str(write_fd)
        child = subprocess.Popen(command, env=child_env, pass_fds=(write_fd,), **stdio)
    except BaseException:
        os.close(read_fd)
        raise
    finally:
        os.close(write_fd)
    return child, read_fd


def stop_child(child, label):
    if child.poll() is not None:
        return
    child.terminate()
    try:
        child.wait(timeout=STOP_TIMEOUT)
    except subprocess.TimeoutExpired:
        LOG.warning("%s did not stop in %s seconds; killing PID %s", label, STOP_TIMEOUT, child.pid)
        child.kill()
        child.wait()


def request_hotplug_restart(child, label):
    if child.poll() is not None:
        return
    sigusr1 = getattr(signal, "SIGUSR1", None)
    if sigusr1 is not None:
        try:
            child.send_signal(sigusr1)
            child.wait(timeout=HOTPLUG_STOP_TIMEOUT)
            return
        except (OSError, subprocess.TimeoutExpired):
            pass
    stop_child(child, label)


def supervise(
    command: list[str],
    label: str,
    *,
    env=None,
    handoff_status=None,
    startup_timeout=None,
    hotplug_monitor=None,
) -> int:
    LOG.info("Starting %s", label)
    try:
        child, ready_fd = spawn_child(command, env, startup_timeout is not None)
    except OSError as error:
        if startup_timeout is not None:
            raise StartupFailed(f"Could not launch process: {error}") from error
        LOG.error("Unable to start %s: %s", label, error)
        return 1

    def request_shutdown(signum, _frame):
        raise ShutdownRequested(signum)

    watched = (signal.SIGINT, signal.SIGTERM)
    previous = {signum: signal.signal(signum, request_shutdown) for signum in watched}
    monitor_fd = hotplug_monitor.fileno() if hotplug_monitor is not None else None
    try:
        if ready_fd is not None:
            readable, _, _ = select.select([ready_fd], [], [], startup_timeout)
            if not readable:
                stop_child(child, label)
                raise StartupFailed(f"No visible window within {startup_timeout} seconds")
            if os.read(ready_fd, 1) != b"1":
                stop_child(child, label)
                raise StartupFailed(f"Process exited before showing a window (status {child.returncode})")
            LOG.info("%s displayed its window", label)
            watch_fds = [ready_fd] + ([monitor_fd] if monitor_fd is not None else [])
            deadline = time.monotonic() + HEARTBEAT_TIMEOUT
            while True:
                remaining = max(0.0, deadline - time.monotonic())
                readable, _, _ = select.select(watch_fds, [], [], remaining)
                if not readable:
                    LOG.error("%s stopped responding", label)
                    stop_child(child, label)
                    return 124
                if monitor_fd is not None and monitor_fd in readable:
                    if hotplug_monitor.handle_event():
                        LOG.info("%s detected HDMI hotplug reconnect; restarting display output", label)
                        request_hotplug_restart(child, label)
                        return DRM_HOTPLUG_RESTART_STATUS
                if ready_fd in readable:
                    if not os.read(ready_fd, 4096):
                        # Older clients close the pipe after reporting readiness.
                        break
                    deadline = time.monotonic() + HEARTBEAT_TIMEOUT
        if monitor_fd is not None and child.poll() is None:
            while child.poll() is None:
                readable, _, _ = select.select([monitor_fd], [], [], 0.5)
                if monitor_fd in readable and hotplug_monitor.handle_event():
                    LOG.info("%s detected HDMI hotplug reconnect; restarting display output", label)
                    request_hotplug_restart(child, label)
                    return DRM_HOTPLUG_RESTART_STATUS
        result = child.wait()
    except ShutdownRequested as shutdown:
        for signum in watched:
            signal.signal(signum, signal.SIG_IGN)
        LOG.info("Stopping %s after %s", label, signal.Signals(shutdown.signum).name)
        stop_child(child, label)
        raise
    except BaseException:
        stop_child(child, label)
        raise
    finally:
        if ready_fd is not None:
            os.close(ready_fd)
        for signum, handler in previous.items():
            signal.signal(signum, handler)

    if result == 0:
        LOG.info("%s exited normally", label)
        return 0
    if result == handoff_status or result == RESTART_EXIT_STATUS or result == UPDATE_RESTART_STATUS:
        LOG.info("%s requested a session handoff", label)
        return result
    if result == DRM_HOTPLUG_RESTART_STATUS:
        LOG.info("%s requested a DRM output restart", label)
        return result
    if result < 0:
        LOG.error("%s was terminated by signal %s", label, -result)
        return 128 - result
    LOG.error("%s exited with status %s", label, result)
    return result


def _refresh_pythonpath_for_layout(child_env: dict[str, str]) -> None:
    layout = detect_install_layout()
    if layout.current_src is None or not layout.current_src.is_dir():
        return
    src_str = str(layout.current_src)
    existing = child_env.get("PYTHONPATH", "")
    parts = [p for p in existing.split(os.pathsep) if p and p != src_str]
    child_env["PYTHONPATH"] = os.pathsep.join([src_str, *parts])


def supervise_whale(command, label, *, env=None, watch_drm_hotplug: bool = False, **options) -> int:
    child_env = dict(os.environ if env is None else env)
    child_env[SUPERVISED_ENV] = "1"
    child_env[CONTROLLER_POLICY_ENV] = controller_policy(child_env)
    child_env.pop(RESTART_FOCUS_PATH_ENV, None)
    try:
        focus_directory = tempfile.TemporaryDirectory(prefix="whale-restart-")
    except OSError as error:
        LOG.warning("Could not prepare focus restoration after restart: %s", error)
        focus_directory = nullcontext()
    with focus_directory as directory:
        if directory is not None:
            child_env[RESTART_FOCUS_PATH_ENV] = str(Path(directory) / "focus.json")
        restart_timestamps: list[float] = []
        handoff_status = options.get("handoff_status")
        while True:
            rotate_native_output_log()
            if _SILENT_CONSOLE_ACTIVE:
                clear_native_console()
            monitor_ctx = DrmHotplugMonitor() if watch_drm_hotplug else nullcontext()
            try:
                with monitor_ctx as hotplug_monitor:
                    result = supervise(
                        command, label, env=child_env, hotplug_monitor=hotplug_monitor, **options
                    )
            except StartupFailed:
                reverted, notice = handle_failed_boot()
                if reverted:
                    LOG.warning("%s failed to start after update; %s", label, notice)
                    _refresh_pythonpath_for_layout(child_env)
                    child_env[AUTO_ROLLBACK_NOTICE_ENV] = notice
                    continue
                raise
            if result not in (DRM_HOTPLUG_RESTART_STATUS, RESTART_EXIT_STATUS, UPDATE_RESTART_STATUS):
                if result not in (0, handoff_status):
                    reverted, notice = handle_failed_boot()
                    if reverted:
                        LOG.warning("%s exited with status %s after update; %s", label, result, notice)
                        _refresh_pythonpath_for_layout(child_env)
                        child_env[AUTO_ROLLBACK_NOTICE_ENV] = notice
                        continue
                return result
            now = time.monotonic()
            restart_timestamps = [t for t in restart_timestamps if now - t <= RESTART_LOOP_WINDOW]
            restart_timestamps.append(now)
            if len(restart_timestamps) > RESTART_LOOP_LIMIT:
                LOG.error(
                    "%s exceeded %s internal restarts within %.0fs; stopping restart loop",
                    label, RESTART_LOOP_LIMIT, RESTART_LOOP_WINDOW,
                )
                return result
            child_env.pop(RETURN_ERROR_ENV, None)
            child_env.pop(RETURN_TILE_ENV, None)
            if result == DRM_HOTPLUG_RESTART_STATUS:
                LOG.info("Resetting DRM outputs before restarting %s", label)
                reset_drm_outputs()
                continue
            if result == UPDATE_RESTART_STATUS:
                LOG.info("Restarting %s after update or rollback", label)
                _refresh_pythonpath_for_layout(child_env)
                continue
            _refresh_pythonpath_for_layout(child_env)
            LOG.info("Restarting %s after a settings change", label)


def restore_lightdm() -> int:
    """Request the normal login service once, with existing administrator delegation."""
    try:
        if subprocess.run(LIGHTDM_STATUS, timeout=5).returncode == 0:
            LOG.warning("LightDM is already active. Use its local login screen; no service restart was requested")
            return 0
        LOG.warning("No usable X11 session. Requesting the LightDM login screen")
        subprocess.run(LIGHTDM_START, check=True, timeout=LIGHTDM_START_TIMEOUT)
        if subprocess.run(LIGHTDM_STATUS, timeout=5).returncode == 0:
            LOG.info("LightDM is active. The supervisor is handing control to the login service")
            return 0
        LOG.error("LightDM did not report an active state after the start request")
    except subprocess.CalledProcessError:
        LOG.error("LightDM start failed. Check service logs and the narrow sudo permission for the recovery command")
    except (OSError, subprocess.TimeoutExpired) as error:
        LOG.error("Could not confirm LightDM recovery: %s", error)
    return 1


def launch_eglfs(command: list[str], *, env=None, handoff_status=None, recovery: X11Recovery | None = None) -> int:
    if recovery is None:
        return supervise_whale(
            command, "Whale on eglfs", env=env, handoff_status=handoff_status, watch_drm_hotplug=True
        )
    for attempt in range(recovery.retries + 1):
        try:
            result = supervise_whale(
                command, "Whale on eglfs", env=env, handoff_status=handoff_status,
                startup_timeout=recovery.timeout, watch_drm_hotplug=True,
            )
        except StartupFailed as error:
            LOG.warning("EGLFS startup attempt %s/%s failed: %s", attempt + 1, recovery.retries + 1, error)
            continue
        if result == 0 or result == handoff_status:
            return result
        LOG.warning("EGLFS attempt %s/%s ended unexpectedly with status %s",
                    attempt + 1, recovery.retries + 1, result)

    fallback_env = dict(os.environ if env is None else env)
    if not fallback_env.get("DISPLAY"):
        LOG.warning("X11 recovery needs DISPLAY from an available session")
    else:
        fallback_env.pop(REQUEST_PATH_ENV, None)
        fallback_env.pop(ACTIONS_ENV, None)
        fallback_env.pop("QT_QPA_EGLFS_INTEGRATION", None)
        fallback_env[X11_RECOVERY_ENV] = "1"
        LOG.warning("Recovering Whale on X11 display %s", fallback_env["DISPLAY"])
        try:
            result = supervise_whale(recovery.command, "Whale on xcb", env=fallback_env, startup_timeout=recovery.timeout)
            if result == 0 or not recovery.recover_lightdm:
                return result
        except StartupFailed as error:
            LOG.error("X11 recovery failed: %s", error)
    return restore_lightdm() if recovery.recover_lightdm else 1


def moonlight_labwc_launch(
    config_dir: Path,
    *,
    ui_scale: float | None = None,
) -> tuple[list[str], dict[str, str]]:
    """Build a standalone labwc session that runs Moonlight natively on Wayland."""
    config_dir = Path(config_dir)
    config_dir.mkdir(parents=True, exist_ok=True)
    (config_dir / "rc.xml").write_text(_MOONLIGHT_LABWC_RC_XML, encoding="utf-8")

    scale = DEFAULT_MOONLIGHT_UI_SCALE if ui_scale is None else max(0.75, min(2.5, float(ui_scale)))
    scale_arg = f"{scale:g}"
    labwc_bin = shutil.which("labwc") or "labwc"
    moonlight_cmd = [
        # Start the session bus after labwc has exported its Wayland display.
        # Portal backends activated on this bus inherit that same display.
        "dbus-run-session", "--", "env", "-u", "LD_LIBRARY_PATH", *MOONLIGHT_COMMAND[:2],
        "--nosocket=x11", "--nosocket=fallback-x11",
        "--env=QT_QPA_PLATFORM=wayland",
        "--env=QT_AUTO_SCREEN_SCALE_FACTOR=0",
        "--env=QT_ENABLE_HIGHDPI_SCALING=0",
        f"--env=QT_SCALE_FACTOR={scale_arg}",
        MOONLIGHT_COMMAND[-1],
    ]
    session_script = config_dir / "session.sh"
    session_script.write_text(
        "\n".join([
            "#!/bin/sh",
            shlex.join(moonlight_cmd),
            "STATUS=$?",
            f"{shlex.quote(labwc_bin)} --exit >/dev/null 2>&1 || true",
            'exit "$STATUS"',
            "",
        ]),
        encoding="utf-8",
    )
    try:
        session_script.chmod(0o755)
    except OSError:
        pass

    labwc_command = [labwc_bin, "-C", str(config_dir), "-s", str(session_script)]
    labwc_env = os.environ.copy()
    for key in ("DISPLAY", "WAYLAND_DISPLAY", "WLR_BACKENDS", "QT_QPA_PLATFORM",
                "QT_QPA_EGLFS_INTEGRATION", *_WHALE_INTERNAL_ENV):
        labwc_env.pop(key, None)
    labwc_env.setdefault("LIBSEAT_BACKEND", "logind")
    return labwc_command, labwc_env


def supervise_session(command, label, **options) -> int:
    with session_descendants(STOP_TIMEOUT):
        return supervise(command, label, **options)


def run_moonlight(ui_scale: float | None = None) -> int:
    with tempfile.TemporaryDirectory(prefix="whale-moonlight-labwc-") as directory:
        command, env = moonlight_labwc_launch(Path(directory), ui_scale=ui_scale)
        return supervise_session(command, "Moonlight on labwc", env=env)


def _read_kiosk_overlay_controls() -> bool:
    """Read kiosk/overlay_controls from QSettings INI (default True)."""
    config_root = Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    ini_path = config_root / "MediaCenter" / "MediaCenterUI.conf"
    if not ini_path.is_file():
        return True
    parser = configparser.RawConfigParser()
    try:
        parser.read(ini_path, encoding="utf-8")
    except (OSError, configparser.Error):
        return True
    if parser.has_option("kiosk", "overlay_controls"):
        raw = parser.get("kiosk", "overlay_controls").strip().lower()
        return raw not in ("0", "false", "no", "off")
    return True


def _read_keyboard_close_on_accept() -> bool:
    """Read keyboard/close_on_accept from QSettings INI (default False)."""
    config_root = Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    ini_path = config_root / "MediaCenter" / "MediaCenterUI.conf"
    if not ini_path.is_file():
        return False
    parser = configparser.RawConfigParser()
    try:
        parser.read(ini_path, encoding="utf-8")
    except (OSError, configparser.Error):
        return False
    if parser.has_option("keyboard", "close_on_accept"):
        raw = parser.get("keyboard", "close_on_accept").strip().lower()
        return raw in ("1", "true", "yes", "on")
    return False


def run_web_kiosk(url: str, *, title: str = "Web", accent: str = "#88a9ff") -> int:
    overlay_controls = _read_kiosk_overlay_controls()
    keyboard_close_on_accept = _read_keyboard_close_on_accept()
    command, env = wpe_kiosk_launch(
        url, title=title, accent=accent, use_labwc=True, nested=False,
        overlay_controls=overlay_controls,
        keyboard_close_on_accept=keyboard_close_on_accept,
        controller_policy=controller_policy(os.environ),
    )
    return supervise_session(command, "WPE/Cog on labwc", env=env)


def run_action(actions, action: str, *, url: str | None = None, title: str = "Web", accent: str = "#88a9ff") -> int:
    try:
        if action == "web":
            return actions[action](url, title=title, accent=accent)
        return actions[action]()
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        LOG.error("Unable to start %s: %s", action, error)
        return 1


def run_session_handoffs(whale_command: list[str], platform: str, actions, recovery=None, *, env=None) -> int:
    with tempfile.TemporaryDirectory(prefix="whale-handoff-") as directory:
        request = Path(directory) / "session.json"
        whale_env = dict(os.environ if env is None else env)
        whale_env.update({REQUEST_PATH_ENV: str(request), ACTIONS_ENV: ",".join(actions)})
        whale_env.pop(RETURN_TILE_ENV, None)
        whale_env.pop(RETURN_ERROR_ENV, None)
        returning_from_failsafe = False
        invalid_handoff = False
        while True:
            if returning_from_failsafe:
                try:
                    result = supervise_whale(
                        whale_command, f"Whale on {platform}", env=whale_env,
                        handoff_status=HANDOFF_EXIT_STATUS,
                        startup_timeout=recovery.timeout if recovery else 15,
                        watch_drm_hotplug=(platform == "eglfs"),
                    )
                except StartupFailed as error:
                    LOG.warning("Original mode could not display Whale: %s", error)
                    result = 1
                if result not in (0, HANDOFF_EXIT_STATUS):
                    LOG.warning("Original mode failed. Reopening X11-Fallback")
                    result = run_action(actions, "failsafe")
                    if result == RETURN_FROM_FAILSAFE_STATUS:
                        continue
                    if result and recovery and recovery.recover_lightdm:
                        return restore_lightdm()
                    return result
                returning_from_failsafe = False
            elif platform == "eglfs":
                result = launch_eglfs(whale_command, env=whale_env, handoff_status=HANDOFF_EXIT_STATUS,
                                      recovery=recovery)
            else:
                result = supervise_whale(whale_command, "Whale on xcb", env=whale_env,
                                   handoff_status=HANDOFF_EXIT_STATUS)
            if result != HANDOFF_EXIT_STATUS:
                return result
            try:
                payload = json.loads(request.read_text(encoding="utf-8"))
                request.unlink()
                if not isinstance(payload, dict):
                    raise ValueError("Invalid request")
                action, tile_id = payload.get("action"), payload.get("tile_id")
                if not isinstance(action, str) or action not in actions:
                    raise ValueError("Unavailable action")
                if not isinstance(tile_id, str) or not tile_id:
                    raise ValueError("Missing tile ID")
                url = None
                title = "Web"
                accent = "#88a9ff"
                if action == "web":
                    url = extract_kiosk_url(payload.get("url"))
                    if not url:
                        raise ValueError("Missing or invalid web kiosk URL")
                    if isinstance(payload.get("title"), str) and payload["title"].strip():
                        title = payload["title"].strip()
                    if isinstance(payload.get("accent"), str) and payload["accent"].strip():
                        accent = payload["accent"].strip()
            except (OSError, ValueError) as error:
                LOG.error("Invalid session handoff: %s", error)
                if invalid_handoff:
                    return 1
                invalid_handoff = True
                whale_env.pop(RETURN_TILE_ENV, None)
                whale_env[RETURN_ERROR_ENV] = "invalid-handoff"
                continue
            invalid_handoff = False
            if _SILENT_CONSOLE_ACTIVE:
                clear_native_console()
            result = run_action(actions, action, url=url, title=title, accent=accent)
            rotate_native_output_log()
            if _SILENT_CONSOLE_ACTIVE:
                clear_native_console()
            if action == "failsafe" and result == RETURN_FROM_FAILSAFE_STATUS:
                LOG.info("Returning from X11 failsafe to Whale on %s", platform)
                whale_env.pop(RETURN_ERROR_ENV, None)
                whale_env.pop(RETURN_TILE_ENV, None)
                returning_from_failsafe = True
                continue
            if result:
                LOG.warning("Returning to Whale after %s exit status %s", action, result)
                whale_env[RETURN_ERROR_ENV] = action
            else:
                whale_env.pop(RETURN_ERROR_ENV, None)
                if action == "failsafe":
                    return 0
            whale_env[RETURN_TILE_ENV] = tile_id


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", choices=("xcb", "eglfs"), default="xcb")
    parser.add_argument("--config", help="Path to Whale's TOML configuration")
    parser.add_argument("--prepare-tty3", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--moonlight-labwc", "--moonlight-cage", dest="moonlight_labwc", action="store_true",
                        help="Enable the Moonlight handoff on labwc from EGLFS")
    parser.add_argument("--web-kiosk", "--web-kiosk-cage", dest="web_kiosk", action="store_true",
                        help="Enable the WPE/Cog web kiosk handoff on labwc from EGLFS")
    xfce_options = parser.add_mutually_exclusive_group()
    xfce_options.add_argument("--xfce-on-demand", action="store_true", help="Enable the XFCE desktop from a local EGLFS session")
    xfce_options.add_argument("--xfce-nested", action="store_true", help="Test the XFCE handoff in Xephyr inside an existing X11 session")
    parser.add_argument("--fallback-x11", action="store_true", help="Recover from EGLFS startup failure using the inherited X11 display")
    parser.add_argument("--recover-lightdm", action="store_true", help="Start LightDM if X11 recovery is unavailable, using existing sudo permission")
    parser.add_argument("--eglfs-retries", type=int, default=1, help="EGLFS retries before X11 recovery (0–3)")
    parser.add_argument("--startup-timeout", type=int, default=15, help="Seconds to wait for each window during recovery (1–120)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")

    if args.platform == "xcb" and not os.environ.get("DISPLAY"):
        LOG.error("X11 requires DISPLAY from an active graphical session")
        return 2
    if args.prepare_tty3 and (args.platform != "eglfs" or os.environ.get("XDG_VTNR") != "3"):
        parser.error("--prepare-tty3 requires native EGLFS on tty3")
    if args.fallback_x11 and args.platform != "eglfs":
        parser.error("--fallback-x11 requires --platform eglfs")
    if args.recover_lightdm and not args.fallback_x11:
        parser.error("--recover-lightdm requires --fallback-x11")
    if not 0 <= args.eglfs_retries <= 3 or not 1 <= args.startup_timeout <= 120:
        parser.error("Use 0–3 EGLFS retries and a startup timeout of 1–120 seconds")
    base_command = [sys.executable, "-m", "media_center"]
    if args.config is not None:
        base_command.extend(["--config", args.config])
    command = [*base_command, "--platform", args.platform]
    x11_command = [*base_command, "--platform", "xcb"]
    recovery = None
    if args.fallback_x11:
        recovery = X11Recovery(x11_command, args.eglfs_retries,
                               args.startup_timeout, recover_lightdm=args.recover_lightdm)
    actions = {}
    try:
        if args.moonlight_labwc:
            if args.platform != "eglfs":
                parser.error("--moonlight-labwc requires --platform eglfs")
            for executable in ("labwc", "flatpak"):
                if shutil.which(executable) is None:
                    parser.error(f"--moonlight-labwc requires {executable} in PATH")
            moonlight_scale = moonlight_ui_scale(load_config(args.config))
            actions["moonlight"] = lambda: run_moonlight(moonlight_scale)
        if args.web_kiosk:
            if args.platform != "eglfs":
                parser.error("--web-kiosk requires --platform eglfs")
            for executable in ("labwc", "cog"):
                if shutil.which(executable) is None:
                    parser.error(f"--web-kiosk requires {executable} in PATH")
            actions["web"] = run_web_kiosk
        if args.xfce_on_demand or args.xfce_nested:
            expected_platform = "xcb" if args.xfce_nested else "eglfs"
            if args.platform != expected_platform:
                parser.error(f"This XFCE mode requires --platform {expected_platform}")
            try:
                xfce = XfceSession(nested=args.xfce_nested)
            except ValueError as error:
                parser.error(str(error))
            actions["xfce"] = lambda: xfce.run(supervise_session)
            actions["volumes"] = lambda: xfce.run(supervise_session, volumes=True)
            actions["failsafe"] = lambda: xfce.run(supervise_session, failsafe=x11_command)
        elif recovery and os.environ.get("DISPLAY"):
            actions["failsafe"] = lambda: supervise_whale(
                x11_command, "Whale X11 failsafe", env=os.environ | {X11_FAILSAFE_ENV: "1"},
                handoff_status=RETURN_FROM_FAILSAFE_STATUS,
            )
        output = physical_output_lock() if args.platform == "eglfs" else nullcontext()
        log_redirect = native_output_log() if args.prepare_tty3 else nullcontext()
        keyboard = native_keyboard_mode() if args.prepare_tty3 else nullcontext()
        silent = silent_boot_console() if args.prepare_tty3 else nullcontext()
        with output, log_redirect, keyboard, silent:
            if actions:
                env = os.environ | {CONTROLLER_POLICY_ENV: "disabled"} if args.xfce_nested else None
                return run_session_handoffs(command, args.platform, actions, recovery, env=env)
            if args.platform == "eglfs":
                return launch_eglfs(command, recovery=recovery)
            return supervise_whale(command, f"Whale on {args.platform}")
    except PhysicalOutputBusy as error:
        LOG.error("%s", error)
        return PHYSICAL_OUTPUT_BUSY_STATUS
    except ShutdownRequested as shutdown:
        return 128 + shutdown.signum
    except subprocess.CalledProcessError as error:
        LOG.error("Unable to set the tty3 keyboard mode: %s", error)
        return 1
    except SessionCleanupFailed as error:
        LOG.error("External session cleanup failed: %s", error)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
