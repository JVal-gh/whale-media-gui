# Whale Media GUI

<img src="src/media_center/assets/whale-logo.png" alt="Whale Media GUI" width="160">

[English](README.md) | [Español](README.es.md)

La [versión 0.0.11](CHANGELOG.md#v0011) incorpora [inicio nativo en EGLFS](docs/NATIVE_LOGIN.md) en tty3, con acceso automático opcional y retorno a LightDM. La rama principal anterior sigue disponible como `legacy`.

La rama experimental conserva la base 0.0.11 para probar el inicio nativo en EGLFS, el acceso automático opcional, XFCE bajo demanda y la recuperación en X11. Las mejoras posteriores están en [`refactor/stability`](https://github.com/JVal-gh/whale-media-gui/tree/refactor/stability). Esa rama incluye el prelanzamiento 0.0.11.1 y los cambios de recuperación del supervisor, propiedad del mando, exclusividad de la salida física y escaneo del mando. Su [guía del supervisor](https://github.com/JVal-gh/whale-media-gui/blob/refactor/stability/docs/SUPERVISOR.md) describe los cambios y las pruebas.

Whale Media GUI es una interfaz multimedia a pantalla completa para Debian y XFCE, desarrollada con Python y PySide6. Permite navegar con mando Xbox, teclado y ratón.

Creado por [JVal-gh](https://github.com/JVal-gh), con la colaboración de Codex en el desarrollo.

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

El lanzador normal abre Whale en la sesión gráfica activa. Consulta la [guía del supervisor](docs/SUPERVISOR.md) para el arranque supervisado, la recuperación manual en X11 y XFCE bajo demanda.

```bash
PYTHONPATH=src python3 -m media_center --config config/defaults.toml
```

La cruceta y el stick permiten navegar, A selecciona y B vuelve atrás. F11 alterna la pantalla completa. En **Opciones → Interfaz** puedes activar el carrusel Qt Quick experimental y reiniciar Whale para probarlo.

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

## Versiones y licencia

Consulta [CHANGELOG.md](CHANGELOG.md) para ver los cambios. El proyecto se distribuye bajo GPLv3. Los recursos de terceros conservan sus licencias y marcas. Las fuentes de los recursos figuran en `src/media_center/assets/brand-sources.txt`.
