# Hoja de ruta

Propuesta de la auditoría 0.0.11.2 REV2. Los números futuros son orientativos. Consulta [STATUS](STATUS.md) antes de elegir un bloque.

## P0 · 0.0.11.3

1. **Supervisor y mando.** En aislamiento se verificaron salida inesperada, watchdog de 30 s, recuperación X11, liberación del bloqueo tras SIGKILL y reinicios por idioma, acento y tiles. Quedan tty3/autologin real, recuperación con LightDM activo y comprobación física de DRM y permisos. En hardware, ejecutar 20 ciclos con Moonlight y 20 con XFCE, probar reconexión Bluetooth y botones mantenidos, coexistencia con VNC y medir escaneo con Xbox accesible.
2. **Integridad de tiles.** Validados el esquema, los catálogos corruptos, el orden y la selección por ID, los comandos inválidos y los conflictos entre dos procesos en VNC. Quedan la concurrencia VNC/EGLFS y la recuperación del mando físico.
3. **Silent Handoff.** Reutilizar el fundido de Qt para presentar negro en 150–200 ms antes de cerrar Whale y ceder DRM al supervisor. Cubrir Cage, Xorg, retorno a EGLFS y reinicio por ajustes. Conservar los registros y el protocolo de disponibilidad y latidos. Evaluar la limpieza de la TTY y la restauración del cursor, incluida la recuperación tras una terminación abrupta.

**Aceptación en TV.** Durante el traspaso normal no deben verse el prompt ni los diagnósticos. Medir el tiempo de transición y comprobar que el mando vuelve a responder y que finalizan los procesos de la sesión anterior. Registrar parpadeos de DRM/KMS, fbcon y límites de HDMI o firmware. Mantener el supervisor y la arquitectura existentes.

## Etapas posteriores

| Objetivo | Alcance |
|---|---|
| 0.0.12 · WPE/Cog | Módulo independiente de auditoría. Evaluar Cage, tiles URL, VA-API y codecs, 4K60, entrada, cookies, retorno y consumo frente a Firefox. Conservar el kiosco Firefox durante la evaluación. Marcarlo como obsoleto cuando se valide su sustitución por WPE/Cog. |
| 0.0.13 · Rendimiento | Páginas secundarias bajo demanda, consultas y temporizadores, marquee, composición y suspensión QML. Prototipar QQuickWindow, evaluar ListView y cachés. Verificar iGPU y medir partículas antes de evaluar Scene Graph o shaders. Conservar los tres modos. |
| 0.0.14 · Modularización y escalado | Separar páginas, foco y acciones de MainWindow, encapsular X11/XTest y revisar limpieza. Validar fuentes, iconos, márgenes y navegación en 720p, 1080p, 1440p y 2160p. |
| 0.0.15 · Consolidación | Instalación Debian 13, actualización con preferencias, rollback y regresión prolongada. |
| 0.1.0 | Primera versión estable propuesta. |

## Silent Boot · versión posterior por definir

Definir un arranque reversible que mantenga la pantalla en negro hasta el primer fotograma de Whale en EGLFS y evalúe un fundido de entrada. Revisar instalador, launcher, getty/autologin, PAM/MOTD y shell. Mantener visibles el login manual y la recuperación, y conservar registros, acceso administrativo, SSH y GRUB. La validación futura cubrirá arranque en frío, reinicio, apagado, fallos y reversión. Los cambios globales de GRUB, kernel o systemd requieren autorización específica.

Objetivos de medición orientativos según [TESTING](TESTING.md). Priorizar correcciones demostradas y mantener Python/PySide6.
