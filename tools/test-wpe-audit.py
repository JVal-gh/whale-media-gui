"""Unit tests for the independent WPE/Cog audit module (0.0.12)."""

from __future__ import annotations

import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.request import Request, urlopen

from media_center.wpe_audit import (
    MetricSample,
    ProcessTreeSampler,
    build_cog_command,
    build_firefox_command,
    discover_url_tiles,
    prepare_profile_paths,
    probe_environment,
    resolve_audit_target,
    summarise_samples,
)
from media_center.wpe_audit.__main__ import main as cli_main
from media_center.wpe_audit.harness import AuditHarnessServer
from media_center.wpe_audit.metrics import collect_descendant_pids, parse_smaps_rollup_pss_kib, parse_stat_cpu_ticks, parse_status_rss_kib
from media_center.wpe_audit.probe import parse_vainfo_output, probe_drm_outputs, probe_input_devices
from media_center.wpe_audit.runner import BrowserAuditResult, format_comparison_markdown


SAMPLE_VAINFO = """
vainfo: VA-API version: 1.22 (libva 2.22.0)
vainfo: Driver version: Intel iHD driver for Intel(R) Gen Graphics - 25.1.2 ()
vainfo: Supported profile and entrypoints
      VAProfileH264Main               : VAEntrypointVLD
      VAProfileH264High               : VAEntrypointVLD
      VAProfileHEVCMain               : VAEntrypointVLD
      VAProfileHEVCMain10             : VAEntrypointVLD
      VAProfileVP9Profile0            : VAEntrypointVLD
      VAProfileAV1Profile0            : VAEntrypointVLD
"""


class TilesDiscoveryTests(unittest.TestCase):
    def test_discovers_kiosk_and_url_tiles_without_mutating_catalog(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tiles_file = root / "tiles.json"
            original = {
                "version": 1,
                "tiles": [
                    {
                        "id": "yt",
                        "name": "YouTube",
                        "description": "Web",
                        "icon": "web",
                        "type": "command",
                        "value": "firefox --kiosk https://www.youtube.com/tv",
                        "kiosk": True,
                    },
                    {
                        "id": "jellyfin",
                        "name": "Jellyfin",
                        "description": "Media",
                        "icon": "tv",
                        "type": "command",
                        "value": "xdg-open http://localhost:8096",
                        "kiosk": False,
                    },
                    {
                        "id": "moonlight",
                        "name": "Moonlight",
                        "description": "Stream",
                        "icon": "game",
                        "type": "command",
                        "value": "flatpak run com.moonlight_stream.Moonlight",
                    },
                ],
            }
            raw_text = json.dumps(original)
            tiles_file.write_text(raw_text, encoding="utf-8")

            found = discover_url_tiles(tiles_path=tiles_file)
            self.assertEqual([t.id for t in found], ["yt", "jellyfin"])
            self.assertTrue(found[0].kiosk)
            self.assertEqual(found[0].url, "https://www.youtube.com/tv")
            self.assertFalse(found[1].kiosk)
            self.assertEqual(found[1].url, "http://localhost:8096")
            self.assertEqual(tiles_file.read_text(encoding="utf-8"), raw_text)

            url, tile = resolve_audit_target(tile_id="yt", tiles_path=tiles_file)
            self.assertEqual(url, "https://www.youtube.com/tv")
            self.assertIsNotNone(tile)

    def test_falls_back_to_config_jellyfin_when_tiles_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = root / "defaults.toml"
            cfg.write_text('[apps]\njellyfin_url = "http://127.0.0.1:8096"\n', encoding="utf-8")

            found = discover_url_tiles(tiles_path=root / "missing.json", config_path=cfg)
            self.assertEqual(len(found), 1)
            self.assertEqual(found[0].id, "jellyfin")
            self.assertEqual(found[0].url, "http://127.0.0.1:8096")

    def test_rejects_non_http_url(self):
        with self.assertRaises(ValueError):
            resolve_audit_target(url="file:///etc/passwd")


class ProbeTests(unittest.TestCase):
    def test_parses_vainfo_codecs_and_10bit(self):
        va = parse_vainfo_output(SAMPLE_VAINFO)
        self.assertTrue(va.available)
        self.assertIn("Intel iHD", va.driver or "")
        self.assertEqual(va.codecs["h264"], ["H264High", "H264Main"])
        self.assertIn("HEVCMain10", va.codecs["hevc"])
        self.assertTrue(va.ten_bit_hevc)
        self.assertEqual(va.codecs["vp9"], ["VP9Profile0"])
        self.assertEqual(va.codecs["av1"], ["AV1Profile0"])

    def test_probes_drm_4k_and_input_devices(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            drm = root / "drm"
            hdmi = drm / "card0-HDMI-A-1"
            hdmi.mkdir(parents=True)
            (hdmi / "status").write_text("connected\n", encoding="utf-8")
            (hdmi / "modes").write_text("3840x2160\n1920x1080\n", encoding="utf-8")

            outputs = probe_drm_outputs(sysfs_drm=drm)
            self.assertEqual(len(outputs), 1)
            self.assertTrue(outputs[0].supports_4k)
            self.assertEqual(outputs[0].status, "connected")

            sys_input = root / "sys_input"
            dev_input = root / "dev_input"
            dev_input.mkdir(parents=True)
            ev0_dev = sys_input / "event0" / "device"
            ev0_dev.mkdir(parents=True)
            (ev0_dev / "name").write_text("Microsoft X-Box One pad\n", encoding="utf-8")
            (dev_input / "event0").write_text("", encoding="utf-8")

            devices = probe_input_devices(
                sysfs_input=sys_input,
                dev_input=dev_input,
                access_check=lambda _p, _m: True,
            )
            self.assertEqual(len(devices), 1)
            self.assertEqual(devices[0].kind, "gamepad")
            self.assertTrue(devices[0].readable)

    def test_probe_environment_reports_missing_packages(self):
        def fake_which(name: str) -> str | None:
            return {"firefox-esr": "/usr/bin/firefox-esr", "vainfo": "/usr/bin/vainfo"}.get(name)

        def fake_run(argv: list[str], _timeout: float) -> tuple[int, str, str]:
            if argv[0] == "/usr/bin/vainfo" and len(argv) == 1:
                return 0, SAMPLE_VAINFO, ""
            if argv[0] == "/usr/bin/firefox-esr":
                return 0, "Mozilla Firefox 153.9.0esr\n", ""
            return 0, "vainfo 1.22\n", ""

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            report = probe_environment(
                which=fake_which,
                runner=fake_run,
                sysfs_drm=root / "drm",
                sysfs_input=root / "input",
                dev_input=root / "dev",
            )
        self.assertIn("cog", report.missing_debian_packages)
        self.assertIn("cage", report.missing_debian_packages)
        self.assertTrue(report.vaapi.available)
        md = report.to_markdown()
        self.assertIn("sudo apt install", md)
        self.assertIn("Intel iHD", md)


class ProfilesAndCommandsTests(unittest.TestCase):
    def test_cog_and_firefox_commands_isolate_profiles_and_env(self):
        with tempfile.TemporaryDirectory() as tmp:
            profiles = prepare_profile_paths(Path(tmp), profile_name="tv-test", create=True)
            base_env = {
                "DISPLAY": ":0",
                "WAYLAND_DISPLAY": "wayland-0",
                "QT_QPA_PLATFORM": "eglfs",
                "WHALE_CONTROLLER_POLICY": "enabled",
                "PATH": "/usr/bin",
            }
            cog_cmd, cog_env = build_cog_command(
                "http://localhost:8096",
                profiles=profiles,
                use_cage=True,
                nested=False,
                cog_bin="/usr/bin/cog",
                cage_bin="/usr/bin/cage",
                base_env=base_env,
            )
            self.assertEqual(cog_cmd[:3], ["/usr/bin/cage", "--", "/usr/bin/cog"])
            self.assertIn(f"--cookie-jar=sqlite:{profiles.cog_cookies}", cog_cmd)
            self.assertEqual(cog_cmd[-1], "http://localhost:8096")
            self.assertNotIn("DISPLAY", cog_env)
            self.assertNotIn("QT_QPA_PLATFORM", cog_env)
            self.assertEqual(cog_env["LIBSEAT_BACKEND"], "logind")
            self.assertEqual(cog_env["XDG_DATA_HOME"], str(profiles.cog_data))
            self.assertNotIn("firefox-kiosk", cog_env["XDG_DATA_HOME"])

            ff_cmd, ff_env = build_firefox_command(
                "http://localhost:8096",
                profiles=profiles,
                use_cage=True,
                nested=True,
                firefox_bin="/usr/bin/firefox-esr",
                cage_bin="/usr/bin/cage",
                base_env=base_env,
            )
            self.assertEqual(ff_cmd[:3], ["/usr/bin/cage", "--", "/usr/bin/firefox-esr"])
            self.assertIn("--kiosk", ff_cmd)
            self.assertEqual(ff_env["MOZ_ENABLE_WAYLAND"], "1")
            self.assertEqual(ff_env["DISPLAY"], ":0")


class MetricsTests(unittest.TestCase):
    def test_process_tree_sampler_aggregates_parent_and_child_metrics(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = Path(tmp)
            # Parent PID 100
            p100 = proc / "100"
            (p100 / "task" / "100").mkdir(parents=True)
            (p100 / "task" / "100" / "children").write_text("101\n", encoding="utf-8")
            (p100 / "status").write_text("Name:\tcog\nVmRSS:\t  20480 kB\n", encoding="utf-8")
            (p100 / "smaps_rollup").write_text("Pss:\t  15360 kB\n", encoding="utf-8")
            (p100 / "stat").write_text("100 (cog) S 1 100 100 0 -1 0 0 0 0 0 10 5 0 0 20 0 1 0 100\n", encoding="utf-8")

            # Child PID 101 (WPEWebProcess)
            p101 = proc / "101"
            (p101 / "task" / "101").mkdir(parents=True)
            (p101 / "task" / "101" / "children").write_text("", encoding="utf-8")
            (p101 / "status").write_text("Name:\tWPEWebProcess\nVmRSS:\t  81920 kB\n", encoding="utf-8")
            (p101 / "smaps_rollup").write_text("Pss:\t  61440 kB\n", encoding="utf-8")
            (p101 / "stat").write_text("101 (WPEWebProcess) S 100 100 100 0 -1 0 0 0 0 0 20 10 0 0 20 0 1 0 100\n", encoding="utf-8")

            self.assertEqual(collect_descendant_pids(100, proc_root=proc), [100, 101])
            self.assertEqual(parse_status_rss_kib("VmRSS:   1024 kB\n"), 1024)
            self.assertEqual(parse_smaps_rollup_pss_kib("Pss:   512 kB\n"), 512)
            self.assertEqual(parse_stat_cpu_ticks("100 (cog) S 1 1 1 0 0 0 0 0 0 0 10 5 0 0"), 15)

            sampler = ProcessTreeSampler(100, proc_root=proc, clock_ticks_per_sec=100.0)
            s1 = sampler.sample(now=10.0)
            self.assertEqual(s1.process_count, 2)
            self.assertAlmostEqual(s1.rss_mib, 100.0, places=2)
            self.assertAlmostEqual(s1.pss_mib or 0.0, 75.0, places=2)
            self.assertEqual(s1.cpu_percent, 0.0)

            # Advance ticks by +50 over 1.0s => 50% CPU
            (p101 / "stat").write_text("101 (WPEWebProcess) S 100 100 100 0 -1 0 0 0 0 0 60 20 0 0 20 0 1 0 100\n", encoding="utf-8")
            s2 = sampler.sample(now=11.0)
            self.assertAlmostEqual(s2.cpu_percent, 50.0, places=2)

            summary = summarise_samples([s1, s2], duration_s=1.0, first_telemetry_s=0.4, return_cleanup_s=0.12, leftover_pids=[])
            self.assertEqual(summary.peak_process_count, 2)
            self.assertAlmostEqual(summary.avg_rss_mib, 100.0, places=2)
            self.assertAlmostEqual(summary.peak_cpu_percent, 50.0, places=2)
            self.assertEqual(summary.leftover_pids, [])


class HarnessAndCliTests(unittest.TestCase):
    def test_harness_serves_html_and_collects_telemetry(self):
        with AuditHarnessServer(host="127.0.0.1", port=0) as harness:
            with urlopen(harness.url, timeout=3) as resp:
                html = resp.read().decode("utf-8")
                self.assertEqual(resp.status, 200)
                self.assertIn("MediaCapabilities", html)

            payload = json.dumps({"fps": {"avgFps": 59.8, "p95FrameMs": 16.9}}).encode("utf-8")
            req = Request(harness.url + "report", data=payload, headers={"Content-Type": "application/json"}, method="POST")
            with urlopen(req, timeout=3) as resp:
                self.assertEqual(resp.status, 204)

            latest = harness.latest_report()
            self.assertIsNotNone(latest)
            self.assertEqual(latest["fps"]["avgFps"], 59.8)
            self.assertIsNotNone(harness.first_report_time)

    def test_comparison_markdown_and_cli_dry_run(self):
        cog_metrics = summarise_samples(
            [MetricSample(0.0, 3, 140.0, 110.0, 0.0), MetricSample(1.0, 3, 150.0, 115.0, 12.5)],
            duration_s=1.0,
            first_telemetry_s=0.6,
            return_cleanup_s=0.15,
        )
        ff_metrics = summarise_samples(
            [MetricSample(0.0, 6, 380.0, 310.0, 0.0), MetricSample(1.0, 6, 410.0, 330.0, 24.0)],
            duration_s=1.0,
            first_telemetry_s=1.4,
            return_cleanup_s=0.45,
        )
        cog_res = BrowserAuditResult("cog", "http://127.0.0.1:8765/", ["cage", "--", "cog"], True, 0, cog_metrics)
        ff_res = BrowserAuditResult("firefox", "http://127.0.0.1:8765/", ["firefox-esr"], False, 0, ff_metrics)

        md = format_comparison_markdown(cog_res, ff_res)
        self.assertIn("WPE/Cog", md)
        self.assertIn("145.0 / 150.0 MiB", md)
        self.assertIn("395.0 / 410.0 MiB", md)

        with tempfile.TemporaryDirectory() as tmp:
            stdout = io.StringIO()
            with patch("sys.stdout", stdout):
                code = cli_main(["--audit-root", tmp, "run", "cog", "--url", "http://localhost:8096", "--dry-run"])
            self.assertEqual(code, 0)
            data = json.loads(stdout.getvalue())
            self.assertEqual(data["browser"], "cog")
            self.assertTrue(data["use_cage"])


if __name__ == "__main__":
    unittest.main()
