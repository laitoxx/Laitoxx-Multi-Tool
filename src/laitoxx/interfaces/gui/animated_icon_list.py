from PyQt6.QtCore import QEvent, QModelIndex, QPersistentModelIndex, Qt, QVariantAnimation
from PyQt6.QtGui import QIcon, QPalette
from PyQt6.QtWidgets import QApplication, QListWidget, QStyle, QStyledItemDelegate, QStyleOptionViewItem

from laitoxx.core.settings.visual_effects import effect_enabled

from .icon_motion import MotionIconEngine
from .vector_icons import icon

ICON_ROLE = int(Qt.ItemDataRole.UserRole) + 71


def set_item_icon(item, name):
    item.setIcon(icon(name))
    item.setData(ICON_ROLE, name)


class MotionDelegate(QStyledItemDelegate):
    def paint(self, painter, option, index):
        view = self.parent()
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        name = index.data(ICON_ROLE)
        if name:
            view.color = opt.palette.color(
                QPalette.ColorRole.HighlightedText
                if opt.state & QStyle.StateFlag.State_Selected
                else QPalette.ColorRole.Text
            ).name()
            opt.icon = icon(name, view.color)
            if view.hover_index == index and view.original is not None and effect_enabled("icon_motion"):
                opt.icon = QIcon(MotionIconEngine(view))
        view.style().drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, painter, view)


class AnimatedIconList(QListWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.progress = 0.0
        self.original = None
        self.hover_index = QPersistentModelIndex()
        self._observed_window = None
        self.setMouseTracking(True)
        self.setItemDelegate(MotionDelegate(self))
        self.animation = QVariantAnimation(self)
        self.animation.setDuration(800)
        self.animation.setStartValue(0.0)
        self.animation.setEndValue(1.0)
        self.animation.valueChanged.connect(self._frame)
        self.animation.finished.connect(self.stop_motion)
        self.entered.connect(self._hover)
        self.verticalScrollBar().valueChanged.connect(self.stop_motion)
        self.horizontalScrollBar().valueChanged.connect(self.stop_motion)
        self.model().modelAboutToBeReset.connect(self.stop_motion)
        self.model().rowsAboutToBeRemoved.connect(self.stop_motion)
        QApplication.instance().applicationStateChanged.connect(self._app_state)

    def _hover(self, index):
        if self.hover_index == index:
            return
        self.stop_motion()
        name = index.data(ICON_ROLE)
        if not effect_enabled("icon_motion") or not self.isEnabled() or not name:
            return
        self.hover_index = QPersistentModelIndex(index)
        self.name = name
        self.original = index.data(Qt.ItemDataRole.DecorationRole)
        self.progress = 0.0
        self.animation.start()

    def _frame(self, progress):
        if not effect_enabled("icon_motion") or not self.hover_index.isValid():
            self.stop_motion()
            return
        self.progress = progress
        self.viewport().update(self.visualRect(QModelIndex(self.hover_index)))

    def stop_motion(self, *_args):
        previous = QModelIndex(self.hover_index)
        self.animation.stop()
        self.hover_index = QPersistentModelIndex()
        self.original = None
        if previous.isValid():
            self.viewport().update(self.visualRect(previous))

    def set_power_saving(self, enabled):
        if enabled:
            self.stop_motion()

    def refresh_effects(self):
        if not effect_enabled("icon_motion"):
            self.stop_motion()

    def _app_state(self, state):
        if state != Qt.ApplicationState.ApplicationActive:
            self.stop_motion()

    def showEvent(self, event):
        super().showEvent(event)
        window = self.window()
        if window is not self._observed_window:
            if self._observed_window is not None:
                self._observed_window.removeEventFilter(self)
            self._observed_window = window
            window.installEventFilter(self)

    def eventFilter(self, watched, event):
        if watched is self._observed_window and event.type() == QEvent.Type.WindowDeactivate:
            self.stop_motion()
        return super().eventFilter(watched, event)

    def changeEvent(self, event):
        if hasattr(self, "animation") and event.type() in (QEvent.Type.EnabledChange, QEvent.Type.PaletteChange):
            self.stop_motion()
        super().changeEvent(event)

    def leaveEvent(self, event):
        self.stop_motion()
        super().leaveEvent(event)

    def hideEvent(self, event):
        self.stop_motion()
        super().hideEvent(event)
