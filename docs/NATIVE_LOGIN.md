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
