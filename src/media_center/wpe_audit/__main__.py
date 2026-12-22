"""CLI for the independent WPE/Cog evaluation module (Whale 0.0.12)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import time

from .harness import AuditHarnessServer
from .probe import probe_environment
from .profiles import build_cog_command, build_firefox_command, prepare_profile_paths
from .runner import (
    run_comparison,
    run_cookie_persistence_check,
    run_single_audit,
    save_report,
)
from .tiles import discover_url_tiles, resolve_audit_target


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python3 -m media_center.wpe_audit",
        description="Módulo independiente de auditoría WPE/Cog frente a Firefox para Whale.",
    )
    parser.add_argument("--audit-root", type=Path, help="Directorio raíz aislado para perfiles e informes")
    parser.add_argument("--profile", default="default", help="Nombre de perfil aislado dentro de --audit-root")
    parser.add_argument("--tiles-path", type=Path, help="Ruta a tiles.json (solo lectura)")
    parser.add_argument("--config", type=Path, default=Path("config/defaults.toml"), help="Ruta a defaults.toml")

    sub = parser.add_subparsers(dest="subcommand", required=True)

    p_probe = sub.add_parser("probe", help="Sondear Cage, Cog, Firefox, VA-API, GStreamer, DRM 4K y entrada")
    p_probe.add_argument("--json", action="store_true", help="Mostrar salida en JSON")

    p_tiles = sub.add_parser("tiles", help="Listar tiles URL detectados en Whale (solo lectura)")
    p_tiles.add_argument("--json", action="store_true", help="Mostrar salida en JSON")

    p_harness = sub.add_parser("harness", help="Levantar la página local de auditoría (4K60, codecs, cookies, entrada)")
    p_harness.add_argument("--host", default="127.0.0.1")
    p_harness.add_argument("--port", type=int, default=8765)

    p_run = sub.add_parser("run", help="Ejecutar y medir un navegador aislado (cog o firefox)")
    p_run.add_argument("browser", choices=("cog", "firefox"))
    target_run = p_run.add_mutually_exclusive_group(required=True)
    target_run.add_argument("--url", help="URL http(s) a abrir")
    target_run.add_argument("--tile-id", help="ID de un tile URL de Whale")
    target_run.add_argument("--harness", action="store_true", help="Usar el servidor local de auditoría")
    p_run.add_argument("--duration", type=float, default=15.0, help="Duración en segundos (por defecto 15)")
    p_run.add_argument("--interval", type=float, default=0.5, help="Intervalo de muestreo en segundos")
    p_run.add_argument("--no-cage", action="store_true", help="No envolver Cog en Cage")
    p_run.add_argument("--with-cage", action="store_true", help="Envolver también Firefox en Cage (Wayland)")
    p_run.add_argument("--nested", action="store_true", help="Mantener DISPLAY/WAYLAND_DISPLAY para pruebas anidadas")
    p_run.add_argument("--headless", action="store_true", help="Ejecutar Cage con WLR_BACKENDS=headless sin tocar la TV")
    p_run.add_argument("--cog-platform", default="wl", help="Backend de Cog (--platform=wl|fdo|drm|gtk4)")
    p_run.add_argument("--interactive", action="store_true", help="Esperar a cierre manual del navegador")
    p_run.add_argument("--dry-run", action="store_true", help="Mostrar comando y entorno sin ejecutar")
    p_run.add_argument("--save", action="store_true", help="Guardar informe JSON en --audit-root/reports")

    p_cmp = sub.add_parser("compare", help="Comparar WPE/Cog frente a Firefox con la misma URL o harness")
    target_cmp = p_cmp.add_mutually_exclusive_group(required=True)
    target_cmp.add_argument("--url", help="URL http(s) a comparar")
    target_cmp.add_argument("--tile-id", help="ID de un tile URL de Whale")
    target_cmp.add_argument("--harness", action="store_true", help="Usar el servidor local de auditoría")
    p_cmp.add_argument("--duration", type=float, default=15.0, help="Duración por navegador en segundos")
    p_cmp.add_argument("--interval", type=float, default=0.5, help="Intervalo de muestreo en segundos")
    p_cmp.add_argument("--no-cage", action="store_true", help="Ejecutar Cog sin Cage")
    p_cmp.add_argument("--firefox-cage", action="store_true", help="Ejecutar también Firefox dentro de Cage")
    p_cmp.add_argument("--nested", action="store_true", help="Modo anidado (conserva DISPLAY/WAYLAND_DISPLAY)")
    p_cmp.add_argument("--cog-platform", default="wl", help="Backend de Cog (--platform=wl|fdo|drm|gtk4)")
    p_cmp.add_argument("--save", action="store_true", help="Guardar JSON y Markdown en --audit-root/reports")

    p_cookies = sub.add_parser("cookies", help="Comprobar persistencia de cookies y localStorage en dos arranques")
    p_cookies.add_argument("browser", choices=("cog", "firefox"))
    p_cookies.add_argument("--duration", type=float, default=6.0, help="Duración de cada arranque en segundos")
    p_cookies.add_argument("--no-cage", action="store_true", help="No envolver Cog en Cage")
    p_cookies.add_argument("--with-cage", action="store_true", help="Envolver Firefox en Cage")
    p_cookies.add_argument("--nested", action="store_true", help="Modo anidado")
    p_cookies.add_argument("--headless", action="store_true", help="Ejecutar Cage con WLR_BACKENDS=headless")
    p_cookies.add_argument("--cog-platform", default="wl")
    p_cookies.add_argument("--save", action="store_true", help="Guardar informe JSON")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.subcommand == "probe":
        report = probe_environment()
        if args.json:
            print(json.dumps(report.to_dict(), indent=2, ensure_ascii=False))
        else:
            print(report.to_markdown(), end="")
        return 0

    if args.subcommand == "tiles":
        tiles = discover_url_tiles(tiles_path=args.tiles_path, config_path=args.config)
        if args.json:
            print(json.dumps([t.to_dict() for t in tiles], indent=2, ensure_ascii=False))
        elif not tiles:
            print("No se encontraron tiles URL en el catálogo ni en la configuración.")
        else:
            for tile in tiles:
                tag = "kiosk" if tile.kiosk else "url"
                print(f"- [{tag}] {tile.id}: {tile.name} -> {tile.url}")
        return 0

    if args.subcommand == "harness":
        with AuditHarnessServer(host=args.host, port=args.port) as harness:
            print(f"Servidor de auditoría activo en {harness.url} (Ctrl+C para detener)", flush=True)
            try:
                while True:
                    time.sleep(1.0)
            except KeyboardInterrupt:
                latest = harness.latest_report()
                if latest is not None:
                    print(json.dumps(latest, indent=2, ensure_ascii=False))
        return 0

    profiles = prepare_profile_paths(args.audit_root, profile_name=args.profile, create=not getattr(args, "dry_run", False))

    if args.subcommand == "run":
        use_cage = (not args.no_cage) if args.browser == "cog" else bool(args.with_cage)
        if args.dry_run:
            url = "http://127.0.0.1:<puerto>/" if args.harness else resolve_audit_target(
                url=args.url, tile_id=args.tile_id, tiles_path=args.tiles_path, config_path=args.config
            )[0]
            if args.browser == "cog":
                cmd, env = build_cog_command(url, profiles=profiles, platform=args.cog_platform, use_cage=use_cage, nested=args.nested, headless=args.headless)
            else:
                cmd, env = build_firefox_command(url, profiles=profiles, use_cage=use_cage, nested=args.nested)
            preview = {
                "browser": args.browser,
                "use_cage": use_cage,
                "command": cmd,
                "profile_env": {k: env[k] for k in ("XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_CONFIG_HOME", "LIBSEAT_BACKEND", "MOZ_ENABLE_WAYLAND") if k in env},
            }
            print(json.dumps(preview, indent=2, ensure_ascii=False))
            return 0

        if args.harness:
            with AuditHarnessServer() as harness:
                result = run_single_audit(
                    args.browser,
                    harness.url,
                    profiles=profiles,
                    duration_s=args.duration,
                    sample_interval_s=args.interval,
                    use_cage=use_cage,
                    nested=args.nested,
                    headless=args.headless,
                    cog_platform=args.cog_platform,
                    interactive=args.interactive,
                    harness=harness,
                )
        else:
            url, _ = resolve_audit_target(
                url=args.url, tile_id=args.tile_id, tiles_path=args.tiles_path, config_path=args.config
            )
            result = run_single_audit(
                args.browser,
                url,
                profiles=profiles,
                duration_s=args.duration,
                sample_interval_s=args.interval,
                use_cage=use_cage,
                nested=args.nested,
                cog_platform=args.cog_platform,
                interactive=args.interactive,
            )

        payload = result.to_dict()
        if args.save:
            json_path, _ = save_report(profiles, f"run-{args.browser}", payload)
            payload["saved_report"] = str(json_path)
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0 if result.error is None else 1

    if args.subcommand == "compare":
        url = None
        if not args.harness:
            url, _ = resolve_audit_target(
                url=args.url, tile_id=args.tile_id, tiles_path=args.tiles_path, config_path=args.config
            )
        payload, markdown = run_comparison(
            url,
            use_harness=args.harness,
            profiles=profiles,
            duration_s=args.duration,
            sample_interval_s=args.interval,
            cog_use_cage=not args.no_cage,
            firefox_use_cage=args.firefox_cage,
            nested=args.nested,
            cog_platform=args.cog_platform,
        )
        if args.save:
            json_path, md_path = save_report(profiles, "compare-cog-vs-firefox", payload, markdown=markdown)
            print(f"Informes guardados en:\n- {json_path}\n- {md_path}\n", file=sys.stderr)
        print(markdown, end="")
        return 0

    if args.subcommand == "cookies":
        use_cage = (not args.no_cage) if args.browser == "cog" else bool(args.with_cage)
        payload = run_cookie_persistence_check(
            args.browser,
            profiles=profiles,
            run_duration_s=args.duration,
            use_cage=use_cage,
            nested=args.nested,
            headless=args.headless,
            cog_platform=args.cog_platform,
        )
        if args.save:
            json_path, _ = save_report(profiles, f"cookies-{args.browser}", payload)
            payload["saved_report"] = str(json_path)
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0 if payload["cookie_persisted"] else 1

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
