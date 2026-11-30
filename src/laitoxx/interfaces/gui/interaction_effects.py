import math

from PyQt6 import sip
from PyQt6.QtCore import QEvent, QPointF, QRectF, Qt, QVariantAnimation
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QWidget

from laitoxx.core.settings.visual_effects import effect_enabled


class InteractionPulse(QWidget):


    def __init__(self, target, kind, color, origin=None):
        super().__init__(target)
        self._finished = False
        self.target = target
        self.kind = kind
        self.color = QColor(color)
        self.origin = QPointF(origin or target.rect().center())
        self.progress = 0.0
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setGeometry(target.rect())
        target.installEventFilter(self)
        self.animation = QVariantAnimation(self)
        self.animation.setDuration(360 if kind == "click_ripple" else 300)
        self.animation.setStartValue(0.0)
        self.animation.setEndValue(1.0)
        self.animation.valueChanged.connect(self._frame)
        self.animation.finished.connect(self.finish)
        self.show()
        self.raise_()
        self.animation.start()

    def _frame(self, value):
        if not effect_enabled(self.kind):
            self.finish()
            return
        self.progress = value
        self.update()

    def finish(self):
        if sip.isdeleted(self) or self._finished:
            return
        self._finished = True
        self.animation.stop()
        parent = self.parent()
        if parent is not None and not sip.isdeleted(parent):
            parent.removeEventFilter(self)
        self.hide()
        self.deleteLater()

    def refresh_effects(self):
        if not effect_enabled(self.kind):
            self.finish()

    def set_power_saving(self, enabled):
        if enabled:
            self.finish()

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Type.Hide, QEvent.Type.FocusOut, QEvent.Type.EnabledChange):
            self.finish()
        elif event.type() == QEvent.Type.Resize:
            self.setGeometry(watched.rect())
        return False

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
        clip = QPainterPath()
        clip.addRoundedRect(rect, 7, 7)
        painter.setClipPath(clip)
        color = QColor(self.color)
        if self.kind == "click_ripple":
            color.setAlphaF(0.15 * (1 - self.progress))
            painter.setBrush(color)
            painter.setPen(Qt.PenStyle.NoPen)
            radius = math.hypot(self.width(), self.height()) * self.progress
            painter.drawEllipse(self.origin, radius, radius)
        else:
            color.setAlphaF(0.65 * math.sin(math.pi * self.progress))
            painter.setPen(QPen(color, 2.5))
            painter.drawRoundedRect(rect, 7, 7)


class TabSlide(QWidget):


    def __init__(self, bar):
        super().__init__(bar)
        self.bar = bar
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.previous = bar.currentIndex()
        self.color = QColor("#a78bfa")
        self.progress = 0.0
        self.animation = QVariantAnimation(self)
        self.animation.setDuration(180)
        self.animation.setStartValue(0.0)
        self.animation.setEndValue(1.0)
        self.animation.valueChanged.connect(self._frame)
        self.animation.finished.connect(self.stop)
        bar.installEventFilter(self)
        bar.currentChanged.connect(self.change_tab)
        self.hide()

    def change_tab(self, index):
        bar = self.parent()
        previous, self.previous = self.previous, index
        self.stop()
        if not effect_enabled("tab_slide") or not bar.isVisible() or min(index, previous) < 0:
            return
        self.start_rect = QRectF(bar.tabRect(previous))
        self.end_rect = QRectF(bar.tabRect(index))
        self.setGeometry(bar.rect())
        self.progress = 0.0
        self.show()
        self.raise_()
        self.animation.start()

    def _frame(self, value):
        if not effect_enabled("tab_slide"):
            self.stop()
            return
        self.progress = value
        self.update()

    def stop(self):
        self.animation.stop()
        self.hide()

    def refresh_effects(self):
        if not effect_enabled("tab_slide"):
            self.stop()

    def set_power_saving(self, enabled):
        if enabled:
            self.stop()

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Type.Hide, QEvent.Type.Resize, QEvent.Type.Wheel):
            self.stop()
        return False

    def paintEvent(self, event):
        eased = 1 - (1 - self.progress) ** 3
        rect = self.start_rect
        end = self.end_rect
        left = rect.left() + (end.left() - rect.left()) * eased
        width = rect.width() + (end.width() - rect.width()) * eased
        color = QColor(self.color)
        color.setAlphaF(1 - self.progress * self.progress)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawRoundedRect(QRectF(left + 6, end.bottom() - 3, max(0, width - 12), 3), 1.5, 1.5)
