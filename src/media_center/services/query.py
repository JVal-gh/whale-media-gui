"""Run one blocking probe at a time and deliver only the latest result."""
import logging

from PySide6.QtCore import QObject, QThreadPool, Qt, Signal, Slot


class BackgroundQuery(QObject):
    ready = Signal(object)
    _finished = Signal(object, object)

    def __init__(self, parent):
        super().__init__(parent)
        self._active = False
        self._pending = None
        self._finished.connect(self._deliver, Qt.ConnectionType.QueuedConnection)

    def request(self, probe, *, replace=False):
        if self._active:
            if replace:
                self._pending = probe
            return
        self._active = True

        def run():
            try:
                result = probe()
            except Exception:
                logging.exception("Background query failed")
                result = None
                success = False
            else:
                success = True
            try:
                self._finished.emit(success, result)
            except RuntimeError:
                pass  # The owner was destroyed while the query was running.

        QThreadPool.globalInstance().start(run)

    @Slot(object, object)
    def _deliver(self, success, result):
        self._active = False
        pending, self._pending = self._pending, None
        if pending is not None:
            self.request(pending)
        elif success:
            self.ready.emit(result)
