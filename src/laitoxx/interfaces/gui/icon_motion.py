import weakref

from PyQt6.QtCore import QEvent, QObject, Qt, QVariantAnimation
from PyQt6.QtGui import QIcon, QIconEngine, QPainter, QPalette, QPixmap
from PyQt6.QtWidgets import QApplication, QPushButton

from laitoxx.core.settings.visual_effects import effect_enabled

from .icon_animation_paint import paint_motion


class MotionIconEngine(QIconEngine):
    def __init__(self, motion):
        super().__init__()
        self._motion = weakref.ref(motion) if motion is not None else lambda: None

    def clone(self):
        return MotionIconEngine(self._motion())

    def paint(self, painter, rect, mode, state):
        motion = self._motion()
        if motion is None:
            return
        painter.save()
        if mode == QIcon.Mode.Disabled:
            painter.setOpacity(0.38)
        paint_motion(painter, rect, motion.name, motion.color, motion.progress)
        painter.restore()

    def pixmap(self, size, mode, state):
        return self.scaledPixmap(size, mode, state, 1.0)

    def scaledPixmap(self, size, mode, state, scale):
        pixels = QPixmap(size * scale)
        pixels.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixels)
        self.paint(painter, pixels.rect(), mode, state)
        painter.end()
        pixels.setDevicePixelRatio(scale)
        return pixels


class IconMotion(QObject):
    def __init__(self, button):
        super().__init__(button)
        self.button = button
        self.progress = 0.0
        self.original = None
        self.window = None
        self.animation = QVariantAnimation(self)
        self.animation.setDuration(800)
        self.animation.setStartValue(0.0)
        self.animation.setEndValue(1.0)
        self.animation.valueChanged.connect(self._frame)
        self.animation.finished.connect(self.stop)

    def start(self):
        self.stop()
        button = self.button
        name = button.property("iconName")
        if not effect_enabled("icon_motion") or not name or not button.isVisible() or not button.isEnabled():
            return
        self.name = name
        self.color = button.property("iconColor") or button.palette().color(QPalette.ColorRole.ButtonText).name()
        self.original = QIcon(button.icon())
        self.progress = 0.0
        self.window = button.window()
        self.window.installEventFilter(self)
        QApplication.instance().applicationStateChanged.connect(self._application_state)
        QPushButton.setIcon(button, QIcon(MotionIconEngine(self)))
        self.animation.start()

    def stop(self, restore=True):
        self.animation.stop()
        if self.original is not None:
            original, self.original = self.original, None
            self.window.removeEventFilter(self)
            QApplication.instance().applicationStateChanged.disconnect(self._application_state)
            if restore:
                QPushButton.setIcon(self.button, original)
        self.progress = 0.0

    def _frame(self, progress):
        if not effect_enabled("icon_motion"):
            self.stop()
            return
        self.progress = progress
        self.button.update()

    def _application_state(self, state):
        if state != Qt.ApplicationState.ApplicationActive:
            self.stop()

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Type.WindowDeactivate, QEvent.Type.Hide, QEvent.Type.Close):
            self.stop()
        return False
