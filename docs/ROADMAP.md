# Hoja de ruta

Propuesta de la auditoría 0.0.11.2 REV2. Los números futuros son orientativos. Consulta [STATUS](STATUS.md) antes de elegir un bloque.

## P0 · 0.0.11.3

1. **Supervisor y mando.** En aislamiento se verificaron salida inesperada, watchdog de 30 s, recuperación X11, liberación del bloqueo tras SIGKILL y reinicios por idioma, acento y tiles. Quedan tty3/autologin real, recuperación con LightDM activo y comprobación física de DRM y permisos. En hardware, ejecutar 20 ciclos con Moonlight y 20 con XFCE, probar reconexión Bluetooth y botones mantenidos, coexistencia con VNC y medir escaneo con Xbox accesible.
2. **Integridad de tiles.** Validados el esquema, los catálogos corruptos, el orden por ID y los conflictos entre dos procesos en VNC. Quedan la concurrencia VNC/EGLFS, la selección por ID, los comandos inválidos y la recuperación del mando físico.
3. **Silent Handoff.** Inspeccionar animaciones, hijos y TTY física. Presentar un fotograma negro tras un fundido de 150–200 ms antes de ceder DRM. Evaluar limpieza y cursor de esa TTY, logs de hijos y conservación de readiness/heartbeat. Cubrir Cage, Xorg, retorno a EGLFS y reinicio. Restaurar consola en salidas y prever recuperación externa tras terminación abrupta.
4. **Silent Boot.** Inspeccionar instalador, launcher, getty/autologin, PAM/MOTD y shell. Proponer un modo reversible con pantalla negra hasta EGLFS y fundido de entrada si es viable. Conservar login manual visible, logs, acceso administrativo, SSH, GRUB y recuperación. Los ajustes globales de GRUB, kernel o systemd requieren autorización específica.

**Aceptación en TV.** Sin pérdida de control ni procesos residuales. En funcionamiento normal, ningún prompt, comando o diagnóstico visible durante login y handoff. Medir tiempos, probar arranque en frío, reinicio, apagado, login manual, fallos y rollback. Documentar parpadeos DRM/KMS, fbcon y límites de HDMI o firmware. Mantener el supervisor y la arquitectura existentes, sin añadir compositor, Plymouth, daemon, splash ni esperas artificiales.

## Etapas posteriores

| Objetivo | Alcance |
|---|---|
| 0.0.12 · WPE/Cog | Módulo independiente de auditoría. Evaluar Cage, tiles URL, VA-API y codecs, 4K60, entrada, cookies, retorno y consumo frente a Firefox. Conservar Firefox hasta validar. |
| 0.0.13 · Rendimiento | Páginas secundarias bajo demanda, consultas y temporizadores, marquee, composición y suspensión QML. Prototipar QQuickWindow, evaluar ListView y cachés. Verificar iGPU y medir partículas antes de evaluar Scene Graph o shaders. Conservar los tres modos. |
| 0.0.14 · Modularización y escalado | Separar páginas, foco y acciones de MainWindow, encapsular X11/XTest y revisar limpieza. Validar fuentes, iconos, márgenes y navegación en 720p, 1080p, 1440p y 2160p. |
| 0.0.15 · Consolidación | Instalación Debian 13, actualización con preferencias, rollback y regresión prolongada. |
| 0.1.0 | Primera versión estable propuesta. |

Objetivos de medición orientativos según [TESTING](TESTING.md). Priorizar correcciones demostradas y mantener Python/PySide6.
