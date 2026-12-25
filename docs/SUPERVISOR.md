# Whale supervisor

The supervisor runs one Whale instance in the foreground. It selects a Qt platform, inherits the current session environment, logs the process lifecycle to stderr and returns the child's exit status. It uses the Python standard library.

From an active X11 session in the project directory:

~~~bash
PYTHONPATH=src python3 -m media_center.supervisor --platform xcb --config config/defaults.toml
~~~

For EGLFS, select `--platform eglfs` and use the local seat and display preparation in [EGLFS_POC.md](archive/EGLFS_POC.md). An installed package also exposes the `whale-supervisor` command.

On SIGINT or SIGTERM, the supervisor asks the running child to terminate. It waits up to five seconds before force-stopping that child. A signal produces exit status `128 + signal`. The default launch runs once. The opt-in Moonlight and web-kiosk handoffs run under `labwc` (Wayland) and return to Whale on exit; [MOONLIGHT_CAGE.md](archive/MOONLIGHT_CAGE.md) is kept as historical reference.

## XFCE on demand

The experimental `--xfce-on-demand` option lets **View desktop** open an XFCE session from Whale on EGLFS. The supervisor closes Whale, runs XFCE on a dedicated Xorg server and restarts Whale at the same carousel tile when the user logs out of XFCE. If Xorg cannot start, Whale returns with an in-app error. The feature requires `xinit`, `xauth`, `dbus-run-session`, `xfce4-session` and `Xorg`.

Use the local VT preparation from [EGLFS_POC.md](archive/EGLFS_POC.md), then add `--xfce-on-demand` to the EGLFS supervisor command. This requires an authenticated local VT with `XDG_VTNR` and access to run Xorg. The physical EGLFS-to-Xorg transition still needs verification on the TV.

To exercise the same handoff from an existing X11 test session, use Xephyr:

~~~bash
PYTHONPATH=src python3 -m media_center.supervisor --platform xcb \
  --xfce-nested --config config/defaults.toml
~~~

Open **View desktop** and press **Ctrl + Alt + M** to open Whale's floating menu. Use the arrow keys and **Enter** to choose **Return to Media Center** or the on-screen keyboard. In a local XFCE session, **View + Menu** opens the same menu, the D-pad moves the selection, and **A** confirms it. XFCE's **Log Out** action also returns to Whale.

The floating menu stays open until one of its two actions is chosen. After opening the on-screen keyboard, click another text field or use Tab and Shift+Tab to change the destination. Esc closes the on-screen keyboard.

The temporary XFCE desktop shows Whale's shortcut hint and moves it to the bottom-right corner after three seconds. Native on-demand X11 sessions use 2× UI scaling for GTK and Qt, including the volume configurator. The Xephyr test session uses its usual scale.

Xephyr uses a separate X display with temporary XFCE settings. The nested mode leaves physical controller capture to the host session. To roll back, relaunch the supervisor without the XFCE option. A regular X11 launch continues to use the existing desktop integration.

The NUC test in VNC `:2` opened a real nested XFCE desktop, logged out, and verified that Whale returned with **View desktop** selected. Simulated failures of the X server and the XFCE session both returned to the same tile with an error. The test also checked that the nested X server and its display socket were gone after closing.

A separate isolated VNC run verified that **Ctrl + Alt + M** opens the menu and the arrow keys and **Enter** return to the selected tile in Whale. It also checked that clicking outside leaves the menu open, that text goes to the field clicked with the on-screen keyboard open, and that XFCE lists the installed applications.

## Automatic mount volume

The temporary XFCE desktop includes **Automatic Mount Volume** in Applications. The Debian installer also adds the shortcut to Applications and to the user's desktop directory when available.

With the on-demand supervisor enabled, selecting **Automatic Mount Volume** in Whale's Options opens a separate X11 session containing only the full-screen configurator and `xfwm4`. Close it with **Back**, **Esc**, or Xbox **B** to return to the same option in Whale. An isolated VNC test verified both the shortcut and the full-screen return.

## EGLFS recovery

**Options → X11 failsafe** forces the X11 fallback manually. With `--xfce-on-demand`, the supervisor starts a dedicated X11 session and shows the **X11-Fallback** indicator in Whale. If the supervisor is using `--fallback-x11` with an inherited X display, it can reuse that display. In the forced session, **Options → Return to Whale** restarts the original mode. Closing Whale ends the supervised run.

When an X11 session is available for recovery, launch the supervisor with the display and authentication environment for that session:

~~~bash
PYTHONPATH=src python3 -m media_center.supervisor --platform eglfs \
  --fallback-x11 --config config/defaults.toml
~~~

Whale signals the supervisor when Qt exposes the window. If the EGLFS process exits without that signal or fails to expose a window within 15 seconds, the supervisor stops that attempt, retries EGLFS once and then attempts X11 once. Use `--eglfs-retries` to choose 0–3 retries and `--startup-timeout` to set the limit for each attempt. After startup, Whale sends a heartbeat from the Qt event loop. An unexpected exit or 30 seconds without a heartbeat counts as a failed EGLFS attempt. The supervisor stops and reaps an unresponsive child before retrying or attempting X11. A normal exit, an accepted session handoff and a request to stop the supervisor end the current attempt without triggering recovery.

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

## Interface restart and external session cleanup

During a supervised handoff or interface restart, a visible Whale window fades to black in 180 ms before the normal shutdown path. The supervisor waits for the process to exit before starting the next session. The last VNC frame and process order were checked in isolation. Visibility of the final EGLFS frame, DRM/TTY behavior and physical Xbox transfers still require testing.

Accent, language and catalog changes close the current Whale window through its normal shutdown path. The launcher waits for it to exit before opening Whale again. In supervised recovery mode the new process starts with a fresh readiness handshake and heartbeat.

A display-wake DRM reset or HDMI hotplug reconnect exits with `DRM_HOTPLUG_RESTART_STATUS` (`45`), which resets DRM outputs before restarting Whale without counting as an unexpected crash. Internal restarts (`44` and `45`) clear stale handoff variables (`WHALE_SESSION_FAILED`, `WHALE_RETURN_TILE_ID`) and are capped at 5 restarts within 30 seconds to stop reboot loops. In native `tty3` mode, supervisor logs and child output are redirected to `~/.local/state/whale-media-gui/supervisor.log` and automatically rotated to `supervisor.log.1` at 2 MiB between restarts and handoffs.

For `labwc` (Moonlight / web-kiosk) and dedicated XFCE sessions, the supervisor also adopts and reaps descendants left behind by the session leader. It gives them time to exit on SIGTERM, then uses SIGKILL if needed. If cleanup cannot be confirmed, it ends the supervised run to avoid starting Whale over a session that may still hold the seat. Processes independently launched by a service manager are outside this process tree.

## Exclusive ownership of the physical output

The native EGLFS supervisor takes a nonblocking exclusive lock on `/run/lock/whale-eglfs.lock` before starting Whale or preparing tty3. It holds the lock through Whale restarts, `labwc`, XFCE and X11 recovery. A competing native supervisor exits with status 75. X11 clients, including VNC and nested tests, can run independently. The kernel releases the lock when its owner exits, including after a crash. Leave the lock file in place, since deleting it while a supervisor is running would allow another instance to lock a different inode.

## Controller ownership across handoffs

The supervisor sets `WHALE_CONTROLLER_POLICY` for Whale. Native EGLFS, physical X11 recovery and the native XFCE bridge can capture the controller. Whale on the test display `:2` and the nested XFCE setup disable capture by default. For another test display, launch with `WHALE_CONTROLLER_POLICY=disabled`. Keyboard and mouse still work. For a standalone X11 launch, pass `--controller-policy enabled` or `--controller-policy disabled` to `python3 -m media_center --platform xcb`. The bridge receives its policy separately from the XFCE desktop, whose terminals inherit disabled capture. Whale and the bridge keep permission only for themselves. Closing or crashing releases the kernel grab with the process descriptor, and a live owner retries after contention or disconnect only while its capture is active. `labwc`, `cog` and Moonlight manage their own controller input. The policy coordinates Whale components, and the evdev grab provides kernel exclusivity.

Controller discovery skips devices that sysfs identifies as outside the supported Xbox name and Microsoft vendor rules. Incomplete sysfs metadata falls back to evdev validation. The last successful device is a priority hint. Each attempt still checks the current node, address and input capabilities, so a reconnect can change its event number.

On the NUC, 300 scans of 17 event nodes after warmup took 39.942 ms median, 52.052 ms at p95 and 64.259 ms maximum before filtering. The same test took 1.401 ms, 1.686 ms and 1.861 ms after filtering. The probe never attempted a kernel grab and found no accessible Xbox candidate. The p95 is below the 5 ms target for this case. Measure again with an Xbox connected before considering udev notifications or a worker thread.

Whale closes its evdev descriptor before leaving. XFCE uses its own controller bridge and Moonlight handles the gamepad during playback. When Whale returns, it ignores controls held through the transition and retries if the device is unavailable. A missing or invalid handoff request reopens Whale once with a notice.
