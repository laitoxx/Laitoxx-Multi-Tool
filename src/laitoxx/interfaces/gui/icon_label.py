from PyQt6.QtCore import QRectF, QVariantAnimation
from PyQt6.QtGui import QPainter, QPalette
from PyQt6.QtWidgets import QLabel

from laitoxx.core.settings.visual_effects import effect_enabled

from .icon_animation_paint import paint_motion
from .vector_icons import split_icon_text


class IconLabel(QLabel):
    def __init__(self, text="", parent=None, name=None):
        self._explicit_icon = name
        self._icon_name = name
        self._progress = 0.0
        super().__init__(parent)
        self._animation = QVariantAnimation(self)
        self._animation.setDuration(900)
        self._animation.setStartValue(0.0)
        self._animation.setEndValue(1.0)
        self._animation.valueChanged.connect(self._frame)
        self._animation.finished.connect(lambda: self._frame(0.0))
        self.setText(text)

    def setText(self, text):
        name, label = split_icon_text(text)
        self._icon_name = name or self._explicit_icon
        self.setContentsMargins(24 if self._icon_name else 0, 0, 0, 0)
        super().setText(label)

    def _frame(self, value):
        self._progress = float(value)
        self.update()

    def enterEvent(self, event):
        super().enterEvent(event)
        if self._icon_name and effect_enabled("icon_motion") and self._animation.state() != QVariantAnimation.State.Running:
            self._animation.start()

    def hideEvent(self, event):
        self._animation.stop()
        self._progress = 0.0
        super().hideEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self._icon_name:
            painter = QPainter(self)
            color = self.palette().color(QPalette.ColorRole.WindowText).name()
            paint_motion(painter, QRectF(0, (self.height() - 18) / 2, 18, 18), self._icon_name, color, self._progress)
            painter.end()
