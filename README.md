# Media Center UI

Interfaz de salón a pantalla completa para Debian + XFCE, escrita en Python y PySide6. Este prototipo no modifica XFCE, LightDM, Bluetooth ni los autostarts existentes.

## Escalado de pantalla

La interfaz escala automáticamente a partir del tamaño de su ventana, tomando 1920×1080 como base: aproximadamente 1× a 1080p, 1,33× a 1440p y 2× a 4K. El escalado ajusta tipografía, márgenes y tarjetas y se recalcula al cambiar el tamaño de pantalla o ventana.

## Temas

El selector presenta **Classic**, que conserva la pantalla principal original, y **Carrusel**, una pantalla alternativa con selección de foco fijo y cinta horizontal animada. La elección se guarda para los siguientes arranques.

## Requisitos

- Python 3.11 o posterior
- PySide6
- python3-evdev (para capturar el mando Xbox en exclusiva)

En Debian se recomienda instalar las dependencias con el gestor del sistema o crear un entorno virtual. Por ejemplo, si los paquetes están disponibles:

```bash
sudo apt install python3-pyside6.qtwidgets python3-evdev
```

Arranque desde el directorio del proyecto:

```bash
PYTHONPATH=src python3 -m media_center
```

Pulsa `F11` para alternar pantalla completa y `Esc` para volver a la tarjeta inicial. El mando admite cruceta/stick, A para activar y B para volver. La aplicación captura el dispositivo Xbox en exclusiva con `EVIOCGRAB`, así XFCE no recibe a la vez sus botones. Al abrir Moonlight, la captura se libera para que el cliente pueda usar el mando; se recupera al volver al menú. Si no puede obtener acceso exclusivo, la interfaz muestra el motivo y sigue disponible con teclado y ratón.

## Configuración

Edita `config/defaults.toml` y pasa su ruta como argumento:

```bash
PYTHONPATH=src python3 -m media_center --config config/defaults.toml
```

Los comandos y direcciones son configurables. Jellyfin se abre con `xdg-open`; el navegador y la forma de mostrarlo a pantalla completa dependen de la configuración de Debian. Moonlight se lanza como proceso y, cuando termina, la interfaz vuelve al menú. Reiniciar y apagar ejecutan `systemctl` mediante `sudo -n`, sin diálogo de confirmación ni solicitud de contraseña; para ello se requiere una regla sudoers limitada a esas dos acciones.

## Integración futura

La integración con el autostart de XFCE queda deliberadamente fuera de este prototipo. Moonlight y el script de emparejamiento Xbox existentes deben revisarse antes de decidir cómo coordinarlos con la nueva pantalla principal.
