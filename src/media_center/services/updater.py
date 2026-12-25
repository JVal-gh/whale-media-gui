"""Self-update and rollback service for Whale Media GUI (stdlib only)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import getpass
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib
from typing import Any
import urllib.error
import urllib.request


DEFAULT_REPO = "JVal-gh/whale-media-gui"
DEFAULT_CHANNEL = "releases"
VALID_CHANNELS = ("releases", "tags", "branch")
DEFAULT_BRANCH = "refactor/stability"
DEFAULT_API_BASE = "https://api.github.com"
DEFAULT_ARCHIVE_BASE = "https://github.com"
INSTALL_ROOT_ENV = "WHALE_INSTALL_ROOT"
DEFAULT_INSTALL_ROOT = Path.home() / ".local" / "share" / "whale-media-gui"
RELEASE_FILE = "release.json"
PENDING_BOOT_FILE = "pending_boot.json"
SYSTEM_TRACKED_FILES = (
    "install.sh",
    "packaging/70-whale-xbox.rules",
    "packaging/72-whale-uinput.rules",
    "packaging/systemd/whale-controller-monitor.service",
)
_USER_AGENT = "whale-media-gui-updater/1.0"
_VERSION_NUM_RE = re.compile(r"\d+")


@dataclass(frozen=True)
class InstallLayout:
    mode: str  # "symlink" | "direct" | "readonly"
    root: Path
    current_dir: Path | None
    previous_dir: Path | None
    current_src: Path | None
    installed_version: str
    installed_commit: str
    installed_ref: str
    previous_version: str
    has_rollback: bool
    can_update: bool
    blocked_reason: str = ""


@dataclass(frozen=True)
class UpdateCheckResult:
    ok: bool
    update_available: bool
    current_version: str
    available_version: str
    ref: str
    commit: str
    tarball_url: str
    system_warning: str = ""
    message: str = ""


@dataclass(frozen=True)
class UpdateActionResult:
    ok: bool
    version: str
    previous_version: str
    message: str
    system_warning: str = ""
    needs_sudo: bool = False
    system_files_changed: tuple[str, ...] = ()
    pending_system_dir: str = ""


def parse_version(raw: str) -> tuple[int, ...]:
    """Parse a version/tag string into a comparable numeric tuple."""
    text = str(raw or "").strip()
    if text.startswith(("v", "V")):
        text = text[1:]
    parts = [int(match) for match in _VERSION_NUM_RE.findall(text)]
    return tuple(parts)


def read_pyproject_version(root: Path | None) -> str:
    """Read [project].version from root/pyproject.toml, or empty string."""
    if root is None:
        return ""
    pyproject = Path(root) / "pyproject.toml"
    if not pyproject.is_file():
        return ""
    try:
        data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
        version = data.get("project", {}).get("version", "")
        return str(version).strip()
    except (OSError, tomllib.TOMLDecodeError):
        return ""


def compute_system_hashes(root: Path) -> dict[str, str]:
    """Compute SHA-256 digests for tracked system-level files under root."""
    root = Path(root)
    digests: dict[str, str] = {}
    for rel in SYSTEM_TRACKED_FILES:
        path = root / rel
        if not path.is_file():
            continue
        try:
            hasher = hashlib.sha256()
            hasher.update(path.read_bytes())
            digests[rel] = hasher.hexdigest()
        except OSError:
            continue
    return digests


def read_build_metadata(build_dir: Path | None) -> dict[str, Any]:
    """Read release.json metadata if present, falling back to pyproject.toml."""
    if build_dir is None:
        return {}
    build_path = Path(build_dir)
    release_path = build_path / RELEASE_FILE
    data: dict[str, Any] = {}
    if release_path.is_file():
        try:
            loaded = json.loads(release_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data = loaded
        except (OSError, ValueError):
            data = {}
    pyproject_version = read_pyproject_version(build_path)
    if pyproject_version:
        data["version"] = pyproject_version
    return data


def _is_valid_build_dir(path: Path | None) -> bool:
    if path is None:
        return False
    return (Path(path) / "src" / "media_center" / "__init__.py").is_file()


def _is_writable_dir(path: Path) -> bool:
    return path.is_dir() and os.access(path, os.W_OK | os.X_OK)


def _atomic_symlink(link_path: Path, target: Path | str) -> None:
    """Atomically create or replace link_path pointing to target."""
    link_path = Path(link_path)
    tmp_name = f".{link_path.name}.tmp.{os.getpid()}.{os.urandom(4).hex()}"
    tmp_link = link_path.parent / tmp_name
    try:
        os.symlink(str(target), str(tmp_link))
        os.replace(str(tmp_link), str(link_path))
    except BaseException:
        try:
            tmp_link.unlink()
        except OSError:
            pass
        raise


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
        os.replace(tmp_name, str(path))
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _detect_root_from_package() -> Path | None:
    """Infer installation root from the location of this module."""
    # services/updater.py -> media_center -> src -> <build_or_repo_root>
    pkg_root = Path(__file__).resolve().parents[3]
    parent = pkg_root.parent
    if pkg_root.name == "current" or pkg_root.name.startswith("build."):
        if (parent / "current").is_symlink():
            return parent
    return pkg_root


def detect_install_layout(install_root: Path | None = None) -> InstallLayout:
    """Detect whether Whale runs from a symlink slot layout, direct folder, or dev checkout."""
    if install_root is not None:
        root = Path(install_root)
    else:
        env_root = os.environ.get(INSTALL_ROOT_ENV, "").strip()
        if env_root:
            root = Path(env_root)
        elif (DEFAULT_INSTALL_ROOT / "current").is_symlink():
            root = DEFAULT_INSTALL_ROOT
        else:
            root = _detect_root_from_package() or DEFAULT_INSTALL_ROOT

    current_link = root / "current"
    previous_link = root / "previous"

    # Symlink layout (standard install.sh layout)
    if current_link.is_symlink():
        current_meta = read_build_metadata(current_link)
        has_rollback = _is_valid_build_dir(previous_link)
        previous_meta = read_build_metadata(previous_link) if has_rollback else {}
        can_update = _is_writable_dir(root)
        blocked = "" if can_update else "El directorio de instalación no tiene permisos de escritura."
        return InstallLayout(
            mode="symlink",
            root=root,
            current_dir=current_link,
            previous_dir=previous_link if has_rollback else previous_link,
            current_src=current_link / "src",
            installed_version=str(current_meta.get("version", "")),
            installed_commit=str(current_meta.get("commit", "")),
            installed_ref=str(current_meta.get("ref", "")),
            previous_version=str(previous_meta.get("version", "")),
            has_rollback=has_rollback,
            can_update=can_update,
            blocked_reason=blocked,
        )

    # Dev checkout (.git present) -> readonly
    if (root / ".git").exists():
        meta = read_build_metadata(root)
        return InstallLayout(
            mode="readonly",
            root=root,
            current_dir=root,
            previous_dir=None,
            current_src=root / "src" if (root / "src" / "media_center").is_dir() else None,
            installed_version=str(meta.get("version", "")),
            installed_commit=str(meta.get("commit", "")),
            installed_ref=str(meta.get("ref", "")),
            previous_version="",
            has_rollback=False,
            can_update=False,
            blocked_reason="Ejecución desde un repositorio Git de desarrollo; actualiza con git.",
        )

    # Direct folder layout (e.g. /home/user/whale-native)
    if _is_valid_build_dir(root):
        prev_dir = root / "rollback" / "previous"
        current_meta = read_build_metadata(root)
        has_rollback = _is_valid_build_dir(prev_dir)
        previous_meta = read_build_metadata(prev_dir) if has_rollback else {}
        can_update = _is_writable_dir(root)
        blocked = "" if can_update else "El directorio de instalación no tiene permisos de escritura."
        return InstallLayout(
            mode="direct" if can_update else "readonly",
            root=root,
            current_dir=root,
            previous_dir=prev_dir,
            current_src=root / "src",
            installed_version=str(current_meta.get("version", "")),
            installed_commit=str(current_meta.get("commit", "")),
            installed_ref=str(current_meta.get("ref", "")),
            previous_version=str(previous_meta.get("version", "")),
            has_rollback=has_rollback,
            can_update=can_update,
            blocked_reason=blocked,
        )

    return InstallLayout(
        mode="readonly",
        root=root,
        current_dir=None,
        previous_dir=None,
        current_src=None,
        installed_version="",
        installed_commit="",
        installed_ref="",
        previous_version="",
        has_rollback=False,
        can_update=False,
        blocked_reason="No se encontró una instalación actualizable de Whale.",
    )


def pending_boot_path(layout: InstallLayout | None = None) -> Path:
    resolved = layout if layout is not None else detect_install_layout()
    return resolved.root / PENDING_BOOT_FILE


def _fetch_json(url: str, timeout: int = 10) -> Any:
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": _USER_AGENT,
        },
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        raw = response.read().decode("utf-8")
    return json.loads(raw)


def _download_file(url: str, dest: Path, timeout: int = 30) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        with open(dest, "wb") as stream:
            shutil.copyfileobj(response, stream)


def _changed_system_files(new_hashes: dict[str, str], current_meta: dict[str, Any]) -> tuple[str, ...]:
    old_hashes = current_meta.get("system_files_sha256")
    if not isinstance(old_hashes, dict) or not old_hashes:
        return ()
    return tuple(
        rel
        for rel in SYSTEM_TRACKED_FILES
        if old_hashes.get(rel) != new_hashes.get(rel) and (rel in old_hashes or rel in new_hashes)
    )


def _detect_system_warning(new_hashes: dict[str, str], current_meta: dict[str, Any]) -> str:
    changed = _changed_system_files(new_hashes, current_meta)
    if not changed:
        return ""
    files = ", ".join(Path(rel).name for rel in changed)
    return f"Esta versión cambia archivos de sistema ({files}). Conviene ejecutar install.sh en consola."


def check_for_updates(
    repo: str = DEFAULT_REPO,
    channel: str = DEFAULT_CHANNEL,
    branch: str = DEFAULT_BRANCH,
    *,
    layout: InstallLayout | None = None,
    api_base: str = DEFAULT_API_BASE,
    archive_base: str = DEFAULT_ARCHIVE_BASE,
    timeout: int = 10,
) -> UpdateCheckResult:
    """Query the remote repository for a newer release/tag or branch commit."""
    resolved = layout if layout is not None else detect_install_layout()
    current_version = resolved.installed_version
    current_commit = resolved.installed_commit
    api = api_base.rstrip("/")
    archive = archive_base.rstrip("/")
    norm_channel = channel if channel in VALID_CHANNELS else DEFAULT_CHANNEL
    clean_repo = str(repo or DEFAULT_REPO).strip().strip("/")
    clean_branch = str(branch or DEFAULT_BRANCH).strip()

    try:
        if norm_channel == "releases":
            try:
                release_data = _fetch_json(f"{api}/repos/{clean_repo}/releases/latest", timeout=timeout)
            except urllib.error.HTTPError as http_err:
                if http_err.code == 404:
                    return UpdateCheckResult(
                        ok=True,
                        update_available=False,
                        current_version=current_version,
                        available_version="",
                        ref="",
                        commit="",
                        tarball_url="",
                        message="No se encontraron releases publicadas en el repositorio.",
                    )
                raise
            if not isinstance(release_data, dict) or not release_data.get("tag_name"):
                return UpdateCheckResult(
                    ok=True,
                    update_available=False,
                    current_version=current_version,
                    available_version="",
                    ref="",
                    commit="",
                    tarball_url="",
                    message="No se encontraron releases publicadas en el repositorio.",
                )
            tag = str(release_data["tag_name"]).strip()
            tarball_url = str(release_data.get("tarball_url") or "") or f"{archive}/{clean_repo}/tar.gz/refs/tags/{tag}"
            commit = str(release_data.get("target_commitish") or "")[:7]
            available_version = tag.lstrip("vV")
            update_available = bool(
                parse_version(tag) and (not current_version or parse_version(tag) > parse_version(current_version))
            )
            msg = (
                f"Nueva release disponible: {tag}."
                if update_available
                else f"Ya tienes la última release ({current_version or tag})."
            )
            return UpdateCheckResult(
                ok=True,
                update_available=update_available,
                current_version=current_version,
                available_version=available_version,
                ref=tag,
                commit=commit,
                tarball_url=tarball_url,
                message=msg,
            )

        if norm_channel == "tags":
            tags_data = _fetch_json(f"{api}/repos/{clean_repo}/tags?per_page=30", timeout=timeout)
            if not isinstance(tags_data, list):
                tags_data = []
            candidates = [
                item
                for item in tags_data
                if isinstance(item, dict)
                and str(item.get("name", "")).strip().startswith(("v", "V"))
                and parse_version(str(item.get("name", "")))
            ]
            if not candidates:
                return UpdateCheckResult(
                    ok=True,
                    update_available=False,
                    current_version=current_version,
                    available_version="",
                    ref="",
                    commit="",
                    tarball_url="",
                    message="No se encontraron tags publicados en el repositorio.",
                )
            best = max(candidates, key=lambda item: parse_version(str(item.get("name", ""))))
            tag = str(best["name"]).strip()
            tarball_url = str(best.get("tarball_url") or "") or f"{archive}/{clean_repo}/tar.gz/refs/tags/{tag}"
            commit_obj = best.get("commit")
            commit = str(commit_obj.get("sha") or "")[:7] if isinstance(commit_obj, dict) else ""
            available_version = tag.lstrip("vV")
            update_available = bool(
                parse_version(tag) and (not current_version or parse_version(tag) > parse_version(current_version))
            )
            msg = (
                f"Nuevo tag disponible: {tag}."
                if update_available
                else f"Ya tienes el último tag ({current_version or tag})."
            )
            return UpdateCheckResult(
                ok=True,
                update_available=update_available,
                current_version=current_version,
                available_version=available_version,
                ref=tag,
                commit=commit,
                tarball_url=tarball_url,
                message=msg,
            )

        # Branch channel
        commit_data = _fetch_json(f"{api}/repos/{clean_repo}/commits/{clean_branch}", timeout=timeout)
        if not isinstance(commit_data, dict) or not commit_data.get("sha"):
            return UpdateCheckResult(
                ok=False,
                update_available=False,
                current_version=current_version,
                available_version="",
                ref=clean_branch,
                commit="",
                tarball_url="",
                message=f"No se pudo obtener el último commit de la rama {clean_branch}.",
            )
        sha = str(commit_data["sha"]).strip()
        short_sha = sha[:7]
        tarball_url = f"{archive}/{clean_repo}/tar.gz/refs/heads/{clean_branch}"
        update_available = bool(short_sha and short_sha != current_commit[:7])
        msg = (
            f"Nuevo commit disponible en {clean_branch}: {short_sha}."
            if update_available
            else f"Ya estás en el último commit de {clean_branch} ({short_sha})."
        )
        return UpdateCheckResult(
            ok=True,
            update_available=update_available,
            current_version=current_version,
            available_version=f"{clean_branch}@{short_sha}",
            ref=clean_branch,
            commit=short_sha,
            tarball_url=tarball_url,
            message=msg,
        )
    except urllib.error.HTTPError as error:
        return UpdateCheckResult(
            ok=False,
            update_available=False,
            current_version=current_version,
            available_version="",
            ref="",
            commit="",
            tarball_url="",
            message=f"Error del repositorio (HTTP {error.code}).",
        )
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as error:
        return UpdateCheckResult(
            ok=False,
            update_available=False,
            current_version=current_version,
            available_version="",
            ref="",
            commit="",
            tarball_url="",
            message=f"No se pudo comprobar actualizaciones: {error}",
        )


def _extract_tarball_safely(archive_path: Path, dest_dir: Path) -> Path:
    """Safely extract a gzip/tar archive into dest_dir and return the extracted repo root."""
    dest_resolved = dest_dir.resolve()
    with tarfile.open(archive_path, "r:*") as tf:
        for member in tf.getmembers():
            member_path = Path(member.name)
            if member_path.is_absolute() or ".." in member_path.parts:
                raise ValueError(f"Ruta insegura en el archivo: {member.name}")
            if member.issym() or member.islnk() or member.isdev() or member.isfifo():
                raise ValueError(f"Entrada no permitida en el archivo: {member.name}")
            target_path = (dest_resolved / member.name).resolve()
            if target_path != dest_resolved and dest_resolved not in target_path.parents:
                raise ValueError(f"Entrada fuera del directorio destino: {member.name}")
        tf.extractall(path=dest_resolved)

    entries = [p for p in dest_resolved.iterdir() if p.is_dir()]
    if len(entries) == 1 and (entries[0] / "src" / "media_center").is_dir():
        return entries[0]
    if (dest_resolved / "src" / "media_center").is_dir():
        return dest_resolved
    raise ValueError("El archivo descargado no contiene src/media_center.")


def _prevalidate_stage(stage_dir: Path, timeout: int = 20) -> None:
    """Compile and import-check the staged media_center package in an isolated subprocess."""
    src_dir = stage_dir / "src"
    pkg_dir = src_dir / "media_center"
    check_code = (
        "import compileall, sys; "
        "ok = compileall.compile_dir(sys.argv[1], quiet=1); "
        "assert ok, 'compileall failed'; "
        "import media_center.config, media_center.handoff; "
        "media_center.config.load_config(None)"
    )
    env = os.environ.copy()
    env["PYTHONPATH"] = str(src_dir)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    proc = subprocess.run(
        [sys.executable, "-c", check_code, str(pkg_dir)],
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(f"La prevalidación ha fallado: {detail or f'exit {proc.returncode}'}")


def _prune_old_builds(root: Path, keep_targets: set[Path], extra_keep: int = 1) -> None:
    """Remove old build.* directories under root while keeping active/previous and extra_keep recent ones."""
    resolved_keep = {p.resolve() for p in keep_targets if p is not None and p.exists()}
    candidates: list[Path] = []
    for entry in root.iterdir():
        if not entry.is_dir() or not entry.name.startswith("build."):
            continue
        try:
            if entry.resolve() in resolved_keep:
                continue
        except OSError:
            continue
        candidates.append(entry)
    candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    for obsolete in candidates[extra_keep:]:
        shutil.rmtree(obsolete, ignore_errors=True)


def _populate_stage(repo_tree: Path, stage_dir: Path, *, ref: str, commit: str, channel: str) -> tuple[dict[str, Any], dict[str, str]]:
    """Copy user-space files into stage_dir and write release.json."""
    stage_src = stage_dir / "src"
    stage_src.mkdir(parents=True, exist_ok=True)
    shutil.copytree(
        repo_tree / "src" / "media_center",
        stage_src / "media_center",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "_qt_gl"),
    )
    pyproject = repo_tree / "pyproject.toml"
    if pyproject.is_file():
        shutil.copy2(pyproject, stage_dir / "pyproject.toml")
    whale_login = repo_tree / "packaging" / "whale-login.sh"
    if whale_login.is_file():
        dest_login = stage_dir / "whale-login.sh"
        shutil.copy2(whale_login, dest_login)
        try:
            dest_login.chmod(0o755)
        except OSError:
            pass
    version = read_pyproject_version(repo_tree) or ref.lstrip("vV")
    system_hashes = compute_system_hashes(repo_tree)
    metadata: dict[str, Any] = {
        "version": version,
        "ref": ref,
        "commit": commit[:7],
        "channel": channel,
        "installed_at": datetime.now(timezone.utc).isoformat(),
        "system_files_sha256": system_hashes,
    }
    _atomic_write_json(stage_dir / RELEASE_FILE, metadata)
    return metadata, system_hashes


def _copy_direct_snapshot(source_root: Path, dest_dir: Path) -> None:
    """Copy src, pyproject.toml, and release.json from direct root into dest_dir."""
    if dest_dir.exists():
        shutil.rmtree(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    shutil.copytree(
        source_root / "src",
        dest_dir / "src",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "_qt_gl"),
    )
    for name in ("pyproject.toml", RELEASE_FILE, "whale-login.sh"):
        src_file = source_root / name
        if src_file.is_file():
            shutil.copy2(src_file, dest_dir / name)
    if not (dest_dir / RELEASE_FILE).is_file():
        version = read_pyproject_version(source_root)
        _atomic_write_json(
            dest_dir / RELEASE_FILE,
            {
                "version": version,
                "ref": f"v{version}" if version else "",
                "commit": "",
                "channel": "install",
            },
        )


def apply_update(
    check: UpdateCheckResult,
    *,
    layout: InstallLayout | None = None,
    channel: str = DEFAULT_CHANNEL,
    timeout: int = 30,
) -> UpdateActionResult:
    """Download, pre-validate, and atomically switch to the update described by check."""
    resolved = layout if layout is not None else detect_install_layout()
    if not resolved.can_update:
        return UpdateActionResult(
            ok=False,
            version=resolved.installed_version,
            previous_version=resolved.previous_version,
            message=resolved.blocked_reason or "Esta instalación no se puede actualizar desde la UI.",
        )
    if not check.tarball_url:
        return UpdateActionResult(
            ok=False,
            version=resolved.installed_version,
            previous_version=resolved.previous_version,
            message="No hay URL de descarga para la actualización.",
        )

    current_meta = read_build_metadata(resolved.current_dir)
    stage_dir: Path | None = None
    try:
        with tempfile.TemporaryDirectory(prefix="whale-update-dl-") as tmp_root:
            tmp_path = Path(tmp_root)
            archive_path = tmp_path / "release.tar.gz"
            extract_dir = tmp_path / "extract"
            extract_dir.mkdir(parents=True, exist_ok=True)
            _download_file(check.tarball_url, archive_path, timeout=timeout)
            repo_tree = _extract_tarball_safely(archive_path, extract_dir)

            if resolved.mode == "symlink":
                safe_ver = re.sub(r"[^0-9A-Za-z._-]", "_", check.available_version or "next")
                stage_dir = Path(tempfile.mkdtemp(prefix=f"build.{safe_ver}.", dir=str(resolved.root)))
            else:
                stage_dir = Path(tempfile.mkdtemp(prefix=".whale-stage.", dir=str(resolved.root)))

            metadata, system_hashes = _populate_stage(
                repo_tree, stage_dir, ref=check.ref, commit=check.commit, channel=channel
            )
            _prevalidate_stage(stage_dir)
            changed_system = _changed_system_files(system_hashes, current_meta)
            system_warning = check.system_warning or _detect_system_warning(system_hashes, current_meta)
            pending_sys_dir_str = ""
            if changed_system:
                pending_sys_dir = resolved.root / "pending_system"
                if pending_sys_dir.exists():
                    shutil.rmtree(pending_sys_dir, ignore_errors=True)
                for rel in changed_system:
                    src_sys = repo_tree / rel
                    if src_sys.is_file():
                        dest_sys = pending_sys_dir / rel
                        dest_sys.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(src_sys, dest_sys)
                if pending_sys_dir.is_dir():
                    pending_sys_dir_str = str(pending_sys_dir)

            old_version = resolved.installed_version
            new_version = str(metadata.get("version") or check.available_version)

            if resolved.mode == "symlink":
                current_link = resolved.root / "current"
                previous_link = resolved.root / "previous"
                old_target = Path(os.readlink(current_link))
                if not old_target.is_absolute():
                    old_target = (resolved.root / old_target).resolve()
                _atomic_symlink(previous_link, old_target)
                _atomic_symlink(current_link, stage_dir)
                _prune_old_builds(resolved.root, {stage_dir, old_target}, extra_keep=1)
                stage_dir = None  # Committed; do not delete in finally.
            else:
                rollback_root = resolved.root / "rollback"
                rollback_root.mkdir(parents=True, exist_ok=True)
                prev_dir = rollback_root / "previous"
                prev_tmp = rollback_root / f"previous.tmp.{os.getpid()}"
                _copy_direct_snapshot(resolved.root, prev_tmp)
                if prev_dir.exists():
                    old_prev = rollback_root / f"previous.old.{os.getpid()}"
                    if old_prev.exists():
                        shutil.rmtree(old_prev, ignore_errors=True)
                    prev_dir.replace(old_prev)
                    prev_tmp.replace(prev_dir)
                    shutil.rmtree(old_prev, ignore_errors=True)
                else:
                    prev_tmp.replace(prev_dir)

                src_target = resolved.root / "src"
                src_old = resolved.root / f".src.old.{os.getpid()}"
                if src_old.exists():
                    shutil.rmtree(src_old, ignore_errors=True)
                src_target.replace(src_old)
                try:
                    (stage_dir / "src").replace(src_target)
                    for name in ("pyproject.toml", RELEASE_FILE, "whale-login.sh"):
                        staged_file = stage_dir / name
                        if staged_file.is_file():
                            os.replace(staged_file, resolved.root / name)
                except BaseException:
                    if src_target.exists():
                        shutil.rmtree(src_target, ignore_errors=True)
                    src_old.replace(src_target)
                    raise
                else:
                    shutil.rmtree(src_old, ignore_errors=True)

            _atomic_write_json(
                pending_boot_path(resolved),
                {
                    "version": new_version,
                    "ref": check.ref,
                    "commit": check.commit,
                    "previous_version": old_version,
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                },
            )
            return UpdateActionResult(
                ok=True,
                version=new_version,
                previous_version=old_version,
                message=f"Actualización a v{new_version} instalada. Reiniciando Whale…",
                system_warning=system_warning,
                needs_sudo=bool(changed_system and pending_sys_dir_str),
                system_files_changed=changed_system,
                pending_system_dir=pending_sys_dir_str,
            )
    except Exception as error:
        return UpdateActionResult(
            ok=False,
            version=resolved.installed_version,
            previous_version=resolved.previous_version,
            message=f"No se pudo instalar la actualización: {error}",
        )
    finally:
        if stage_dir is not None and stage_dir.exists():
            shutil.rmtree(stage_dir, ignore_errors=True)


def rollback_to_previous(layout: InstallLayout | None = None, *, auto: bool = False) -> UpdateActionResult:
    """Restore the previous installation snapshot completely offline."""
    resolved = layout if layout is not None else detect_install_layout()
    if not resolved.has_rollback or resolved.previous_dir is None:
        return UpdateActionResult(
            ok=False,
            version=resolved.installed_version,
            previous_version="",
            message="No hay una versión anterior disponible para revertir.",
        )

    old_version = resolved.installed_version
    target_version = resolved.previous_version

    try:
        if resolved.mode == "symlink":
            current_link = resolved.root / "current"
            previous_link = resolved.root / "previous"
            current_target = Path(os.readlink(current_link))
            if not current_target.is_absolute():
                current_target = (resolved.root / current_target).resolve()
            previous_target = Path(os.readlink(previous_link))
            if not previous_target.is_absolute():
                previous_target = (resolved.root / previous_target).resolve()
            if not _is_valid_build_dir(previous_target):
                return UpdateActionResult(
                    ok=False,
                    version=old_version,
                    previous_version="",
                    message="La copia de la versión anterior está incompleta.",
                )
            _atomic_symlink(current_link, previous_target)
            if not auto:
                _atomic_symlink(previous_link, current_target)
        elif resolved.mode == "direct":
            prev_dir = resolved.root / "rollback" / "previous"
            if not _is_valid_build_dir(prev_dir):
                return UpdateActionResult(
                    ok=False,
                    version=old_version,
                    previous_version="",
                    message="La copia de la versión anterior está incompleta.",
                )
            rollback_root = resolved.root / "rollback"
            current_snap = rollback_root / f"current.swap.{os.getpid()}"
            _copy_direct_snapshot(resolved.root, current_snap)
            src_target = resolved.root / "src"
            src_old = resolved.root / f".src.old.{os.getpid()}"
            if src_old.exists():
                shutil.rmtree(src_old, ignore_errors=True)
            src_target.replace(src_old)
            try:
                shutil.copytree(
                    prev_dir / "src",
                    src_target,
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "_qt_gl"),
                )
                for name in ("pyproject.toml", RELEASE_FILE, "whale-login.sh"):
                    prev_file = prev_dir / name
                    dest_file = resolved.root / name
                    if prev_file.is_file():
                        shutil.copy2(prev_file, dest_file)
                    elif name == RELEASE_FILE and dest_file.exists():
                        dest_file.unlink()
            except BaseException:
                if src_target.exists():
                    shutil.rmtree(src_target, ignore_errors=True)
                src_old.replace(src_target)
                shutil.rmtree(current_snap, ignore_errors=True)
                raise
            else:
                shutil.rmtree(src_old, ignore_errors=True)
                if auto:
                    shutil.rmtree(current_snap, ignore_errors=True)
                else:
                    old_prev = rollback_root / f"previous.old.{os.getpid()}"
                    if old_prev.exists():
                        shutil.rmtree(old_prev, ignore_errors=True)
                    prev_dir.replace(old_prev)
                    current_snap.replace(prev_dir)
                    shutil.rmtree(old_prev, ignore_errors=True)
        else:
            return UpdateActionResult(
                ok=False,
                version=old_version,
                previous_version=target_version,
                message=resolved.blocked_reason or "Esta instalación no permite rollback automático.",
            )

        pending = pending_boot_path(resolved)
        if pending.exists():
            try:
                pending.unlink()
            except OSError:
                pass

        label = f"v{target_version}" if target_version else "la versión anterior"
        msg = (
            f"Actualización revertida automáticamente a {label}."
            if auto
            else f"Volviendo a {label}. Reiniciando Whale…"
        )
        return UpdateActionResult(
            ok=True,
            version=target_version,
            previous_version=old_version,
            message=msg,
        )
    except Exception as error:
        return UpdateActionResult(
            ok=False,
            version=old_version,
            previous_version=target_version,
            message=f"No se pudo revertir a la versión anterior: {error}",
        )


def confirm_boot_ok(install_root: Path | None = None) -> bool:
    """Clear pending_boot.json after the new build starts cleanly."""
    resolved = detect_install_layout(install_root)
    pending = pending_boot_path(resolved)
    if not pending.exists():
        return False
    try:
        pending.unlink()
        return True
    except OSError:
        return False


def clear_pending_system_updates(layout: InstallLayout | None = None) -> None:
    """Remove any staged system-file update directory."""
    resolved = layout if layout is not None else detect_install_layout()
    pending_dir = resolved.root / "pending_system"
    if pending_dir.exists():
        shutil.rmtree(pending_dir, ignore_errors=True)


def apply_system_updates_with_sudo(
    pending_dir: Path,
    username: str,
    password: str,
    *,
    timeout: int = 30,
    runner=subprocess.run,
) -> tuple[bool, str]:
    """Install staged system files (udev rules) using sudo without persisting the password."""
    clean_user = str(username or "").strip()
    clean_pass = str(password or "")
    if not clean_user:
        return False, "Indica un usuario con permisos de sudo."
    if not clean_pass:
        return False, "Introduce la contraseña."
    target_dir = Path(pending_dir)
    if not target_dir.is_dir():
        return False, "No hay cambios de sistema pendientes."

    commands: list[str] = []
    udev_installed = False
    for rule_name in ("70-whale-xbox.rules", "72-whale-uinput.rules"):
        rule_path = target_dir / "packaging" / rule_name
        if rule_path.is_file():
            commands.append(
                f"install -o root -g root -m 644 {shlex.quote(str(rule_path))} "
                f"{shlex.quote('/etc/udev/rules.d/' + rule_name)}"
            )
            udev_installed = True
    if udev_installed:
        commands.append("udevadm control --reload-rules")
    if not commands:
        shutil.rmtree(target_dir, ignore_errors=True)
        return True, "No había archivos de sistema aplicables automáticamente."

    script = " && ".join(commands)
    current_user = getpass.getuser()
    if clean_user == current_user:
        argv = ["sudo", "-S", "-k", "-p", "", "/bin/sh", "-c", script]
    else:
        argv = ["su", "-s", "/bin/sh", clean_user, "-c", f"sudo -S -k -p '' /bin/sh -c {shlex.quote(script)}"]

    try:
        proc = runner(
            argv,
            input=clean_pass + "\n",
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as error:
        return False, f"No se pudo ejecutar sudo: {error}"

    if proc.returncode == 0:
        shutil.rmtree(target_dir, ignore_errors=True)
        return True, "Cambios de sistema aplicados con sudo."
    return False, "Contraseña incorrecta o sin permisos de sudo."


def handle_failed_boot(install_root: Path | None = None) -> tuple[bool, str]:
    """If an update is pending boot confirmation, revert to previous and return a notice."""
    resolved = detect_install_layout(install_root)
    pending = pending_boot_path(resolved)
    if not pending.exists() or not resolved.has_rollback:
        return False, ""
    result = rollback_to_previous(resolved, auto=True)
    if result.ok:
        return True, result.message
    return False, ""
