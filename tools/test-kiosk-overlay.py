"""Unit tests for kiosk_bar CLI flags, OSK layout, and wtype key injection."""

from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from media_center.ui import kiosk_bar


class KioskOverlayCliTests(unittest.TestCase):
    def test_no_menu_defaults_to_false(self):
        args = kiosk_bar.build_parser().parse_args([])
        self.assertFalse(args.no_menu)
        self.assertEqual(args.title, "Web")

    def test_no_menu_flag_sets_true(self):
        args = kiosk_bar.build_parser().parse_args(["--title", "YouTube", "--no-menu"])
        self.assertTrue(args.no_menu)
        self.assertEqual(args.title, "YouTube")

    def test_main_forwards_no_menu_to_run_bar(self):
        with patch.object(kiosk_bar, "run_bar", return_value=0) as mock_run:
            rc = kiosk_bar.main(["--title", "Web", "--no-menu"])
        self.assertEqual(rc, 0)
        mock_run.assert_called_once_with(
            title="Web",
            accent="#88a9ff",
            exit_command="labwc --exit",
            scale=None,
            no_menu=True,
        )


class KioskOskLayoutTests(unittest.TestCase):
    def test_letters_lowercase_and_uppercase(self):
        lower = kiosk_bar.keyboard_rows(upper=False, symbols=False)
        self.assertEqual(len(lower), 4)
        self.assertIn("qwertyuiop/", lower)
        self.assertIn("asdfghjklñ:", lower)

        upper = kiosk_bar.keyboard_rows(upper=True, symbols=False)
        self.assertEqual(upper, [row.upper() for row in lower])
        self.assertIn("ASDFGHJKLÑ:", upper)

    def test_symbols_pages_include_spanish_accents(self):
        page1 = kiosk_bar.keyboard_rows(symbols=True, symbol_page=1)
        joined1 = "".join(page1)
        for ch in "áéíóúñüÁÉÍÓÚÑÜ":
            self.assertIn(ch, joined1)

        page2 = kiosk_bar.keyboard_rows(symbols=True, symbol_page=2)
        joined2 = "".join(page2)
        for ch in "¡¿…«»":
            self.assertIn(ch, joined2)

    def test_controls_for_letters_and_symbol_pages(self):
        self.assertEqual(
            kiosk_bar.keyboard_controls(symbols=False),
            [("Mayús", 4), ("Símbolos", 4), ("Espacio", 14)],
        )
        self.assertEqual(
            kiosk_bar.keyboard_controls(symbols=True, symbol_page=1),
            [("Letras", 4), ("Más", 4), ("Espacio", 14)],
        )
        self.assertEqual(
            kiosk_bar.keyboard_controls(symbols=True, symbol_page=2),
            [("Letras", 4), ("Anterior", 4), ("Espacio", 14)],
        )


class KioskWtypeInjectionTests(unittest.TestCase):
    def test_build_wtype_command_special_and_text_keys(self):
        self.assertEqual(kiosk_bar.build_wtype_command("Borrar"), ["wtype", "-k", "BackSpace"])
        self.assertEqual(kiosk_bar.build_wtype_command("BackSpace"), ["wtype", "-k", "BackSpace"])
        self.assertEqual(kiosk_bar.build_wtype_command("Intro"), ["wtype", "-k", "Return"])
        self.assertEqual(kiosk_bar.build_wtype_command("Return"), ["wtype", "-k", "Return"])
        self.assertEqual(kiosk_bar.build_wtype_command("Espacio"), ["wtype", "--", " "])
        self.assertEqual(kiosk_bar.build_wtype_command("ñ"), ["wtype", "--", "ñ"])
        self.assertEqual(kiosk_bar.build_wtype_command("-"), ["wtype", "--", "-"])
        self.assertEqual(kiosk_bar.build_wtype_command(""), [])

    def test_inject_key_invokes_popen(self):
        with patch.object(kiosk_bar.subprocess, "Popen") as mock_popen:
            self.assertTrue(kiosk_bar.inject_key("á"))
        mock_popen.assert_called_once_with(
            ["wtype", "--", "á"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    def test_inject_key_handles_missing_binary_and_oserror(self):
        with patch.object(kiosk_bar.subprocess, "Popen", side_effect=FileNotFoundError):
            self.assertFalse(kiosk_bar.inject_key("a"))
        with patch.object(kiosk_bar.subprocess, "Popen", side_effect=OSError("boom")):
            self.assertFalse(kiosk_bar.inject_key("Intro"))
        with patch.object(kiosk_bar.subprocess, "Popen") as mock_popen:
            self.assertFalse(kiosk_bar.inject_key(""))
            mock_popen.assert_not_called()


if __name__ == "__main__":
    unittest.main()
