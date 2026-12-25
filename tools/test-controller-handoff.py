"""Regression checks for controller ownership and supervised handoffs."""

import errno
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, Mock, patch

from PySide6.QtCore import QCoreApplication
from evdev import ecodes as ec

from media_center import supervisor, xfce_session
from media_center.handoff import (
    CONTROLLER_POLICY_ENV, DRM_HOTPLUG_RESTART_STATUS, HANDOFF_EXIT_STATUS,
    PHYSICAL_OUTPUT_BUSY_STATUS, REQUEST_PATH_ENV,
    RESTART_EXIT_STATUS, RESTART_FOCUS_PATH_ENV, RETURN_ERROR_ENV,
    RETURN_FROM_FAILSAFE_STATUS, RETURN_TILE_ENV, SUPERVISED_ENV,
    X11_FAILSAFE_ENV, X11_RECOVERY_ENV, controller_policy, take_controller_permission,
)
from media_center.input.controller import Controller, possible_xbox


class ControllerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QCoreApplication.instance() or QCoreApplication([])

    def setUp(self):
        with patch.dict(os.environ, {CONTROLLER_POLICY_ENV: "enabled"}):
            self.controller = Controller()
        self.controller.timer.stop()
        self.addCleanup(self.controller.close)
        self.device = Mock()
        self.device.name = "Xbox controller"
        self.device.info.vendor = 0x045E
        self.device.capabilities.return_value = {
            ec.EV_KEY: [ec.BTN_SOUTH, ec.BTN_EAST],
            ec.EV_ABS: [ec.ABS_X, ec.ABS_Y, ec.ABS_RY],
        }
        self.device.active_keys.return_value = [ec.BTN_SOUTH]
        self.device.absinfo.return_value = SimpleNamespace(min=-100, max=100, value=80)
        self.device.read.side_effect = BlockingIOError
        self.factory = Mock(return_value=self.device)
        self.controller.evdev = SimpleNamespace(InputDevice=self.factory)
        scan = patch("media_center.input.controller.glob.glob", return_value=["/dev/input/fake"])
        scan.start()
        self.addCleanup(scan.stop)
        settings = patch("media_center.input.controller.QSettings")
        settings.start().return_value.value.return_value = ""
        self.addCleanup(settings.stop)

    def test_sysfs_filters_known_non_xbox_but_keeps_supported_candidates(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            entries = [
                ("keyboard", "1234", "USB keyboard"),
                ("usb", "045e", "USB controller"),
                ("bluetooth", "028e", "Xbox Wireless Controller"),
                ("missing", None, None),
            ]
            for name, vendor, device_name in entries:
                if vendor is not None:
                    device = root / name / "device"
                    (device / "id").mkdir(parents=True)
                    (device / "id" / "vendor").write_text(vendor)
                    (device / "name").write_text(device_name)
            with patch("media_center.input.controller.SYS_INPUT", root):
                self.assertEqual(
                    [possible_xbox("/dev/input/" + name) for name, _, _ in entries],
                    [False, True, True, True],
                )
            with (patch("media_center.input.controller.SYS_INPUT", root),
                  patch("media_center.input.controller.glob.glob",
                        return_value=["/dev/input/" + name for name, _, _ in entries])):
                self.assertTrue(self.controller.acquire())
            self.factory.assert_called_once_with("/dev/input/bluetooth")

    def test_cached_path_is_revalidated_and_a_reconnected_device_is_found(self):
        paths = ["/dev/input/event1", "/dev/input/event8"]
        with (patch("media_center.input.controller.glob.glob", return_value=paths),
              patch("media_center.input.controller.possible_xbox", return_value=True),
              patch("media_center.input.controller.Path.read_text", side_effect=FileNotFoundError)):
            self.controller.last_device_path = paths[1]
            self.factory.side_effect = [OSError(errno.ENODEV, "reconnected elsewhere"), self.device]
            self.assertTrue(self.controller.acquire())
        self.assertEqual([call.args[0] for call in self.factory.call_args_list], paths[::-1])
        self.assertEqual(self.controller.last_device_path, paths[0])

    def test_release_closes_descriptor_and_clears_input(self):
        self.assertTrue(self.controller.acquire())
        self.assertTrue(self.controller.acquire())
        self.device.grab.assert_called_once()
        self.assertIn(ec.BTN_SOUTH, self.controller.blocked_keys)
        self.assertIn(ec.ABS_RY, self.controller.blocked_axes)
        self.controller.right_y = .8
        self.controller.release()
        self.device.close.assert_called_once()
        self.assertFalse(self.controller.grabbed)
        self.assertEqual(self.controller.right_y, 0)
        self.assertIsNone(self.controller.device)

    def test_unplug_while_arming_does_not_publish_closed_descriptor(self):
        self.device.active_keys.side_effect = OSError(errno.ENODEV, "unplugged")
        self.assertFalse(self.controller.acquire())
        self.assertIsNone(self.controller.device)
        self.device.close.assert_called_once()
        self.device.active_keys.side_effect = None
        self.controller.scan_frames = 59
        self.controller.poll()
        self.assertTrue(self.controller.grabbed)

    def test_busy_controller_retries_and_ignores_held_button(self):
        self.device.grab.side_effect = OSError(errno.EBUSY, "owned elsewhere")
        self.assertFalse(self.controller.acquire())
        self.assertIsNone(self.controller.device)
        self.device.grab.side_effect = None
        self.controller.scan_frames = 59
        self.controller.poll()
        self.assertTrue(self.controller.grabbed)
        activated = Mock()
        self.controller.activate.connect(activated)
        self.device.read.side_effect = None
        self.device.read.return_value = [
            SimpleNamespace(type=ec.EV_KEY, code=ec.BTN_SOUTH, value=value)
            for value in (1, 0, 1)
        ]
        self.controller.poll()
        activated.assert_called_once()

    def test_releasing_during_signal_discards_remaining_events(self):
        self.assertTrue(self.controller.acquire())
        self.controller.activate.connect(self.controller.release)
        reordered = Mock()
        self.controller.reorder.connect(reordered)
        self.device.read.side_effect = None
        self.device.read.return_value = [
            SimpleNamespace(type=ec.EV_KEY, code=code, value=value)
            for code, value in [(ec.BTN_SOUTH, 0), (ec.BTN_SOUTH, 1), (ec.BTN_NORTH, 1)]
        ]
        self.controller.poll()
        reordered.assert_not_called()
        self.device.close.assert_called_once()


    def test_disconnect_retries_only_until_the_session_releases(self):
        self.assertTrue(self.controller.acquire())
        self.device.read.side_effect = OSError(errno.ENODEV, "unplugged")
        self.controller.poll()
        self.assertIsNone(self.controller.device)
        self.assertTrue(self.controller.capture_enabled)
        self.device.read.side_effect = BlockingIOError
        self.controller.poll()
        self.assertTrue(self.controller.grabbed)

        self.controller.release()
        self.factory.reset_mock()
        self.controller.scan_frames = 59
        self.controller.poll()
        self.factory.assert_not_called()

    def test_disabled_session_cannot_open_device_or_start_polling(self):
        with patch.dict(os.environ, {CONTROLLER_POLICY_ENV: "disabled"}):
            controller = Controller()
        self.addCleanup(controller.close)
        desktop = Mock()
        with (patch("media_center.input.controller.glob.glob") as scan,
              patch("media_center.input.controller.DesktopInput", return_value=desktop)):
            self.assertIsNone(controller.evdev)
            self.assertFalse(controller.acquire())
            self.assertTrue(controller.enter_desktop())
            controller.resume_after_resync()
            controller.poll()
            controller._find_xbox()
            scan.assert_not_called()
        self.assertFalse(controller.capture_enabled)
        self.assertFalse(controller.timer.isActive())


class PhysicalOutputTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.lock_path = Path(directory.name) / "physical.lock"
        lock = patch.object(supervisor, "PHYSICAL_LOCK_PATH", self.lock_path)
        lock.start()
        self.addCleanup(lock.stop)

    def test_physical_lock_is_held_during_the_session_and_released_after_exit(self):
        def run(*_args, **_kwargs):
            with self.assertRaises(supervisor.PhysicalOutputBusy):
                with supervisor.physical_output_lock():
                    self.fail("another supervisor acquired the physical lock")
            return 0

        with patch.object(supervisor, "run_session_handoffs", side_effect=run), patch.object(supervisor, "XfceSession"):
            self.assertEqual(supervisor.main(["--platform", "eglfs", "--xfce-on-demand"]), 0)
        with supervisor.physical_output_lock():
            with patch.object(supervisor, "launch_eglfs") as launch:
                self.assertEqual(supervisor.main(["--platform", "eglfs"]), PHYSICAL_OUTPUT_BUSY_STATUS)
            launch.assert_not_called()

    def test_contending_native_launcher_does_not_change_keyboard_mode(self):
        with (supervisor.physical_output_lock(), patch.dict(os.environ, {"XDG_VTNR": "3"}),
              patch.object(supervisor, "native_keyboard_mode", return_value=MagicMock()) as keyboard,
              patch.object(supervisor, "launch_eglfs") as launch):
            self.assertEqual(
                supervisor.main(["--platform", "eglfs", "--prepare-tty3"]), PHYSICAL_OUTPUT_BUSY_STATUS,
            )
        keyboard.return_value.__enter__.assert_not_called()
        launch.assert_not_called()

    def test_virtual_supervisors_do_not_take_the_physical_lock(self):
        with (supervisor.physical_output_lock(), patch.dict(os.environ, {"DISPLAY": ":2"}),
              patch.object(supervisor, "supervise_whale", return_value=0) as run,
              patch.object(supervisor, "run_session_handoffs", return_value=0) as nested,
              patch.object(supervisor, "XfceSession")):
            self.assertEqual(supervisor.main(["--platform", "xcb"]), 0)
            self.assertEqual(supervisor.main(["--platform", "xcb", "--xfce-nested"]), 0)
        run.assert_called_once()
        nested.assert_called_once()

    def test_killing_owner_releases_lock_while_spawned_child_remains(self):
        marker = self.lock_path.with_suffix(".child")
        holder_code = """
import subprocess, sys
from pathlib import Path
from media_center import supervisor

supervisor.PHYSICAL_LOCK_PATH = Path(sys.argv[1])
with supervisor.physical_output_lock():
    child_code = (
        "import os, sys, time; from pathlib import Path; "
        "target = Path(sys.argv[1]); tmp = target.with_suffix('.tmp'); "
        "tmp.write_text(str(os.getpid())); tmp.replace(target); time.sleep(8)"
    )
    child, _ = supervisor.spawn_child([sys.executable, "-c", child_code, sys.argv[2]], None, False)
    child.wait()
"""
        with subprocess.Popen([sys.executable, "-c", holder_code, str(self.lock_path), str(marker)]) as holder:
            try:

                deadline = time.monotonic() + 5
                while not marker.is_file() and time.monotonic() < deadline:
                    time.sleep(.025)
                self.assertTrue(marker.exists())
                child_pid = int(marker.read_text())
                self.addCleanup(os.kill, child_pid, 15)
                with self.assertRaises(supervisor.PhysicalOutputBusy):
                    with supervisor.physical_output_lock():
                        pass
                holder.kill()
                holder.wait(timeout=5)
                self.assertTrue(Path(f"/proc/{child_pid}").exists())
                with supervisor.physical_output_lock():
                    self.assertTrue(self.lock_path.exists())
            finally:
                if holder.poll() is None:
                    holder.kill()


class SupervisorTests(unittest.TestCase):
    def test_recipient_does_not_pass_its_permission_to_children(self):
        env = {CONTROLLER_POLICY_ENV: "enabled"}
        self.assertTrue(take_controller_permission(env))
        self.assertEqual(controller_policy(env.copy()), "disabled")
        self.assertFalse(take_controller_permission(env))

    def test_only_the_bridge_receives_xfce_capture_permission(self):
        with (patch.dict(os.environ, {CONTROLLER_POLICY_ENV: "enabled"}),
              patch.object(xfce_session.subprocess, "Popen") as start):
            start.return_value.wait.return_value = 0
            self.assertEqual(xfce_session.run_desktop("enabled", "xfce4-session", "logout", "native"), 0)
        desktop, bridge = start.call_args_list
        self.assertEqual(desktop.kwargs["env"][CONTROLLER_POLICY_ENV], "disabled")
        self.assertEqual(bridge.kwargs["env"][CONTROLLER_POLICY_ENV], "enabled")

    def test_controller_policy_is_set_per_whale_child(self):
        for env, expected in [({}, "enabled"), ({"DISPLAY": ":0"}, "enabled"),
                              ({"DISPLAY": ":2.0"}, "disabled"),
                              ({"DISPLAY": ":4", CONTROLLER_POLICY_ENV: "disabled"}, "disabled")]:
            with self.subTest(env=env), patch.object(supervisor, "supervise", return_value=0) as run:
                self.assertEqual(supervisor.supervise_whale(["unused"], "test", env=env), 0)
                self.assertEqual(run.call_args.kwargs["env"][CONTROLLER_POLICY_ENV], expected)

    def test_standalone_x11_uses_the_explicit_policy(self):
        from media_center.__main__ import main

        for policy in ("enabled", "disabled"):
            args = ["media_center", "--platform", "xcb", "--controller-policy", policy]
            with (self.subTest(policy=policy),
                  patch.object(sys, "argv", args),
                  patch.dict(os.environ, {SUPERVISED_ENV: ""}),
                  patch.object(supervisor, "supervise_whale", return_value=0) as run):
                self.assertEqual(main(), 0)
                self.assertEqual(run.call_args.kwargs["env"][CONTROLLER_POLICY_ENV], policy)

    def test_moonlight_labwc_launch_builds_session_and_strips_capture_policy(self):
        with tempfile.TemporaryDirectory() as directory:
            config_dir = Path(directory) / "labwc"
            with (patch.dict(os.environ, {CONTROLLER_POLICY_ENV: "disabled", "DISPLAY": ":0"}),
                  patch.object(supervisor.shutil, "which", return_value="/usr/bin/labwc")):
                command, env = supervisor.moonlight_labwc_launch(config_dir)
            self.assertEqual(command[:3], ["/usr/bin/labwc", "-C", str(config_dir)])
            self.assertEqual(command[3], "-s")
            session_script = Path(command[4])
            self.assertTrue(session_script.is_file())
            self.assertTrue((config_dir / "rc.xml").is_file())
            script_text = session_script.read_text(encoding="utf-8")
            self.assertIn("dbus-run-session -- env -u LD_LIBRARY_PATH flatpak run", script_text)
            self.assertIn("--env=QT_AUTO_SCREEN_SCALE_FACTOR=0", script_text)
            self.assertIn("--env=QT_ENABLE_HIGHDPI_SCALING=0", script_text)
            self.assertIn("--env=QT_SCALE_FACTOR=1.35", script_text)
            self.assertIn("com.moonlight_stream.Moonlight", script_text)
            self.assertIn("/usr/bin/labwc --exit", script_text)
        self.assertNotIn(CONTROLLER_POLICY_ENV, env)
        self.assertNotIn("DISPLAY", env)
        self.assertEqual(env.get("LIBSEAT_BACKEND"), "logind")
        self.assertEqual(controller_policy({CONTROLLER_POLICY_ENV: "invalid"}), "disabled")

    def test_moonlight_ui_scale_override_and_clamping(self):
        from media_center.config import DEFAULT_MOONLIGHT_UI_SCALE, moonlight_ui_scale
        from media_center.services.applications import with_moonlight_scale

        self.assertEqual(moonlight_ui_scale({}), DEFAULT_MOONLIGHT_UI_SCALE)
        self.assertEqual(moonlight_ui_scale({"apps": {"moonlight_scale": "invalid"}}), DEFAULT_MOONLIGHT_UI_SCALE)
        self.assertEqual(moonlight_ui_scale({"apps": {"moonlight_scale": 5.0}}), 2.5)
        self.assertEqual(moonlight_ui_scale({"apps": {"moonlight_scale": 0.2}}), 0.75)

        with tempfile.TemporaryDirectory() as directory:
            with patch.object(supervisor.shutil, "which", return_value="/usr/bin/labwc"):
                command, _env = supervisor.moonlight_labwc_launch(Path(directory), ui_scale=1.5)
            script_text = Path(command[4]).read_text(encoding="utf-8")
            self.assertIn("--env=QT_SCALE_FACTOR=1.5", script_text)

        argv, env = with_moonlight_scale(
            ["flatpak", "run", "com.moonlight_stream.Moonlight"],
            env={"DISPLAY": ":0"},
            ui_scale=1.5,
        )
        self.assertEqual(env["QT_SCALE_FACTOR"], "1.5")
        self.assertEqual(env["QT_AUTO_SCREEN_SCALE_FACTOR"], "0")
        self.assertEqual(env["QT_ENABLE_HIGHDPI_SCALING"], "0")
        self.assertIn("--env=QT_SCALE_FACTOR=1.5", argv)
        self.assertEqual(argv[-1], "com.moonlight_stream.Moonlight")

    def test_native_output_log_and_silent_console_redirect_child_io_and_restore_tty(self):
        with tempfile.TemporaryDirectory() as directory:
            log_path = Path(directory) / "supervisor.log"
            tty_path = Path(directory) / "fake_tty3"
            tty_path.write_bytes(b"")
            with supervisor.native_output_log(log_path), supervisor.silent_boot_console(str(tty_path)):
                self.assertTrue(supervisor._SILENT_CONSOLE_ACTIVE)
                child, _ = supervisor.spawn_child(
                    [sys.executable, "-c", "import sys; print('stdout-msg'); print('stderr-msg', file=sys.stderr)"],
                    None,
                    False,
                )
                self.assertEqual(child.wait(timeout=5), 0)
                supervisor.LOG.info("handoff-log-entry")
                supervisor.clear_native_console(str(tty_path))
            self.assertFalse(supervisor._SILENT_CONSOLE_ACTIVE)
            log_text = log_path.read_text(encoding="utf-8")
            self.assertIn("stdout-msg", log_text)
            self.assertIn("stderr-msg", log_text)
            self.assertIn("handoff-log-entry", log_text)
            tty_bytes = tty_path.read_bytes()
            self.assertTrue(tty_bytes.startswith(supervisor._ANSI_HIDE_AND_CLEAR))
            self.assertTrue(tty_bytes.endswith(supervisor._ANSI_RESTORE_CONSOLE))

    def test_restart_reopens_whale_with_a_new_startup_handshake(self):
        with tempfile.TemporaryDirectory() as directory:
            started = Path(directory) / "started"
            code = (
                "import os, sys; from pathlib import Path; "
                f"assert os.environ[{SUPERVISED_ENV!r}] == '1'; "
                "os.write(int(os.environ['WHALE_STARTUP_READY_FD']), b'1'); "
                "marker = Path(sys.argv[1]); "
                f"status = 0 if marker.exists() else {RESTART_EXIT_STATUS}; "
                "marker.touch(); raise SystemExit(status)"
            )
            self.assertEqual(supervisor.supervise_whale(
                [sys.executable, "-c", code, str(started)], "restart test", startup_timeout=5), 0)

    def test_session_reaps_detached_descendants_and_keeps_other_children(self):
        with tempfile.TemporaryDirectory() as directory:
            detached_pid = Path(directory) / "detached"
            detached = (
                "import os, signal, sys, time; from pathlib import Path; "
                "signal.signal(signal.SIGTERM, signal.SIG_IGN); "
                "Path(sys.argv[1]).write_text(str(os.getpid())); time.sleep(60)"
            )
            leader = (
                "import subprocess, sys, time; from pathlib import Path; "
                "subprocess.Popen([sys.executable, '-c', sys.argv[1], sys.argv[2]], start_new_session=True); "
                "marker = Path(sys.argv[2]); "
                "deadline = time.monotonic() + 5\n"
                "while not marker.exists() and time.monotonic() < deadline: time.sleep(.01)\n"
                "assert marker.exists(); raise SystemExit(7)"
            )
            with subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"]) as unrelated:
                try:
                    with patch.object(supervisor, "STOP_TIMEOUT", .25):
                        self.assertEqual(supervisor.supervise_session(
                            [sys.executable, "-c", leader, detached, str(detached_pid)], "cleanup test"), 7)
                    self.assertFalse(Path("/proc", detached_pid.read_text()).exists())
                    self.assertIsNone(unrelated.poll())
                finally:
                    unrelated.terminate()

    def test_action_return_and_failure_restore_tile(self):
        for action, outcome in [("moonlight", 0), ("moonlight", 7), ("xfce", OSError("spawn failed"))]:
            with self.subTest(action=action, outcome=outcome):
                handoff = Mock(side_effect=outcome if isinstance(outcome, OSError) else None,
                               return_value=outcome)
                calls = []

                def whale(_command, *, env, **_kwargs):
                    calls.append(env.copy())
                    if len(calls) == 1:
                        Path(env[REQUEST_PATH_ENV]).write_text(json.dumps({"action": action, "tile_id": "selected"}))
                        return HANDOFF_EXIT_STATUS
                    handoff.assert_called_once()
                    return 0

                with patch.object(supervisor, "launch_eglfs", side_effect=whale):
                    self.assertEqual(supervisor.run_session_handoffs([], "eglfs", {action: handoff}), 0)
                self.assertEqual(calls[1][RETURN_TILE_ENV], "selected")
                self.assertEqual(calls[1].get(RETURN_ERROR_ENV), action if outcome else None)

    def test_recovery_after_visible_child_crashes_or_stalls(self):
        for behavior in ("raise SystemExit(7)", "time.sleep(60)"):
            with self.subTest(behavior=behavior):
                ready = ("import os, time; "
                         "os.write(int(os.environ['WHALE_STARTUP_READY_FD']), b'1'); ")
                command = [sys.executable, "-c", ready + behavior]
                fallback = [sys.executable, "-c",
                            "import os; assert os.environ['WHALE_RECOVERED_TO_X11'] == '1'"]
                # The fallback also participates in the startup handshake.
                fallback[-1] = ready + fallback[-1]
                recovery = supervisor.X11Recovery(fallback, retries=0, timeout=5)
                with patch.object(supervisor, "HEARTBEAT_TIMEOUT", .2):
                    self.assertEqual(supervisor.launch_eglfs(
                        command, env={"DISPLAY": ":test"}, recovery=recovery), 0)

    def test_normal_exit_and_handoff_skip_recovery(self):
        for status in (0, HANDOFF_EXIT_STATUS):
            with self.subTest(status=status), patch.object(supervisor, "supervise", return_value=status) as supervise:
                recovery = supervisor.X11Recovery(["unused"], retries=1, timeout=5)
                self.assertEqual(supervisor.launch_eglfs(
                    [], handoff_status=HANDOFF_EXIT_STATUS, recovery=recovery), status)
                supervise.assert_called_once()

    def test_crash_on_return_reopens_manual_failsafe(self):
        def request_failsafe(_command, *, env, **_kwargs):
            Path(env[REQUEST_PATH_ENV]).write_text('{"action": "failsafe", "tile_id": "options"}')
            return HANDOFF_EXIT_STATUS

        failsafe = Mock(return_value=RETURN_FROM_FAILSAFE_STATUS)
        with (patch.object(supervisor, "launch_eglfs", side_effect=request_failsafe),
              patch.object(supervisor, "supervise", side_effect=[7, 0])):
            self.assertEqual(supervisor.run_session_handoffs([], "eglfs", {"failsafe": failsafe}), 0)
        self.assertEqual(failsafe.call_count, 2)

    def test_invalid_request_restarts_once(self):
        action = Mock()
        with patch.object(supervisor, "launch_eglfs", return_value=HANDOFF_EXIT_STATUS) as whale:
            self.assertEqual(supervisor.run_session_handoffs([], "eglfs", {"xfce": action}), 1)
        self.assertEqual(whale.call_count, 2)
        action.assert_not_called()

    def test_web_kiosk_handoff_passes_validated_url_and_restores_tile(self):
        seen_envs = []

        def fake_whale(_command, *, env, **_kwargs):
            seen_envs.append(dict(env))
            if len(seen_envs) == 1:
                Path(env[REQUEST_PATH_ENV]).write_text(
                    json.dumps({
                        "action": "web",
                        "tile_id": "builtin-1",
                        "url": "http://media-srv:8096",
                        "title": "Jellyfin",
                        "accent": "#88a9ff",
                    }),
                    encoding="utf-8",
                )
                return HANDOFF_EXIT_STATUS
            return 0

        web_action = Mock(return_value=0)
        with patch.object(supervisor, "launch_eglfs", side_effect=fake_whale):
            self.assertEqual(supervisor.run_session_handoffs([], "eglfs", {"web": web_action}), 0)
        web_action.assert_called_once_with("http://media-srv:8096", title="Jellyfin", accent="#88a9ff")
        self.assertEqual(seen_envs[1].get(RETURN_TILE_ENV), "builtin-1")
        self.assertNotIn(RETURN_ERROR_ENV, seen_envs[1])

    def test_web_kiosk_handoff_rejects_invalid_url(self):
        def bad_request(_command, *, env, **_kwargs):
            Path(env[REQUEST_PATH_ENV]).write_text(
                json.dumps({"action": "web", "tile_id": "builtin-1", "url": "file:///etc/passwd"}),
                encoding="utf-8",
            )
            return HANDOFF_EXIT_STATUS

        web_action = Mock(return_value=0)
        with patch.object(supervisor, "launch_eglfs", side_effect=bad_request):
            self.assertEqual(supervisor.run_session_handoffs([], "eglfs", {"web": web_action}), 1)
        web_action.assert_not_called()

    def test_wpe_kiosk_launch_isolates_dbus_and_uses_labwc_session_mode(self):
        from media_center.services.kiosk import wpe_kiosk_launch

        with tempfile.TemporaryDirectory() as directory:
            cmd, env = wpe_kiosk_launch(
                "http://media-srv:8096",
                title="Jellyfin",
                accent="#88a9ff",
                use_labwc=True,
                nested=False,
                profile_root=Path(directory),
                base_env={
                    "PATH": "/usr/bin",
                    "DBUS_SESSION_BUS_ADDRESS": "unix:path=/run/user/1000/bus",
                    "DISPLAY": ":2",
                },
            )
            self.assertIn("-S", cmd)
            self.assertNotIn("DBUS_SESSION_BUS_ADDRESS", env)
            self.assertNotIn("DISPLAY", env)
            self.assertEqual(env["GTK_USE_PORTAL"], "0")
            self.assertEqual(env["LIBSEAT_BACKEND"], "logind")
            session_sh = (Path(directory) / "labwc" / "session.sh").read_text(encoding="utf-8")
            self.assertIn("GDK_BACKEND=wayland", session_sh)
            self.assertIn("trap cleanup INT TERM EXIT", session_sh)
            self.assertNotIn("--scale", session_sh)

    def test_wpe_kiosk_launch_scales_bar_and_labwc_menus(self):
        from media_center.services.kiosk import wpe_kiosk_launch
        from media_center.ui import kiosk_bar

        self.assertEqual(kiosk_bar.scale_for_height(1080), 1.0)
        self.assertEqual(kiosk_bar.scale_for_height(2160), 2.0)
        self.assertEqual(kiosk_bar.scale_for_height(480), 0.75)
        self.assertEqual(kiosk_bar.scale_for_height(0), 1.0)
        css = kiosk_bar._build_css("#88a9ff", 2.0).decode()
        self.assertIn("background-image: none;", css)
        self.assertIn("font-size: 26px", css)
        self.assertIn("padding: 8px 28px", css)
        with tempfile.TemporaryDirectory() as directory:
            wpe_kiosk_launch(
                "http://media-srv:8096", profile_root=Path(directory), base_env={"PATH": "/usr/bin"}, scale=2.0,
            )
            session_sh = (Path(directory) / "labwc" / "session.sh").read_text(encoding="utf-8")
            rc = (Path(directory) / "labwc" / "rc.xml").read_text(encoding="utf-8")
            self.assertIn("--scale 2", session_sh)
            self.assertIn("--scale=2", session_sh)
            self.assertIn('<font place="MenuItem" name="DejaVu Sans" size="20" />', rc)

    def test_drm_hotplug_uevent_parsing_and_transitions(self):
        from media_center.drm_hotplug import (
            DrmHotplugMonitor, is_drm_hotplug_event, parse_drm_uevent,
        )

        payload = b"change@/devices/pci0/drm/card0\x00ACTION=change\x00SUBSYSTEM=drm\x00HOTPLUG=1\x00"
        fields = parse_drm_uevent(payload)
        self.assertTrue(is_drm_hotplug_event(fields))
        self.assertFalse(is_drm_hotplug_event(parse_drm_uevent(b"SUBSYSTEM=usb\x00HOTPLUG=1\x00")))
        self.assertFalse(is_drm_hotplug_event(parse_drm_uevent(b"SUBSYSTEM=drm\x00HOTPLUG=0\x00")))

        with tempfile.TemporaryDirectory() as directory:
            status_file = Path(directory) / "card0-HDMI-A-1" / "status"
            status_file.parent.mkdir(parents=True)
            status_file.write_text("connected\n", encoding="utf-8")

            monitor = DrmHotplugMonitor(sysfs_root=Path(directory), cooldown=10.0, open_socket=False)
            # Still connected -> no reconnect trigger
            self.assertFalse(monitor.check_statuses())
            # TV powered off -> disconnected (no trigger yet)
            status_file.write_text("disconnected\n", encoding="utf-8")
            self.assertFalse(monitor.check_statuses())
            # TV powered on -> disconnected -> connected triggers recovery
            status_file.write_text("connected\n", encoding="utf-8")
            self.assertTrue(monitor.check_statuses())
            # Immediate bounce within cooldown is suppressed
            status_file.write_text("disconnected\n", encoding="utf-8")
            self.assertFalse(monitor.check_statuses())
            status_file.write_text("connected\n", encoding="utf-8")
            self.assertFalse(monitor.check_statuses())

    def test_eglfs_hotplug_restarts_without_consuming_retries_or_lightdm(self):
        if not hasattr(signal, "SIGUSR1"):
            self.skipTest("SIGUSR1 not available on this platform")

        with tempfile.TemporaryDirectory() as directory:
            events_file = Path(directory) / "events.log"
            child_script = Path(directory) / "fake_eglfs.py"
            child_script.write_text(
                "\n".join([
                    "import json, os, signal, sys, time",
                    "from pathlib import Path",
                    f"events = Path({str(events_file)!r})",
                    "focus_path = Path(os.environ['WHALE_RESTART_FOCUS_PATH'])",
                    "ready_fd = int(os.environ['WHALE_STARTUP_READY_FD'])",
                    "run_id = 2 if focus_path.exists() else 1",
                    "with events.open('a', encoding='utf-8') as f:",
                    "    f.write(f'start:{run_id}:' + (focus_path.read_text(encoding='utf-8').strip() if focus_path.exists() else 'none') + '\\n')",
                    "os.write(ready_fd, b'1')",
                    "if run_id == 2:",
                    "    sys.exit(0)",
                    "def on_usr1(_s, _f):",
                    "    focus_path.write_text(json.dumps({'tile_id': 'jellyfin'}), encoding='utf-8')",
                    "    with events.open('a', encoding='utf-8') as f:",
                    "        f.write('usr1:saved\\n')",
                    "    sys.exit(44)",
                    "signal.signal(signal.SIGUSR1, on_usr1)",
                    "for _ in range(50):",
                    "    os.write(ready_fd, b'1')",
                    "    time.sleep(0.1)",
                    "sys.exit(2)",
                ]),
                encoding="utf-8",
            )

            call_count = 0
            reset_calls = []

            class FakeMonitor:
                def __init__(self):
                    nonlocal call_count
                    call_count += 1
                    self.run = call_count
                    self.r_fd, self.w_fd = os.pipe()
                    if self.run == 1:
                        # Trigger a hotplug event shortly after startup
                        threading.Timer(0.15, lambda: os.write(self.w_fd, b"1")).start()

                def fileno(self):
                    return self.r_fd

                def handle_event(self):
                    os.read(self.r_fd, 16)
                    return self.run == 1

                def close(self):
                    for fd in (self.r_fd, self.w_fd):
                        try:
                            os.close(fd)
                        except OSError:
                            pass

                def __enter__(self):
                    return self

                def __exit__(self, *_exc):
                    self.close()

            def fake_reset():
                reset_calls.append("reset")
                with events_file.open("a", encoding="utf-8") as f:
                    f.write("drm_reset\n")
                return True

            recovery = supervisor.X11Recovery(
                [sys.executable, "-c", "import sys; sys.exit(9)"],
                retries=0,
                timeout=5,
                recover_lightdm=True,
            )
            with patch.object(supervisor, "DrmHotplugMonitor", FakeMonitor), \
                 patch.object(supervisor, "reset_drm_outputs", fake_reset), \
                 patch.object(supervisor, "restore_lightdm") as mock_lightdm:
                status = supervisor.launch_eglfs(
                    [sys.executable, str(child_script)],
                    recovery=recovery,
                )

            self.assertEqual(status, 0)
            self.assertEqual(reset_calls, ["reset"])
            mock_lightdm.assert_not_called()
            lines = events_file.read_text(encoding="utf-8").splitlines()
            self.assertEqual(lines[0], "start:1:none")
            self.assertEqual(lines[1], "usr1:saved")
            self.assertEqual(lines[2], "drm_reset")
            self.assertIn("start:2:", lines[3])
            self.assertIn("jellyfin", lines[3])

    def test_supervise_whale_stops_restart_loop(self):
        calls = 0

        def fake_supervise(*_args, **_kwargs):
            nonlocal calls
            calls += 1
            return DRM_HOTPLUG_RESTART_STATUS

        with (patch.object(supervisor, "RESTART_LOOP_LIMIT", 2),
              patch.object(supervisor, "RESTART_LOOP_WINDOW", 60.0),
              patch.object(supervisor, "supervise", side_effect=fake_supervise),
              patch.object(supervisor, "reset_drm_outputs") as mock_reset,
              patch.object(supervisor.time, "monotonic", side_effect=[10.0, 11.0, 12.0])):
            result = supervisor.supervise_whale(["unused"], "Whale test")

        self.assertEqual(result, DRM_HOTPLUG_RESTART_STATUS)
        self.assertEqual(calls, 3)
        self.assertEqual(mock_reset.call_count, 2)

    def test_supervise_whale_clears_stale_handoff_env_on_restart(self):
        seen_envs = []
        statuses = [RESTART_EXIT_STATUS, 0]

        def fake_supervise(_command, _label, *, env, **_kwargs):
            seen_envs.append(dict(env))
            return statuses.pop(0)

        initial_env = {
            "PATH": "/usr/bin",
            RETURN_ERROR_ENV: "xfce",
            RETURN_TILE_ENV: "builtin-1",
        }
        with patch.object(supervisor, "supervise", side_effect=fake_supervise):
            result = supervisor.supervise_whale(["unused"], "Whale test", env=initial_env)

        self.assertEqual(result, 0)
        self.assertEqual(seen_envs[0].get(RETURN_ERROR_ENV), "xfce")
        self.assertEqual(seen_envs[0].get(RETURN_TILE_ENV), "builtin-1")
        self.assertNotIn(RETURN_ERROR_ENV, seen_envs[1])
        self.assertNotIn(RETURN_TILE_ENV, seen_envs[1])

    def test_supervise_logs_drm_hotplug_restart_as_info(self):
        with self.assertLogs("whale-supervisor", level="INFO") as logs:
            result = supervisor.supervise(
                [sys.executable, "-c", f"import sys; sys.exit({DRM_HOTPLUG_RESTART_STATUS})"],
                "Whale test",
            )
        self.assertEqual(result, DRM_HOTPLUG_RESTART_STATUS)
        self.assertTrue(any("DRM output restart" in entry for entry in logs.output))
        self.assertFalse(any("ERROR" in entry for entry in logs.output))

    def test_supervise_keeps_monitoring_hotplug_after_ready_fd_closes(self):
        r_fd, w_fd = os.pipe()
        self.addCleanup(lambda: os.close(r_fd))
        self.addCleanup(lambda: os.close(w_fd))

        class FakeMonitor:
            def fileno(self):
                return r_fd

            def handle_event(self):
                os.read(r_fd, 16)
                return True

        script = (
            "import os, time; "
            "fd = int(os.environ['WHALE_STARTUP_READY_FD']); "
            "os.write(fd, b'1'); os.close(fd); time.sleep(10)"
        )
        timer = threading.Timer(0.2, lambda: os.write(w_fd, b"1"))
        timer.start()
        self.addCleanup(timer.cancel)

        result = supervisor.supervise(
            [sys.executable, "-c", script],
            "Whale test",
            startup_timeout=5,
            hotplug_monitor=FakeMonitor(),
        )
        self.assertEqual(result, DRM_HOTPLUG_RESTART_STATUS)

    def test_native_keyboard_mode_does_not_mask_exception_on_restore(self):
        side_effects = [
            subprocess.CompletedProcess(supervisor.NATIVE_KEYBOARD_MODE, 0),
            subprocess.TimeoutExpired(supervisor.NATIVE_KEYBOARD_MODE, supervisor.KEYBOARD_MODE_TIMEOUT),
        ]
        with patch.object(supervisor.subprocess, "run", side_effect=side_effects) as mock_run:
            with self.assertRaises(supervisor.ShutdownRequested):
                with supervisor.native_keyboard_mode():
                    raise supervisor.ShutdownRequested(signal.SIGTERM)
        self.assertEqual(mock_run.call_count, 2)
        for call in mock_run.call_args_list:
            self.assertEqual(call.kwargs.get("timeout"), supervisor.KEYBOARD_MODE_TIMEOUT)

    def test_rotate_native_output_log_rotates_and_continues_writing(self):
        with tempfile.TemporaryDirectory() as directory:
            log_path = Path(directory) / "supervisor.log"
            with (patch.object(supervisor, "SUPERVISOR_LOG_MAX_BYTES", 32),
                  supervisor.native_output_log(log_path)):
                supervisor.LOG.info("first-entry-" + ("x" * 64))
                self.assertTrue(supervisor.rotate_native_output_log())
                supervisor.LOG.info("second-entry")
                backup = log_path.with_suffix(".log.1")
                self.assertTrue(backup.exists())
                self.assertIn("first-entry-", backup.read_text(encoding="utf-8"))
                self.assertIn("second-entry", log_path.read_text(encoding="utf-8"))

    def test_moonlight_labwc_launch_strips_internal_whale_env(self):
        with tempfile.TemporaryDirectory() as directory:
            fake_env = {
                "PATH": "/usr/bin",
                "DISPLAY": ":2",
                SUPERVISED_ENV: "1",
                RESTART_FOCUS_PATH_ENV: "/tmp/focus.json",
                X11_RECOVERY_ENV: "1",
                X11_FAILSAFE_ENV: "1",
                RETURN_ERROR_ENV: "xfce",
                RETURN_TILE_ENV: "builtin-1",
            }
            with patch.dict(os.environ, fake_env, clear=True):
                _cmd, env = supervisor.moonlight_labwc_launch(Path(directory))
            for key in (
                "DISPLAY", SUPERVISED_ENV, RESTART_FOCUS_PATH_ENV,
                X11_RECOVERY_ENV, X11_FAILSAFE_ENV, RETURN_ERROR_ENV, RETURN_TILE_ENV,
            ):
                self.assertNotIn(key, env)

    def test_xfce_shortcuts_imports_and_uses_background_query(self):
        from media_center import xfce_shortcuts
        from media_center.services.query import BackgroundQuery

        self.assertIs(xfce_shortcuts.BackgroundQuery, BackgroundQuery)


if __name__ == "__main__":
    unittest.main()
