# ruff: noqa: F405

from .image_search_window_context import *  # noqa: F403
from .image_search_window_part1 import ImageSearchWindowMixin1
from .image_search_window_part2 import ImageSearchWindowMixin2
from .image_search_window_part3 import ImageSearchWindowMixin3
from .image_search_window_part4 import ImageSearchWindowMixin4
from .image_search_window_part5 import ImageSearchWindowMixin5
from .image_search_window_part6 import ImageSearchWindowMixin6
from .image_search_window_part7 import ImageSearchWindowMixin7


class ImageSearchWindow(
    ImageSearchWindowMixin1,
    ImageSearchWindowMixin2,
    ImageSearchWindowMixin3,
    ImageSearchWindowMixin4,
    ImageSearchWindowMixin5,
    ImageSearchWindowMixin6,
    ImageSearchWindowMixin7,
    QDialog,
):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(_t("is_title", "LAITOXX - Image Analysis"))
        self.setMinimumSize(520, 420)
        screen = self.screen().availableGeometry() if self.screen() else None
        self.resize(min(1360, screen.width() - 40) if screen else 1180, min(900, screen.height() - 60) if screen else 820)

        self._theme: dict[str, Any] = {}
        self._load_theme_from_parent()
        self._apply_style()


        self._file_path: str | None = None
        self._pil_original: Image.Image | None = None
        self._pil_edited: Image.Image | None = None
        self._current_tool: str = "search"
        self._hashes: dict[str, str] = {}
        self._search_urls: dict[str, str] = {}
        self._show_original = False
        self._search_btn: QPushButton | None = None


        self._search_thread: QThread | None = None
        self._hash_thread: QThread | None = None
        self._forensics_thread: QThread | None = None


        self._tasks = {}
        self._edit_timer = QTimer(self)
        self._edit_timer.setSingleShot(True)
        self._edit_timer.setInterval(120)
        self._edit_timer.timeout.connect(self._apply_edits)

        self._build_ui()
        self.finished.connect(self._cleanup_threads)
        self.finished.connect(self._geo_shutdown)

    def _start_task(self, name, worker, **callbacks):
        from PyQt6 import sip

        from .worker_task import WorkerTask

        previous = self._tasks.pop(name, None)
        if previous is not None and not sip.isdeleted(previous):
            previous.cancel()
        task = WorkerTask(self, worker, **callbacks)
        self._tasks[name] = task
        setattr(self, f"_{name}_thread", task.thread)

    def closeEvent(self, event):
        self._cleanup_threads()
        self._geo_shutdown()
        super().closeEvent(event)

    def _task_running(self, name):
        from PyQt6 import sip

        task = self._tasks.get(name)
        return task is not None and not sip.isdeleted(task) and task.active

    def _wire_copy_button(self, button, value):
        from .vector_icons import set_icon

        button.setText("")
        set_icon(button, "copy")
        timer = QTimer(button)
        timer.setSingleShot(True)
        timer.timeout.connect(lambda: button.setText(""))

        def copy():
            QApplication.clipboard().setText(value)
            button.setText("OK")
            timer.start(1200)

        button.clicked.connect(copy)
