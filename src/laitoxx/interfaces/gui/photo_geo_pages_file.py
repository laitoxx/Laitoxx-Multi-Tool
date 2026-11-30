from __future__ import annotations

from PyQt6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from .image_widgets import ScalableImageLabel
from .photo_geo_case import _t, esc
from .photo_geo_page import MethodPage

_CATEGORY_KEYS = {"photo": "pg_cat_photo", "ai": "pg_cat_ai", "digital_art": "pg_cat_digital_art", "vector": "pg_cat_vector", "insufficient": "pg_cat_insufficient"}


def _classify(path: str):
    from PIL import Image

    from laitoxx.features.utilities.photo_intel.authenticity import classify_image

    with Image.open(path) as image:
        return classify_image(image)


class AuthenticityPage(MethodPage):
    key = "authenticity"
    title_key = "pg_auth_title"
    hint_key = "pg_auth_hint"
    icon = "shield"

    def run(self) -> None:
        if not self.case.path:
            self.message(_t("pg_need_image"), "warning")
            return
        self.run_job(_classify, self._done, self.case.path)

    def activated(self) -> None:
        if self.case.path and self.case.authenticity is None and self.worker is None:
            self.run()

    def _done(self, result: dict) -> None:
        self.case.authenticity = result
        self.workbench.authenticity_changed(result)
        verdict = result["verdict"]
        if verdict == "insufficient":
            self.message(_t("pg_auth_insufficient"), "warning")
            return
        tone = {"photo": "success", "ai": "danger", "digital_art": "warning", "vector": "warning"}[verdict]
        bars = []
        for name, value in sorted(result["probs"].items(), key=lambda item: -item[1]):
            width = max(2, int(value * 240))
            bars.append(
                f"<tr><td style='padding-right:10px'>{esc(_t(_CATEGORY_KEYS[name]))}</td>"
                f"<td><div style='background:{self.color('accent')}; width:{width}px; height:10px'></div></td>"
                f"<td style='padding-left:8px'>{value * 100:.0f}%</td></tr>"
            )
        parts = [
            f"<p style='font-size:16px; font-weight:700; color:{self.color(tone)}'>"
            f"{esc(_t(_CATEGORY_KEYS[verdict]))} · {result['confidence'] * 100:.0f}%</p>",
            f"<table>{''.join(bars)}</table>",
        ]
        if result["generator"]:
            parts.append(self.section(_t("pg_auth_generator"), [
                (item["family"], f"{item['p'] * 100:.0f}%") for item in result["generator"]
            ]))
        if result.get("low_resolution"):
            parts.append(f"<p style='color:{self.color('warning')}'>{esc(_t('pg_auth_low_res'))}</p>")
        context = self.case.context
        evidence = []
        if context.get("camera"):
            evidence.append((_t("pg_auth_camera"), esc(context["camera"])))
        if context.get("datetime_text"):
            evidence.append((_t("pg_auth_time"), esc(context["datetime_text"])))
        if context.get("gps"):
            evidence.append(("GPS", _t("pg_yes")))
        if evidence:
            parts.append(self.section(_t("pg_auth_evidence"), evidence))
        if verdict != "photo" and context.get("camera"):
            parts.append(f"<p style='color:{self.color('warning')}'>{esc(_t('pg_auth_conflict'))}</p>")
        parts.append(f"<p style='color:{self.color('text_secondary')}'>{esc(_t('pg_auth_caveat'))}</p>")
        self.show_html("".join(parts))


class JpegOriginPage(MethodPage):
    key = "jpeg"
    title_key = "pg_jpeg_title"
    hint_key = "pg_jpeg_hint"
    icon = "fingerprint"

    def run(self) -> None:
        if not self.case.path:
            self.message(_t("pg_need_image"), "warning")
            return
        from laitoxx.features.utilities.photo_intel.jpeg_origin import fingerprint

        def job(path, exif):
            with open(path, "rb") as handle:
                return fingerprint(handle.read(), exif)

        self.run_job(job, self._done, self.case.path, self.case.context.get("exif", {}))

    def _done(self, result: dict) -> None:
        names = {key: _t("pg_src_" + key) for key in (
            "telegram", "whatsapp", "vk", "instagram", "facebook", "twitter", "iphone_original",
            "camera_or_android_original", "edited", "screenshot", "messenger_or_social",
        )}
        rows = [(names.get(item["source"], item["source"]), f"<b>{item['score']}</b> · " + esc("; ".join(item["reasons"])))
                for item in result["hypotheses"]]
        body = self.section(_t("pg_jpeg_hypotheses"), rows or [(_t("pg_none"), "")])
        self.show_html(body)

    def activated(self) -> None:
        if self.case.path and not self.case.path.lower().endswith((".jpg", ".jpeg", ".jfif")):
            self.message(_t("pg_jpeg_not_jpeg"), "warning")


class ThumbnailPage(MethodPage):
    key = "thumbnail"
    title_key = "pg_thumb_title"
    hint_key = "pg_thumb_hint"
    icon = "image"

    def build(self) -> None:
        row = QHBoxLayout()
        self.views = []
        for key in ("pg_thumb_embedded", "pg_thumb_main", "pg_thumb_difference"):
            column = QVBoxLayout()
            label = QLabel(_t(key))
            label.setObjectName("Muted")
            view = ScalableImageLabel()
            view.setAcceptDrops(False)
            view.setMinimumHeight(140)
            column.addWidget(label)
            column.addWidget(view, 1)
            holder = QWidget()
            holder.setLayout(column)
            row.addWidget(holder)
            self.views.append(view)
        self.layout().insertLayout(4, row)

    def run(self) -> None:
        exif_bytes = self.case.context.get("exif_bytes") or b""
        from laitoxx.features.utilities.photo_intel.thumbnail import compare, extract_thumbnail

        data = extract_thumbnail(exif_bytes)
        if not data:
            self.message(_t("pg_thumb_none"), "text_secondary")
            return
        self.run_job(compare, self._done, self.case.image, data)

    def _done(self, result: dict) -> None:
        from ._image_workers import pil_to_qpixmap

        for view, key in zip(self.views, ("thumbnail", "fitted", "difference"), strict=True):
            view.set_pixmap(pil_to_qpixmap(result[key]))
        verdicts = {"aspect_changed": _t("pg_thumb_cropped"), "content_changed": _t("pg_thumb_edited")}
        tone = "danger" if result["findings"] else "success"
        text = "; ".join(verdicts[item] for item in result["findings"]) or _t("pg_thumb_match")
        body = f"<p style='font-weight:700; color:{self.color(tone)}'>{esc(text)}</p>"
        body += self.section(_t("pg_details"), [
            (_t("pg_thumb_ratio"), f"{result['thumb_ratio']} / {result['main_ratio']}"),
            (_t("pg_thumb_mean"), str(result["mean_difference"])),
            (_t("pg_thumb_changed"), f"{result['changed_share'] * 100:.1f}%"),
        ])
        self.show_html(body)


class StatusBarPage(MethodPage):
    key = "statusbar"
    title_key = "pg_status_title"
    hint_key = "pg_status_hint"
    icon = "phone"

    def build(self) -> None:
        self.carrier = QLineEdit()
        self.clock = QLineEdit()
        self.clock.setPlaceholderText("21:41 / 9:41 PM")
        self.date = QLineEdit()
        self.date.setPlaceholderText("14.10 / 10/14 / 2024/10/14")
        self.interface = QLineEdit()
        self.interface.setPlaceholderText(_t("pg_status_interface_hint"))
        self.form.addRow(_t("pg_status_carrier"), self.carrier)
        self.form.addRow(_t("pg_status_clock"), self.clock)
        self.form.addRow(_t("pg_status_date"), self.date)
        self.form.addRow(_t("pg_status_interface"), self.interface)
        for field in (self.carrier, self.clock, self.date, self.interface):
            field.returnPressed.connect(self.run)
        read = QPushButton(_t("pg_status_read"))
        read.clicked.connect(self.read_from_image)
        self.actions.insertWidget(1, read)

    def read_from_image(self) -> None:
        if self.case.image is None:
            self.message(_t("pg_need_image"), "warning")
            return

        def job(image):
            from laitoxx.features.utilities.photo_intel.auto_screen import OCR_LANGUAGES
            from laitoxx.features.utilities.photo_intel.ocr import ensure_languages
            from laitoxx.features.utilities.photo_intel.screenshot import read_statusbar

            return read_statusbar(image.convert("RGB"), ensure_languages(OCR_LANGUAGES)) or {}

        self.run_job(job, self._read_done, self.case.image, busy_key="pg_status_reading")

    def _read_done(self, statusbar: dict) -> None:
        if not any(statusbar.get(key) for key in ("carrier", "clock", "date")):
            self.message(_t("pg_status_not_found"), "warning")
            return
        self.fill(statusbar)

    def run(self) -> None:
        from laitoxx.features.utilities.photo_intel.statusbar import infer

        result = infer(self.carrier.text(), self.clock.text(), self.date.text(), self.interface.text())
        if not result["ranked"]:
            self.message(_t("pg_status_empty"), "warning")
            return
        try:
            from babel import Locale

            territories = Locale.parse(_t("pg_locale_code")).territories
        except Exception:
            territories = {}
        rows = [(f"{territories.get(item['country'], item['country'])} ({item['country']})", f"{item['score']}") for item in result["ranked"]]
        body = self.section(_t("pg_status_result"), rows)
        body += self.section(_t("pg_status_reasons"), [("", esc(reason)) for reason in result["reasons"]])
        self.show_html(body)

    def fill(self, statusbar: dict) -> None:
        self.carrier.setText(statusbar.get("carrier", ""))
        self.clock.setText(statusbar.get("clock", ""))
        self.date.setText(statusbar.get("date", ""))
        self.interface.setText(" ".join(statusbar.get("groups", []))[:200])
        if any(statusbar.get(key) for key in ("carrier", "clock", "date")):
            self.run()
