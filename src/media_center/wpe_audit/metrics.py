"""Process-tree resource sampler (RSS, PSS, CPU %) and clean return verification."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import os
from pathlib import Path
import signal
import subprocess
import time
from typing import Iterable


@dataclass(frozen=True)
class MetricSample:
    elapsed_s: float
    process_count: int
    rss_mib: float
    pss_mib: float | None
    cpu_percent: float


@dataclass(frozen=True)
class RunMetrics:
    sample_count: int
    duration_s: float
    peak_process_count: int
    avg_rss_mib: float
    peak_rss_mib: float
    avg_pss_mib: float | None
    peak_pss_mib: float | None
    avg_cpu_percent: float
    peak_cpu_percent: float
    first_telemetry_s: float | None = None
    return_cleanup_s: float | None = None
    leftover_pids: list[int] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def parse_status_rss_kib(text: str) -> int:
    """Parse VmRSS (in KiB) from /proc/<pid>/status."""
    for line in text.splitlines():
        if line.startswith("VmRSS:"):
            parts = line.split()
            if len(parts) >= 2:
                try:
                    return int(parts[1])
                except ValueError:
                    return 0
    return 0


def parse_smaps_rollup_pss_kib(text: str) -> int | None:
    """Parse Pss (in KiB) from /proc/<pid>/smaps_rollup."""
    for line in text.splitlines():
        if line.startswith("Pss:"):
            parts = line.split()
            if len(parts) >= 2:
                try:
                    return int(parts[1])
                except ValueError:
                    return None
    return None


def parse_stat_cpu_ticks(text: str) -> int | None:
    """Parse utime + stime clock ticks from /proc/<pid>/stat."""
    rparen = text.rfind(")")
    if rparen == -1:
        return None
    fields = text[rparen + 2 :].split()
    # After comm: state(0), ppid(1), ..., utime(11), stime(12)
    if len(fields) <= 12:
        return None
    try:
        return int(fields[11]) + int(fields[12])
    except ValueError:
        return None


def parse_stat_ppid(text: str) -> int | None:
    rparen = text.rfind(")")
    if rparen == -1:
        return None
    fields = text[rparen + 2 :].split()
    if len(fields) <= 1:
        return None
    try:
        return int(fields[1])
    except ValueError:
        return None


def collect_descendant_pids(root_pid: int, proc_root: Path = Path("/proc")) -> list[int]:
    """Return root_pid and all live descendant PIDs from /proc."""
    if not (proc_root / str(root_pid)).is_dir():
        return []

    children_map: dict[int, list[int]] = {}
    used_task_children = False

    def read_task_children(pid: int) -> list[int]:
        nonlocal used_task_children
        found: list[int] = []
        task_dir = proc_root / str(pid) / "task"
        if not task_dir.is_dir():
            return found
        for tid_dir in task_dir.iterdir():
            child_file = tid_dir / "children"
            if not child_file.is_file():
                continue
            used_task_children = True
            try:
                raw = child_file.read_text(encoding="utf-8", errors="replace").split()
            except OSError:
                continue
            for token in raw:
                if token.isdigit():
                    found.append(int(token))
        return found

    visited: set[int] = set()
    queue: list[int] = [root_pid]
    while queue:
        current = queue.pop(0)
        if current in visited:
            continue
        if not (proc_root / str(current)).is_dir():
            continue
        visited.add(current)
        for child in read_task_children(current):
            if child not in visited:
                queue.append(child)

    if not used_task_children:
        # Fallback for kernels without CONFIG_PROC_CHILDREN
        for entry in proc_root.iterdir():
            if not entry.name.isdigit():
                continue
            pid = int(entry.name)
            try:
                stat_text = (entry / "stat").read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            ppid = parse_stat_ppid(stat_text)
            if ppid is not None:
                children_map.setdefault(ppid, []).append(pid)
        queue = [root_pid]
        while queue:
            current = queue.pop(0)
            for child in children_map.get(current, ()):
                if child not in visited:
                    visited.add(child)
                    queue.append(child)

    return sorted(visited)


class ProcessTreeSampler:
    """Samples RSS, PSS and CPU % across a root PID and all its descendants."""

    def __init__(
        self,
        root_pid: int,
        *,
        proc_root: Path = Path("/proc"),
        clock_ticks_per_sec: float | None = None,
    ):
        self.root_pid = root_pid
        self.proc_root = proc_root
        if clock_ticks_per_sec is not None:
            self._clk_tck = clock_ticks_per_sec
        else:
            try:
                self._clk_tck = float(os.sysconf("SC_CLK_TCK"))
            except (AttributeError, ValueError, OSError):
                self._clk_tck = 100.0
        self._start_time = time.monotonic()
        self._prev_time: float | None = None
        self._prev_ticks: dict[int, int] = {}

    def sample(self, now: float | None = None) -> MetricSample:
        ts = time.monotonic() if now is None else now
        pids = collect_descendant_pids(self.root_pid, proc_root=self.proc_root)
        total_rss_kib = 0
        total_pss_kib = 0
        pss_readings = 0
        current_ticks: dict[int, int] = {}

        for pid in pids:
            pdir = self.proc_root / str(pid)
            try:
                status_text = (pdir / "status").read_text(encoding="utf-8", errors="replace")
                total_rss_kib += parse_status_rss_kib(status_text)
            except OSError:
                continue
            try:
                smaps_text = (pdir / "smaps_rollup").read_text(encoding="utf-8", errors="replace")
                pss = parse_smaps_rollup_pss_kib(smaps_text)
                if pss is not None:
                    total_pss_kib += pss
                    pss_readings += 1
            except OSError:
                pass
            try:
                stat_text = (pdir / "stat").read_text(encoding="utf-8", errors="replace")
                ticks = parse_stat_cpu_ticks(stat_text)
                if ticks is not None:
                    current_ticks[pid] = ticks
            except OSError:
                pass

        cpu_percent = 0.0
        if self._prev_time is not None and ts > self._prev_time:
            dt = ts - self._prev_time
            delta_ticks = 0
            for pid, ticks in current_ticks.items():
                prev = self._prev_ticks.get(pid)
                if prev is not None and ticks >= prev:
                    delta_ticks += ticks - prev
            cpu_percent = (delta_ticks / self._clk_tck) / dt * 100.0

        self._prev_time = ts
        self._prev_ticks = current_ticks

        return MetricSample(
            elapsed_s=round(max(0.0, ts - self._start_time), 3),
            process_count=len(pids),
            rss_mib=round(total_rss_kib / 1024.0, 2),
            pss_mib=round(total_pss_kib / 1024.0, 2) if pss_readings > 0 else None,
            cpu_percent=round(cpu_percent, 2),
        )


def summarise_samples(
    samples: Iterable[MetricSample],
    *,
    duration_s: float,
    first_telemetry_s: float | None = None,
    return_cleanup_s: float | None = None,
    leftover_pids: list[int] | None = None,
) -> RunMetrics:
    items = list(samples)
    if not items:
        return RunMetrics(
            sample_count=0,
            duration_s=round(duration_s, 3),
            peak_process_count=0,
            avg_rss_mib=0.0,
            peak_rss_mib=0.0,
            avg_pss_mib=None,
            peak_pss_mib=None,
            avg_cpu_percent=0.0,
            peak_cpu_percent=0.0,
            first_telemetry_s=first_telemetry_s,
            return_cleanup_s=return_cleanup_s,
            leftover_pids=list(leftover_pids or []),
        )

    rss_vals = [s.rss_mib for s in items]
    pss_vals = [s.pss_mib for s in items if s.pss_mib is not None]
    # Skip first sample CPU% (always 0.0) when more than one sample exists.
    cpu_vals = [s.cpu_percent for s in (items[1:] if len(items) > 1 else items)]

    return RunMetrics(
        sample_count=len(items),
        duration_s=round(duration_s, 3),
        peak_process_count=max(s.process_count for s in items),
        avg_rss_mib=round(sum(rss_vals) / len(rss_vals), 2),
        peak_rss_mib=round(max(rss_vals), 2),
        avg_pss_mib=round(sum(pss_vals) / len(pss_vals), 2) if pss_vals else None,
        peak_pss_mib=round(max(pss_vals), 2) if pss_vals else None,
        avg_cpu_percent=round(sum(cpu_vals) / len(cpu_vals), 2),
        peak_cpu_percent=round(max(cpu_vals), 2),
        first_telemetry_s=round(first_telemetry_s, 3) if first_telemetry_s is not None else None,
        return_cleanup_s=round(return_cleanup_s, 3) if return_cleanup_s is not None else None,
        leftover_pids=list(leftover_pids or []),
    )


def terminate_process_tree(
    process: subprocess.Popen,
    *,
    timeout: float = 5.0,
    proc_root: Path = Path("/proc"),
) -> tuple[float, list[int]]:
    """Gracefully terminate a spawned browser session and verify no descendants remain."""
    start = time.monotonic()
    if process.poll() is None:
        try:
            if hasattr(os, "killpg"):
                os.killpg(process.pid, signal.SIGTERM)
            else:
                process.terminate()
        except ProcessLookupError:
            pass
        except PermissionError:
            process.terminate()
        try:
            process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            try:
                if hasattr(os, "killpg"):
                    os.killpg(process.pid, signal.SIGKILL)
                else:
                    process.kill()
            except ProcessLookupError:
                pass
            except PermissionError:
                process.kill()
            try:
                process.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                pass

    # Brief settle window to allow kernel reaping of descendant processes.
    deadline = time.monotonic() + 1.0
    leftovers = collect_descendant_pids(process.pid, proc_root=proc_root)
    while leftovers and time.monotonic() < deadline:
        time.sleep(0.05)
        leftovers = collect_descendant_pids(process.pid, proc_root=proc_root)

    return round(time.monotonic() - start, 3), leftovers
