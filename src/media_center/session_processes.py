"""Reap processes left by an ending XFCE or labwc session on Linux."""

from contextlib import contextmanager
import ctypes
import os
from pathlib import Path
import signal
import time


PR_SET_CHILD_SUBREAPER = 36
PR_GET_CHILD_SUBREAPER = 37


class SessionCleanupFailed(Exception):
    """The supervisor must stop because the previous session still has children."""


@contextmanager
def session_descendants(timeout: float):
    # Subreaping keeps descendants attributable to this session even if they
    # create a new process group. The VT and foreground group stay intact.
    libc = ctypes.CDLL(None, use_errno=True)
    old = ctypes.c_int()
    if libc.prctl(PR_GET_CHILD_SUBREAPER, ctypes.byref(old), 0, 0, 0) != 0:
        raise SessionCleanupFailed("Cannot inspect the child subreaper state")
    children_path = Path(f"/proc/self/task/{os.getpid()}/children")
    try:
        baseline = set(children_path.read_text().split())
    except OSError as error:
        raise SessionCleanupFailed("Cannot inspect the supervisor's children") from error
    if libc.prctl(PR_SET_CHILD_SUBREAPER, 1, 0, 0, 0) != 0:
        raise SessionCleanupFailed("Cannot enable the child subreaper")
    try:
        try:
            yield
        finally:
            try:
                reap_session_children(children_path, baseline, timeout)
            except OSError as error:
                raise SessionCleanupFailed("Cannot reap the external session") from error
    finally:
        if libc.prctl(PR_SET_CHILD_SUBREAPER, old.value, 0, 0, 0) != 0:
            raise SessionCleanupFailed("Cannot restore the child subreaper state")


def reap_session_children(children_path: Path, baseline: set[str], timeout: float) -> None:
    # The direct child has exited. Live orphaned descendants are now
    # children of this supervisor. Earlier children are outside this run.
    for signum in (signal.SIGTERM, signal.SIGKILL):
        deadline = time.monotonic() + timeout
        signaled = set()
        while True:
            children = set(children_path.read_text().split()) - baseline
            if not children:
                return
            for value in children:
                pid = int(value)
                try:
                    reaped, _ = os.waitpid(pid, os.WNOHANG)
                    if reaped:
                        signaled.discard(pid)
                    elif pid not in signaled:
                        os.kill(pid, signum)
                        signaled.add(pid)
                except (ChildProcessError, ProcessLookupError):
                    continue
            if time.monotonic() >= deadline:
                break
            time.sleep(.025)
    raise SessionCleanupFailed("Processes remain after shutting down the external session")
