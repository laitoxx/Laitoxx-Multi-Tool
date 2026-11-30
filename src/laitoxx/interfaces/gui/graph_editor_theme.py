from PyQt6.QtWidgets import QFrame, QLabel, QPushButton, QSlider

from .design_system import apply_stylesheet, resolved_theme
from .graph_controls import GlassPanel, SectionLabel
from .graph_properties import _PropPanel
from .secondary_windows import polish_window


class GraphEditorThemeMixin:
    def _on_panel_opacity(self, value: float):
        self._panel_alpha = value
        for panel in (self._left_panel, self._center_panel, self._right_panel):
            panel.set_alpha(value)

    def update_theme(self, theme_data: dict):
        from laitoxx.core.settings.app_settings import settings

        signature = repr(
            (
                sorted((theme_data or {}).items(), key=lambda item: str(item[0])),
                settings.performance_mode,
                sorted(settings.visual_effects.items()) if isinstance(settings.visual_effects, dict) else settings.visual_effects,
            )
        )
        if signature == getattr(self, "_theme_signature", None):
            return
        self._theme_signature = signature
        self._theme = dict(theme_data or {})
        theme = resolved_theme(self._theme)
        self._apply_global_style()
        self._restyle_widgets(theme)
        if not getattr(self, "_embedded_host_styled", False):
            polish_window(self, self._theme)

    def _restyle_widgets(self, theme):
        border = theme["border_subtle_color"]
        for frame in self.findChildren(QFrame):
            if frame.frameShape() in (QFrame.Shape.VLine, QFrame.Shape.HLine):
                apply_stylesheet(frame, f"background: {border}; border: none;")
        for panel in self.findChildren(GlassPanel):
            panel.set_theme(border, theme["surface_raised_color"])
        for label in self.findChildren(QLabel):
            if not isinstance(label.parentWidget(), _PropPanel):
                apply_stylesheet(label, "")
        for label in self.findChildren(SectionLabel):
            label.setObjectName("SectionLabel")
        for button in self.findChildren(QPushButton):
            if button.property("_color") is None:
                apply_stylesheet(button, "")
        for slider in self.findChildren(QSlider):
            apply_stylesheet(slider, "")
        for panel in self.findChildren(_PropPanel):
            panel.apply_theme(theme["accent_color"], border, theme["text_primary_color"], theme["text_secondary_color"])
        apply_stylesheet(self._nodes_list, "")
        apply_stylesheet(self._edges_list, "")
        self._raw_code.setStyleSheet(
            f"font-family: '{theme['code_font_family']}'; font-size: 11px; "
            f"background: {theme['surface_input_color']}; color: {theme['text_secondary_color']};"
        )
        apply_stylesheet(self._accent_line, f"background: {border}; border: none;")
        apply_stylesheet(self._main_splitter, "")
        apply_stylesheet(self._center_splitter, "")
        self._status.setObjectName("Muted")
        self._node_count.setObjectName("CountBadge")
        self._edge_count.setObjectName("CountBadge")


        self._mermaid_view.apply_theme(self._theme)
