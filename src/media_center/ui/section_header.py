from datetime import datetime

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget


class SectionHeader(QWidget):
    def __init__(self, breadcrumb, height):
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        brand = QLabel(breadcrumb)
        brand.setObjectName("eyebrow")
        layout.addWidget(brand)
        layout.addStretch(1)
        self.clock = QLabel()
        self.clock.setObjectName("clock")
        layout.addWidget(self.clock)
        self.setFixedHeight(height)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_clock)
        self.timer.setInterval(1000)
        self.update_clock()

    def showEvent(self, event):
        super().showEvent(event)
        self.update_clock()
        self.timer.start()

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    def update_clock(self):
        now = datetime.now()
        days = ("LUN", "MAR", "MIÉ", "JUE", "VIE", "SÁB", "DOM")
        months = ("ENE", "FEB", "MAR", "ABR", "MAY", "JUN", "JUL", "AGO", "SEP", "OCT", "NOV", "DIC")
        self.clock.setText(f"{now:%H:%M}   ·   {days[now.weekday()]} {now.day:02d} {months[now.month - 1]}")
