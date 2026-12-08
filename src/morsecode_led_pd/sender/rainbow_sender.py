from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QStyle, QStyleOptionButton


def enable_rainbow_text(button, speed_ms=4):
    hue = 0
    timer = QTimer(button)

    def custom_paint(event):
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

    def update_hue():
        nonlocal hue
        hue = (hue + 5) % 360
        button.update()

    button.paintEvent = custom_paint
    timer.timeout.connect(update_hue)
    timer.start(speed_ms)
    return timer
