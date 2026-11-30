from __future__ import annotations

import argparse
import statistics
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from PyQt6 import sip
from PyQt6.QtCore import QCoreApplication, QEvent, Qt
from PyQt6.QtGui import QColor, QMovie, QPixmap, QTextCursor
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QPlainTextEdit, QVBoxLayout, QWidget

from laitoxx.interfaces.gui.background_widget import BackgroundWidget
from laitoxx.interfaces.gui.buffered_output import BufferedPlainTextEdit
from laitoxx.interfaces.gui.terminal_window import TerminalWindow
from laitoxx.interfaces.gui.theme_widget_hue_sat_wheel import _HueSatWheel


def streaming_output() -> None:
    output = BufferedPlainTextEdit()
    output.resize(600, 250)
    output.show()
    QApplication.processEvents()
    changes = []
    output.document().contentsChanged.connect(lambda: changes.append(True))
    for index in range(5000):
        output.append_text(f"line {index}\n")
    assert not changes, "Output must be coalesced before updating the document"
    output.flush_pending()
    assert len(changes) <= 3, "A burst must not cause one layout update per line"
    assert output.toPlainText().endswith("line 4999\n")
    assert output.document().blockCount() <= 2000

    output.clear()
    output.append_text("short line\n" * 20_000)
    output._flush_tick()
    assert output._pending_chars > 0 and output._flush_timer.isActive()
    assert len(QPlainTextEdit.toPlainText(output)) <= output.CHARS_PER_TICK
    previous_limit = output._tick_limit
    with patch("laitoxx.interfaces.gui.buffered_output.perf_counter", side_effect=(0.0, 0.040)):
        output._flush_tick()
    assert output._tick_limit < previous_limit, "Slow layouts must reduce the next batch"

    output.append_text("discard this")
    output.clear()
    QTest.qWait(50)
    assert not output.toPlainText()
    output.append_text("stale")
    output.setPlainText("replacement")
    output.append_text(" + queued\n")
    assert output.toPlainText() == "replacement + queued\n"
    assert not output._flush_timer.isActive(), "Idle output must not keep a frame timer running"

    output.setPlainText("".join(f"row {index}\n" for index in range(200)))
    cursor = output.textCursor()
    cursor.setPosition(0)
    cursor.setPosition(5, QTextCursor.MoveMode.KeepAnchor)
    output.setTextCursor(cursor)
    output.verticalScrollBar().setValue(0)
    output.append_text("new row\n")
    QTest.qWait(80)
    assert QPlainTextEdit.toPlainText(output).endswith("new row\n"), "Timer must flush idle output"
    assert output.textCursor().selectedText() == "row 0"
    assert output.verticalScrollBar().value() == 0
    output.verticalScrollBar().setValue(output.verticalScrollBar().maximum())
    output.append_text("follow me\n")
    output.flush_pending()
    assert output.verticalScrollBar().value() == output.verticalScrollBar().maximum()


    output.MAX_PENDING_CHARS = 1024
    output.MAX_DOCUMENT_CHARS = 1024
    output.clear()
    for _ in range(100):
        output.append_text("a" * 100)
    assert output._pending_chars <= 1024
    assert output.toPlainText() == "a" * 1024
    output.append_text("b" * 100)
    assert output.toPlainText() == "a" * 924 + "b" * 100
    output.setPlainText("x" * 4096 + "tail")
    assert output.toPlainText() == "x" * 1020 + "tail"
    output.close()
    output.deleteLater()


def background_lifecycle() -> None:
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "animation.gif"
        frames = [Image.new("RGB", (16, 16), color) for color in ("red", "blue", "green")]
        frames[0].save(path, save_all=True, append_images=frames[1:], duration=40, loop=0)
        host = QWidget()
        background = BackgroundWidget(host)
        QVBoxLayout(host).addWidget(background)
        background.set_performance_mode(False)
        assert background.set_source(str(path))
        movie = background._movie
        assert movie.state() == QMovie.MovieState.NotRunning
        assert not movie.currentPixmap().isNull(), "A paused background still needs a preview"
        assert background._player is None, "GIFs must not allocate a video player"

        with patch.object(QApplication, "applicationState", return_value=Qt.ApplicationState.ApplicationActive):
            host.show()
            QApplication.processEvents()
            assert movie.state() == QMovie.MovieState.Running
            changes = []
            movie.frameChanged.connect(changes.append)
            QTest.qWait(140)
            assert changes
            host.hide()
            count = len(changes)
            QTest.qWait(120)
            assert len(changes) == count, "Hidden windows must not decode background frames"
            host.show()
            QApplication.processEvents()
            assert movie.state() == QMovie.MovieState.Running
            host.showMinimized()
            QApplication.processEvents()
            assert movie.state() != QMovie.MovieState.Running
            host.showNormal()
            QApplication.processEvents()
            background.set_performance_mode(True)
            assert background.graphicsEffect() is None
            assert background._movie is None and background._player is None
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            assert sip.isdeleted(movie), "Energy saving must release the decoder, not just pause it"
            background.set_performance_mode(False)
            movie = background._movie
            assert movie.state() == QMovie.MovieState.Running

        with patch.object(QApplication, "applicationState", return_value=Qt.ApplicationState.ApplicationInactive):
            background._sync_playback()
            assert movie.state() == QMovie.MovieState.Paused

        for _ in range(5):
            assert background.set_source(str(path))
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        assert sip.isdeleted(movie), "Replacing backgrounds must release old decoders"
        assert len(background.findChildren(QMovie)) == 1
        background.release_media()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        assert not background.findChildren(QMovie)
        host.close()
        host.deleteLater()


def color_wheel_cache() -> None:
    wheel = _HueSatWheel()
    wheel.show()
    QApplication.processEvents()
    image = QPixmap(wheel.size())
    wheel.set_color(QColor.fromHsvF(0.3, 0.5, 0.8))
    wheel.render(image)
    square = wheel._sv_cache.toImage()
    dark = square.pixelColor(square.width() // 2, square.height() - 2)
    assert max(dark.red(), dark.green(), dark.blue()) < 8 and dark.alpha() == 255
    ring_key = wheel._ring_cache.cacheKey()
    square_key = wheel._sv_cache.cacheKey()
    before = image.toImage()
    for saturation in (0.2, 0.4, 0.6):
        wheel.set_color(QColor.fromHsvF(0.3, saturation, 0.8))
        wheel.render(image)
        assert wheel._ring_cache.cacheKey() == ring_key
        assert wheel._sv_cache.cacheKey() == square_key
    assert image.toImage() != before, "Selection indicators must still be redrawn"
    before = image.toImage()
    wheel.set_color(QColor.fromHsvF(0.8, 0.6, 0.8))
    wheel.render(image)
    assert wheel._ring_cache.cacheKey() == ring_key
    assert wheel._sv_cache.cacheKey() != square_key
    assert image.toImage() != before, "Hue changes must invalidate the square"


    with patch.object(wheel, "devicePixelRatioF", return_value=2.0):
        wheel.render(image)
        assert wheel._ring_cache.devicePixelRatio() == 2.0
        assert wheel._ring_cache.width() == 2 * wheel.width()
        assert wheel._sv_cache.devicePixelRatio() == 2.0
    wheel.close()
    wheel.deleteLater()


def terminal_disposal() -> None:
    host = QWidget()
    for _ in range(3):
        terminal = TerminalWindow({}, parent=host)
        terminal.show()
        terminal.append_text("queued output\n")
        assert terminal.get_text() == "queued output\n"
        terminal.close()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        assert sip.isdeleted(terminal), "Closed terminals must release their text documents"
    assert not host.findChildren(TerminalWindow)
    host.deleteLater()


def benchmark() -> None:
    output = BufferedPlainTextEdit()
    output.resize(800, 350)
    output.show()
    wheel = _HueSatWheel()
    wheel.show()
    QApplication.processEvents()
    pixmap = QPixmap(wheel.size())
    timings = {"output_5000_lines": [], "wheel_200_renders": []}
    for _ in range(5):
        output.clear()
        start = time.perf_counter()
        for index in range(5000):
            output.append_text(f"{index}: A local report message with representative output data.\n")
        output.flush_pending()
        QApplication.processEvents()
        timings["output_5000_lines"].append(time.perf_counter() - start)
        start = time.perf_counter()
        for index in range(200):
            wheel.set_color(QColor.fromHsvF(0.3, index / 200, 0.8))
            wheel.render(pixmap)
        timings["wheel_200_renders"].append(time.perf_counter() - start)
    for name, values in timings.items():
        print(f"BENCH {name}: median={statistics.median(values) * 1000:.2f} ms")
    output.close()
    wheel.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--benchmark", action="store_true")
    args = parser.parse_args()
    app = QApplication.instance() or QApplication([])
    for case in (streaming_output, background_lifecycle, color_wheel_cache, terminal_disposal):
        case()
        print(f"PASS {case.__name__}")
    if args.benchmark:
        benchmark()
    app.processEvents()
    print("cases=4 failed=0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
