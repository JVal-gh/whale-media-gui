# Whale supervisor

The supervisor runs one Whale instance in the foreground. It selects a Qt platform, inherits the current session environment, logs the process lifecycle to stderr and returns the child's exit status. It uses the Python standard library.

From an active X11 session in the project directory:

~~~bash
PYTHONPATH=src python3 -m media_center.supervisor --platform xcb --config config/defaults.toml
~~~

For EGLFS, select `--platform eglfs` and use the local seat and display preparation in [EGLFS_POC.md](EGLFS_POC.md). An installed package also exposes the `whale-supervisor` command.

On SIGINT or SIGTERM, the supervisor asks the running child to terminate. It waits up to five seconds before force-stopping that child. A signal produces exit status `128 + signal`. The default launch runs once. The opt-in [Moonlight handoff](MOONLIGHT_CAGE.md) manages the return to Whale after Cage exits. Automatic backend fallback and service integration are future work.

On the NUC, isolated process checks covered clean exit, nonzero exit, spawn failure, missing X11 display and SIGTERM. The supervisor started Whale on X11 in VNC :2 and on EGLFS from a temporary VT. The EGLFS run logged OpenGL ES 3.2 on Mesa Intel ADL-N. Both supervised runs exited with status 143 after the test sent SIGTERM. After the native test, LightDM and Xorg returned, VNC :2 remained active, and no test process remained. Physical input was outside this check.

A separate NUC test used a child that ignored SIGTERM. The supervisor killed and reaped that child after 5.02 seconds and returned 143.
