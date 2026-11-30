from weakref import WeakSet

from PyQt6 import sip
from PyQt6.QtCore import QEvent, QObject
from PyQt6.QtWidgets import QApplication, QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QTabWidget, QVBoxLayout

from laitoxx.core.settings.visual_effects import effect_enabled

from .design_system import apply_stylesheet, resolved_theme
from .icon_label import IconLabel
from .interaction_effects import InteractionPulse, TabSlide
from .motion import refresh_visuals
from .vector_icons import icon_color

_WINDOWS = WeakSet()


class MetricCard(QFrame):
    def __init__(self, title, name, parent=None):
        super().__init__(parent)
        self.setObjectName("MetricCard")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        label = IconLabel(title, name=name)
        label.setObjectName("Muted")
        self.value = QLabel("0")
        self.value.setObjectName("MetricValue")
        layout.addWidget(label)
        layout.addWidget(self.value)


class WindowHeader(QFrame):
    def __init__(self, title, subtitle, name, parent=None):
        super().__init__(parent)
        self.setObjectName("PageHeader")
        self.icon_name = name
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(18, 14, 18, 14)
        self.row.setSpacing(14)
        from .motion_mark import MotionMark

        self.mark = MotionMark(name, size=26, box=42)
        self.mark.setObjectName("HeaderMark")
        self.row.addWidget(self.mark)
        copy = QVBoxLayout()
        copy.setSpacing(3)
        self.title = QLabel(title)
        self.title.setObjectName("WindowTitle")
        self.subtitle = QLabel(subtitle)
        self.subtitle.setObjectName("Muted")
        self.subtitle.setWordWrap(True)
        copy.addWidget(self.title)
        copy.addWidget(self.subtitle)
        self.row.addLayout(copy, 1)

    def update_theme(self, theme):
        self.mark.set_icon(self.icon_name, theme["accent_color"])


def secondary_qss(theme):
    t = resolved_theme(theme)
    radius = max(2, int(t.get("border_radius", 10)) + int(t.get("radius_delta", 0)))
    header = t["surface_raised_color"]
    if effect_enabled("surface_gradients"):
        header = (
            f"qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 {t['accent_soft_color']}, "
            f"stop:0.65 {t['surface_raised_color']}, stop:1 {t['surface_base_color']})"
        )
    return f"""
QDialog[secondaryWindow="true"] {{ background: {t["surface_base_color"]}; }}
QFrame#PageHeader {{ background: {header}; border: 1px solid {t["border_subtle_color"]};
    border-radius: {radius + 4}px; }}
QLabel#WindowTitle {{ color: {t["text_primary_color"]}; font-size: 22px; font-weight: 700; }}
QLabel#HeaderMark {{ background: {t["accent_soft_color"]}; border: 1px solid {t["border_subtle_color"]};
    border-radius: {radius}px; }}
QWidget[panelRole="sidebar"], QFrame#ToolOptions {{ background: {t["surface_raised_color"]};
    border: 1px solid {t["border_subtle_color"]}; border-radius: {radius}px; }}
QWidget[panelRole="editor"] {{ background: {t["surface_work_color"]};
    border: 1px solid {t["border_subtle_color"]}; border-radius: {radius}px; }}
QLabel#SectionLabel {{ color: {t["text_secondary_color"]}; font-size: 11px; font-weight: 700; padding: 6px 4px; }}
QTabBar::tab {{ padding: 8px 14px; margin-right: 3px; border-top-left-radius: {radius}px;
    border-top-right-radius: {radius}px; }}
QTabBar::tab:selected {{ color: {t["text_primary_color"]}; border-bottom: 2px solid {t["accent_color"]}; }}
QSplitter::handle {{ background: {t["border_subtle_color"]}; }}
QSplitter::handle:hover {{ background: {t["accent_color"]}; }}
QListWidget::item {{ padding: 7px 9px; margin: 1px 0; border-radius: {max(2, radius - 3)}px; }}
QListWidget::item:selected {{ color: {t["text_primary_color"]}; background: {t["accent_soft_color"]}; }}
QLabel#MetricValue {{ color: {t["text_primary_color"]}; font-size: 24px; font-weight: 700; }}
QFrame#MetricCard {{ background: {t["surface_raised_color"]}; border: 1px solid {t["border_subtle_color"]};
    border-radius: {radius}px; }}
QSlider::groove:horizontal {{ height: 4px; background: {t["border_subtle_color"]}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {t["accent_color"]}; border-radius: 2px; }}
QSlider::handle:horizontal {{ width: 14px; margin: -5px 0; background: {t["accent_color"]};
    border: 2px solid {t["surface_raised_color"]}; border-radius: 7px; }}
QSlider::handle:horizontal:focus {{ border-color: {t["text_primary_color"]}; }}
QProgressBar {{ background: {t["surface_input_color"]}; border: 1px solid {t["border_subtle_color"]};
    border-radius: 3px; text-align: center; color: {t["text_primary_color"]}; }}
QProgressBar::chunk {{ background: {t["accent_color"]}; border-radius: 2px; }}
QScrollBar:horizontal {{ background: {t["surface_input_color"]}; height: 8px; margin: 0; }}
QScrollBar::handle:horizontal {{ background: {t["border_strong_color"]}; min-width: 26px; border-radius: 4px; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{ background: transparent; }}
QPushButton[variant="danger"] {{ color: {t["danger_color"]}; border: 1px solid {t["danger_color"]}; }}
"""


class WindowEffects(QObject):
    def __init__(self, root, refresh):
        super().__init__(root)
        self.root = root
        self.refresh = refresh
        self.source = {}
        self.slides = []
        root.installEventFilter(self)
        QApplication.instance().focusChanged.connect(self._focus)
        _WINDOWS.add(self)

    def configure(self, source):
        self.slides = [slide for slide in self.slides if not sip.isdeleted(slide)]
        self.source = dict(source or {})
        theme = resolved_theme(source)
        self.accent = icon_color(theme["accent_color"])
        for tabs in self.root.findChildren(QTabWidget):
            bar = tabs.tabBar()
            slide = bar.findChild(TabSlide)
            if slide is None:
                slide = TabSlide(bar)
                self.slides.append(slide)
            slide.color = self.accent
        for header in self.root.findChildren(WindowHeader):
            header.update_theme(theme)
        refresh_visuals(self.root, theme)

    def _focus(self, previous, current):
        if (
            sip.isdeleted(self.root)
            or not effect_enabled("focus_pulse")
            or not isinstance(current, (QLineEdit, QComboBox))
            or sip.isdeleted(current)
            or not self.root.isAncestorOf(current)
            or current.window() is not self.root.window()
        ):
            return

        ancestor = current.parentWidget()
        while ancestor is not None and ancestor is not self.root:
            if hasattr(ancestor, "_window_effects"):
                return
            ancestor = ancestor.parentWidget()
        for pulse in self.root.findChildren(InteractionPulse):
            if pulse.kind == "focus_pulse":
                pulse.finish()
        InteractionPulse(current, "focus_pulse", self.accent)

    def eventFilter(self, watched, event):
        if sip.isdeleted(self.root):
            return False
        if event.type() in (QEvent.Type.WindowDeactivate, QEvent.Type.Hide, QEvent.Type.Close):
            for pulse in self.root.findChildren(InteractionPulse):
                pulse.finish()
            for slide in self.root.findChildren(TabSlide):
                slide.stop()
        return False


def polish_window(root, theme, refresh=None, base=None):

    root.setProperty("secondaryWindow", True)
    current = root.styleSheet() if base is None else base
    previous = getattr(root, "_secondary_qss", "")
    if base is None and previous and current.endswith(previous):
        current = current[: -len(previous)]
    qss = secondary_qss(theme)
    root._secondary_qss = qss
    apply_stylesheet(root, current + qss)
    if not hasattr(root, "_window_effects"):
        root._window_effects = WindowEffects(root, refresh or getattr(root, "update_theme", None))
    root._window_effects.configure(theme)


def refresh_secondary_windows():
    for controller in list(_WINDOWS):
        if not sip.isdeleted(controller) and controller.refresh is not None:
            controller.refresh(dict(controller.source))
