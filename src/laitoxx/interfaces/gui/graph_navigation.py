import math

from PyQt6.QtCore import (
    QAbstractAnimation,
    QEasingCurve,
    QObject,
    QPoint,
    QPointF,
    QRectF,
    QSignalBlocker,
    QVariantAnimation,
)
from PyQt6.QtWidgets import QGraphicsView

from laitoxx.core.settings.visual_effects import effect_enabled


class GraphNavigation(QObject):
    MIN_SCALE = 0.08
    MAX_SCALE = 4.0

    def __init__(self, view):
        super().__init__(view)
        self.view = view
        self._target = 1.0
        self._anchor = QPoint()
        self.animation = QVariantAnimation(self)
        self.animation.setDuration(120)
        self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.animation.valueChanged.connect(self._set_scale)

    def stop(self) -> None:
        self.animation.stop()

    def finish(self):
        if self.animation.state() == QAbstractAnimation.State.Running:
            self.animation.stop()
            self._set_scale(self._target)

    def zoom(self, factor: float, anchor: QPoint | None = None) -> None:
        if not math.isfinite(factor) or factor <= 0:
            return
        current = self.view.transform().m11()
        running = self.animation.state() == QAbstractAnimation.State.Running
        target = (self._target if running else current) * factor
        self._target = max(self.MIN_SCALE, min(self.MAX_SCALE, target))
        self._anchor = anchor if anchor is not None else self.view.viewport().rect().center()
        self.animation.stop()
        if not effect_enabled("graph_motion") or not self.view.isVisible():
            self._set_scale(self._target)
            return
        if math.isclose(current, self._target):
            return
        with QSignalBlocker(self.animation):
            self.animation.setStartValue(current)
            self.animation.setEndValue(self._target)
            self.animation.setCurrentTime(0)
        self.animation.start()

    def _set_scale(self, scale: float) -> None:
        current = self.view.transform().m11()
        if current <= 0:
            return
        anchor = self.view.mapToScene(self._anchor)
        previous = self.view.transformationAnchor()
        self.view.setTransformationAnchor(QGraphicsView.ViewportAnchor.NoAnchor)
        factor = float(scale) / current
        self.view.scale(factor, factor)


        viewport = self.view.viewport()
        top_left = anchor - QPointF(self._anchor) / float(scale)
        required = QRectF(top_left.x(), top_left.y(), viewport.width() / scale, viewport.height() / scale)
        self.view.setSceneRect(self.view.scene().sceneRect().united(required.adjusted(-8, -8, 8, 8)))
        offset = QPointF(viewport.rect().center() - self._anchor) / float(scale)
        self.view.centerOn(anchor + offset)
        self.view.setTransformationAnchor(previous)
