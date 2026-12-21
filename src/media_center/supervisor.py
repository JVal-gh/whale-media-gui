"""Run one Whale instance in the current graphical session."""

import argparse
import logging
import os
import signal
import subprocess
import sys


LOG = logging.getLogger("whale-supervisor")
STOP_TIMEOUT = 5


class ShutdownRequested(Exception):
    def __init__(self, signum: int):
        self.signum = signum


def supervise(command: list[str], platform: str) -> int:
    LOG.info("Starting Whale on %s", platform)
    try:
        child = subprocess.Popen(command)
    except OSError as error:
        LOG.error("Unable to start Whale: %s", error)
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
        LOG.info("Stopping Whale after %s", signal.Signals(shutdown.signum).name)
        child.terminate()
        try:
            child.wait(timeout=STOP_TIMEOUT)
        except subprocess.TimeoutExpired:
            LOG.warning("Whale did not stop in %s seconds; killing PID %s", STOP_TIMEOUT, child.pid)
            child.kill()
            child.wait()
        return 128 + shutdown.signum
    finally:
        for signum, handler in previous.items():
            signal.signal(signum, handler)

    if result == 0:
        LOG.info("Whale exited normally")
        return 0
    if result < 0:
        LOG.error("Whale was terminated by signal %s", -result)
        return 128 - result
    LOG.error("Whale exited with status %s", result)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", choices=("xcb", "eglfs"), default="xcb")
    parser.add_argument("--config", help="Path to Whale's TOML configuration")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")

    if args.platform == "xcb" and not os.environ.get("DISPLAY"):
        LOG.error("X11 requires DISPLAY from an active graphical session")
        return 2
    command = [sys.executable, "-m", "media_center", "--platform", args.platform]
    if args.config is not None:
        command.extend(["--config", args.config])
    return supervise(command, args.platform)


if __name__ == "__main__":
    raise SystemExit(main())
