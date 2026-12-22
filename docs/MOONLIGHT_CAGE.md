# Experimental Moonlight handoff (historical)

> **Historical reference:** Production Moonlight and `--web-kiosk` handoffs now use `labwc` (Wayland) instead of Cage. This document is kept for historical context from the original PoC.

Run this experiment from an active local Linux VT with access to the display and a recovery plan for LightDM. The supervisor needs Cage and the Moonlight Flatpak available. It uses the same native Wayland command as the standalone Cage test and defaults to the logind seat backend.

```bash
PYTHONPATH=src QT_QPA_EGLFS_INTEGRATION=eglfs_kms \
  python3 -m media_center.supervisor --platform eglfs --moonlight-cage --config config/defaults.toml
```

Select the tile configured as `flatpak run com.moonlight_stream.Moonlight`. Whale saves only that tile's ID in the supervisor's temporary directory and exits through its usual close handler. The supervisor waits for Whale to exit, runs the fixed Cage/Moonlight command, waits for Cage to exit, and reopens Whale with the original tile highlighted. A Moonlight failure is logged and Whale displays a temporary notice on return. A supervisor shutdown signal ends the session.

The option applies only to the experimental supervised EGLFS run. The ordinary X11 launcher and other tiles keep their existing behavior. The supervisor does not stop or start LightDM itself. Use the existing reversible local test procedure to make the physical seat available.

## NUC validation

- An isolated GUI check in VNC :2 verified the requested tile ID, normal GUI shutdown and selection restoration. A simulated Cage failure verified that the supervisor starts Whale again.
- The standalone Cage test on the TV streamed at 3840 × 2160 at 60 FPS using Moonlight's hardware HEVC decoder through Intel VAAPI.
- The physical integration test completed `Whale (EGLFS) → Moonlight (Cage and Wayland) → Whale (EGLFS)` and started a second cycle. The tester confirmed keyboard navigation with the Rii receiver.
- On the test NUC, Qt's default input backend did not open the Rii device nodes even after temporary read access was granted. The successful run used `QT_QPA_EGLFS_NO_LIBINPUT=1` and passed the receiver's keyboard and mouse nodes through `QT_QPA_EVDEV_KEYBOARD_PARAMETERS` and `QT_QPA_EVDEV_MOUSE_PARAMETERS`. The test launcher schedules restoration of the original ACLs. The device paths are local test settings, with no system-wide input configuration changes.
- One integrated stream showed a black screen despite VAAPI decoding frames. A subsequent comparison used the same Cage command for a direct start and a tile-triggered start. Both runs initialized audio and the EGL/GLES renderer with VAAPI at 60 FPS, and the tester reported successful playback. The black screen did not reproduce in that comparison and its cause remains undetermined.
- At the end of the comparison Moonlight exited normally and Whale reopened on EGLFS. After the test supervisor was stopped, LightDM and the original Rii permissions were verified.
- The tester confirmed that the physical Xbox controller worked in Whale on EGLFS, during Moonlight playback, and again after returning to Whale in an earlier run.
- A later physical test confirmed the Rii, standalone keyboard and standalone mouse with Qt evdev discovery and a temporary seat-scoped udev rule. The controller did not respond in that run. Debian detected it and granted the user access, and both the VNC and physical Whale instances had its device open. Which process had exclusive capture was not verified. Repeat the controller test with only the physical Whale instance attempting capture.
- A controlled VNC :2 test simulated Cage exiting with status 7. The supervisor reopened an isolated Whale instance, and the test confirmed the visible recovery notice and restored Moonlight tile. This test used X11 for the recovery window and left the physical session untouched.
- The recovery notice and the EGLFS availability messages appear in an in-window panel that does not take keyboard focus. A VNC :2 smoke test also verified the separate in-window keyboard path: the tile editor accepted typed text, Esc cancelled an edit, and the emoji search received its query directly without desktop text injection. The keyboard smoke test did not use physical EGLFS output.
