"""Read-only capability probing for Cage, WPE/Cog, VA-API, GStreamer, DRM and input."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import os
from pathlib import Path
import re
import shutil
import subprocess
from typing import Callable


CommandRunner = Callable[[list[str], float], tuple[int, str, str]]


@dataclass(frozen=True)
class BinaryStatus:
    name: str
    path: str | None
    version: str | None = None


@dataclass(frozen=True)
class VaapiStatus:
    available: bool
    driver: str | None = None
    codecs: dict[str, list[str]] = field(default_factory=dict)
    ten_bit_hevc: bool = False
    error: str | None = None


@dataclass(frozen=True)
class GStreamerStatus:
    available: bool
    va_decoders: list[str] = field(default_factory=list)
    vaapi_decoders: list[str] = field(default_factory=list)
    core_elements: dict[str, bool] = field(default_factory=dict)


@dataclass(frozen=True)
class DrmOutputStatus:
    connector: str
    status: str
    modes: list[str] = field(default_factory=list)
    supports_4k: bool = False


@dataclass(frozen=True)
class InputDeviceStatus:
    event_node: str
    name: str
    readable: bool
    kind: str


@dataclass(frozen=True)
class EnvironmentReport:
    binaries: dict[str, BinaryStatus]
    vaapi: VaapiStatus
    gstreamer: GStreamerStatus
    drm_outputs: list[DrmOutputStatus]
    input_devices: list[InputDeviceStatus]
    missing_debian_packages: list[str]
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)

    def to_markdown(self) -> str:
        lines = ["# Auditoría de entorno WPE/Cog", "", "## Binarios"]
        for key, info in self.binaries.items():
            state = f"`{info.path}`" if info.path else "no encontrado"
            ver = f" ({info.version})" if info.version else ""
            lines.append(f"- **{key}**: {state}{ver}")

        lines.extend(["", "## VA-API"])
        if self.vaapi.available:
            lines.append(f"- **Driver**: `{self.vaapi.driver or 'desconocido'}`")
            for codec, profiles in self.vaapi.codecs.items():
                lines.append(f"- **{codec.upper()}**: {', '.join(profiles) if profiles else 'sin perfiles'}")
            lines.append(f"- **HEVC 10-bit**: {'sí' if self.vaapi.ten_bit_hevc else 'no'}")
        else:
            lines.append(f"- No disponible ({self.vaapi.error or 'sin vainfo'})")

        lines.extend(["", "## GStreamer (backend multimedia de WPE WebKit)"])
        if self.gstreamer.available:
            lines.append(f"- **Decodificadores `va` modernos**: {', '.join(self.gstreamer.va_decoders) or 'ninguno'}")
            lines.append(f"- **Decodificadores `vaapi` clásicos**: {', '.join(self.gstreamer.vaapi_decoders) or 'ninguno'}")
            missing_core = [name for name, ok in self.gstreamer.core_elements.items() if not ok]
            lines.append(
                f"- **Elementos base**: {'completos' if not missing_core else 'faltan ' + ', '.join(missing_core)}"
            )
        else:
            lines.append("- `gst-inspect-1.0` no encontrado")

        lines.extend(["", "## Salidas DRM / 4K"])
        if self.drm_outputs:
            for out in self.drm_outputs:
                four_k = "4K anunciado" if out.supports_4k else "sin 4K anunciado"
                top_modes = ", ".join(out.modes[:4]) if out.modes else "sin modos"
                lines.append(f"- **{out.connector}** ({out.status}, {four_k}): {top_modes}")
        else:
            lines.append("- Sin salidas DRM detectadas en `/sys/class/drm`")

        lines.extend(["", "## Entrada (`/dev/input/event*`)"])
        if self.input_devices:
            readable = [d for d in self.input_devices if d.readable]
            lines.append(f"- Dispositivos detectados: {len(self.input_devices)} ({len(readable)} legibles por el usuario actual)")
            for dev in self.input_devices[:12]:
                access = "lectura OK" if dev.readable else "sin permiso de lectura"
                lines.append(f"  - `{dev.event_node}` [{dev.kind}]: {dev.name} ({access})")
        else:
            lines.append("- No se detectaron nodos en `/dev/input/event*`")

        if self.missing_debian_packages:
            pkg_list = " ".join(self.missing_debian_packages)
            lines.extend([
                "",
                "## Paquetes sugeridos en Debian 13 (no instalados automáticamente)",
                f"```bash\nsudo apt install {pkg_list}\n```",
            ])

        if self.notes:
            lines.extend(["", "## Notas"])
            for note in self.notes:
                lines.append(f"- {note}")
        return "\n".join(lines) + "\n"


def _default_run(argv: list[str], timeout: float = 5.0) -> tuple[int, str, str]:
    try:
        completed = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return completed.returncode, completed.stdout, completed.stderr
    except (OSError, subprocess.SubprocessError) as exc:
        return 127, "", str(exc)


def _first_line(text: str) -> str | None:
    for line in text.splitlines():
        stripped = line.strip()
        if stripped:
            return stripped
    return None


def parse_vainfo_output(output: str) -> VaapiStatus:
    driver = None
    codecs: dict[str, list[str]] = {"h264": [], "hevc": [], "vp9": [], "av1": []}
    ten_bit_hevc = False

    for line in output.splitlines():
        stripped = line.strip()
        if driver is None and "Driver version:" in stripped:
            driver = stripped.split("Driver version:", 1)[1].strip()
        if "VAEntrypointVLD" not in stripped:
            continue
        match = re.match(r"VAProfile(\w+)\s*:", stripped)
        if not match:
            continue
        profile = match.group(1)
        lower = profile.lower()
        if lower.startswith("h264"):
            codecs["h264"].append(profile)
        elif lower.startswith("hevc"):
            codecs["hevc"].append(profile)
            if "main10" in lower:
                ten_bit_hevc = True
        elif lower.startswith("vp9"):
            codecs["vp9"].append(profile)
        elif lower.startswith("av1"):
            codecs["av1"].append(profile)

    for key in codecs:
        codecs[key] = sorted(set(codecs[key]))

    has_any = bool(driver or any(codecs.values()))
    return VaapiStatus(
        available=has_any,
        driver=driver,
        codecs=codecs,
        ten_bit_hevc=ten_bit_hevc,
        error=None if has_any else "No se detectaron perfiles VA-API de decodificación",
    )


def probe_vaapi(
    which: Callable[[str], str | None] = shutil.which,
    runner: CommandRunner = _default_run,
) -> VaapiStatus:
    vainfo_bin = which("vainfo")
    if not vainfo_bin:
        return VaapiStatus(available=False, error="vainfo no encontrado")
    code, stdout, stderr = runner([vainfo_bin], 5.0)
    combined = "\n".join(part for part in (stdout, stderr) if part)
    if code != 0 and "VAEntrypointVLD" not in combined:
        return VaapiStatus(available=False, error=_first_line(combined) or f"vainfo código {code}")
    return parse_vainfo_output(combined)


def probe_gstreamer(
    which: Callable[[str], str | None] = shutil.which,
    runner: CommandRunner = _default_run,
) -> GStreamerStatus:
    inspect_bin = which("gst-inspect-1.0")
    if not inspect_bin:
        return GStreamerStatus(available=False)

    va_candidates = ["vah264dec", "vah265dec", "vavp9dec", "vaav1dec", "vapostproc"]
    vaapi_candidates = ["vaapidecodebin", "vaapih264dec", "vaapih265dec", "vaapivp9dec"]
    core_candidates = [
        "playbin3",
        "qtdemux",
        "matroskademux",
        "dashdemux",
        "hlsdemux",
        "opusdec",
        "avdec_aac",
        "glimagesink",
    ]

    def has_element(name: str) -> bool:
        code, _, _ = runner([inspect_bin, name], 3.0)
        return code == 0

    va_decoders = [name for name in va_candidates if has_element(name)]
    vaapi_decoders = [name for name in vaapi_candidates if has_element(name)]
    core_elements = {name: has_element(name) for name in core_candidates}
    return GStreamerStatus(
        available=True,
        va_decoders=va_decoders,
        vaapi_decoders=vaapi_decoders,
        core_elements=core_elements,
    )


def probe_drm_outputs(sysfs_drm: Path = Path("/sys/class/drm")) -> list[DrmOutputStatus]:
    if not sysfs_drm.is_dir():
        return []
    outputs: list[DrmOutputStatus] = []
    for entry in sorted(sysfs_drm.iterdir()):
        status_file = entry / "status"
        if not status_file.is_file():
            continue
        try:
            status = status_file.read_text(encoding="utf-8", errors="replace").strip()
        except OSError:
            continue
        modes: list[str] = []
        modes_file = entry / "modes"
        if modes_file.is_file():
            try:
                modes = [line.strip() for line in modes_file.read_text(encoding="utf-8", errors="replace").splitlines() if line.strip()]
            except OSError:
                modes = []
        supports_4k = any(mode.startswith("3840x2160") for mode in modes)
        outputs.append(
            DrmOutputStatus(
                connector=entry.name,
                status=status,
                modes=modes,
                supports_4k=supports_4k,
            )
        )
    return outputs


def _classify_input_name(name: str) -> str:
    lower = name.lower()
    if any(token in lower for token in ("xbox", "gamepad", "controller", "joystick", "x-box")):
        return "gamepad"
    if any(token in lower for token in ("mouse", "pointer", "touchpad", "trackpad")):
        return "mouse"
    if any(token in lower for token in ("keyboard", "kbd", "rii", "wireless")):
        return "keyboard"
    return "other"


def probe_input_devices(
    sysfs_input: Path = Path("/sys/class/input"),
    dev_input: Path = Path("/dev/input"),
    access_check: Callable[[Path, int], bool] | None = None,
) -> list[InputDeviceStatus]:
    if not sysfs_input.is_dir():
        return []
    can_access = access_check or (lambda path, mode: os.access(path, mode))
    devices: list[InputDeviceStatus] = []
    for entry in sorted(sysfs_input.glob("event*")):
        name_file = entry / "device" / "name"
        try:
            name = name_file.read_text(encoding="utf-8", errors="replace").strip() if name_file.is_file() else entry.name
        except OSError:
            name = entry.name
        node = dev_input / entry.name
        readable = node.exists() and can_access(node, os.R_OK)
        devices.append(
            InputDeviceStatus(
                event_node=str(node),
                name=name,
                readable=readable,
                kind=_classify_input_name(name),
            )
        )
    return devices


def probe_environment(
    *,
    which: Callable[[str], str | None] = shutil.which,
    runner: CommandRunner = _default_run,
    sysfs_drm: Path = Path("/sys/class/drm"),
    sysfs_input: Path = Path("/sys/class/input"),
    dev_input: Path = Path("/dev/input"),
) -> EnvironmentReport:
    """Inspect host readiness for WPE/Cog vs Firefox auditing (read-only)."""
    binary_specs = [
        ("cog", ("cog",), ["--version"]),
        ("cage", ("cage",), ["-v"]),
        ("firefox", ("firefox", "firefox-esr"), ["--version"]),
        ("vainfo", ("vainfo",), ["--version"]),
        ("gst-inspect-1.0", ("gst-inspect-1.0",), ["--version"]),
        ("intel_gpu_top", ("intel_gpu_top",), ["-h"]),
    ]
    binaries: dict[str, BinaryStatus] = {}
    for label, candidates, version_args in binary_specs:
        found = next((which(name) for name in candidates if which(name)), None)
        version = None
        if found and label != "intel_gpu_top":
            code, stdout, stderr = runner([found, *version_args], 3.0)
            if code == 0 or stdout.strip():
                version = _first_line(stdout) or _first_line(stderr)
        binaries[label] = BinaryStatus(name=label, path=found, version=version)

    vaapi = probe_vaapi(which=which, runner=runner)
    gstreamer = probe_gstreamer(which=which, runner=runner)
    drm_outputs = probe_drm_outputs(sysfs_drm=sysfs_drm)
    input_devices = probe_input_devices(sysfs_input=sysfs_input, dev_input=dev_input)

    missing_pkgs: list[str] = []
    notes: list[str] = []

    if not binaries["cog"].path:
        missing_pkgs.append("cog")
        notes.append("Cog no está instalado todavía; la auditoría real de WPE requiere instalar 'cog'.")
    if not binaries["cage"].path:
        missing_pkgs.append("cage")
        notes.append("Cage no está instalado; necesario para evaluar WPE/Cog en compositor Wayland kiosk.")
    if not binaries["gst-inspect-1.0"].path:
        missing_pkgs.append("gstreamer1.0-tools")
    if gstreamer.available and not gstreamer.va_decoders and not gstreamer.vaapi_decoders:
        missing_pkgs.append("gstreamer1.0-vaapi")
        notes.append("No se detectaron decodificadores VA/VA-API en GStreamer.")
    if not vaapi.available:
        notes.append("VA-API no respondió en este entorno (puede requerir acceso a /dev/dri/renderD128 o sesión local).")

    return EnvironmentReport(
        binaries=binaries,
        vaapi=vaapi,
        gstreamer=gstreamer,
        drm_outputs=drm_outputs,
        input_devices=input_devices,
        missing_debian_packages=missing_pkgs,
        notes=notes,
    )
