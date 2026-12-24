"""Catalog regressions using temporary files and the normal load path."""

import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from media_center.config import load_config
from media_center.services import tile_catalog as catalog_mod
from media_center.ui import main_window as ui


def tile(tile_id="custom-1", **fields):
    return {
        "id": tile_id,
        "name": "Custom",
        "description": "",
        "icon": "",
        "type": "command",
        "value": "/bin/true",
        **fields,
    }


class TileCatalogTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "tiles.json"
        catalog_path = patch.object(catalog_mod, "tile_catalog_path", return_value=self.path)
        catalog_path.start()
        self.addCleanup(catalog_path.stop)
        self.config = load_config(None)

    def write(self, payload):
        data = (json.dumps(payload, ensure_ascii=False) + "\n").encode()
        self.path.write_bytes(data)
        return data

    def load(self):
        return catalog_mod.load_tile_catalog(self.config)

    def test_partial_catalog_uses_valid_entries_without_rewriting(self):
        moonlight = tile("builtin-0", type="builtin", value="moonlight")
        invalid = [
            None, "bad", ["id"], tile("wrong-value", value=7),
            tile("wrong-flag", background="false"), tile("wrong-type", type="other"),
            tile("unknown-builtin", type="builtin", value="unknown"),
            tile("", name="Blank ID"), tile("custom-1", name="Duplicate"),
        ]
        data = self.write({"version": 1, "tiles": [moonlight, tile(), *invalid, tile("custom-2")]})
        with self.assertLogs(catalog_mod.__name__, level="WARNING"):
            catalog = self.load()
        self.assertEqual([item["id"] for item in catalog], ["builtin-0", "custom-1", "custom-2"])
        self.assertEqual(catalog[0]["type"], "command")
        self.assertEqual(catalog[1]["name"], "Custom")
        self.assertEqual(self.path.read_bytes(), data)

    def test_legacy_complete_catalog_migrates_atomically(self):
        self.write({
            "tiles": [
                tile("builtin-0", type="builtin", value="moonlight"),
                tile("builtin-2", type="builtin", value="desktop", name="Salir al escritorio"),
            ]
        })
        catalog = self.load()
        self.assertEqual(catalog[0]["type"], "command")
        self.assertEqual(catalog[1]["name"], "Ver escritorio")
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8")), {"version": 1, "tiles": catalog})

    def test_migration_write_failure_keeps_loaded_tiles(self):
        data = self.write({"version": 1, "tiles": [tile("builtin-0", type="builtin", value="moonlight")]})
        with (patch.object(catalog_mod, "save_tile_catalog", side_effect=OSError("read-only")),
              self.assertLogs(catalog_mod.__name__, level="WARNING")):
            catalog = self.load()
        self.assertEqual([item["id"] for item in catalog], ["builtin-0"])
        self.assertEqual(catalog[0]["type"], "command")
        self.assertEqual(self.path.read_bytes(), data)

    def test_bad_document_uses_defaults_without_rewriting(self):
        future = json.dumps({"version": 2, "tiles": [tile()]}).encode()
        boolean_version = json.dumps({"version": True, "tiles": [tile()]}).encode()
        for data in (b"{", b"\xff", b"null", b"[]", b'{"version":1,"tiles":{}}', boolean_version, future):
            with self.subTest(data=data), self.assertLogs(catalog_mod.__name__, level="WARNING"):
                self.path.write_bytes(data)
                self.assertEqual(self.load(), self.default_catalog())
                self.assertEqual(self.path.read_bytes(), data)

    def test_missing_catalog_uses_defaults_without_creating_file(self):
        self.assertEqual(self.load(), self.default_catalog())
        self.assertFalse(self.path.exists())

    def test_legacy_firefox_and_jellyfin_tiles_migrate_to_wpe_kiosk(self):
        self.write({
            "version": 1,
            "tiles": [
                tile("builtin-1", type="builtin", value="jellyfin"),
                tile("custom-ff", value="firefox --kiosk https://example.com/tv", kiosk=False),
                tile("custom-esr", value="firefox-esr https://192.168.0.13:9443/"),
            ],
        })
        catalog = self.load()
        self.assertEqual(catalog[0]["value"], "xdg-open http://localhost:8096")
        self.assertTrue(catalog[0]["kiosk"])
        self.assertEqual(catalog[1]["value"], "xdg-open https://example.com/tv")
        self.assertTrue(catalog[1]["kiosk"])
        self.assertEqual(catalog[2]["value"], "xdg-open https://192.168.0.13:9443/")
        self.assertTrue(catalog[2]["kiosk"])
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8")), {"version": 1, "tiles": catalog})

    def default_catalog(self):
        with patch.object(catalog_mod, "tile_catalog_path", return_value=self.path.with_name("missing.json")):
            return self.load()


class CarouselOrderTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "carousel-order.json"
        order_path = patch.object(catalog_mod, "carousel_order_path", return_value=self.path)
        order_path.start()
        self.addCleanup(order_path.stop)

    def test_legacy_load_uses_catalog_order_for_duplicate_names_and_defers_migration(self):
        catalog = [tile("first", name="Same"), tile("second", name="Other"), tile("third", name="Same")]
        old = b'{"order":["Other","Same","Same","Missing"]}'
        self.path.write_bytes(old)
        indices = catalog_mod.load_carousel_order(catalog)
        self.assertEqual(indices, [1, 0, 2])
        self.assertEqual(self.path.read_bytes(), old)

        catalog_mod.write_carousel_order([catalog[i]["id"] for i in indices])
        data = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(data, {"version": 2, "order": ["second", "first", "third"]})
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])
        self.assertEqual(catalog_mod.load_carousel_order(catalog), indices)

    def test_ids_keep_order_after_rename_and_ignore_deleted_entries(self):
        catalog_mod.write_carousel_order(["deleted", "second", "first", "second"])
        catalog = [tile("first", name="Renamed"), tile("second", name="Renamed"), tile("new", name="New")]
        self.assertEqual(catalog_mod.load_carousel_order(catalog), [1, 0, 2])

    def test_unknown_order_version_uses_catalog_order_without_writing(self):
        old = b'{"version":3,"order":["second","first"]}'
        self.path.write_bytes(old)
        self.assertEqual(catalog_mod.load_carousel_order([tile("first"), tile("second")]), [0, 1])
        self.assertEqual(self.path.read_bytes(), old)

    def test_builtin_ids_stay_attached_to_their_actions_when_defaults_are_reordered(self):
        with (patch.object(catalog_mod, "DEFAULT_BUILTIN_TILES", tuple(reversed(catalog_mod.DEFAULT_BUILTIN_TILES))),
              patch.object(catalog_mod, "tile_catalog_path", return_value=self.path.with_name("missing.json"))):
            catalog = catalog_mod.load_tile_catalog(load_config(None))
        self.assertEqual([(item["id"], item["value"]) for item in catalog[:2]],
                         [("builtin-2", "desktop"), ("builtin-1", "bluetooth")])
        self.assertEqual(catalog[2]["id"], "builtin-0")


class TileEditorConflictTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "tiles.json"
        catalog_path = patch.object(catalog_mod, "tile_catalog_path", return_value=self.path)
        catalog_path.start()
        self.addCleanup(catalog_path.stop)
        self.order_path = self.path.with_name("carousel-order.json")
        order_path = patch.object(catalog_mod, "carousel_order_path", return_value=self.order_path)
        order_path.start()
        self.addCleanup(order_path.stop)

    def revisions(self):
        return catalog_mod.tile_revision(self.path), catalog_mod.tile_revision(self.order_path)

    def test_second_editor_cannot_overwrite_first(self):
        initial = self.revisions()
        catalog_mod.save_tile_editor([tile("first")], initial)
        saved = self.revisions()
        with self.assertRaises(catalog_mod.TileRevisionConflict):
            catalog_mod.save_tile_editor([tile("second")], initial)
        self.assertEqual(self.revisions(), saved)

    def test_editor_detects_order_only_change(self):
        initial = self.revisions()
        carousel = SimpleNamespace(
            catalog=[tile("first")],
            tile_app_indices=[0],
            order_revision=initial[1],
            _order_path=ui.CarouselHomePage._order_path,
            _write_order=ui.CarouselHomePage._write_order,
        )
        ui.CarouselHomePage._save_order(carousel)
        saved = self.revisions()
        self.assertEqual(carousel.order_revision, saved[1])
        with self.assertRaises(catalog_mod.TileRevisionConflict):
            catalog_mod.save_tile_editor([tile("second")], initial)
        self.assertEqual(self.revisions(), saved)

    def test_failed_order_write_restores_exact_catalog(self):
        self.path.write_text(json.dumps({"version": 1, "tiles": [tile("first")]}), encoding="utf-8")
        initial = self.revisions()
        with patch.object(catalog_mod, "write_carousel_order", side_effect=OSError("write failed")):
            with self.assertRaisesRegex(OSError, "write failed"):
                catalog_mod.save_tile_editor([tile("second")], initial)
        self.assertEqual(self.revisions(), initial)

    def test_main_window_reexports_and_carousel_delegation(self):
        self.assertIs(ui.load_tile_catalog, catalog_mod.load_tile_catalog)
        self.assertIs(ui.save_tile_catalog, catalog_mod.save_tile_catalog)
        self.assertIs(ui.TileRevisionConflict, catalog_mod.TileRevisionConflict)
        self.assertIs(ui._tile_write_lock, catalog_mod.tile_write_lock)
        self.assertIs(ui._tile_revision, catalog_mod.tile_revision)
        self.assertIs(ui._check_tile_revision, catalog_mod.check_tile_revision)
        self.assertIs(ui._save_tile_editor, catalog_mod.save_tile_editor)

        catalog = [tile("first"), tile("second")]
        ui.CarouselHomePage._write_order(["second", "first"])
        self.assertEqual(ui.CarouselHomePage._load_order(catalog), [1, 0])


if __name__ == "__main__":
    unittest.main()
