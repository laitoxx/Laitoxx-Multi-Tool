from pathlib import Path

from PyQt6.QtCore import QEvent, Qt, QUrl
from PyQt6.QtGui import QMovie
from PyQt6.QtWidgets import QApplication, QGraphicsBlurEffect, QLabel, QStackedWidget

from laitoxx.core.settings.app_settings import settings
from laitoxx.core.settings.visual_effects import effect_enabled


class BackgroundWidget(QStackedWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._label = QLabel(self)
        self._label.setScaledContents(True)
        self.addWidget(self._label)
        self._movie: QMovie | None = None
        self._player = None
        self._video = None
        self._awaiting_video_preview = False
        self._performance_mode = None
        self._source_path = ""
        self._displayed = False
        self._observed_window = None
        app = QApplication.instance()
        app.applicationStateChanged.connect(self._sync_playback)
        self.set_performance_mode(settings.performance_mode)

    def set_power_saving(self, enabled: bool) -> None:
        self.set_performance_mode(enabled)

    def set_performance_mode(self, enabled: bool) -> None:
        if enabled == self._performance_mode:
            return
        self._performance_mode = enabled
        self.refresh_effects()
        if enabled:


            self.release_media()
            self._label.clear()
            self.setCurrentWidget(self._label)
        elif self._source_path:
            self.set_source(self._source_path)
        self._sync_playback()

    def refresh_effects(self):
        wanted = not self._performance_mode and effect_enabled("background_blur")
        if wanted and self.graphicsEffect() is None:
            self.setGraphicsEffect(QGraphicsBlurEffect(self, blurRadius=10))
        elif not wanted and self.graphicsEffect() is not None:
            self.setGraphicsEffect(None)

    def set_source(self, path: str) -> bool:
        self.release_media()
        path = str(path)
        self._source_path = path
        suffix = Path(path).suffix.lower()
        if self._performance_mode:
            return suffix in {".gif", ".mp4", ".avi"} and Path(path).is_file()
        if suffix == ".gif":
            movie = QMovie(path, parent=self)
            movie.setCacheMode(QMovie.CacheMode.CacheNone)
            if not movie.isValid():
                movie.deleteLater()
                return False
            self._movie = movie
            self._label.setMovie(movie)
            movie.jumpToFrame(0)
            self.setCurrentWidget(self._label)
        elif suffix in {".mp4", ".avi"}:
            # I defer multimedia initialization until a video background is selected.
            from PyQt6.QtMultimedia import QMediaPlayer
            from PyQt6.QtMultimediaWidgets import QVideoWidget

            self._video = QVideoWidget(self)
            self._video.videoSink().videoFrameChanged.connect(self._video_frame_ready)
            self.addWidget(self._video)
            self._player = QMediaPlayer(self)
            self._player.setVideoOutput(self._video)
            self._player.setLoops(QMediaPlayer.Loops.Infinite)
            self._player.setSource(QUrl.fromLocalFile(str(Path(path).resolve())))
            self._awaiting_video_preview = True
            self.setCurrentWidget(self._video)
        else:
            return False
        self._sync_playback()
        return True

    def release_media(self) -> None:
        self._awaiting_video_preview = False
        if self._movie is not None:
            self._movie.stop()
            self._label.clear()
            self._movie.deleteLater()
            self._movie = None
        if self._player is not None:
            self._player.stop()
            self._player.setSource(QUrl())
            self._player.setVideoOutput(None)
            self._player.deleteLater()
            self._player = None
        if self._video is not None:
            self.removeWidget(self._video)
            self._video.deleteLater()
            self._video = None

    def _sync_playback(self, *_args) -> None:
        active = QApplication.instance().applicationState() == Qt.ApplicationState.ApplicationActive
        visible = self._displayed and not self.window().isMinimized() and active
        running = visible and not self._performance_mode
        if self._movie is not None:
            if running:
                if self._movie.state() == QMovie.MovieState.NotRunning:
                    self._movie.start()
                elif self._movie.state() == QMovie.MovieState.Paused:
                    self._movie.setPaused(False)
            elif self._movie.state() == QMovie.MovieState.Running:
                self._movie.setPaused(True)
        if self._player is not None:
            if running or (visible and self._awaiting_video_preview):
                self._player.play()
            else:
                self._player.pause()

    def _video_frame_ready(self, frame) -> None:
        if self._awaiting_video_preview and frame.isValid():
            self._awaiting_video_preview = False
            self._sync_playback()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        window = self.window()
        if window is not self._observed_window:
            if self._observed_window is not None:
                self._observed_window.removeEventFilter(self)
            self._observed_window = window
            window.installEventFilter(self)
        self._displayed = True
        self._sync_playback()

    def hideEvent(self, event) -> None:
        self._displayed = False
        self._sync_playback()
        super().hideEvent(event)

    def eventFilter(self, watched, event) -> bool:
        if watched is self._observed_window and event.type() == QEvent.Type.WindowStateChange:
            self._sync_playback()
        return super().eventFilter(watched, event)
