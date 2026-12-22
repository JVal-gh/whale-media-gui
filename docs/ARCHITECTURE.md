# Arquitectura

- `src/media_center/__main__.py` inicia la aplicación PySide6 en X11 (XCB) o EGLFS (DRM/KMS). `config/defaults.toml` configura las acciones. Los tiles del usuario son datos persistentes.
- `ui/main_window.py` coordina navegación, foco y lanzamientos. Crea la vista activa entre clásico QWidget, carrusel QWidget y carrusel Qt Quick integrado. `ui/layout.toml`, `ui/theme/style.qss` y los componentes compartidos definen la presentación. `ui/background.py` administra fondos y suspensión visual.
- `services/` reúne procesos externos, consultas asíncronas, Bluetooth y seguimiento de ventanas X11. `input/` cubre evdev, políticas de captura, mapeo de escritorio, atajos y reconexión.
- `supervisor.py` controla la salida física, arranque, recuperación y cambios de sesión mediante `handoff.py` y `session_processes.py`. En nativo, Whale cede DRM antes de abrir Moonlight en `labwc`/Wayland, el kiosco web (`cog` + barra superior `ui/kiosk_bar.py` en `labwc`/Wayland) o una sesión Xorg para XFCE o el configurador de volúmenes. El supervisor recupera Whale al terminar y admite recuperación X11 y LightDM opcional. VNC prueba rutas X11 en otra sesión.
- `xfce_session.py` gestiona XFCE bajo demanda. `xfce_shortcuts.py` ofrece retorno y teclado flotante. En X11 independiente, la propia GUI gestiona el retorno desde aplicaciones externas.
- El configurador de volúmenes y `ops/ssd-monitor/` tienen su propio ciclo de instalación. El inicio de Whale no requiere el servicio de automontaje.

Guías operativas [Supervisor](SUPERVISOR.md) y [inicio nativo](NATIVE_LOGIN.md). La [PoC EGLFS](EGLFS_POC.md), [MOONLIGHT_CAGE.md](MOONLIGHT_CAGE.md) y [WPE_COG_AUDIT.md](WPE_COG_AUDIT.md) (módulo `wpe_audit/`) documentan pruebas y auditorías históricas o independientes; `cage` ya no se usa en producción.
