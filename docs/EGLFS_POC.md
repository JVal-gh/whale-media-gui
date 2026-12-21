# Qt Quick display compatibility test

This standalone experiment does not start Whale or change its settings. It tests a fullscreen Qt Quick window, text, animation and basic keyboard/mouse input. It does not test the Xbox daemon or the full Whale interface.

## X11 baseline

From the project directory in the existing desktop session, use the Python environment that provides PySide6 (Qt Quick and QML modules required).

```bash
QT_QPA_PLATFORM=xcb QSG_INFO=1 python3 tools/eglfs_poc.py --seconds 15
```

Use the arrow keys to select a tile, Enter to advance, click a tile or press Esc to exit. Without `--seconds`, the test runs until closed. On the NUC use VNC :2 for the X11 check and leave :0 untouched.

## EGLFS prerequisites

Check the local NUC without changing system state.

```bash
ls -l /dev/dri/
loginctl session-status
python3 -c 'from PySide6.QtCore import QLibraryInfo; print(QLibraryInfo.path(QLibraryInfo.LibraryPath.PluginsPath))'
```

Inspect the printed plugin directory for `platforms/libqeglfs.so` and available EGLFS device integrations. A plugin alone does not establish DRM access. EGLFS requires a local seat with the display available. X11/VNC cannot display the native EGLFS output. Do not stop LightDM or change device permissions for this test without a separate approved recovery plan.

Only after arranging a local display window and confirming SSH or TTY recovery, run from the authorized local session with the display available.

```bash
QT_QPA_PLATFORM=eglfs QT_QPA_EGLFS_INTEGRATION=eglfs_kms \
QSG_RHI_BACKEND=opengl QSG_INFO=1 python3 tools/eglfs_poc.py --seconds 15
```

Record the Qt platform, scene graph API and renderer reported by Qt, actual display mode, input behavior and exit status. Software rendering such as llvmpipe does not satisfy hardware validation. If startup fails, retain the exact error and stop before changing system services.

## Recovery

The environment variables above apply only to the command. The timeout closes the test automatically; otherwise use Esc or terminate the test process from SSH. Resume the existing X11 workflow in its original session. No service, boot setting, permission or Whale configuration is changed by the test. If the graphical session itself needs restoration, use the previously verified local TTY/SSH recovery plan.

## NUC results

- VNC `:2` with X11 (`xcb`) initialized Qt Quick with Mesa Intel ADL-N and OpenGL 4.6. The test closed automatically.
- The native EGLFS/KMS test opened an OpenGL ES 3.2 context on Mesa Intel ADL-N and exited with status `0`. Qt reported a 16.67 ms vsync interval. The HDMI resolution and display refresh mode remain unverified.
- The native test ran on a temporary VT as the desktop user. The launcher scheduled a transient LightDM recovery timer before stopping LightDM. After the test, SSH confirmed LightDM and Xorg `:0` had returned, VNC `:2` was still running, and the POC process had exited.
- Both runs loaded missing QML modules from packages extracted into the POC directory. The TV image and input on the physical session still need a hands-on check.

## Whale compatibility branch

The application accepts `--platform eglfs` or `--platform xcb`. With no flag, Qt selects its platform as before. Use a separate `XDG_CONFIG_HOME` when testing from a checkout so the test has its own settings.

In EGLFS, Whale defaults to the Widgets carousel at fullscreen size. Set `WHALE_QUICK_CAROUSEL=1` to try the Qt Quick carousel with the QML modules available. The gear opens the in-window Options page directly. External tiles, Show Desktop, logout and the standalone volume configurator display an availability message when invoked. Use the existing Close action to exit.

The branch passed a launch, Options and controlled-close check under X11 in VNC :2. The full application also passed a native EGLFS smoke test on the NUC from an isolated checkout. The harness verified that the fullscreen window and Options page were visible according to Qt and that the application exited with status 0. Qt reported Mesa Intel ADL-N with OpenGL ES 3.2. The harness used the Widgets carousel and the CPU path for Widgets composition. LightDM and Xorg :0 returned, and VNC :2 remained available. TV image, display mode and physical input remain unverified.

A second native run explicitly enabled Qt Quick and asserted that `QQuickWidget` loaded the QML carousel. It opened Options, exited with status 0, and restored LightDM. The run did not measure animation smoothness or exercise physical input.

An automated X11 regression check in VNC :2 passed with both carousels. It exercised the selection logic, checked both carousel boundaries, verified the QML selected index and confirmed that returning from Options preserved the selection. The check invoked application methods directly.

A native capture verified that the visible Qt Quick carousel rendered at 3840 × 2160 with all five tiles and their icons. The tiles shared a lower baseline. This was an application capture, so the TV image and HDMI refresh mode still need verification on site.

## Reproduce the Whale test

From the branch checkout, create an isolated Qt settings directory. For EGLFS, run from an authorized local VT with the display released and LightDM recovery scheduled as described above.

~~~bash
test_settings=$(mktemp -d)
XDG_CONFIG_HOME="$test_settings" PYTHONPATH=src QT_QPA_EGLFS_INTEGRATION=eglfs_kms \
QSG_RHI_BACKEND=opengl QSG_INFO=1 WHALE_DISABLE_GPU=1 WHALE_QUICK_CAROUSEL=1 \
python3 -m media_center --platform eglfs --config config/defaults.toml
~~~

If needed, select the Carrusel theme under Opciones → Interfaz → Temas. If Debian's QML modules are loaded from extracted packages, set `QML_IMPORT_PATH` to their Qt QML directory before running. Omit `WHALE_QUICK_CAROUSEL=1` to test the Widgets carousel.

For the in-person check, record the TV input mode, move through both ends of the carousel with the keyboard and Xbox controller, open and exit Options, then close Whale and confirm the LightDM screen returns. To return to the existing X11 workflow, use its normal launcher after LightDM is active. The temporary Qt settings directory is separate from the user's regular settings.
