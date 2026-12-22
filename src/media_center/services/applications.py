from __future__ import annotations

import shutil
import subprocess
import webbrowser
from collections.abc import Callable

from PySide6.QtCore import QObject, Signal


class ApplicationService(QObject):
    returned = Signal()
    failed = Signal(str)

    def __init__(self, config: dict, parent: QObject | None = None):
        super().__init__(parent)
        self.config = config
        self._process: subprocess.Popen | None = None
        self.last_process = None

    def launch(self, argv: list[str], wait: bool = False, *, env: dict[str, str] | None = None) -> bool:
        if not argv:
            self.failed.emit("No hay un comando configurado para esta acción.")
            return False
        if shutil.which(argv[0]) is None:
            self.failed.emit(f"No se encuentra «{argv[0]}». Revisa la configuración.")
            return False
        try:
            process = subprocess.Popen(argv, env=env, start_new_session=True)
        except OSError as exc:
            self.failed.emit(f"No se pudo iniciar la aplicación: {exc}")
            return False
        self.last_process = process
        if wait:
            self._process = process
            # Revisión del proceso desde el hilo de interfaz, sin bloquear Qt.
            from PySide6.QtCore import QTimer
            timer = QTimer(self)
            timer.setInterval(500)

            def poll() -> None:
                code = process.poll()
                if code is not None:
                    timer.stop()
                    timer.deleteLater()
                    self._process = None
                    self.returned.emit()
                    if code:
                        self.failed.emit(f"Moonlight terminó con código {code}.")

            timer.timeout.connect(poll)
            timer.start()
        return True

    def open_moonlight(self) -> bool:
        return self.launch(self.config["apps"]["moonlight"], wait=True)

    def open_jellyfin(self) -> None:
        url = self.config["apps"]["jellyfin_url"]
        if not webbrowser.open(url):
            self.failed.emit(f"No se pudo abrir Jellyfin: {url}")

    def open_bluetooth(self) -> None:
        self.launch(self.config["apps"]["bluetooth"])

    def open_settings(self) -> None:
        self.launch(self.config["apps"]["settings"])

    def system_action(self, action: str) -> None:
        argv = list(self.config["system"][action])
        if argv and argv[0] == "systemctl" and "--no-ask-password" not in argv:
            argv.insert(1, "--no-ask-password")
        if not argv:
            self.failed.emit("No hay un comando configurado para esta acción.")
            return
        if shutil.which(argv[0]) is None:
            self.failed.emit(f"No se encuentra «{argv[0]}». Revisa la configuración.")
            return
        try:
            process = subprocess.Popen(
                argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, start_new_session=True,
            )
        except OSError as exc:
            self.failed.emit(f"No se pudo ejecutar la acción del sistema: {exc}")
            return

        from PySide6.QtCore import QTimer
        timer = QTimer(self)
        timer.setInterval(200)

        def poll() -> None:
            if process.poll() is None:
                return
            timer.stop()
            timer.deleteLater()
            output, _ = process.communicate()
            if process.returncode != 0:
                details = (output or "").strip()
                self.failed.emit(details or f"La acción terminó con código {process.returncode}.")

        timer.timeout.connect(poll)
        timer.start()
