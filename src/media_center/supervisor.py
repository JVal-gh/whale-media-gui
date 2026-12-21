"""Run one Whale instance in the current graphical session."""

import argparse
import json
import logging
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile

from .handoff import MOONLIGHT_COMMAND, MOONLIGHT_EXIT_STATUS, REQUEST_PATH_ENV, RETURN_ERROR_ENV, RETURN_TILE_ENV


LOG = logging.getLogger("whale-supervisor")
STOP_TIMEOUT = 5


class ShutdownRequested(Exception):
    def __init__(self, signum: int):
        self.signum = signum


def supervise(command: list[str], label: str, *, env=None, handoff_status=None) -> int:
    LOG.info("Starting %s", label)
    try:
        child = subprocess.Popen(command, env=env)
    except OSError as error:
        LOG.error("Unable to start %s: %s", label, error)
        return 1

    def request_shutdown(signum, _frame):
        raise ShutdownRequested(signum)

    watched = (signal.SIGINT, signal.SIGTERM)
    previous = {signum: signal.signal(signum, request_shutdown) for signum in watched}
    try:
        result = child.wait()
    except ShutdownRequested as shutdown:
        for signum in watched:
            signal.signal(signum, signal.SIG_IGN)
        LOG.info("Stopping %s after %s", label, signal.Signals(shutdown.signum).name)
        child.terminate()
        try:
            child.wait(timeout=STOP_TIMEOUT)
        except subprocess.TimeoutExpired:
            LOG.warning("%s did not stop in %s seconds; killing PID %s", label, STOP_TIMEOUT, child.pid)
            child.kill()
            child.wait()
        raise
    finally:
        for signum, handler in previous.items():
            signal.signal(signum, handler)

    if result == 0:
        LOG.info("%s exited normally", label)
        return 0
    if result == handoff_status:
        LOG.info("%s requested a Moonlight handoff", label)
        return result
    if result < 0:
        LOG.error("%s was terminated by signal %s", label, -result)
        return 128 - result
    LOG.error("%s exited with status %s", label, result)
    return result


def moonlight_cage_launch() -> tuple[list[str], dict[str, str]]:
    cage_command = [
        "cage", "--", "env", "-u", "LD_LIBRARY_PATH", *MOONLIGHT_COMMAND[:2],
        "--nosocket=x11", "--nosocket=fallback-x11", "--env=QT_QPA_PLATFORM=wayland",
        MOONLIGHT_COMMAND[-1],
    ]
    cage_env = os.environ.copy()
    for key in ("DISPLAY", "WAYLAND_DISPLAY", "WLR_BACKENDS", "QT_QPA_PLATFORM",
                "QT_QPA_EGLFS_INTEGRATION", REQUEST_PATH_ENV, RETURN_ERROR_ENV, RETURN_TILE_ENV):
        cage_env.pop(key, None)
    cage_env.setdefault("LIBSEAT_BACKEND", "logind")
    return cage_command, cage_env


def run_moonlight_session(whale_command: list[str]) -> int:
    cage_command, cage_env = moonlight_cage_launch()
    with tempfile.TemporaryDirectory(prefix="whale-handoff-") as directory:
        request = Path(directory) / "moonlight.json"
        whale_env = os.environ | {REQUEST_PATH_ENV: str(request)}
        whale_env.pop(RETURN_TILE_ENV, None)
        whale_env.pop(RETURN_ERROR_ENV, None)
        while True:
            result = supervise(whale_command, "Whale on eglfs", env=whale_env,
                               handoff_status=MOONLIGHT_EXIT_STATUS)
            if result != MOONLIGHT_EXIT_STATUS:
                return result
            try:
                tile_id = json.loads(request.read_text(encoding="utf-8"))
                if not isinstance(tile_id, str) or not tile_id:
                    raise ValueError("Missing tile ID")
                request.unlink()
            except (OSError, ValueError) as error:
                LOG.error("Invalid Moonlight handoff: %s", error)
                return 1
            result = supervise(cage_command, "Moonlight on Cage", env=cage_env)
            if result:
                LOG.warning("Returning to Whale after Moonlight exit status %s", result)
                whale_env[RETURN_ERROR_ENV] = "1"
            else:
                whale_env.pop(RETURN_ERROR_ENV, None)
            whale_env[RETURN_TILE_ENV] = tile_id


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", choices=("xcb", "eglfs"), default="xcb")
    parser.add_argument("--config", help="Path to Whale's TOML configuration")
    parser.add_argument("--moonlight-cage", action="store_true", help="Enable the experimental Moonlight handoff from EGLFS")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")

    if args.platform == "xcb" and not os.environ.get("DISPLAY"):
        LOG.error("X11 requires DISPLAY from an active graphical session")
        return 2
    command = [sys.executable, "-m", "media_center", "--platform", args.platform]
    if args.config is not None:
        command.extend(["--config", args.config])
    try:
        if args.moonlight_cage:
            if args.platform != "eglfs":
                parser.error("--moonlight-cage requires --platform eglfs")
            for executable in ("cage", "flatpak"):
                if shutil.which(executable) is None:
                    parser.error(f"--moonlight-cage requires {executable} in PATH")
            return run_moonlight_session(command)
        return supervise(command, f"Whale on {args.platform}")
    except ShutdownRequested as shutdown:
        return 128 + shutdown.signum


if __name__ == "__main__":
    raise SystemExit(main())
