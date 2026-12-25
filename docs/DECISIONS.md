# Decisiones de arquitectura

## Decisiones vigentes

| Decisión | Motivo |
|---|---|
| Conservar Python y PySide6, consolidando Qt Quick/QML como único motor de interfaz de forma incremental (`0.0.14` y `0.0.14.1`) | Eliminar la deuda técnica de mantener vistas duplicadas en Qt Widgets (`Classic` y `Widget`) sin bloquear la entrega en un rediseño monolítico. En `0.0.14` se modulariza `main_window.py`, se encapsula X11/XTest y se migran las vistas home (`Quick` y `Classic`) a QML sobre `WhaleController` + `TileListModel` (con `QT_QUICK_BACKEND=software` como respaldo), conservando `QMainWindow` + `QQuickWidget` de forma transitoria para los diálogos del sistema. En `0.0.14.1` se da el salto a `QQuickWindow` puro y overlays QML según las mediciones de `0.0.13`. *(Sustituye a la decisión anterior de conservar QWidget).* |
| Delegar el cambio de sesión física al supervisor | Un solo propietario de la salida DRM y recuperación centralizada (incluidos hotplug HDMI 2.0 y reinicios internos acotados). |
| Usar `labwc` + `kiosk_bar` + `cog` para sesiones web kiosco y retirar `cage` y Firefox | Menor sobrecarga, cookies SQLite persistentes, escalado responsive 1080p–4K y control de overlay/teclado propio en Wayland. Firefox sale del proyecto. |
| Coordinar el mando con políticas por sesión, exclusividad `evdev` y puente `uinput` en `kiosk_bar` | Una instancia de prueba no debe capturar el mando de la TV. `WHALE_CONTROLLER_POLICY` se acota al proceso autorizado (`kiosk_bar` en Wayland/Cog con `uinput`), mientras Moonlight y el escritorio administran su propia entrada. *(Sustituye a la versión anterior sin puente `uinput`).* |
| Resolver consultas lentas fuera del hilo Qt y construir solo la vista activa | Evitar bloqueos del hilo gráfico y del watchdog de 30 s. Ante fallos en una vista QML, el respaldo es el tema integrado y el backend software de Qt Quick, sin depender de Qt Widgets. *(Sustituye a la decisión anterior con respaldo en QWidget).* |
| Separar la capa de sistema de la vista QML y abrir temas 3rd-party mediante contrato versionado (`0.2.0`) | Permitir paquetes de temas externos (`theme.json` + `Main.qml`) sin tocar el núcleo, manteniendo intocables el Silent Handoff, Opciones, menú de energía, teclado y fallback automático al tema integrado. |
| Ejecutar plugins de datos externos fuera de proceso (*out-of-process*) con caché local (`0.2.0`) | Evitar que peticiones de red, fallos o dependencias Python de terceros bloqueen Qt o disparen el watchdog. El núcleo solo consume JSON por `stdout` y caché local de carátulas. |
| Conservar partículas originales y prerender como modos separados | Mantener la apariencia y limitar el repintado del modo prerender mediante regiones. |
| Mantener integraciones como tiles opcionales | Las instalaciones nuevas deben funcionar sin servicios locales como Jellyfin o Portainer (aplica también a futuros plugins). |
| Priorizar cambios reversibles y pruebas aisladas | Proteger la sesión física y comparar resultados sin interferencias. |
| Fijar `QSG_RENDER_LOOP=basic` en `ui/graphics.py` cuando Qt Quick usa OpenGL | En PySide6 con OpenGL real (`eglfs` y `xcb` sobre Mesa Intel), el `threaded render loop` entra en deadlock con el GIL de Python al invocar overrides Python (`QuickWindow.event()`, `QQuickPaintedItem`). El bucle `basic` conserva la aceleración por hardware OpenGL sin bloquear el primer fotograma. |

## Decisiones sustituidas / históricas

| Decisión | Motivo original | Estado |
|---|---|---|
| Conservar Python, PySide6, QWidget y Qt Quick | Mantener los tres modos y las rutas EGLFS/X11 durante cambios incrementales. Una ventana Qt Quick nativa requiere prototipo. | **Sustituida (`0.0.14`):** se retira Qt Widgets y se consolida Qt Quick/QML como motor único. |
| Coordinar el mando con políticas por sesión y exclusividad evdev | Una instancia de prueba no debe capturar el mando de la TV. `labwc`, `cog` y Moonlight administran su propia entrada (`cage` ya no se usa en producción). | **Sustituida (`0.0.13.4`):** en `labwc`/`cog` el mando se coordina ahora desde `kiosk_bar` con `WHALE_CONTROLLER_POLICY` y puente `uinput`. |
| Resolver consultas lentas fuera del hilo Qt y construir solo el menú activo | Evitar bloqueos y widgets ocultos. QWidget sirve de respaldo si falla Qt Quick. | **Sustituida (`0.0.14`):** el respaldo pasa a ser el tema QML integrado y `QT_QUICK_BACKEND=software`, sin depender de QWidget. |