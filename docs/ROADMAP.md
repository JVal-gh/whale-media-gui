# Hoja de ruta

Propuesta de la auditoría 0.0.11.2 REV2. Los números futuros son orientativos. Consulta [STATUS](STATUS.md) antes de elegir un bloque.

## P0 · 0.0.11.3

1. **Supervisor y mando.** En aislamiento se verificaron salida inesperada, watchdog de 30 s, recuperación X11, liberación del bloqueo tras SIGKILL y reinicios por idioma, acento y tiles. En hardware ya están verificados el arranque real en `tty3`/autologin (`whale-login.sh` → `supervisor` → `eglfs`) y la recuperación automática real a LightDM (`Xorg :0` en `vt7`). Quedan en hardware ejecutar 20 ciclos con Moonlight y 20 con XFCE, probar reconexión Bluetooth y botones mantenidos, coexistencia con VNC y medir escaneo con Xbox accesible.
2. **Integridad de tiles.** Validados el esquema, los catálogos corruptos, el orden y la selección por ID, los comandos inválidos y los conflictos entre dos procesos en VNC. Quedan la concurrencia VNC/EGLFS y la recuperación del mando físico.
3. **Silent Handoff.** Fundido negro implementado y validado en VNC (`15/15` en `classic`, `widget` y `quick`) y traspaso limpio con XFCE en `tty3` en TV. Falta completar la validación formal con el resto de destinos y la recuperación tras una terminación abrupta.

**Aceptación en TV.** Durante el traspaso normal no deben verse el prompt ni los diagnósticos. Medir el tiempo de transición y comprobar que el mando vuelve a responder y que finalizan los procesos de la sesión anterior. Registrar parpadeos de DRM/KMS, fbcon y límites de HDMI o firmware. Mantener el supervisor y la arquitectura existentes.

## Etapas posteriores

| Objetivo | Alcance |
|---|---|
| 0.0.12 · WPE/Cog | Migrado de Cage a `labwc` + `kiosk_bar` + `cog` con cookies SQLite persistentes y escalado responsive (1080p–4K en VNC `:2`). Falta validación física en TV 4K60, VA-API/codecs, entrada y consumo propio. Firefox sale del proyecto y no se realizarán pruebas ni comparativas de rendimiento sobre él. |
| 0.0.13 · Rendimiento | «Acerca de» bajo demanda y suspensión de la cinta QML ya hechos (`v0.0.13`), junto con el bloque `v0.0.13.1` (cursor oculto, Reiniciar/Apagar en `⚙`, recuperación HDMI 2.0 en `drm_hotplug.py` y portales D-Bus en `labwc`). Quedan la medición de `x` en EGLFS/iGPU y, si se justifica, prototipar `QQuickWindow`, evaluar `ListView`/cachés y medir partículas en iGPU. |
| 0.0.14 · Modularización y escalado | Separar páginas, foco y acciones de MainWindow, encapsular X11/XTest y revisar limpieza. Validar fuentes, iconos, márgenes y navegación en 720p, 1080p, 1440p y 2160p. |
| 0.0.15 · Consolidación | Instalación Debian 13, actualización con preferencias, rollback y regresión prolongada. |
| 0.1.0 | Primera versión estable propuesta. |

## Silent Boot · versión posterior por definir

Definir un arranque reversible que mantenga la pantalla en negro hasta el primer fotograma de Whale en EGLFS y evalúe un fundido de entrada. Revisar instalador, launcher, getty/autologin, PAM/MOTD y shell. Mantener visibles el login manual y la recuperación, y conservar registros, acceso administrativo, SSH y GRUB. La validación futura cubrirá arranque en frío, reinicio, apagado, fallos y reversión. Los cambios globales de GRUB, kernel o systemd requieren autorización específica.

Objetivos de medición orientativos según [TESTING](TESTING.md). Priorizar correcciones demostradas y mantener Python/PySide6.
