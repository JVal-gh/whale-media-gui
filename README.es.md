# Whale Media GUI

![Whale Media GUI](src/media_center/assets/whale-logo.png)

[English](README.md) | [Español](README.es.md)

Interfaz multimedia a pantalla completa para Debian y XFCE, escrita en Python y PySide6. Admite navegación con teclado, ratón y mando Xbox.

## Escalado

La interfaz adapta tipografías, márgenes y tarjetas al tamaño de la ventana tomando 1920×1080 como base.

## Temas

**Classic** conserva la distribución original. **Carrusel** utiliza una posición fija de selección y una cinta horizontal animada. El tema elegido se guarda entre arranques.

## Requisitos

- Python 3.11 o posterior
- PySide6
- python3-evdev para el acceso exclusivo al mando Xbox
- Debian y XFCE para la integración de escritorio

```bash
sudo apt install python3-pyside6.qtwidgets python3-evdev
```

## Ejecución

```bash
PYTHONPATH=src python3 -m media_center --config config/defaults.toml
```

F11 alterna la pantalla completa y Esc vuelve al menú principal. La cruceta y el stick permiten navegar, A selecciona y B vuelve atrás. Al abrir Moonlight se libera la captura exclusiva del mando y se recupera al regresar.

El teclado en pantalla integrado está disponible desde el panel de atajos del
escritorio y los campos de texto. Admite navegación con mando, símbolos y edición.

## Configuración

Edita `config/defaults.toml` para configurar comandos y direcciones. El apagado y reinicio mediante `sudo -n` requieren una regla sudoers limitada a esas acciones.

## SSD

El monitor independiente de systemd está en `ops/ssd-monitor/`. El instalador original utiliza un UUID NTFS y una ruta específicos.

```bash
python3 tools/ssd-configurator.py
```

El configurador independiente detecta volúmenes, exporta JSON y puede aplicar los ajustes mediante un asistente administrativo.

Para un monitor ya instalado, actualízalo con
`sudo bash ops/ssd-monitor/update.sh` e instala el asistente con
`sudo install -o root -g root -m 755 ops/ssd-monitor/configure.py /usr/local/libexec/media-ssd-configure`.
El asistente actualiza la entrada de fstab y reinicia el monitor. Desmonta el
volumen anterior antes de cambiarlo. Se conservan copias de fstab.
El instalador original sigue dirigido al SSD original. Revisa UID/GID 1000
en el asistente para otros usuarios. Exportar JSON no modifica el sistema.

## Integración y licencia

La aplicación conserva Debian, XFCE, LightDM y BlueZ. Revisa los autostarts existentes antes de activar el inicio automático.

El proyecto usa GPLv3. Los recursos de terceros conservan sus licencias y marcas.
