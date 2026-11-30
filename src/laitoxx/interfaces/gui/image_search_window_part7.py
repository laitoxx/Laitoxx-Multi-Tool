# ruff: noqa: F405

from .image_search_window_context import *  # noqa: F403


class ImageSearchWindowMixin7:
    def _build_ctx_geo(self) -> QWidget:
        from .photo_geo_workbench import MethodList

        c = self._tc()
        w = QWidget()
        w.setStyleSheet("background: transparent;")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(8)
        lay.addWidget(_section_label(_t("pg_methods", "Methods"), c["text_dim"]))
        self._geo_methods = MethodList()
        self._geo_methods.setStyleSheet(
            f"QListWidget {{ background: transparent; border: none; color: {c['text_sec']}; }}"
            f"QListWidget::item {{ padding: 5px 4px; }}"
            f"QListWidget::item:selected {{ background: {c['accent_dim']}; color: {c['text_pri']}; border-radius: 6px; }}"
        )
        lay.addWidget(self._geo_methods, 1)
        hint = QLabel(_t("pg_sidebar_hint", "Methods in italics need a real photo"))
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color: {c['text_dim']}; font-size: 11px;")
        lay.addWidget(hint)
        return w

    def _geo_workbench_widget(self):
        workbench = getattr(self, "_geo_workbench", None)
        if workbench is None:
            from .photo_geo_workbench import PhotoGeoWorkbench

            workbench = PhotoGeoWorkbench(self._theme, self._results_container)
            workbench.bind_list(self._geo_methods)
            self._geo_workbench = workbench
            self._geo_loaded_path = None
        return workbench

    def _show_geo(self) -> None:
        if not self._pil_original or not self._file_path:
            label = QLabel(_t("pg_load_hint", "Load a photo to start geo-verification"))
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setWordWrap(True)
            label.setStyleSheet(f"color: {self._tc()['text_dim']}; padding: 24px;")
            self._add_result_widget(label)
            return
        workbench = self._geo_workbench_widget()
        self._add_result_widget(workbench)
        workbench.show()
        self._v_splitter.setSizes([150, 900])
        if self._geo_loaded_path != self._file_path:
            self._geo_loaded_path = self._file_path
            workbench.load(self._file_path, self._pil_original)
            self._geo_methods.select("auto")
        elif self._geo_methods.currentRow() < 0:
            self._geo_methods.select("auto")

    def _geo_shutdown(self, *_args) -> None:
        workbench = getattr(self, "_geo_workbench", None)
        if workbench is not None:
            workbench.shutdown()

    def _authenticity_html(self, result: dict, html_parts: list[str]) -> str:
        c = self._tc()
        if "error" in result:
            html_parts.append(f'<p style="color:{ORANGE}">! {_t("is_check_authenticity", "Authenticity")}: {result["error"]}</p>')
            return ""
        names = {
            "photo": _t("pg_cat_photo", "Real photo"),
            "ai": _t("pg_cat_ai", "AI-generated"),
            "digital_art": _t("pg_cat_digital_art", "Digital art"),
            "vector": _t("pg_cat_vector", "Vector graphics"),
            "insufficient": _t("pg_cat_insufficient", "Not enough data"),
        }
        verdict = result["verdict"]
        color = GREEN if verdict == "photo" else (RED if verdict == "ai" else ORANGE)
        html_parts.append(f'<p><b style="color:{c["accent"]}">{_t("is_check_authenticity", "Authenticity")}</b></p>')
        html_parts.append(f'<p><b style="color:{color}">{names[verdict]} {result["confidence"] * 100:.0f}%</b> &nbsp; '
                          + " · ".join(f"{names[k]} {v * 100:.0f}%" for k, v in sorted(result["probs"].items(), key=lambda kv: -kv[1]))
                          + "</p>")
        if result.get("generator"):
            html_parts.append("<p>" + _t("pg_auth_generator", "Likely generator") + ": "
                              + ", ".join(f"{g['family']} {g['p'] * 100:.0f}%" for g in result["generator"]) + "</p>")
        html_parts.append(f'<p style="color:{c["text_dim"]}">{_t("pg_auth_caveat", "")}</p>')
        return f"{names[verdict]} {result['confidence'] * 100:.0f}%" if verdict == "ai" else ""

