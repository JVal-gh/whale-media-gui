# Native login / Inicio nativo

## English

Start from Debian 13 with XFCE, Bash, systemd, active and enabled LightDM,
a local DRM/KMS display and a working rescue login on tty2 or SSH.
Use a dedicated local account with sudo access. Disable any existing Whale
autostart entry in XFCE so it cannot launch a second copy during desktop handoff.
Keep the checkout for rollback. Run these commands as the intended user.

| Command | Effect |
| --- | --- |
| `bash install.sh` | Install or update the app without changing the boot target. |
| `bash install.sh --dry-run --eglfs` | Simulate package installation only. |
| `bash install.sh --eglfs` | Boot to tty3 and launch Whale after password login. |
| `bash install.sh --eglfs --autologin` | Log in automatically once per boot. Anyone with physical access can use the account and XFCE. |
| `bash install.sh --x11` | Undo managed native boot and restore LightDM on the next boot. |

Choose one installation mode. Reboot manually after changing modes. To update
a managed installation, use the plain installer in XFCE. To change login mode,
restore X11 first and reboot. The installer refuses conflicting system files.
Existing manual prototypes need their original rollback procedure. When reverting an update that uses tile IDs for carousel order, keep the backup of tiles.json and carousel-order.json together with the previous code and launcher.

The getty override selects tty3. The profile hook runs the supervisor from
`~/.local/share/whale-media-gui/current` only for the configured local user.
SSH, VNC and other consoles skip the hook. Normal exit returns to login.
Only keyboard restoration on tty3 and starting LightDM receive passwordless
sudo rules. The Rii rule targets the Telink 05ac:0257 receiver on the active seat.
Other input devices require appropriate active-seat permissions. Check input
before relying on the TV alone. See [supervisor](SUPERVISOR.md) for handoffs.

On the first automatic boot, a five-minute timer checks for the supervisor
on tty3, including during XFCE or Cage use. Keep the supervised session open
until then. If absent, the check restores graphical boot and requests LightDM.
The timer checks that the process is running. The supervisor uses
`/run/lock/whale-eglfs.lock` to reserve the physical output before setting the
tty3 keyboard mode. It keeps the reservation across handoffs and restores the
keyboard mode before releasing it. A competing start exits with status 75
without changing the keyboard mode or requesting LightDM. Other nonzero
supervisor exits request LightDM. Manual recovery from SSH or tty2 is `bash install.sh --x11`
from this checkout, then `sudo reboot`. If the checkout is unavailable, use
`sudo systemctl set-default graphical.target` and reboot. Installed packages,
the controller monitor and user settings are retained.

## Español

Parte de Debian 13 con XFCE, Bash, systemd, LightDM activo y habilitado, una
pantalla DRM/KMS local y acceso de rescate por tty2 o SSH. Usa una cuenta local
con sudo. Desactiva cualquier inicio automático anterior de Whale en XFCE
para evitar una segunda instancia al abrir el escritorio. Conserva el repositorio.

| Comando | Resultado |
| --- | --- |
| `bash install.sh` | Instala o actualiza sin modificar el arranque. |
| `bash install.sh --dry-run --eglfs` | Simula únicamente la instalación de paquetes. |
| `bash install.sh --eglfs` | Abre Whale tras iniciar sesión con contraseña en tty3. |
| `bash install.sh --eglfs --autologin` | Entra automáticamente una vez por arranque. Cualquier persona con acceso físico podrá usar la cuenta y XFCE. |
| `bash install.sh --x11` | Deshace el arranque nativo gestionado y recupera LightDM en el siguiente inicio. |

Elige un modo y reinicia manualmente tras cambiarlo. Actualiza con el instalador
sin opciones desde XFCE. Para cambiar el tipo de inicio de sesión, restaura X11
y reinicia primero. El instalador conserva archivos previos y rechaza conflictos.
Las pruebas manuales anteriores requieren su propio procedimiento de reversión. Para revertir una actualización que guarde el orden por ID, conserva juntas las copias de tiles.json y carousel-order.json y la versión anterior del código y del lanzador.

El servicio de consola selecciona tty3. El perfil ejecuta el supervisor desde
`~/.local/share/whale-media-gui/current` solo para el usuario local configurado.
SSH, VNC y otras consolas quedan fuera. Al cerrar Whale se vuelve al login.
Los únicos permisos sudo sin contraseña son restaurar el teclado de tty3 e
iniciar LightDM. La regla del Rii se limita al receptor Telink 05ac:0257 de la
sesión activa. Otros dispositivos necesitan permisos de entrada adecuados.
Prueba los controles antes de depender solo de la TV. Consulta la
[guía del supervisor](SUPERVISOR.md).

En el primer inicio automático, mantén la sesión abierta cinco minutos.
El temporizador busca el supervisor en tty3, incluso al usar XFCE o Cage.
Si falta, restaura el arranque gráfico y solicita LightDM. El temporizador
comprueba que el proceso sigue activo. El supervisor reserva la salida física
con `/run/lock/whale-eglfs.lock` antes de cambiar el modo del teclado de tty3.
Conserva la reserva durante los traspasos y restaura el teclado antes de
liberarla. Un segundo arranque termina con código 75 sin cambiar el teclado
ni solicitar LightDM. Los demás errores del supervisor solicitan LightDM.
Para volver manualmente desde SSH o tty2, ejecuta `bash install.sh --x11`
desde el repositorio y después `sudo reboot`. Si no tienes el repositorio,
ejecuta `sudo systemctl set-default graphical.target` y reinicia. Se conservan
los paquetes, el monitor del mando y los ajustes del usuario.
## Silent Boot experimental en tty3

El supervisor admite `WHALE_SILENT_BOOT=1` en el entorno del lanzador nativo. El valor predeterminado conserva el arranque existente. Con `--prepare-tty3`, después de adquirir la salida física, limpia la consola con fondo negro y oculta el cursor. Al salir del contexto, incluso por excepción, restablece los atributos de texto y muestra el cursor. Para revertir la opción, retirar la variable del entorno del lanzador antes del siguiente arranque.

Esta primera etapa cubre desde la entrada al supervisor. Queda medir en la TV el intervalo anterior (getty, PAM y shell), la transición DRM al primer fotograma y el comportamiento tras un cierre abrupto. El flujo de login manual y los registros requieren comprobación durante el ensayo físico.

### Recorrido anterior al supervisor en el NUC

Inspección por SSH en modo de lectura, sin iniciar una sesión nueva en tty3.

| Etapa | Configuración observada | Consecuencia para Silent Boot |
|---|---|---|
| getty | El override de tty3 usa un wrapper con autologin de un solo uso. La versión instalada crea `/run/whale-login-once` antes de `chvt 3`; la plantilla del repo lo crea después. Ambas ramas de agetty usan `--noclear`. Existe `/etc/issue`. | Si falla el cambio de VT, el wrapper instalado ya ha consumido el intento automático. Probar por separado el primer acceso y el siguiente prompt manual. |
| login y PAM | La pila `/etc/pam.d/login` incluye dos llamadas a `pam_motd` y una a `pam_mail`. Existen tanto `/run/motd.dynamic` como `/etc/motd`. | Son posibles fuentes de texto antes de Bash. Confirmar con una observación en pantalla cuáles aparecen durante el autologin. |
| Bash | El usuario usa `/bin/bash`. El perfil global carga los scripts de `/etc/profile.d`. En el NUC falta `whale-native.sh` en ese directorio. El enganche está en `~/.profile`, después de cargar `~/.bashrc`, y carga `~/whale-native/packaging/whale-profile.sh`. | En el NUC hay más código de inicio antes del lanzador que en la instalación descrita por la plantilla. Un cambio limitado al perfil empaquetado puede dejar intacta esa ventana. |

Para validar en TV, registrar la secuencia desde el cambio a tty3 hasta el primer fotograma EGLFS en autologin y repetir con login manual. Anotar por separado el texto previo al login, los avisos de sesión y la salida del lanzador. Elegir el punto de intervención después de identificar el primer texto visible. Conservar el prompt de recuperación y los avisos administrativos en las demás sesiones.

### Ensayo físico de Silent Boot

1. Acordar la ventana de uso de la TV y el reinicio antes de empezar. Confirmar acceso de rescate y anotar qué copia del supervisor usa el lanzador, si recibe `--prepare-tty3` y el valor efectivo de `WHALE_SILENT_BOOT`. Si falta alguno de estos datos, marcarlo como desconocido. Un cambio de despliegue o de servicios requiere autorización aparte.
2. Encuadrar solo la pantalla y comenzar a grabar antes del arranque autorizado. En la primera pasada, dejar que tty3 entre por autologin. Revisar la grabación fotograma a fotograma hasta la primera imagen reconocible de Whale. Tomar como referencia temporal la primera aparición identificable de tty3 o, si no se distingue, el inicio de la grabación. Anotar la referencia y la frecuencia de la grabación.
3. Registrar cada cambio visible en orden, incluidos cursor, destellos, intervalos negros, pérdida de señal y texto fugaz. Transcribir solo lo legible, omitiendo datos personales. Atribuir una línea a getty, PAM, Bash o al lanzador solo si hay evidencia. Anotar por separado el instante de la primera imagen de Whale. Si aparece XFCE o se pierde la señal hasta el final, dejar el primer fotograma EGLFS como pendiente.
4. En la misma sesión de arranque, respetar los cinco minutos de la comprobación inicial si está activa. Cuando esté autorizado cerrar la sesión física, salir normalmente de Whale. El autologin de un solo uso ya está consumido. En el siguiente prompt de tty3 comprobar desde la distancia habitual que se leen el prompt y el nombre al escribir, que el cursor se distingue y que al pulsar Intro aparece una petición de contraseña legible. Pausar la grabación para introducir las credenciales y comprobar que la contraseña no tiene eco. Reanudar tras autenticarse y observar la vuelta a Whale. Si el prompt no se puede leer, detener la prueba antes de introducir credenciales.

| Pasada | Tiempo desde la referencia | Texto o imagen observados | Origen probable y evidencia |
|---|---|---|---|
| Autologin | | | |
| Manual | | | |

Añadir una fila por cambio. Evaluar por separado si la grabación muestra texto de consola durante el autologin y si el login manual permite leer ambos prompts y completar el acceso. Registrar como inconclusa cualquier parte que la captura o la observación directa no permita evaluar.
