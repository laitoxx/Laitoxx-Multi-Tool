from PyQt6.QtCore import QEasingCurve, QEvent, QObject, QPropertyAnimation, QRectF, Qt, QVariantAnimation
from PyQt6.QtGui import QColor, QPainter, QPalette, QPen
from PyQt6.QtWidgets import QGraphicsOpacityEffect, QPushButton, QStyle, QStyleOptionButton, QStylePainter, QWidget

from laitoxx.core.settings.app_settings import settings
from laitoxx.core.settings.visual_effects import effect_enabled

from .icon_motion import IconMotion
from .vector_icons import icon_color, set_icon, split_icon_text


class AnimatedButton(QPushButton):


    def __init__(self, text: str = "", parent=None):
        if isinstance(text, QWidget):
            parent, text = text, ""
        super().__init__(parent)
        self._hover = 0.0
        self._motion = None
        self._auto_icon = False
        self._icon_motion = None
        self.accent = QColor("#a78bfa")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setText(text)

    def setText(self, text):
        name, label = split_icon_text(text)
        if name:
            set_icon(self, name)
            self._auto_icon = True
            if not label:
                self.setAccessibleName(self.toolTip() or name.replace("-", " "))
        elif self._auto_icon:
            from PyQt6.QtGui import QIcon

            self.setIcon(QIcon())
            self.setProperty("iconName", None)
            self._auto_icon = False
        super().setText(label)

    def setIcon(self, icon):
        motion = getattr(self, "_icon_motion", None)
        if motion is not None:
            motion.stop(restore=False)
        super().setIcon(icon)

    def set_power_saving(self, enabled):
        if enabled:
            self.stop_motion()

    def refresh_effects(self):
        if not effect_enabled("hover_glow"):
            if self._motion is not None:
                self._motion.stop()
            self._hover = 0.0
            self.update()
        if not effect_enabled("icon_motion") and self._icon_motion is not None:
            self._icon_motion.stop()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.isEnabled() and effect_enabled("click_ripple"):
            from .interaction_effects import InteractionPulse

            for pulse in self.findChildren(InteractionPulse):
                pulse.finish()
            InteractionPulse(self, "click_ripple", self.accent, event.position())
        super().mousePressEvent(event)

    def changeEvent(self, event):
        if event.type() in (QEvent.Type.EnabledChange, QEvent.Type.StyleChange, QEvent.Type.PaletteChange):
            if getattr(self, "_icon_motion", None) is not None:
                self._icon_motion.stop()
            if not self.isEnabled() and hasattr(self, "_motion"):
                self.stop_motion()
        super().changeEvent(event)

    def setToolTip(self, text):
        super().setToolTip(text)
        if not self.text():
            self.setAccessibleName(text)

    def showEvent(self, event):
        name = self.property("iconName")
        if name:
            set_icon(self, name, self.palette().color(QPalette.ColorRole.ButtonText).name())
        super().showEvent(event)

    def _animate(self, target):
        if not effect_enabled("hover_glow") or not self.isVisible() or not self.isEnabled():
            if self._motion is not None:
                self._motion.stop()
            self._hover = 0.0
            return
        if self._motion is None:
            self._motion = QVariantAnimation(self)
            self._motion.setDuration(140)
            self._motion.setEasingCurve(QEasingCurve.Type.OutCubic)
            self._motion.valueChanged.connect(self._frame)
        self._motion.stop()
        self._motion.setStartValue(self._hover)
        self._motion.setEndValue(float(target))
        self._motion.start()

    def _frame(self, value):
        self._hover = value
        self.update()

    def stop_motion(self):
        if self._icon_motion is not None:
            self._icon_motion.stop()
        if self._motion is not None:
            self._motion.stop()
        self._hover = 0.0
        self.update()

    def enterEvent(self, event):
        super().enterEvent(event)
        self._animate(1)
        if effect_enabled("icon_motion") and self.property("iconName") and self.isEnabled():
            if self._icon_motion is None:
                self._icon_motion = IconMotion(self)
            self._icon_motion.start()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self._animate(0)
        if self._icon_motion is not None:
            self._icon_motion.stop()

    def hideEvent(self, event):
        self.stop_motion()
        super().hideEvent(event)

    def paintEvent(self, event):
        if self.property("toolCard"):
            option = QStyleOptionButton()
            self.initStyleOption(option)
            rect = self.style().subElementRect(QStyle.SubElement.SE_PushButtonContents, option, self)
            reserved = option.iconSize.width() + 8 if not option.icon.isNull() else 0
            option.text = self.fontMetrics().elidedText(
                option.text, Qt.TextElideMode.ElideRight, max(0, rect.width() - reserved)
            )
            painter = QStylePainter(self)
            painter.drawControl(QStyle.ControlElement.CE_PushButton, option)
            painter.end()
        else:
            super().paintEvent(event)
        if self._hover <= 0 or not effect_enabled("hover_glow"):
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor(self.accent)
        color.setAlphaF(0.65 * self._hover)
        painter.setPen(QPen(color, 1.2))
        color.setAlphaF(0.045 * self._hover)
        painter.setBrush(color)
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 8, 8)


def refresh_visuals(root, theme):

    from PyQt6.QtWidgets import QAbstractButton

    for button in root.findChildren(QAbstractButton):
        name = button.property("iconName")
        if name:
            key = "accent_text_color" if button.property("variant") == "primary" else "text_primary_color"
            set_icon(button, name, theme[key])
        if isinstance(button, AnimatedButton):
            button.accent = icon_color(theme["accent_color"])
            if settings.performance_mode:
                button.stop_motion()


class Reveal(QObject):


    def __init__(self, widget):
        super().__init__(widget)
        self.widget = widget
        self._finished = False
        self.effect = QGraphicsOpacityEffect(widget)
        self.effect.setOpacity(0.35)
        widget.setGraphicsEffect(self.effect)
        widget.installEventFilter(self)
        self.animation = QPropertyAnimation(self.effect, b"opacity", self)
        self.animation.setDuration(180)
        self.animation.setStartValue(0.35)
        self.animation.setEndValue(1.0)
        self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.animation.finished.connect(self.finish)
        self.animation.start()

    def finish(self):
        if self._finished:
            return
        self._finished = True
        self.animation.stop()
        self.widget.removeEventFilter(self)
        self.widget.setGraphicsEffect(None)
        self.deleteLater()

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Hide:
            self.finish()
        return False


def reveal(widget):
    if widget.isVisible() and effect_enabled("entrance_fade") and widget.graphicsEffect() is None:
        Reveal(widget)
