from .design_system import apply_stylesheet, build_workspace_qss, resolved_theme


class GraphEditorStylesheetMixin:
    def _apply_global_style(self):
        theme = resolved_theme(self._theme)
        base = "" if getattr(self, "_embedded_host_styled", False) else build_workspace_qss(self._theme)
        apply_stylesheet(
            self,
            base
            + f"""
QFrame#graphAnalysisBar, QWidget#graphAuthorToolbar {{
    background: {theme["surface_raised_color"]}; border: 1px solid {theme["border_subtle_color"]};
    border-radius: {max(2, int(theme["border_radius"]))}px;
}}
QLabel {{ background: transparent; }}
"""
        )
