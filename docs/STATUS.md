# Estado de continuidad

## Verificado en Git local

- `refactor/stability` está en `2b49171` (0.0.11.2) y coincide con la referencia local `origin/refactor/stability`. `main` está en `388863c` (0.0.11).
- `8f0019e` integra consultas asíncronas, recuperación de aplicaciones, creación del menú activo y optimización de partículas. Los commits posteriores ya integran aislamiento del supervisor y políticas de captura del mando. Consulta el [changelog](../CHANGELOG.md) antes de reabrir esos bloques.

## NUC y pendientes

- El usuario confirmó el despliegue de `8f0019e` en `~/whale-native/src` y su respaldo en `~/whale-deploy.ZlVB0u7F/previous-src`. La revisión ejecutada hoy en el NUC queda por comprobar.
- Durante la auditoría se cerró la instancia X11 antigua y se conservó su autostart como `~/.config/autostart/media-center.desktop.before-whale-native`. XFCE siguió activo. Comprueba el estado efectivo antes de restaurar ese archivo o lanzar otra instancia.
- Sigue aplazada la validación física de los cambios recientes con EGLFS, DRM y mando Xbox. Las pruebas X11 y simuladas están en [TESTING](TESTING.md).

## Próximo módulo

La auditoría 0.0.11.2 REV2 del 22/12/2026 actualiza la prioridad a P0. Empezar por inspección de la integridad de tiles y las rutas de supervisor o consola que se puedan contrastar sin TV. Silent Handoff y Silent Boot son propuestas pendientes. La validación física sigue aplazada. Revisar el módulo elegido antes de proponer cambios y esperar autorización para implementar. Los paneles bajo demanda pasan a P1. Véase [ROADMAP](ROADMAP.md).