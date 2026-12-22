# Decisiones vigentes

| Decisión | Motivo |
|---|---|
| Conservar Python, PySide6, QWidget y Qt Quick | Mantener los tres modos y las rutas EGLFS/X11 durante cambios incrementales. Una ventana Qt Quick nativa requiere prototipo. |
| Delegar el cambio de sesión física al supervisor | Un solo propietario de la salida DRM y recuperación centralizada. |
| Coordinar el mando con políticas por sesión y exclusividad evdev | Una instancia de prueba no debe capturar el mando de la TV. `labwc`, `cog` y Moonlight administran su propia entrada (`cage` ya no se usa en producción). |
| Resolver consultas lentas fuera del hilo Qt y construir solo el menú activo | Evitar bloqueos y widgets ocultos. QWidget sirve de respaldo si falla Qt Quick. |
| Conservar partículas originales y prerender como modos separados | Mantener la apariencia y limitar el repintado del modo prerender mediante regiones. |
| Mantener integraciones como tiles opcionales | Las instalaciones nuevas deben funcionar sin servicios locales como Jellyfin o Portainer. |
| Priorizar cambios reversibles y pruebas aisladas | Proteger la sesión física y comparar resultados sin interferencias. |
