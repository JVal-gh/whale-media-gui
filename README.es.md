# Whale Media GUI

<img src="src/media_center/assets/whale-logo.png" alt="Whale Media GUI" width="160">

[English](README.md) | [Español](README.es.md)

La [versión 0.0.11](CHANGELOG.md#v0011) incorpora [inicio nativo en EGLFS](docs/NATIVE_LOGIN.md) en tty3, con acceso automático opcional y retorno a LightDM. La rama principal anterior sigue disponible como `legacy`.

La [versión 0.0.13](CHANGELOG.md#v0013) integra `labwc` + `kiosk_bar` + WPE/Cog (`--web-kiosk`), corrige el último fotograma negro en los traspasos supervisados, congela la cinta QML durante la suspensión y carga la página «Acerca de» bajo demanda.

La [versión 0.0.14.4](CHANGELOG.md#v00144) devuelve la fecha al menú principal y añade la opción de **Host/IP** en Ajustes, unifica el resalto `activeFillColor` en todos los overlays QML, corrige los metadatos de rollback y el reinicio con código `44` en el actualizador, añade el modal de `sudo` con teclado en pantalla, despliega el teclado en pantalla en campos de texto de Ajustes con mando Xbox y mejora la entrada del mando en Cog/Bluetooth (`B` atrás, `BTN_THUMBR` clic derecho, `BTN_MIDDLE` y fallback `ABS_RZ`).

La [versión 0.0.14.3](CHANGELOG.md#v00143) añade un actualizador integrado en la UI (`⚙` → Actualizaciones) desde el repositorio con prevalidación, conmutación atómica (`current`/`previous` o `rollback/previous`), rollback manual offline siempre disponible y auto-rollback en el supervisor ante fallo de arranque, mueve **Cerrar sesión** (`logout`) a Ajustes y aplica un tono más oscuro del color de acento al botón `⚙` desplegado para distinguirlo de la opción seleccionada.

La [versión 0.0.14.2](CHANGELOG.md#v00142) corrige el deadlock del GIL en Qt Quick OpenGL (`QSG_RENDER_LOOP=basic`), resuelve los fallos tras la migración QML (foco con teclado inalámbrico en Wayland, widget del mando abajo a la derecha, carrusel centrado verticalmente, animaciones del menú engranaje con color de acento dinámico, selector continuo 24×17 RGB/HEX, apertura del configurador de volúmenes y persistencia de `QSettings`/tiles), rediseña los menús de selección múltiple y añade zoom web en Cog (`Ctrl+equal`/`minus`/`0`), escala HiDPI de Moonlight (`1.35x` por defecto) y tamaño de partículas por tema (`50%`–`500%`) con repetición al mantener pulsado y confirmación/progreso de prerenderizado.

La [versión 0.0.14.1](CHANGELOG.md#v00141) pasa el host por defecto a `QQuickWindow` puro (`QuickWindow` sobre `QGuiApplication`, `--legacy-window` conservado temporalmente) con fondo/partículas QML (`Whale.Background 1.0`), overlays QML autocontenidos (`Whale.Overlays 1.0`), cero carga de `QtWidgets`/`QtQuickWidgets` en el arranque por defecto y paridad de foco/suspensión/handoff/`SIGUSR1` validada en Windows y en el NUC.

La [versión 0.0.14](CHANGELOG.md#v0014) consolida las vistas **Classic** y **Carrusel** sobre un único motor Qt Quick/QML (`WhaleController` + `TileListModel` + `ThemeMetrics.qml`) con respaldo automático `QT_QUICK_BACKEND=software`, extrae el catálogo, los diálogos, la capa común X11/XTest y la capa de sistema (`system_layer.py`), y valida el escalado responsive de `720p` a `2160p` en VNC `:2`.

La [versión 0.0.13.4](CHANGELOG.md#v00134) corrige el crash del menú flotante de XFCE, unifica el backend del teclado en pantalla para Qt y Wayland/Cog (`keyboard_backend.py`, `FloatingKeyboard` desacoplado y opción **Teclado** para cerrar al aceptar), y añade navegación y puntero con mando Xbox en Cog (`evdev` + `uinput`, `72-whale-uinput.rules`).

La [versión 0.0.13.3a](CHANGELOG.md#v00133a) añade el proxy LAN HTTPS opcional para Portainer (`opt/portainer-lan-proxy/`) con CA local e integración en Cockpit, corrige la detección del mando Xbox, la lectura de batería y el cierre con botón `B` en el menú flotante de escritorio (`Ctrl+Alt+M`), y se apoya en el refuerzo de QoS de `0.0.13.3`.

La rama `refactor/stability` añade el bloqueo exclusivo de la salida física EGLFS, la recuperación tras el arranque, la limpieza de procesos descendientes de XFCE y `labwc` y una política de captura del mando por sesión. El escaneo usa sysfs para descartar otros dispositivos. En el NUC, sin un mando Xbox accesible, el percentil 95 bajó de 52,052 ms a 1,686 ms. Consulta la [guía del supervisor](docs/SUPERVISOR.md) para ver las condiciones de la prueba y la [guía de inicio nativo](docs/NATIVE_LOGIN.md) para configurar y recuperar el arranque.

Whale Media GUI es una interfaz multimedia a pantalla completa para Debian y XFCE, desarrollada con Python y PySide6. Permite navegar con mando Xbox, teclado y ratón.

Creado por [JVal-gh](https://github.com/JVal-gh), con la colaboración de Codex, Claude y Gemini/Antigravity en el desarrollo.

## Funcionalidades

- **Interfaz:** diseños Classic y Carrusel, escalado adaptable, colores de acento y fondos configurables. Admite imágenes, fondo del sistema, partículas y partículas prerenderizadas.
- **Tiles:** gestión de comandos, ejecutables, iconos y comportamiento de apertura. Reordenación en el carrusel y protección de acciones integradas.
- **Mando:** navegación exclusiva en Media Center, control del escritorio, mapeo configurable y cambio automático de mando Xbox con intento de recuperar la conexión anterior si falla.
- **Bluetooth:** gestión integrada de dispositivos, emparejamiento y transferencia de archivos.
- **Texto:** teclado en pantalla reutilizable con navegación mediante mando, símbolos y edición.
- **Sistema:** indicadores de almacenamiento, explorador integrado de imágenes, interfaz en español e inglés y confirmación de acciones de energía.

## Instalación

Desde el directorio del proyecto, abre una terminal de XFCE/X11 en Debian 13. Usa tu cuenta habitual con acceso a sudo.

```bash
bash install.sh
```

Para una TV dedicada, usa `bash install.sh --eglfs`. Añade `--autologin` solo si cualquier persona con acceso físico puede usar tu cuenta. Recupera el arranque gráfico gestionado con `bash install.sh --x11`. Reinicia manualmente tras cambiar de modo. El instalador sin opciones conserva el arranque existente.

Abre **Whale Media GUI** desde Aplicaciones o el escritorio. El instalador configura Blueman, BlueZ, el monitor Xbox, OpenGL, Firefox ESR y Moonlight. Prepara el asistente de automontaje sin elegir un disco. Usa `bash install.sh --dry-run` para simular APT o `--without-moonlight` para omitir Flatpak. Jellyfin se puede añadir después desde el gestor de tiles. Más detalles en [dependencies.md](dependencies.md).

## Instalación manual

El entorno compatible es Debian con una sesión X11/XFCE. Las dependencias principales son Python 3.11+, PySide6, python3-evdev, BlueZ, python3-dbus, python3-gi, las bibliotecas X11/XTest y x11-utils. La integración puede requerir systemd, xdg-utils, herramientas de ajustes y sesión de XFCE, BlueZ OBEX y utilidades de audio.

Para instalar manualmente, sigue los pasos de [dependencies.md](dependencies.md).

## Ejecución

```bash
PYTHONPATH=src python3 -m media_center --config config/defaults.toml
```

La cruceta y el stick permiten navegar, A selecciona y B vuelve atrás. F11 alterna la pantalla completa. Tanto **Classic** como **Carrusel** usan el motor Qt Quick/QML único con `QT_QUICK_BACKEND=software` como respaldo si no hay aceleración GPU.

En el escritorio, haz clic con el mando en un campo de texto para abrir el teclado. Pulsa **Esc** para cerrarlo. Si la aplicación no expone el campo mediante AT-SPI, pulsa **View + Menu** o **Ctrl + Alt + M** y elige **Abrir teclado**.

## Configuración

Edita `~/.config/media-center-ui/defaults.toml` tras instalar o `config/defaults.toml` si ejecutas desde el código fuente. Usa el gestor de tiles para los comandos y direcciones guardados. Las acciones de energía utilizan los permisos de la sesión.

El monitor pasivo del mando está en `packaging/systemd/whale-controller-monitor.service`. Revisa la ruta del proyecto antes de instalarlo como servicio de usuario. El acceso al mando requiere permisos adecuados sobre sus dispositivos de entrada.

## Automontaje de volúmenes

El monitor independiente de systemd está en `ops/ssd-monitor/`. El configurador independiente detecta volúmenes y exporta JSON:

```bash
python3 tools/ssd-configurator.py
```

Para una instalación existente, actualiza el monitor con `sudo bash ops/ssd-monitor/update.sh` e instala el asistente con `sudo install -o root -g root -m 755 ops/ssd-monitor/configure.py /usr/local/libexec/media-ssd-configure`.
El asistente actualiza la entrada correspondiente de fstab y reinicia el monitor. Desmonta el volumen anterior antes de cambiarlo. Se conservan copias de fstab.
El instalador original utiliza un UUID NTFS y una ruta específicos. Revisa esos valores y UID/GID 1000 antes de instalarlo en otro equipo. Exportar JSON por sí solo no modifica el sistema.

## Proxy LAN opcional para Portainer

Si usas Portainer en local (`:9443`), su certificado autofirmado (`SAN: localhost, 0.0.0.0`) provoca errores TLS al abrirlo por IP LAN en el kiosco WPE/Cog o desde otros equipos. El instalador opcional en [opt/portainer-lan-proxy/](opt/portainer-lan-proxy/README.md) configura un proxy HTTPS `nginx` como servicio `systemd` de usuario con una CA local confiable para el sistema:

```bash
bash opt/portainer-lan-proxy/install.sh --dry-run
bash opt/portainer-lan-proxy/install.sh
```

No se ejecuta con `install.sh` y puede revertirse con `bash opt/portainer-lan-proxy/install.sh --uninstall`.

## Versiones y licencia

Consulta [CHANGELOG.md](CHANGELOG.md) para ver los cambios. El proyecto se distribuye bajo GPLv3. Los recursos de terceros conservan sus licencias y marcas. Las fuentes de los recursos figuran en `src/media_center/assets/brand-sources.txt`.
