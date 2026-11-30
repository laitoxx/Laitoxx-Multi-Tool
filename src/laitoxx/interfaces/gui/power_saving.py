from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QApplication, QGraphicsDropShadowEffect

from laitoxx.core.settings.app_settings import settings
from laitoxx.core.settings.visual_effects import effect_enabled


def sync_shadow(widget, enabled):
    enabled = enabled or not effect_enabled("shadows")
    effect = widget.graphicsEffect()
    if enabled and isinstance(effect, QGraphicsDropShadowEffect):
        widget._saved_shadow = (effect.blurRadius(), effect.offset(), effect.color())
        widget.setGraphicsEffect(None)
    elif not enabled and effect is None and hasattr(widget, "_saved_shadow"):
        radius, offset, color = widget._saved_shadow
        shadow = QGraphicsDropShadowEffect(widget)
        shadow.setBlurRadius(radius)
        shadow.setOffset(offset)
        shadow.setColor(QColor(color))
        widget.setGraphicsEffect(shadow)


def apply_power_saving():
    from .motion import Reveal

    app = QApplication.instance()
    if app is None:
        return
    enabled = settings.performance_mode
    if not effect_enabled("entrance_fade"):
        for window in app.topLevelWidgets():
            for reveal in window.findChildren(Reveal):
                reveal.finish()
    for widget in app.allWidgets():
        setter = getattr(widget, "set_power_saving", None)
        if callable(setter):
            setter(enabled)
        refresh = getattr(widget, "refresh_effects", None)
        if callable(refresh):
            refresh()
        sync_shadow(widget, enabled)
    from .secondary_windows import refresh_secondary_windows

    refresh_secondary_windows()
