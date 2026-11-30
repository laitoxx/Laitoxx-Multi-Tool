from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QFormLayout, QHBoxLayout, QLabel, QPushButton, QTextBrowser, QVBoxLayout, QWidget

from .photo_geo_case import FunctionWorker, GeoCase, _t, esc


class MethodPage(QWidget):
    key = ""
    title_key = ""
    hint_key = ""
    icon = "info"

    def __init__(self, workbench, parent=None):
        super().__init__(parent)
        self.workbench = workbench
        self.case: GeoCase = workbench.case
        self.worker: FunctionWorker | None = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(8)
        title = QLabel(_t(self.title_key))
        title.setObjectName("PanelTitle")
        layout.addWidget(title)
        hint = QLabel(_t(self.hint_key))
        hint.setObjectName("Muted")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.form = QFormLayout()
        self.form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        layout.addLayout(self.form)
        self.actions = QHBoxLayout()
        self.run_button = QPushButton(_t("pg_run"))
        self.run_button.setProperty("variant", "primary")
        self.run_button.clicked.connect(self.run)
        self.actions.addWidget(self.run_button)
        self.actions.addStretch()
        layout.addLayout(self.actions)
        self.output = QTextBrowser()
        self.output.setOpenExternalLinks(True)
        self.output.setMinimumHeight(160)
        layout.addWidget(self.output, 1)
        self.build()

    def build(self) -> None:
        pass

    def run(self) -> None:
        pass

    def activated(self) -> None:
        pass

    def theme(self) -> dict:
        return self.workbench.theme

    def color(self, name: str) -> str:
        from .vector_icons import icon_color

        return icon_color(self.workbench.theme.get(f"{name}_color", "#888888")).name()

    def message(self, text: str, tone: str = "text_secondary") -> None:
        self.output.setHtml(f"<p style='color:{self.color(tone)}'>{esc(text)}</p>")

    def show_html(self, body: str) -> None:
        self.output.setHtml(f"<div style='color:{self.color('text_primary')}'>{body}</div>")

    def section(self, title: str, rows: list[tuple[str, str]]) -> str:
        muted = self.color("text_secondary")
        lines = "".join(
            f"<tr><td style='color:{muted}; padding:2px 12px 2px 0;'>{esc(key)}</td><td>{value}</td></tr>" for key, value in rows
        )
        return f"<p style='margin:10px 0 4px 0; font-weight:700; color:{self.color('accent')}'>{esc(title)}</p><table>{lines}</table>"

    def need_point(self) -> bool:
        if self.case.has_point:
            return True
        self.message(_t("pg_need_point"), "warning")
        return False

    def need_time(self) -> bool:
        if self.case.moment is not None:
            return True
        self.message(_t("pg_need_time"), "warning")
        return False

    def run_job(self, function, done, *args, busy_key: str = "pg_working", **kwargs) -> None:
        self.cancel()
        self.message(_t(busy_key))
        self.run_button.setEnabled(False)
        worker = FunctionWorker(function, *args, **kwargs)
        worker.done.connect(lambda result, w=worker: self._finish(w, done, result))
        worker.failed.connect(lambda error, w=worker: self._fail(w, error))
        worker.progress.connect(self.on_progress)
        self.worker = worker
        worker.launch()

    def on_progress(self, value) -> None:
        if isinstance(value, int):
            self.message(_t("pg_progress", value=value))
        elif value:
            self.message(_t("pg_status", value=str(value)))

    def _finish(self, worker, done, result) -> None:
        if worker is not self.worker:
            return
        self.worker = None
        self.run_button.setEnabled(True)
        done(result)

    def _fail(self, worker, error: str) -> None:
        if worker is not self.worker:
            return
        self.worker = None
        self.run_button.setEnabled(True)
        self.message(_t("pg_failed", message=error), "danger")

    def cancel(self) -> None:
        if self.worker is not None:
            self.worker.cancel()
            self.worker = None
            self.run_button.setEnabled(True)
