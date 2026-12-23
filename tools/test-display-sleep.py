#!/usr/bin/env python3
"""Unit tests for display sleep options and DPMS dispatch."""

from __future__ import annotations

import unittest
from unittest.mock import patch

from media_center.services import display_sleep


class DisplaySleepTests(unittest.TestCase):
    def test_options_match_specification(self) -> None:
        self.assertEqual(
            display_sleep.SCREEN_SLEEP_OPTIONS,
            (
                (0, "Sin apagado"),
                (5, "5 min"),
                (15, "15 min"),
                (30, "30 min"),
                (60, "1 h"),
                (120, "2 h"),
            ),
        )

    def test_normalize_screen_sleep_minutes(self) -> None:
        for minutes in (0, 5, 15, 30, 60, 120):
            self.assertEqual(display_sleep.normalize_screen_sleep_minutes(minutes), minutes)
            self.assertEqual(display_sleep.normalize_screen_sleep_minutes(str(minutes)), minutes)
        for invalid in (-5, 1, 10, 45, 90, "abc", None):
            self.assertEqual(display_sleep.normalize_screen_sleep_minutes(invalid), 0)

    def test_screen_sleep_label(self) -> None:
        self.assertEqual(display_sleep.screen_sleep_label(0), "Sin apagado")
        self.assertEqual(display_sleep.screen_sleep_label(5), "5 min")
        self.assertEqual(display_sleep.screen_sleep_label(15), "15 min")
        self.assertEqual(display_sleep.screen_sleep_label(30), "30 min")
        self.assertEqual(display_sleep.screen_sleep_label(60), "1 h")
        self.assertEqual(display_sleep.screen_sleep_label(120), "2 h")
        self.assertEqual(display_sleep.screen_sleep_label(999), "Sin apagado")

    def test_set_display_dpms_routes_by_backend(self) -> None:
        with patch.object(display_sleep, "set_drm_dpms", return_value=True) as drm_mock, \
             patch.object(display_sleep, "set_x11_dpms", return_value=True) as x11_mock:
            self.assertTrue(display_sleep.set_display_dpms(False, native_display=True))
            drm_mock.assert_called_once_with(False)
            x11_mock.assert_not_called()

        with patch.object(display_sleep, "set_drm_dpms", return_value=True) as drm_mock, \
             patch.object(display_sleep, "set_x11_dpms", return_value=True) as x11_mock:
            self.assertTrue(display_sleep.set_display_dpms(True, native_display=False))
            x11_mock.assert_called_once_with(True)
            drm_mock.assert_not_called()


if __name__ == "__main__":
    unittest.main()
