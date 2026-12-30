from __future__ import annotations

import os
import tempfile
from pathlib import Path

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QIcon, QPixmap
from PyQt6.QtWidgets import QFileDialog, QListWidget, QListWidgetItem, QMenu

from laitoxx.interfaces.gui.domain_intelligence_view import _esc
from laitoxx.interfaces.gui.telegram_common import tr

_SIDE = 170


def moment(value: str) -> str:
    return f"{value[:10]} {value[11:19]} UTC" if value else "-"


def photo_notes(row: dict) -> list[str]:
    notes = [tr(f"photo_{key}") for key in ("video", "generated", "public", "stickers") if row[key]]
    return notes + ([tr("photo_repeat", count=len(row["same_as"]))] if row["same_as"] else [])


def show_photos(view, report: dict) -> str:
    owner, summary = report["owner"], report["photo_summary"]
    view._set_card("id", str(owner["id"]), "")
    view._set_card("dc", f"DC{report['photos'][0]['dc']}" if report["photos"] else "-", tr("dc_note"))
    view._set_card("kind", tr(f"kind_{owner['kind']}"), "")
    view._set_card("seen", summary["last"][:10] or "-", tr("photo_last"))
    view._set_card("count", str(summary["total"]), tr("photos_read", count=summary["read"]))
    gap = summary["longest_gap"]
    hours = ", ".join(f"{hour:02d}: {count}" for hour, count in enumerate(summary["hours_utc"]) if count)
    days = ", ".join(f"{tr(f'weekday_{day}')}: {count}" for day, count in enumerate(summary["weekdays"]) if count)
    rows = [(tr("photo_first"), moment(summary["first"])), (tr("photo_last"), moment(summary["last"])),
            (tr("photo_years"), ", ".join(f"{year}: {count}" for year, count in summary["years"].items())),
            (tr("photo_hours"), hours), (tr("photo_weekdays"), days)]
    if gap:
        rows.append((tr("photo_gap"), tr("photo_gap_value", days=gap["days"], start=gap["from"][:10], end=gap["to"][:10])))
    if summary["batches"]:
        rows.append((tr("photo_batches"), "; ".join(f"{moment(item['date'])}: {item['count']}" for item in summary["batches"])))
    timeline = [(moment(row["date"]), _esc(", ".join([f"{row['width']}x{row['height']}, DC{row['dc']}", *photo_notes(row)])))
                for row in report["photos"]]
    parts = [view._heading(owner["title"], tr("photos_note"))]
    if report["stopped"]:
        parts.append(view._section(tr("coverage"), [("", _esc(tr(f"stopped_{report['stopped']}")))]))
    if report["photos"]:
        parts.append(view._section(tr("photo_activity"), [(name, _esc(value)) for name, value in rows if value]))
    parts.append(view._section(tr("photos"), timeline, tr("no_photos")))
    return "".join(parts)


class TelegramPhotos(QListWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.pictures: dict[str, bytes] = {}
        self._folder: tempfile.TemporaryDirectory | None = None
        self.setViewMode(QListWidget.ViewMode.IconMode)
        self.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.setMovement(QListWidget.Movement.Static)
        self.setIconSize(QSize(_SIDE, _SIDE))
        self.setGridSize(QSize(_SIDE + 34, _SIDE + 74))
        self.setWordWrap(True)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._open_menu)
        self.itemDoubleClicked.connect(self.search_image)

    def show_report(self, report: dict, pictures: dict[str, bytes]) -> None:
        self.clear()
        self.pictures = pictures
        for row in report["photos"]:
            item = QListWidgetItem("\n".join([moment(row["date"]), ", ".join(photo_notes(row))]).strip())
            item.setData(Qt.ItemDataRole.UserRole, row)
            item.setTextAlignment(Qt.AlignmentFlag.AlignHCenter)
            picture = QPixmap()
            if row["id"] in pictures and picture.loadFromData(pictures[row["id"]]):
                item.setIcon(QIcon(picture.scaled(_SIDE, _SIDE, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)))
            self.addItem(item)

    @staticmethod
    def file_name(row: dict) -> str:
        return f"{row['date'][:19].replace('T', '_').replace(':', '-')}_{row['id']}.jpg"

    def _menu(self, item: QListWidgetItem | None) -> QMenu:
        menu = QMenu(self)
        if item is not None and item.data(Qt.ItemDataRole.UserRole)["id"] in self.pictures:
            menu.addAction(tr("photo_search"), lambda: self.search_image(item))
            menu.addAction(tr("photo_save"), lambda: self._save(item))
        menu.addAction(tr("photo_save_all"), self._save_all).setEnabled(bool(self.pictures))
        return menu

    def _open_menu(self, point) -> None:
        self._menu(self.itemAt(point)).popup(self.viewport().mapToGlobal(point))

    def _save(self, item: QListWidgetItem) -> None:
        row = item.data(Qt.ItemDataRole.UserRole)
        path, _filter = QFileDialog.getSaveFileName(self, tr("photo_save"), self.file_name(row), "JPEG (*.jpg)")
        if path:
            Path(path).write_bytes(self.pictures[row["id"]])

    def _save_all(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, tr("photo_save_all"))
        if folder:
            self.save_to(Path(folder))

    def save_to(self, folder: Path) -> None:
        for number in range(self.count()):
            row = self.item(number).data(Qt.ItemDataRole.UserRole)
            if data := self.pictures.get(row["id"]):
                (folder / self.file_name(row)).write_bytes(data)

    def search_image(self, item: QListWidgetItem) -> None:
        # I only open the picture: the user chooses a search service and sends it there.
        row = item.data(Qt.ItemDataRole.UserRole)
        host = self.window().parent()
        controller = getattr(host, "input_controller", None)
        if controller is None or row["id"] not in self.pictures:
            return
        from laitoxx.interfaces.gui.image_search_window import ImageSearchWindow

        if self._folder is None:
            self._folder = tempfile.TemporaryDirectory(prefix="laitoxx-photos-", ignore_cleanup_errors=True)
        path = os.path.join(self._folder.name, self.file_name(row))
        Path(path).write_bytes(self.pictures[row["id"]])
        controller._show_modeless(lambda: ImageSearchWindow(host), "_image_search_window", "Image Search")
        host._image_search_window._load_file(path)

    def forget(self) -> None:
        self.clear()
        self.pictures = {}
        if self._folder is not None:
            self._folder.cleanup()
            self._folder = None
