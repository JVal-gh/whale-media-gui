#!/usr/bin/env python3
"""Tests for media_center.services.updater and the Updates QML overlay."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import sys
import tarfile
import tempfile
import threading
import time

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from media_center.services.updater import (  # noqa: E402
    INSTALL_ROOT_ENV,
    PENDING_BOOT_FILE,
    RELEASE_FILE,
    apply_system_updates_with_sudo,
    apply_update,
    check_for_updates,
    clear_pending_system_updates,
    confirm_boot_ok,
    detect_install_layout,
    handle_failed_boot,
    parse_version,
    rollback_to_previous,
)


def _make_repo_tarball(
    *,
    version: str,
    broken_syntax: bool = False,
    install_sh_content: str = "#!/bin/bash\necho v1\n",
) -> bytes:
    buf = io.BytesIO()
    prefix = f"whale-media-gui-{version}"
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        files = {
            f"{prefix}/pyproject.toml": (
                f'[project]\nname = "media-center-ui"\nversion = "{version}"\n'
            ),
            f"{prefix}/install.sh": install_sh_content,
            f"{prefix}/src/media_center/__init__.py": f'__version__ = "{version}"\n',
            f"{prefix}/src/media_center/config.py": (
                "def load_config(path):\n    return {}\n"
                if not broken_syntax
                else "def load_config(path):\n    return {\n"
            ),
            f"{prefix}/src/media_center/handoff.py": "HANDOFF_EXIT_STATUS = 42\n",
        }
        for name, content in files.items():
            data = content.encode("utf-8")
            info = tarfile.TarInfo(name=name)
            info.size = len(data)
            info.mode = 0o644
            tf.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def _write_direct_install(root: Path, version: str, *, system_hashes: dict[str, str] | None = None) -> None:
    pkg = root / "src" / "media_center"
    pkg.mkdir(parents=True, exist_ok=True)
    (pkg / "__init__.py").write_text(f'__version__ = "{version}"\n', encoding="utf-8")
    (pkg / "config.py").write_text("def load_config(path):\n    return {}\n", encoding="utf-8")
    (pkg / "handoff.py").write_text("HANDOFF_EXIT_STATUS = 42\n", encoding="utf-8")
    (root / "pyproject.toml").write_text(
        f'[project]\nname = "media-center-ui"\nversion = "{version}"\n', encoding="utf-8"
    )
    meta = {
        "version": version,
        "ref": f"v{version}",
        "commit": "aaa1111",
        "channel": "install",
    }
    if system_hashes is not None:
        meta["system_files_sha256"] = system_hashes
    (root / RELEASE_FILE).write_text(json.dumps(meta, indent=2), encoding="utf-8")


class _MockGitHubState:
    def __init__(self) -> None:
        self.routes: dict[str, tuple[int, str, bytes]] = {}


def _start_mock_server(state: _MockGitHubState):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            path = self.path.split("?", 1)[0]
            if path in state.routes:
                code, ctype, body = state.routes[path]
            else:
                code, ctype, body = 404, "application/json", b'{"message": "Not Found"}'
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, _format, *_args):
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    return server, base


def _can_create_symlinks() -> bool:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        target = root / "target"
        target.mkdir()
        link = root / "link"
        try:
            os.symlink(str(target), str(link))
            return True
        except OSError:
            return False


def test_parse_version() -> None:
    assert parse_version("v0.0.14.10") > parse_version("v0.0.14.2")
    assert parse_version("0.0.15") > parse_version("v0.0.14.9")
    assert parse_version("v0.0.14.2") == parse_version("0.0.14.2")
    print("[OK] parse_version ordering")


def test_git_repo_is_readonly() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _write_direct_install(root, "0.0.14.2")
        (root / ".git").mkdir()
        layout = detect_install_layout(root)
        assert layout.mode == "readonly", layout
        assert not layout.can_update, layout
        assert layout.blocked_reason, layout
    print("[OK] git repo detection (readonly)")


def test_mock_http_check_and_direct_update_rollback(base: str, state: _MockGitHubState) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _write_direct_install(root, "0.0.14.2", system_hashes={"install.sh": "oldhash"})

        tar_v15 = _make_repo_tarball(version="0.0.15", install_sh_content="#!/bin/bash\necho v2\n")
        state.routes = {
            "/repos/test/whale/releases/latest": (
                200,
                "application/json",
                json.dumps({"tag_name": "v0.0.14.2", "target_commitish": "1111111"}).encode("utf-8"),
            ),
            "/repos/test/whale/tags": (
                200,
                "application/json",
                json.dumps(
                    [
                        {"name": "v0.0.14.2", "commit": {"sha": "1111111aaaaaaa"}},
                        {"name": "v0.0.15", "commit": {"sha": "2222222bbbbbbb"}},
                    ]
                ).encode("utf-8"),
            ),
            "/test/whale/tar.gz/refs/tags/v0.0.15": (200, "application/gzip", tar_v15),
        }

        layout = detect_install_layout(root)
        assert layout.mode == "direct"
        assert layout.can_update
        assert not layout.has_rollback

        # Releases channel sees only published GitHub Releases (v0.0.14.2 -> up to date).
        rel_check = check_for_updates(
            repo="test/whale",
            channel="releases",
            layout=layout,
            api_base=base,
            archive_base=base,
        )
        assert rel_check.ok and not rel_check.update_available, rel_check

        # Tags channel sees the newer v0.0.15 tag even before a Release is created.
        check = check_for_updates(
            repo="test/whale",
            channel="tags",
            layout=layout,
            api_base=base,
            archive_base=base,
        )
        assert check.ok and check.update_available, check
        assert check.available_version == "0.0.15"
        assert check.ref == "v0.0.15"

        res = apply_update(check, layout=layout, channel="tags")
        assert res.ok, res
        assert res.version == "0.0.15"
        assert "install.sh" in res.system_warning, res
        assert res.needs_sudo is True, res
        assert res.pending_system_dir and Path(res.pending_system_dir).is_dir(), res
        clear_pending_system_updates(detect_install_layout(root))
        assert not Path(res.pending_system_dir).exists()
        assert (root / PENDING_BOOT_FILE).is_file()

        after = detect_install_layout(root)
        assert after.installed_version == "0.0.15"
        assert after.previous_version == "0.0.14.2"
        assert after.has_rollback

        # Auto-rollback when pending_boot.json is still present
        reverted, notice = handle_failed_boot(root)
        assert reverted and "0.0.14.2" in notice, (reverted, notice)
        assert not (root / PENDING_BOOT_FILE).is_file()
        assert detect_install_layout(root).installed_version == "0.0.14.2"

        # Update again, confirm boot ok, then manual rollback offline
        res2 = apply_update(check, layout=detect_install_layout(root), channel="releases")
        assert res2.ok, res2
        assert confirm_boot_ok(root) is True
        assert not (root / PENDING_BOOT_FILE).is_file()

        # Clear routes to prove rollback is 100% offline
        state.routes = {}
        rb = rollback_to_previous(detect_install_layout(root), auto=False)
        assert rb.ok, rb
        assert detect_install_layout(root).installed_version == "0.0.14.2"
        assert detect_install_layout(root).previous_version == "0.0.15"
    print("[OK] mock HTTP tags fallback + direct update + system warning + auto/manual rollback")


def test_broken_tarball_rejected(base: str, state: _MockGitHubState) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _write_direct_install(root, "0.0.14.2")
        bad_tar = _make_repo_tarball(version="0.0.99", broken_syntax=True)
        state.routes = {
            "/repos/test/whale/releases/latest": (
                200,
                "application/json",
                json.dumps(
                    {
                        "tag_name": "v0.0.99",
                        "target_commitish": "deadbee",
                        "tarball_url": f"{base}/bad.tar.gz",
                    }
                ).encode("utf-8"),
            ),
            "/bad.tar.gz": (200, "application/gzip", bad_tar),
        }
        layout = detect_install_layout(root)
        check = check_for_updates(
            repo="test/whale", channel="releases", layout=layout, api_base=base, archive_base=base
        )
        assert check.ok and check.update_available
        res = apply_update(check, layout=layout, channel="releases")
        assert not res.ok, res
        assert detect_install_layout(root).installed_version == "0.0.14.2"
        assert not (root / PENDING_BOOT_FILE).is_file()
    print("[OK] broken tarball rejected by prevalidation")


def test_branch_check(base: str, state: _MockGitHubState) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _write_direct_install(root, "0.0.14.2")
        state.routes = {
            "/repos/test/whale/commits/refactor/stability": (
                200,
                "application/json",
                json.dumps({"sha": "bbb2222999999999"}).encode("utf-8"),
            ),
        }
        check = check_for_updates(
            repo="test/whale",
            channel="branch",
            branch="refactor/stability",
            layout=detect_install_layout(root),
            api_base=base,
            archive_base=base,
        )
        assert check.ok and check.update_available, check
        assert check.commit == "bbb2222"
    print("[OK] branch commit update check")


def test_direct_rollback_without_initial_release_json(base: str, state: _MockGitHubState) -> None:
    """Reproduces /home/user/whale-native having pyproject.toml (0.0.14.2) without release.json."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _write_direct_install(root, "0.0.14.2")
        (root / RELEASE_FILE).unlink()
        tar_v15 = _make_repo_tarball(version="0.0.15")
        state.routes = {
            "/repos/test/whale/releases/latest": (
                200,
                "application/json",
                json.dumps(
                    {
                        "tag_name": "v0.0.15",
                        "target_commitish": "1234567",
                        "tarball_url": f"{base}/v15-norel.tar.gz",
                    }
                ).encode("utf-8"),
            ),
            "/v15-norel.tar.gz": (200, "application/gzip", tar_v15),
        }

        check = check_for_updates(
            repo="test/whale", channel="releases", layout=detect_install_layout(root), api_base=base, archive_base=base
        )
        assert check.ok and check.update_available
        assert apply_update(check, layout=detect_install_layout(root), channel="releases").ok
        assert confirm_boot_ok(root) is True
        assert detect_install_layout(root).installed_version == "0.0.15"

        # Rollback back to 0.0.14.2 -> version must be 0.0.14.2 and 0.0.15 must show as available again.
        rb1 = rollback_to_previous(detect_install_layout(root), auto=False)
        assert rb1.ok, rb1
        after_rb1 = detect_install_layout(root)
        assert after_rb1.installed_version == "0.0.14.2", after_rb1
        assert after_rb1.previous_version == "0.0.15", after_rb1
        check_again = check_for_updates(
            repo="test/whale", channel="releases", layout=after_rb1, api_base=base, archive_base=base
        )
        assert check_again.ok and check_again.update_available, check_again

        # Second rollback swaps cleanly back to 0.0.15.
        rb2 = rollback_to_previous(after_rb1, auto=False)
        assert rb2.ok, rb2
        assert detect_install_layout(root).installed_version == "0.0.15"
        assert detect_install_layout(root).previous_version == "0.0.14.2"
    print("[OK] direct rollback without initial release.json (no stale version)")


def test_symlink_layout(base: str, state: _MockGitHubState) -> None:
    if not _can_create_symlinks():
        print("[SKIP] symlink layout (OS denied symlink creation)")
        return
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        b1 = root / "build.0001"
        _write_direct_install(b1, "0.0.14.2")
        os.symlink(str(b1), str(root / "current"))

        tar_v15 = _make_repo_tarball(version="0.0.15")
        state.routes = {
            "/repos/test/whale/releases/latest": (
                200,
                "application/json",
                json.dumps(
                    {
                        "tag_name": "v0.0.15",
                        "target_commitish": "1234567",
                        "tarball_url": f"{base}/v15.tar.gz",
                    }
                ).encode("utf-8"),
            ),
            "/v15.tar.gz": (200, "application/gzip", tar_v15),
        }

        layout = detect_install_layout(root)
        assert layout.mode == "symlink" and layout.can_update
        check = check_for_updates(
            repo="test/whale", channel="releases", layout=layout, api_base=base, archive_base=base
        )
        assert check.ok and check.update_available
        res = apply_update(check, layout=layout, channel="releases")
        assert res.ok, res
        assert (root / "current").is_symlink()
        assert (root / "previous").is_symlink()
        assert detect_install_layout(root).installed_version == "0.0.15"
        assert detect_install_layout(root).previous_version == "0.0.14.2"

        rb = rollback_to_previous(detect_install_layout(root), auto=False)
        assert rb.ok, rb
        assert detect_install_layout(root).installed_version == "0.0.14.2"
        assert detect_install_layout(root).previous_version == "0.0.15"
    print("[OK] symlink layout atomic switch + rollback")


def test_qml_updates_overlay() -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("QT_QUICK_BACKEND", "software")
    from PySide6.QtCore import QCoreApplication, QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    from media_center.ui.qml_overlays import (
        THEME_OPTIONS_OVERLAY_QML_PATH,
        register_overlay_qml_types,
    )

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _write_direct_install(root, "0.0.15")
        _write_direct_install(root / "rollback" / "previous", "0.0.14.2")
        os.environ[INSTALL_ROOT_ENV] = str(root)
        try:
            app = QGuiApplication.instance() or QGuiApplication([sys.argv[0]])
            register_overlay_qml_types()
            engine = QQmlEngine()
            comp = QQmlComponent(engine, QUrl.fromLocalFile(str(THEME_OPTIONS_OVERLAY_QML_PATH)))
            assert comp.status() == QQmlComponent.Status.Ready, comp.errorString()
            item = comp.create()
            assert item is not None
            ctrl = item.findChild(object, "optionsController")
            assert ctrl is not None

            restarts: list[bool] = []
            item.updateRestartRequested.connect(lambda: restarts.append(True))

            item.openPage("updates")
            assert item.property("page") == "updates"
            assert ctrl.property("installedVersion") == "0.0.15"
            assert ctrl.property("previousVersion") == "0.0.14.2"
            assert ctrl.property("hasRollback") is True
            assert ctrl.property("updateChannel") == "releases"
            ctrl.toggleUpdateChannel()
            assert ctrl.property("updateChannel") == "tags"
            ctrl.toggleUpdateChannel()
            assert ctrl.property("updateChannel") == "branch"
            ctrl.toggleUpdateChannel()
            assert ctrl.property("updateChannel") == "releases"

            # Navigate to row 2 (Rollback) -> open confirm modal -> accept
            item.moveFocus(0, 1)
            item.moveFocus(0, 1)
            assert item.property("listIndex") == 2
            item.activateFocused()
            assert item.property("updateConfirmMode") == "rollback"
            item.activateFocused()

            deadline = time.monotonic() + 5.0
            while not restarts and time.monotonic() < deadline:
                QCoreApplication.processEvents()
                time.sleep(0.02)

            assert restarts, "Expected updateRestartRequested after rollback"
            assert detect_install_layout(root).installed_version == "0.0.14.2"
            item.deleteLater()
            del comp
            del engine
            _ = app
        finally:
            os.environ.pop(INSTALL_ROOT_ENV, None)
    print("[OK] QML ThemeOptionsOverlay updates page + rollback confirmation")


def test_apply_system_updates_with_sudo() -> None:
    import getpass
    import subprocess

    with tempfile.TemporaryDirectory() as tmp:
        pending = Path(tmp) / "pending_system"
        rule_dir = pending / "packaging"
        rule_dir.mkdir(parents=True)
        (rule_dir / "72-whale-uinput.rules").write_text('KERNEL=="uinput"\n', encoding="utf-8")

        captured = {}

        def fake_run(argv, **kwargs):
            captured["argv"] = argv
            captured["input"] = kwargs.get("input")
            return subprocess.CompletedProcess(argv, 0, "", "")

        ok, msg = apply_system_updates_with_sudo(pending, getpass.getuser(), "secret123", runner=fake_run)
        assert ok, msg
        assert captured["argv"][:4] == ["sudo", "-S", "-k", "-p"]
        assert captured["input"] == "secret123\n"
        assert not pending.exists()
    print("[OK] apply_system_updates_with_sudo stdin auth + cleanup")


def main() -> int:
    state = _MockGitHubState()
    server, base = _start_mock_server(state)
    try:
        test_parse_version()
        test_git_repo_is_readonly()
        test_mock_http_check_and_direct_update_rollback(base, state)
        test_broken_tarball_rejected(base, state)
        test_branch_check(base, state)
        test_direct_rollback_without_initial_release_json(base, state)
        test_symlink_layout(base, state)
    finally:
        server.shutdown()
        server.server_close()
    test_apply_system_updates_with_sudo()
    test_qml_updates_overlay()
    print("ALL UPDATER TESTS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
