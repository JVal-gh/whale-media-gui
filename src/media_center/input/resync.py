"""Run the Bluetooth handover without blocking the interface."""
import json
from pathlib import Path
import sys

from PySide6.QtCore import QObject, QProcess, Signal


class ControllerResync(QObject):
    progress = Signal(str)
    finished = Signal(bool, str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.process = QProcess(self)
        self.process.readyReadStandardOutput.connect(self._read)
        self.process.finished.connect(self._finished)
        self.process.errorOccurred.connect(self._error)
        self.running = False
        self.buffer = b""
        self.result = None

    def start(self, address):
        if self.running:
            return
        self.running = True
        self.buffer = b""
        self.result = None
        helper = str(Path(__file__).with_name("switch_controller.py"))
        self.process.start(sys.executable, [helper, address or ""])

    def _read(self):
        self.buffer += bytes(self.process.readAllStandardOutput())
        while b"\n" in self.buffer:
            line, self.buffer = self.buffer.split(b"\n", 1)
            try:
                data = json.loads(line)
            except (ValueError, UnicodeDecodeError):
                continue
            if data.get("kind") == "progress":
                self.progress.emit(data.get("message", ""))
            elif data.get("kind") in ("success", "failure"):
                self.result = data

    def _finished(self, code, status):
        self._read()
        if not self.running:
            return
        self.running = False
        result = self.result or {}
        if result.get("kind") == "success":
            self.finished.emit(True, "Mando conectado y entrada HID disponible.", result["address"])
        else:
            message = result.get("message", "No se pudo ejecutar el cambio de mando.")
            if result.get("disconnected"):
                message += (" Se recuperó el mando anterior." if result.get("restored")
                            else " No se pudo recuperar el mando anterior; ponlo en modo de conexión.")
            self.finished.emit(False, message, "")

    def _error(self, error):
        if error == QProcess.ProcessError.FailedToStart and self.running:
            self.running = False
            self.finished.emit(False, "No se pudo iniciar el cambio de mando.", "")
