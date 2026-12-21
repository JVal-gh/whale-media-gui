# Whale supervisor

The supervisor runs one Whale instance in the foreground. It selects a Qt platform, inherits the current session environment, logs the process lifecycle to stderr and returns the child's exit status. It uses the Python standard library.

From an active X11 session in the project directory:

~~~bash
PYTHONPATH=src python3 -m media_center.supervisor --platform xcb --config config/defaults.toml
~~~

For EGLFS, select `--platform eglfs` and use the local seat and display preparation in [EGLFS_POC.md](EGLFS_POC.md). An installed package also exposes the `whale-supervisor` command.

On SIGINT or SIGTERM, the supervisor asks the running child to terminate. It waits up to five seconds before force-stopping that child. A signal produces exit status `128 + signal`. The default launch runs once. The opt-in [Moonlight handoff](MOONLIGHT_CAGE.md) manages the return to Whale after Cage exits.

## XFCE on demand

The experimental `--xfce-on-demand` option lets **View desktop** open an XFCE session from Whale on EGLFS. The supervisor closes Whale, runs XFCE on a dedicated Xorg server and restarts Whale at the same carousel tile when the user logs out of XFCE. If Xorg cannot start, Whale returns with an in-app error. The feature requires `xinit`, `xauth`, `dbus-run-session`, `xfce4-session` and `Xorg`.

Use the local VT preparation from [EGLFS_POC.md](EGLFS_POC.md), then add `--xfce-on-demand` to the EGLFS supervisor command. This requires an authenticated local VT with `XDG_VTNR` and access to run Xorg. The physical EGLFS-to-Xorg transition still needs verification on the TV.

To exercise the same handoff from an existing X11 test session, use Xephyr:

~~~bash
PYTHONPATH=src python3 -m media_center.supervisor --platform xcb \
  --xfce-nested --config config/defaults.toml
~~~

Open **View desktop** and choose **Log Out** in the nested XFCE session to return. Xephyr uses a separate X display, and the nested XFCE configuration and cache are temporary. To roll back, relaunch the supervisor without the XFCE option. A regular X11 launch continues to use the existing desktop integration.

The NUC test in VNC `:2` opened a real nested XFCE desktop, logged out, and verified that Whale returned with **View desktop** selected. Simulated failures of the X server and the XFCE session both returned to the same tile with an error. The test also checked that the nested X server and its display socket were gone after closing.

## EGLFS startup recovery

When an X11 session is available for recovery, launch the supervisor with the display and authentication environment for that session:

~~~bash
PYTHONPATH=src python3 -m media_center.supervisor --platform eglfs \
  --fallback-x11 --config config/defaults.toml
~~~

Whale signals the supervisor when Qt exposes the window. If the EGLFS process exits without that signal or fails to expose a window within 15 seconds, the supervisor stops that attempt, retries EGLFS once and then attempts X11 once. Use `--eglfs-retries` to choose 0–3 retries and `--startup-timeout` to set the limit for each attempt. A later crash, a normal exit, or a request to stop the supervisor does not start another backend.

The X11 window shows an in-app recovery notice and an `X11-Fallback` label above the home breadcrumb for the whole recovery session. A regular X11 launch has no fallback label. After a Moonlight handoff, the last selected tile is also restored in X11. Recovery uses the inherited `DISPLAY` and X11 credentials.

### Optional LightDM recovery

On a system that already uses LightDM, add `--recover-lightdm` to the command above to hand control to the normal graphical login if X11 is unavailable or fails to start Whale. If LightDM is already active, the supervisor leaves it running. Otherwise it requests a single, non-interactive start and checks the service state. It then exits. The normal graphical login and its autostart settings determine what opens after login.

The supervisor runs as the desktop user. The LightDM start requires existing permission for this exact command:

~~~bash
/usr/bin/sudo -n /usr/bin/systemctl --no-ask-password start lightdm.service
~~~

An administrator who wants automatic recovery can use `visudo` to grant that exact command, substituting the intended local account for `whaleuser`:

~~~sudoers
whaleuser ALL=(root) NOPASSWD: /usr/bin/systemctl --no-ask-password start lightdm.service
~~~

The experimental code does not install this rule or change the service configuration. Missing authorization, a failed start or a timeout is logged and ends the supervisor with an error.

The first recovery test used simulated EGLFS failures and displayed the real X11 recovery window in VNC :2. It verified a failed startup, a timed-out retry, cleanup of the timed-out process, the visible notice, the restored tile, failure without `DISPLAY`, and no retry after readiness. The TV was not used for this test.

A separate NUC test pointed recovery to an unavailable X11 display and confirmed a single failed fallback followed by exit. A simulated shutdown during EGLFS startup stopped and reaped the child without launching X11.

The optional LightDM path was exercised with simulated service commands for an absent or unusable X11 display, an already active service, opt-out, denied authorization, timeout and a service that stayed inactive. A real Whale window then recovered in VNC :2 with the option enabled, and the test confirmed no LightDM start was requested. No service changes or administrator permissions were applied on the NUC.

On the NUC, isolated process checks covered clean exit, nonzero exit, spawn failure, missing X11 display and SIGTERM. The supervisor started Whale on X11 in VNC :2 and on EGLFS from a temporary VT. The EGLFS run logged OpenGL ES 3.2 on Mesa Intel ADL-N. Both supervised runs exited with status 143 after the test sent SIGTERM. After the native test, LightDM and Xorg returned, VNC :2 remained active, and no test process remained. Physical input was outside this check.

A separate NUC test used a child that ignored SIGTERM. The supervisor killed and reaped that child after 5.02 seconds and returned 143.
