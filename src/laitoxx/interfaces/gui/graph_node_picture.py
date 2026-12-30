from __future__ import annotations

import base64
import binascii

from PyQt6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QImageReader, QPainter, QPainterPath, QPen, QPixmap

MAX_TEXT = 400_000
MAX_SIDE = 1024


def load_picture(text: str) -> QPixmap | None:
    # I check the size before decoding, because a graph file can come from another person.
    if not isinstance(text, str) or not text or len(text) > MAX_TEXT:
        return None
    try:
        data = QByteArray(base64.b64decode(text, validate=True))
    except (ValueError, binascii.Error):
        return None
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.ReadOnly)
    reader = QImageReader(buffer)
    size = reader.size()
    if not size.isValid() or max(size.width(), size.height()) > MAX_SIDE:
        return None
    image = reader.read()
    return None if image.isNull() else QPixmap.fromImage(image)


def paint_picture(painter: QPainter, picture: QPixmap, radius: float, border: QColor, width: float) -> None:
    side = min(picture.width(), picture.height())
    source = QRectF((picture.width() - side) / 2, (picture.height() - side) / 2, side, side)
    circle = QPainterPath()
    circle.addEllipse(QPointF(0, 0), radius, radius)
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.setClipPath(circle, Qt.ClipOperation.IntersectClip)
    painter.drawPixmap(QRectF(-radius, -radius, radius * 2, radius * 2), picture, source)
    painter.restore()
    painter.setPen(QPen(border, width))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(circle)
