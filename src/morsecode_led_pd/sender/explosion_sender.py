import math
import random

from PySide6.QtCore import QEvent, QObject, QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget


class _Particle:
    def __init__(self, x, y, colors, scale=1.0):
        self.pos = QPointF(x, y)
        angle = random.uniform(0, 2 * math.pi)

        # Multiply speed by scale so particles travel farther
        speed = random.uniform(4.5, 13.0) * scale
        self.vx = math.cos(angle) * speed
        self.vy = math.sin(angle) * speed

        # Make individual dots slightly larger too
        self.radius = random.uniform(4.0, 8.0) * math.sqrt(scale)
        self.alpha = 255

        # Lower decay means particles live slightly longer to reach farther out
        self.decay = random.uniform(8, 14)
        self.color = (
            QColor(random.choice(colors))
            if colors
            else QColor.fromHsv(random.randint(0, 359), 220, 255)
        )

    def update(self):
        self.pos.setX(self.pos.x() + self.vx)
        self.pos.setY(self.pos.y() + self.vy)
        self.vy += 0.25  # Gravity
        self.vx *= 0.95  # Slightly less air drag so they fly wider
        self.vy *= 0.95
        self.alpha = max(0, self.alpha - self.decay)
        self.radius *= 0.97


class _ResizeWatcher(QObject):
    def __init__(self, overlay):
        super().__init__(overlay)
        self.overlay = overlay

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Resize:
            self.overlay.resize(obj.size())
        return False


class _ExplosionOverlay(QWidget):
    def __init__(self, parent_window):
        super().__init__(parent_window)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.resize(parent_window.size())
        self.show()

        self._watcher = _ResizeWatcher(self)
        parent_window.installEventFilter(self._watcher)

        self.particles = []
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)

    def add_burst(self, center_point, count=60, colors=None, scale=1.5):
        self.raise_()
        for _ in range(count):
            self.particles.append(
                _Particle(center_point.x(), center_point.y(), colors, scale)
            )
        if not self.timer.isActive():
            self.timer.start(16)

    def _tick(self):
        for p in self.particles[:]:
            p.update()
            if p.alpha <= 0 or p.radius < 0.5:
                self.particles.remove(p)

        self.update()
        if not self.particles:
            self.timer.stop()

    def paintEvent(self, event):
        if not self.particles:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)

        for p in self.particles:
            color = QColor(p.color)
            color.setAlpha(int(p.alpha))
            painter.setBrush(color)
            painter.drawEllipse(p.pos, p.radius, p.radius)


def trigger_explosion(button, count=60, colors=None, scale=1.5):
    """
    Triggers a particle explosion centered on the given QPushButton.

    Args:
        button: The QPushButton widget that was clicked.
        count: Number of particles (default 60).
        colors: Optional list of hex strings.
        scale: Size & spread multiplier (1.0 = small, 1.5 = medium-large, 2.5 = huge).
    """
    top_window = button.window()
    if not top_window:
        return

    overlay = top_window.findChild(_ExplosionOverlay)
    if overlay is None:
        overlay = _ExplosionOverlay(top_window)

    center = button.mapTo(top_window, button.rect().center())
    overlay.add_burst(center, count=count, colors=colors, scale=scale)
