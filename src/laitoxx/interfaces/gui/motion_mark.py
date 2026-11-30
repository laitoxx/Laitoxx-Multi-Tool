from PyQt6.QtCore import QRectF, Qt, QVariantAnimation
from PyQt6.QtGui import QPainter
from PyQt6.QtWidgets import QLabel

from laitoxx.core.settings.visual_effects import effect_enabled

from .icon_animation_paint import paint_motion


class MotionMark(QLabel):
    def __init__(self, name: str, color: str = "#b7afce", size: int = 18, parent=None, box: int | None = None):
        super().__init__(parent)
        self.icon_name, self.icon_color, self.icon_size = name, color, size
        self.progress = 0.0
        self._played = False
        if box:
            self.setFixedSize(box, box)
        else:
            self.setFixedSize(size + 4, size + 4)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.animation = QVariantAnimation(self)
        self.animation.setDuration(900)
        self.animation.setStartValue(0.0)
        self.animation.setEndValue(1.0)
        self.animation.valueChanged.connect(self._frame)
        self.animation.finished.connect(self._done)

    def set_icon(self, name: str | None = None, color: str | None = None) -> None:
        self.icon_name = name or self.icon_name
        self.icon_color = color or self.icon_color
        self.update()

    def play(self) -> None:
        if not effect_enabled("icon_motion") or not self.isVisible():
            return
        self.animation.stop()
        self.animation.start()

    def _frame(self, value):
        self.progress = float(value)
        self.update()

    def _done(self):
        self.progress = 0.0
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        if not self._played:
            # I greet the first appearance once; later shows stay still unless hovered.
            self._played = True
            self.play()

    def hideEvent(self, event):
        self.animation.stop()
        self.progress = 0.0
        super().hideEvent(event)

    def enterEvent(self, event):
        super().enterEvent(event)
        if self.animation.state() != QVariantAnimation.State.Running:
            self.play()

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        size = self.icon_size
        rect = QRectF((self.width() - size) / 2, (self.height() - size) / 2, size, size)
        paint_motion(painter, rect, self.icon_name, self.icon_color, self.progress)
        painter.end()
