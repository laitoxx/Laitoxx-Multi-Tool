from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtWidgets import QVBoxLayout, QWidget


class EmbeddedGraphSlot(QWidget):
    def __init__(self, theme_provider: Callable[[], dict] | None = None, parent=None):
        super().__init__(parent)
        self._theme_provider = theme_provider or dict
        self._editor = None
        self._pending: tuple[tuple, dict] | None = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

    @property
    def built(self) -> bool:
        return self._editor is not None

    def editor(self):
        if self._editor is None:
            from .graph_editor import GraphEditorWindow

            self._editor = GraphEditorWindow(self, theme_data=self._theme_provider(), embedded=True)
            self.layout().addWidget(self._editor, 1)
            self._editor.show()
            if self._pending is not None:
                args, kwargs = self._pending
                self._pending = None
                self._editor.set_graph(*args, **kwargs)
        return self._editor

    def set_graph(self, graph, *args, **kwargs) -> None:
        if self._editor is not None:
            self._editor.set_graph(graph, *args, **kwargs)
        elif getattr(graph, "nodes", None):
            self._pending = ((graph, *args), kwargs)
        else:
            self._pending = None

    def update_theme(self, theme_data) -> None:
        if self._editor is not None:
            self._editor.update_theme(theme_data)

    def __getattr__(self, name):
        if name in {"_editor", "_pending", "_theme_provider"}:
            raise AttributeError(name)
        return getattr(self.editor(), name)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.editor()
