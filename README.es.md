# Whale Media GUI

<img src="src/media_center/assets/whale-logo.png" alt="Whale Media GUI" width="160">

[English](README.md) | [Español](README.es.md)

Whale Media GUI es una interfaz multimedia a pantalla completa para Debian y XFCE, desarrollada con Python y PySide6. Permite navegar con mando Xbox, teclado y ratón.

## Funcionalidades

- **Interfaz:** diseños Classic y Carrusel, escalado adaptable, colores de acento y fondos configurables. Admite imágenes, fondo del sistema, partículas y partículas prerenderizadas.
- **Tiles:** gestión de comandos, ejecutables, iconos y comportamiento de apertura. Reordenación en el carrusel y protección de acciones integradas.
- **Mando:** navegación exclusiva en Media Center, control del escritorio, mapeo configurable y cambio automático de mando Xbox con intento de recuperar la conexión anterior si falla.
- **Bluetooth:** gestión integrada de dispositivos, emparejamiento y transferencia de archivos.
- **Texto:** teclado en pantalla reutilizable con navegación mediante mando, símbolos y edición.
- **Sistema:** indicadores de almacenamiento, explorador integrado de imágenes, interfaz en español e inglés y confirmación de acciones de energía.

## Requisitos

El entorno compatible es Debian con una sesión X11/XFCE. Las dependencias principales son Python 3.11+, PySide6, python3-evdev, BlueZ, python3-dbus, python3-gi, las bibliotecas X11/XTest y x11-utils. La integración puede requerir systemd, xdg-utils, herramientas de ajustes y sesión de XFCE, BlueZ OBEX y utilidades de audio.

Consulta [dependencies.md](dependencies.md) para ver los paquetes y comandos de instalación de Debian. Moonlight, Jellyfin y otros servicios externos son opcionales y se configuran por separado.

```bash
sudo apt install python3-pyside6.qtwidgets python3-evdev python3-dbus python3-gi bluez x11-utils libx11-6 libxtst6
```

## Ejecución

```bash
PYTHONPATH=src python3 -m media_center --config config/defaults.toml
```

La cruceta y el stick permiten navegar, A selecciona y B vuelve atrás. F11 alterna la pantalla completa. El panel de atajos del escritorio permite volver a Media Center y abrir el teclado.

## Configuración

Edita `config/defaults.toml` para configurar comandos y direcciones. El gestor de tiles también permite configurar comandos y ejecutables desde la interfaz. Los comandos de energía que usan `sudo -n` requieren una regla sudoers limitada.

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
