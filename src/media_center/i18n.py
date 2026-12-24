"""Interface translations. User-entered values are left unchanged."""
from PySide6.QtCore import QObject, QSettings, QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QApplication, QAbstractButton, QLabel, QMenu, QListWidget, QComboBox, QGroupBox, QLineEdit

EN = dict(line.split("|", 1) for line in """
Opciones|Options
Temas|Themes
Idioma|Language
Interfaz|Interface
Carrusel Qt Quick experimental|Experimental Qt Quick carousel
Aceleración por hardware|Hardware acceleration
Los cambios se aplicarán al reiniciar Whale.|Changes take effect when Whale restarts.
CPU (OpenGL no disponible)|CPU (OpenGL unavailable)
Temas y color de acento|Themes and accent color
Color de acento|Accent color
Azul|Blue
Cian|Cyan
Verde|Green
Violeta|Violet
Ámbar|Amber
Rosa|Pink
Acerca de|About
Información de Whale Media GUI|Whale Media GUI information
Versión: 0.0.13.4|Version: 0.0.13.4
El mando está desactivado en esta sesión.|Controller capture is disabled in this session.
Creador: JVal-gh|Creator: JVal-gh
Licencia: GPLv3|License: GPLv3
Dependencias: Python 3.11+, PySide6, evdev, XFCE, BlueZ, systemd|Dependencies: Python 3.11+, PySide6, evdev, XFCE, BlueZ, systemd
Español|Spanish
Inglés|English
Selecciona el idioma de la interfaz|Choose the interface language
Selecciona la interfaz del centro multimedia|Choose the media center interface
Personaliza la apariencia del centro multimedia|Customize the media center appearance
Mando Xbox|Xbox controller
Mando XBOX|Xbox controller
Resincronizar o cambiar mando|Reconnect or switch controller
Resincronizar y refrescar permisos|Reconnect and refresh permissions
Discos|Disks
Configura el indicador de espacio|Configure the storage indicator
Mapeo|Mapping
Consultar controles de escritorio|View desktop controls
Fondo|Background
Personaliza el fondo de la interfaz|Customize the interface background
Volumen de automontaje|Automatic mount volume
Configura el montaje automático|Configure automatic mounting
Ajustes del sistema|System settings
Gestionar tiles|Manage tiles
Reiniciar|Restart
Apagar|Shut down
Salir al escritorio|View desktop
Ver escritorio|View desktop
Volver al escritorio de XFCE|Return to the XFCE desktop
Conéctate a tu PC gaming|Connect to your gaming PC
Películas y series|Movies and series
Bluetooth|Bluetooth
Mando y dispositivos|Controller and devices
Volver a iniciar el equipo|Restart the computer
Reiniciar el equipo|Restart the computer
Apagar el equipo|Shut down the computer
Cerrar|Close
Cancelar|Cancel
Aceptar|Accept
Guardar|Save
Guardar cambios|Save changes
Comando inválido. Revisa las comillas y las barras invertidas.|Invalid command. Check the quotes and backslashes.
Introduce un comando válido.|Enter a valid command.
Actualizar dispositivos|Refresh devices
Añadir|Add
Editar|Edit
Eliminar|Delete
Volver|Back
Selecciona el punto de montaje que quieres mostrar|Choose the mount point to display
Almacenamiento|Storage
Mapeo del mando|Controller mapping
Mando Xbox desconectado|Xbox controller disconnected
Mando Xbox conectado|Xbox controller connected
Volumen no disponible|Volume unavailable
Consultando espacio…|Checking space…
¿Quieres reiniciar el equipo?|Restart the computer?
¿Quieres apagar el equipo?|Shut down the computer?
¿Quieres cerrar Media Center?|Close Media Center?
¿Quieres cerrar la sesión?|Log out of the session?
Se cerrará la sesión actual.|The current session will close.
No se pudo completar|Could not complete
Selecciona un tile o añade uno nuevo|Select a tile or add a new one
Media Center|Media Center
Volver a Media Center|Return to Media Center
Abrir teclado|Open keyboard
Teclado|Keyboard
Espacio|Space
Borrar|Delete
Mayús|Shift
Sí|Yes
No|No
Información|Information
Adaptador|Adapter
Conectar|Connect
Desconectar|Disconnect
Emparejar|Pair
Olvidar|Forget
Visible en menú|Visible in menu
Volumen|Volume
Ruta de montaje|Mount point
Selecciona un volumen y configura su montaje automático.|Select a volume and configure automatic mounting.
Exportar configuración JSON|Export JSON configuration
Aplicar al sistema|Apply to system
Configuración aplicada.|Configuration applied.
¿Aplicar esta configuración al sistema?|Apply this configuration to the system?
Instala primero el asistente administrativo según el README.|Install the administrative helper first.
Gestionar tiles|Manage tiles
Selecciona un tema|Choose a theme
Controles|Controls
Dispositivos|Devices
Buscar|Search
Buscar emojis|Search emoji
Símbolos|Symbols
Logotipos|Logos
Nombre|Name
Descripción|Description
Comando|Command
Ejecutable|Executable
Seleccionar|Select
Examinar|Browse
Icono|Icon
Resincronizar|Reconnect
Estado|Status
Desconectado|Disconnected
Conectado|Connected
Sin fondo|No background
Fondo del sistema|System wallpaper
Imagen|Image
Partículas|Particles
Seleccionar imagen|Select image
Configuración|Settings
Dispositivo|Device
Desactivar|Disable
Activar|Enable
Eliminar dispositivo|Remove device
Propiedades|Properties
Lista de dispositivos|Device list
Cerrar sesión|Log out
Volver al menú|Return to menu
Espacio en disco|Disk space
Mostrar en el menú|Show in menu
Ruta|Path
Teclado en pantalla|On-screen keyboard
Símbolos y emojis|Symbols and emoji
Selecciona una acción|Choose an action
Esta opción requiere iniciar Whale en X11.|This option requires running Whale on X11.
No se pudo solicitar la apertura de Moonlight.|Could not request Moonlight to open.
Moonlight se cerró por un error. Puedes volver a abrirlo.|Moonlight stopped unexpectedly. You can try opening it again.
No se pudo abrir la aplicación web en WPE/Cog.|Could not open the web app in WPE/Cog.
La aplicación web se cerró por un error. Puedes volver a abrirla.|The web app closed unexpectedly. You can try opening it again.
Kiosco web (WPE/Cog)|Web kiosk (WPE/Cog)
EGLFS no pudo iniciar. Whale está en modo X11.|EGLFS failed to start. Whale is running in X11 mode.
Modo seguro X11|X11 failsafe
Forzar el modo X11-Fallback|Force X11-Fallback mode
Volver a Whale|Return to Whale
Volver al modo original|Return to the original mode
Suspender pantalla|Sleep display
Pantalla|Display
Apagado automático de pantalla|Automatic display sleep
Elige cada cuánto tiempo apagar la pantalla|Choose when to turn off the display
Sin apagado|Never
5 min|5 min
15 min|15 min
30 min|30 min
1 h|1 h
2 h|2 h
Recuperación DRM (HDMI 2.0) al despertar|DRM recovery (HDMI 2.0) on wake
Menú flotante y teclado en pantalla en WebKit/Cog|Floating menu and on-screen keyboard in WebKit/Cog
Comportamiento del teclado en pantalla|On-screen keyboard behavior
Configura el comportamiento del teclado en pantalla|Configure on-screen keyboard behavior
Cerrar el teclado automáticamente al pulsar Aceptar|Automatically close the keyboard when pressing Accept
No se pudo iniciar el modo X11-Fallback.|Could not start X11-Fallback mode.
El modo X11-Fallback requiere iniciar Whale con el supervisor.|X11-Fallback mode requires launching Whale with the supervisor.
Whale ya está en modo X11.|Whale is already running on X11.
No se pudo abrir el escritorio XFCE.|Could not open the XFCE desktop.
XFCE se cerró por un error. Puedes volver a abrirlo.|XFCE exited with an error. You can reopen it.
No se pudo cerrar XFCE.|Could not log out of XFCE.
Usa Cerrar para salir de Whale en EGLFS.|Use Close to exit Whale on EGLFS.
La configuración de volúmenes requiere X11.|Volume configuration requires X11.
No se pudo abrir Volumen de automontaje.|Could not open Automatic Mount Volume.
MEDIA  /  OPCIONES|MEDIA  /  OPTIONS
MEDIA  /  OPCIONES  /  TEMAS|MEDIA  /  OPTIONS  /  THEMES
MEDIA  /  OPCIONES  /  ALMACENAMIENTO|MEDIA  /  OPTIONS  /  STORAGE
MEDIA  /  OPCIONES  /  MAPEO|MEDIA  /  OPTIONS  /  MAPPING
◀ ▶ / ELEGIR   ·   A / ABRIR   ·   B / VOLVER|◀ ▶ / CHOOSE   ·   A / OPEN   ·   B / BACK
↑ ↓ / ELEGIR TEMA   ·   A / APLICAR   ·   B / VOLVER|↑ ↓ / CHOOSE THEME   ·   A / APPLY   ·   B / BACK
""".strip().splitlines() if "|" in line)


class InterfaceLanguage(QObject):
    def __init__(self, app):
        super().__init__(app)
        self.language = QSettings("MediaCenter", "MediaCenterUI").value("language", "es")
        self.timer = QTimer(self)
        self.timer.setInterval(500)
        if self.language == "en":
            self.timer.timeout.connect(self.translate_widgets)
            self.timer.start()

    def translate_widgets(self):
        def translated(text):
            if text in EN:
                return EN[text]
            for prefix in ("⚙   ", "▣   ", "▤   ", "↻   ", "⏻   "):
                if text.startswith(prefix) and text[len(prefix):] in EN:
                    return prefix + EN[text[len(prefix):]]
            return text

        for widget in QApplication.allWidgets():
            if isinstance(widget, (QLabel, QAbstractButton)):
                text = widget.text()
                value = translated(text)
                if value != text:
                    widget.setText(value)
            if isinstance(widget, QListWidget):
                for index in range(widget.count()):
                    item = widget.item(index)
                    value = translated(item.text())
                    if value != item.text():
                        item.setText(value)
            if isinstance(widget, QComboBox):
                for index in range(widget.count()):
                    text = widget.itemText(index)
                    if translated(text) != text:
                        widget.setItemText(index, translated(text))
            if isinstance(widget, QGroupBox) and widget.title() in EN:
                widget.setTitle(EN[widget.title()])
            if isinstance(widget, QLineEdit) and widget.placeholderText() in EN:
                widget.setPlaceholderText(EN[widget.placeholderText()])
            if isinstance(widget, QMenu):
                for action in widget.actions():
                    text = action.text()
                    if text in EN:
                        action.setText(EN[text])
            title = widget.windowTitle()
            if title in EN:
                widget.setWindowTitle(EN[title])
            tip = widget.toolTip()
            if tip in EN:
                widget.setToolTip(EN[tip])
