"""Visual rainbow effects (button text + particle explosion) for the Morse GUI."""

import math
import random

from PySide6.QtCore import QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QStyle, QStyleOptionButton, QWidget


def enable_rainbow_text(button, speed_ms: int = 16, duration_ms: int | None = None):
    """Animates rainbow-colored text on a QPushButton using QPainter."""
    if hasattr(button, "_rainbow_timer") and button._rainbow_timer is not None:
        button._rainbow_timer.stop()

    original_paint = getattr(button, "_original_paint_event", button.paintEvent)
    button._original_paint_event = original_paint

    hue = 0
    timer = QTimer(button)

    def custom_paint(_event):
        painter = QPainter(button)
        painter.setRenderHint(QPainter.Antialiasing)

        opt = QStyleOptionButton()
        button.initStyleOption(opt)
        tekst = opt.text
        opt.text = ""
        button.style().drawControl(QStyle.CE_PushButton, opt, painter, button)

        painter.setPen(QColor.fromHsv(hue, 255, 255))
        painter.setFont(button.font())
        painter.drawText(button.rect(), Qt.AlignCenter, tekst)

    def stop_rainbow():
        timer.stop()
        button.paintEvent = original_paint
        button._rainbow_timer = None
        button.update()

    def update_hue():
        nonlocal hue
        hue = (hue + 6) % 360
        button.update()

    button.paintEvent = custom_paint
    button._rainbow_timer = timer
    timer.timeout.connect(update_hue)
    timer.start(speed_ms)

    if duration_ms is not None:
        QTimer.singleShot(duration_ms, stop_rainbow)

    return timer


class RainbowExplosionOverlay(QWidget):
    """Transparent overlay widget that renders a rainbow particle explosion."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self._particles: list[dict] = []

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._step)
        self.hide()

    def trigger(self, origin: QPointF | None = None, count: int = 90):
        """Spawns a burst of rainbow particles from origin (or window center)."""
        parent = self.parentWidget()
        if parent is not None:
            self.setGeometry(parent.rect())

        if origin is None:
            origin = QPointF(self.width() / 2.0, self.height() / 2.0)

        for _ in range(count):
            angle = random.uniform(0, 2 * math.pi)
            speed = random.uniform(2.5, 11.0)
            self._particles.append(
                {
                    "x": origin.x(),
                    "y": origin.y(),
                    "vx": math.cos(angle) * speed,
                    "vy": math.sin(angle) * speed - 2.5,
                    "size": random.uniform(5.0, 11.0),
                    "hue": random.randint(0, 359),
                    "life": 1.0,
                    "decay": random.uniform(0.015, 0.03),
                }
            )

        self.show()
        self.raise_()
        if not self._timer.isActive():
            self._timer.start(16)

    def _step(self):
        alive = []
        for p in self._particles:
            p["x"] += p["vx"]
            p["y"] += p["vy"]
            p["vy"] += 0.25  # lichte zwaartekracht
            p["vx"] *= 0.98
            p["hue"] = (p["hue"] + 5) % 360
            p["life"] -= p["decay"]
            if p["life"] > 0:
                alive.append(p)

        self._particles = alive
        if not self._particles:
            self._timer.stop()
            self.hide()
        else:
            self.update()

    def paintEvent(self, _event):
        if not self._particles:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)

        for p in self._particles:
            color = QColor.fromHsv(int(p["hue"]), 255, 255, int(255 * p["life"]))
            painter.setBrush(color)
            r = p["size"] * p["life"]
            painter.drawEllipse(QPointF(p["x"], p["y"]), r, r)