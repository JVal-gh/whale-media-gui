# Whale Media GUI

- Al abrir un hilo nuevo o retomar trabajo, lee primero [docs/STATUS.md](docs/STATUS.md) y contrástalo con `git status -sb`. Trabaja por módulos pequeños y actualiza el estado al cerrar cada bloque.
- Antes de rastrear el código para responder cómo funciona algo o qué dependencias usa el proyecto, consulta primero `docs/` y [DEPENDENCIAS-Y-FLUJOS.md](DEPENDENCIAS-Y-FLUJOS.md). Cuando hagas cambios estructurales o sustituyas un componente (p. ej. `cage` → `labwc`), actualiza esa documentación en el mismo bloque para que siga siendo la fuente fiable.
- Conserva márgenes, tipografía y controles compartidos. Verifica foco y navegación con teclado, ratón y mando según el entorno.
- Prueba cambios de interfaz en VNC `:2` y registra lo pendiente si no está disponible. Reserva la TV, la sesión física y los cambios de servicios para autorización específica. Conserva configuración y una vía de reversión.
- Haz commits, push, tags y releases solo con autorización. Al publicar, actualiza versión, changelog, ambos README y documentación de instalación afectada.
- Usa el [mapa de dependencias y flujos](DEPENDENCIAS-Y-FLUJOS.md) para localizar los archivos y pruebas del cambio.
- Consulta según la tarea [arquitectura](docs/ARCHITECTURE.md), [decisiones](docs/DECISIONS.md), [hoja de ruta](docs/ROADMAP.md) o [pruebas](docs/TESTING.md).
- Para ahorrar tokens, lee los fragmentos relevantes, aplica parches puntuales y revisa el diff para comprobar que solo contiene los cambios previstos. Amplía el contexto cuando sea necesario para editar con seguridad.
- Para acceder al NUC desde la raíz del repositorio, usa `ssh -F .local/nuc-ssh.conf nuc`. Git ignora la configuración SSH local. Ese acceso tiene permiso `sudo` para realizar cualquier tarea.
- En Windows, usa `.venv\Scripts\python.exe` (con `QT_QPA_PLATFORM=offscreen`, `QT_QUICK_BACKEND=software` y `PYTHONPATH=src`) para `py_compile` y las pruebas locales que no dependan de `dbus`/`evdev` (`test-qml-views.py`, `test-responsive-metrics.py`, `test-system-layer.py`, `test-x11-layer.py` y `test-display-sleep.py`); reserva `ssh -F .local/nuc-ssh.conf nuc` para pruebas con `dbus`/`evdev`/`bash` (`test-tile-catalog.py`, `test-controller-handoff.py`, `test-kiosk-overlay.py`, `test-ui-stability.py`, `test-native-login.sh`) y validaciones en VNC `:2` / EGLFS.
