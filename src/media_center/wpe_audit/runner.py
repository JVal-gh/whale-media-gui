"""Audit runner comparing WPE/Cog (+Cage) against Firefox kiosk in isolation."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import datetime as dt
import json
from pathlib import Path
import subprocess
import time
from typing import Any

from .harness import AuditHarnessServer
from .metrics import MetricSample, ProcessTreeSampler, RunMetrics, summarise_samples, terminate_process_tree
from .profiles import AuditProfilePaths, build_cog_command, build_firefox_command, prepare_profile_paths


@dataclass(frozen=True)
class BrowserAuditResult:
    browser: str
    url: str
    command: list[str]
    use_cage: bool
    exit_code: int | None
    metrics: RunMetrics
    telemetry: dict[str, Any] | None = None
    error: str | None = None
    samples: list[MetricSample] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "browser": self.browser,
            "url": self.url,
            "command": self.command,
            "use_cage": self.use_cage,
            "exit_code": self.exit_code,
            "metrics": self.metrics.to_dict(),
            "telemetry": self.telemetry,
            "error": self.error,
            "samples": [asdict(s) for s in self.samples],
        }


def run_single_audit(
    browser: str,
    url: str,
    *,
    profiles: AuditProfilePaths,
    duration_s: float = 15.0,
    sample_interval_s: float = 0.5,
    use_cage: bool | None = None,
    nested: bool = False,
    headless: bool = False,
    cog_platform: str = "wl",
    interactive: bool = False,
    harness: AuditHarnessServer | None = None,
    extra_args: list[str] | None = None,
) -> BrowserAuditResult:
    """Launch Cog or Firefox in isolation, sample resources and verify clean return."""
    if browser not in ("cog", "firefox"):
        raise ValueError(f"Navegador no soportado: {browser}")

    effective_cage = (browser == "cog") if use_cage is None else use_cage
    if browser == "cog":
        command, env = build_cog_command(
            url,
            profiles=profiles,
            platform=cog_platform,
            use_cage=effective_cage,
            nested=nested,
            headless=headless,
            extra_args=extra_args,
        )
    else:
        command, env = build_firefox_command(
            url,
            profiles=profiles,
            use_cage=effective_cage,
            nested=nested,
            extra_args=extra_args,
        )

    if harness is not None:
        harness.clear_reports()

    start_ts = time.monotonic()
    try:
        process = subprocess.Popen(
            command,
            env=env,
            start_new_session=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        )
    except OSError as exc:
        empty = summarise_samples([], duration_s=0.0)
        return BrowserAuditResult(
            browser=browser,
            url=url,
            command=command,
            use_cage=effective_cage,
            exit_code=None,
            metrics=empty,
            error=f"No se pudo lanzar {browser}: {exc}",
        )

    sampler = ProcessTreeSampler(process.pid)
    samples: list[MetricSample] = []

    try:
        while True:
            samples.append(sampler.sample())
            if process.poll() is not None:
                break
            elapsed = time.monotonic() - start_ts
            if not interactive and elapsed >= duration_s:
                break
            time.sleep(sample_interval_s)
    except KeyboardInterrupt:
        pass

    return_cleanup_s, leftovers = terminate_process_tree(process)
    total_duration = time.monotonic() - start_ts

    stderr_tail = ""
    if process.stderr is not None:
        try:
            stderr_tail = process.stderr.read().strip()
        except OSError:
            stderr_tail = ""
        finally:
            process.stderr.close()

    telemetry = harness.latest_report() if harness is not None else None
    first_telemetry_s = None
    if harness is not None and harness.first_report_time is not None:
        first_telemetry_s = max(0.0, harness.first_report_time - start_ts)

    metrics = summarise_samples(
        samples,
        duration_s=total_duration,
        first_telemetry_s=first_telemetry_s,
        return_cleanup_s=return_cleanup_s,
        leftover_pids=leftovers,
    )

    error = None
    if process.returncode not in (0, None, -15) and not samples:
        error = stderr_tail or f"Proceso terminó con código {process.returncode}"

    return BrowserAuditResult(
        browser=browser,
        url=url,
        command=command,
        use_cage=effective_cage,
        exit_code=process.returncode,
        metrics=metrics,
        telemetry=telemetry,
        error=error,
        samples=samples,
    )


def run_cookie_persistence_check(
    browser: str,
    *,
    profiles: AuditProfilePaths,
    run_duration_s: float = 6.0,
    use_cage: bool | None = None,
    nested: bool = False,
    headless: bool = False,
    cog_platform: str = "wl",
) -> dict[str, Any]:
    """Run two consecutive launches against the local harness to verify cookies/localStorage."""
    with AuditHarnessServer() as harness:
        first = run_single_audit(
            browser,
            harness.url,
            profiles=profiles,
            duration_s=run_duration_s,
            use_cage=use_cage,
            nested=nested,
            headless=headless,
            cog_platform=cog_platform,
            harness=harness,
        )
        second = run_single_audit(
            browser,
            harness.url,
            profiles=profiles,
            duration_s=run_duration_s,
            use_cage=use_cage,
            nested=nested,
            headless=headless,
            cog_platform=cog_platform,
            harness=harness,
        )

    storage2 = (second.telemetry or {}).get("storage", {})
    return {
        "browser": browser,
        "cookie_persisted": bool(storage2.get("cookiePersistedFromPreviousRun", False)),
        "local_storage_persisted": bool(storage2.get("localStoragePersistedFromPreviousRun", False)),
        "first_run": first.to_dict(),
        "second_run": second.to_dict(),
    }


def format_comparison_markdown(cog_result: BrowserAuditResult, firefox_result: BrowserAuditResult) -> str:
    """Format a Markdown side-by-side comparison table for WPE/Cog vs Firefox."""

    def fmt(val: Any, suffix: str = "") -> str:
        if val is None:
            return "—"
        return f"{val}{suffix}"

    def fps_of(res: BrowserAuditResult) -> str:
        fps = (res.telemetry or {}).get("fps") if res.telemetry else None
        if not isinstance(fps, dict):
            return "—"
        return f"{fps.get('avgFps', '—')} FPS (p95 {fps.get('p95FrameMs', '—')} ms)"

    def webgl_of(res: BrowserAuditResult) -> str:
        gl = (res.telemetry or {}).get("webgl") if res.telemetry else None
        if not isinstance(gl, dict) or not gl.get("supported"):
            return "No / sin telemetría"
        return str(gl.get("renderer") or "WebGL OK")

    def storage_of(res: BrowserAuditResult) -> str:
        st = (res.telemetry or {}).get("storage") if res.telemetry else None
        if not isinstance(st, dict):
            return "—"
        return f"cookie={st.get('currentCookieVisits', 0)}, localStorage={st.get('currentLocalStorageVisits', '—')}"

    cm = cog_result.metrics
    fm = firefox_result.metrics
    lines = [
        "# Comparativa WPE/Cog frente a Firefox",
        "",
        f"- **URL evaluada**: `{cog_result.url}`",
        f"- **Fecha**: {dt.datetime.now().isoformat(timespec='seconds')}",
        "",
        "| Métrica | WPE/Cog | Firefox |",
        "|---|---|---|",
        f"| Cage activo | {'Sí' if cog_result.use_cage else 'No'} | {'Sí' if firefox_result.use_cage else 'No'} |",
        f"| RSS medio / pico | {cm.avg_rss_mib} / {cm.peak_rss_mib} MiB | {fm.avg_rss_mib} / {fm.peak_rss_mib} MiB |",
        f"| PSS medio / pico | {fmt(cm.avg_pss_mib)} / {fmt(cm.peak_pss_mib, ' MiB')} | {fmt(fm.avg_pss_mib)} / {fmt(fm.peak_pss_mib, ' MiB')} |",
        f"| CPU media / pico | {cm.avg_cpu_percent}% / {cm.peak_cpu_percent}% | {fm.avg_cpu_percent}% / {fm.peak_cpu_percent}% |",
        f"| Procesos pico | {cm.peak_process_count} | {fm.peak_process_count} |",
        f"| Primera telemetría | {fmt(cm.first_telemetry_s, ' s')} | {fmt(fm.first_telemetry_s, ' s')} |",
        f"| Limpieza y retorno | {fmt(cm.return_cleanup_s, ' s')} | {fmt(fm.return_cleanup_s, ' s')} |",
        f"| Procesos residuales | {len(cm.leftover_pids)} | {len(fm.leftover_pids)} |",
        f"| Ritmo 4K60 / rAF | {fps_of(cog_result)} | {fps_of(firefox_result)} |",
        f"| Renderer WebGL | {webgl_of(cog_result)} | {webgl_of(firefox_result)} |",
        f"| Cookies / Storage | {storage_of(cog_result)} | {storage_of(firefox_result)} |",
    ]
    if cog_result.error or firefox_result.error:
        lines.extend(["", "## Incidencias"])
        if cog_result.error:
            lines.append(f"- **WPE/Cog**: {cog_result.error}")
        if firefox_result.error:
            lines.append(f"- **Firefox**: {firefox_result.error}")
    return "\n".join(lines) + "\n"


def save_report(profiles: AuditProfilePaths, stem: str, payload: dict[str, Any], markdown: str | None = None) -> tuple[Path, Path | None]:
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    json_path = profiles.reports_dir / f"{stem}-{stamp}.json"
    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    md_path = None
    if markdown is not None:
        md_path = profiles.reports_dir / f"{stem}-{stamp}.md"
        md_path.write_text(markdown, encoding="utf-8")
    return json_path, md_path


def run_comparison(
    url: str | None = None,
    *,
    use_harness: bool = False,
    profiles: AuditProfilePaths | None = None,
    duration_s: float = 15.0,
    sample_interval_s: float = 0.5,
    cog_use_cage: bool = True,
    firefox_use_cage: bool = False,
    nested: bool = False,
    cog_platform: str = "wl",
) -> tuple[dict[str, Any], str]:
    """Run WPE/Cog and Firefox back-to-back on the same URL or local harness."""
    effective_profiles = profiles or prepare_profile_paths()

    if use_harness:
        with AuditHarnessServer() as harness:
            cog_res = run_single_audit(
                "cog",
                harness.url,
                profiles=effective_profiles,
                duration_s=duration_s,
                sample_interval_s=sample_interval_s,
                use_cage=cog_use_cage,
                nested=nested,
                cog_platform=cog_platform,
                harness=harness,
            )
            ff_res = run_single_audit(
                "firefox",
                harness.url,
                profiles=effective_profiles,
                duration_s=duration_s,
                sample_interval_s=sample_interval_s,
                use_cage=firefox_use_cage,
                nested=nested,
                harness=harness,
            )
    else:
        if not url:
            raise ValueError("Se requiere una URL o use_harness=True")
        cog_res = run_single_audit(
            "cog",
            url,
            profiles=effective_profiles,
            duration_s=duration_s,
            sample_interval_s=sample_interval_s,
            use_cage=cog_use_cage,
            nested=nested,
            cog_platform=cog_platform,
        )
        ff_res = run_single_audit(
            "firefox",
            url,
            profiles=effective_profiles,
            duration_s=duration_s,
            sample_interval_s=sample_interval_s,
            use_cage=firefox_use_cage,
            nested=nested,
        )

    payload = {"cog": cog_res.to_dict(), "firefox": ff_res.to_dict()}
    markdown = format_comparison_markdown(cog_res, ff_res)
    return payload, markdown
