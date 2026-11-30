from pathlib import Path

from PyQt6.QtCore import QEasingCurve, QSize, Qt, QVariantAnimation, pyqtSignal
from PyQt6.QtGui import QColor, QImageReader, QPainter, QPixmap
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QPlainTextEdit, QProgressBar, QVBoxLayout, QWidget

from laitoxx.core.localization.i18n import translator
from laitoxx.core.settings.app_settings import settings

from .motion import AnimatedButton
from .vector_icons import icon, set_icon


class StartupWindow(QWidget):
    cancelled = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent, Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self.setObjectName("StartupWindow")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle("Laitoxx")
        self.setFixedSize(560, 320)
        self._finished = False
        self._target = 0
        self._drag = None
        self._background = self._load_background()
        self.setStyleSheet("""
            QWidget#StartupWindow { background: transparent; border: 1px solid #39364f; }
            QLabel { color: #ebe8f6; background: transparent; border: none; font: 13px 'Segoe UI'; }
            QLabel#StartupBrand { font-size: 22px; font-weight: 700; letter-spacing: 4px; }
            QLabel#StartupStage { font-size: 15px; font-weight: 600; }
            QLabel#StartupDetail { color: #a29cb8; font-size: 11px; }
            QProgressBar { background: #252436; border: none; border-radius: 3px; }
            QProgressBar::chunk { border-radius: 3px; background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
                stop:0 #8b5cf6, stop:1 #c4b5fd); }
            QPlainTextEdit { background: rgba(13,15,24,230); color: #dedcea; border: 1px solid #252436;
                border-radius: 8px; padding: 8px; font: 11px 'Consolas', monospace; }
            QPushButton { background: #252436; border: none; border-radius: 6px; color: #c4b5fd; }
            QPushButton:hover { background: #363149; }
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)
        header = QHBoxLayout()
        mark = QLabel()
        mark.setPixmap(icon("brand", "#c4b5fd").pixmap(QSize(36, 36), self.devicePixelRatioF()))
        header.addWidget(mark)
        brand = QLabel("LAITOXX")
        brand.setObjectName("StartupBrand")
        header.addWidget(brand)
        header.addStretch()
        self.close_button = AnimatedButton()
        self.close_button.setFixedSize(28, 28)
        self.close_button.setToolTip(translator.get("startup_cancel"))
        self.close_button.setAccessibleName(translator.get("startup_cancel"))
        set_icon(self.close_button, "close")
        self.close_button.clicked.connect(self.close)
        header.addWidget(self.close_button)
        layout.addLayout(header)
        self.stage = QLabel(translator.get("startup_preparing"))
        self.stage.setObjectName("StartupStage")
        layout.addWidget(self.stage)
        progress_row = QHBoxLayout()
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(6)
        self.percent = QLabel("0%")
        self.percent.setFixedWidth(36)
        self.percent.setAlignment(Qt.AlignmentFlag.AlignRight)
        progress_row.addWidget(self.progress)
        progress_row.addWidget(self.percent)
        layout.addLayout(progress_row)
        self.logs = QPlainTextEdit()
        self.logs.setReadOnly(True)
        self.logs.setMaximumBlockCount(80)
        self.logs.setAccessibleName(translator.get("startup_logs"))
        layout.addWidget(self.logs, 1)
        self.detail = QLabel(translator.get("startup_local"))
        self.detail.setObjectName("StartupDetail")
        layout.addWidget(self.detail)
        self._motion = QVariantAnimation(self)
        self._motion.setDuration(180)
        self._motion.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._motion.valueChanged.connect(lambda value: self.progress.setValue(round(value)))
        screen = self.screen().availableGeometry()
        self.move(screen.center() - self.rect().center())

    def _load_background(self):
        path = Path(__file__).with_name("bg.png")
        reader = QImageReader(str(path))
        size = reader.size()
        if not size.isValid() or size.width() * size.height() > 24_000_000:
            return QPixmap()
        scaled = size.scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding)
        if scaled.width() * scaled.height() > 2_000_000:
            return QPixmap()
        reader.setScaledSize(scaled)
        picture = reader.read()
        return QPixmap.fromImage(picture) if not picture.isNull() else QPixmap()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#11131e"))
        if not self._background.isNull():
            painter.setOpacity(.48)
            x = (self.width() - self._background.width()) // 2
            y = (self.height() - self._background.height()) // 2
            painter.drawPixmap(x, y, self._background)
            painter.setOpacity(1)
        painter.setPen(QColor("#39364f"))
        painter.drawRect(self.rect().adjusted(0, 0, -1, -1))
        painter.end()

    def set_power_saving(self, enabled):
        if enabled:
            self._motion.stop()
            self.progress.setValue(self._target)

    def report(self, value: int, message: str):
        self._target = max(self._target, min(100, value))
        self.stage.setText(message)
        self.percent.setText(f"{self._target}%")
        self.append_log(message)
        self._motion.stop()
        if settings.performance_mode or not self.isVisible():
            self.progress.setValue(self._target)
        else:
            self._motion.setStartValue(float(self.progress.value()))
            self._motion.setEndValue(float(self._target))
            self._motion.start()

    def append_log(self, message: str):
        self.logs.appendPlainText(str(message)[:600])

    def fail(self, message: str, log_path: str):
        self._motion.stop()
        self.stage.setText(translator.get("startup_failed"))
        self.append_log(message)
        self.detail.setText(translator.get("startup_log_path", path=log_path))
        self.detail.setToolTip(log_path)
        self.detail.setWordWrap(True)
        self.close_button.setToolTip(translator.get("Close"))

    def finish(self):
        self._finished = True
        self.close()

    def hideEvent(self, event):
        self._motion.stop()
        self.progress.setValue(self._target)
        super().hideEvent(event)

    def closeEvent(self, event):
        if not self._finished:
            self.cancelled.emit()
        super().closeEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() < 72:
            self._drag = event.globalPosition().toPoint() - self.pos()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag = None
        super().mouseReleaseEvent(event)
