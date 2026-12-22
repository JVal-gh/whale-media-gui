"""Regression checks for controller ownership and supervised handoffs."""

import errno
import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from PySide6.QtCore import QCoreApplication
from evdev import ecodes as ec

from media_center import supervisor
from media_center.handoff import HANDOFF_EXIT_STATUS, REQUEST_PATH_ENV, RETURN_ERROR_ENV, RETURN_TILE_ENV
from media_center.input.controller import Controller


class ControllerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QCoreApplication.instance() or QCoreApplication([])

    def setUp(self):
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


class SupervisorTests(unittest.TestCase):
    def test_action_return_and_failure_restore_tile(self):
        from pathlib import Path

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

    def test_invalid_request_restarts_once(self):
        action = Mock()
        with patch.object(supervisor, "launch_eglfs", return_value=HANDOFF_EXIT_STATUS) as whale:
            self.assertEqual(supervisor.run_session_handoffs([], "eglfs", {"xfce": action}), 1)
        self.assertEqual(whale.call_count, 2)
        action.assert_not_called()


if __name__ == "__main__":
    unittest.main()
