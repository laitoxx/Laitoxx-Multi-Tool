from __future__ import annotations

import argparse
import statistics
import time
from unittest.mock import patch

from PyQt6.QtCore import QAbstractAnimation, QCoreApplication, QEvent, QPointF
from PyQt6.QtGui import QEnterEvent, QIcon, QPixmap
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget
from runtime_graph_render_audit import fixture

from laitoxx.app.tool_registry import CATEGORIES
from laitoxx.core.settings.app_settings import settings
from laitoxx.core.settings.settings_window import SettingsWindow
from laitoxx.features.utilities.ioc_extractor import Entity
from laitoxx.interfaces.gui.animated_icon_list import ICON_ROLE
from laitoxx.interfaces.gui.background_widget import BackgroundWidget
from laitoxx.interfaces.gui.buffered_output import BufferedPlainTextEdit
from laitoxx.interfaces.gui.command_palette import SmartPasteDialog
from laitoxx.interfaces.gui.design_system import resolved_theme
from laitoxx.interfaces.gui.motion import AnimatedButton
from laitoxx.interfaces.gui.power_saving import apply_power_saving
from laitoxx.interfaces.gui.tool_icon_catalog import ICON_MOTIONS, TOOL_ICONS, tool_icon
from laitoxx.interfaces.gui.vector_icons import PATHS, set_icon


def enter(widget):
    point = QPointF(5, 5)
    QApplication.sendEvent(widget, QEnterEvent(point, point, point))


def icon_gestures():
    names = [name for group in CATEGORIES.values() for name in group]
    assert all(name in TOOL_ICONS for name in names)
    assert len({tool_icon(name) for name in names}) == len(names)
    assert all(tool_icon(name) in PATHS and tool_icon(name) in ICON_MOTIONS for name in names)
    assert tool_icon("Phone lookup") == "phone"
    settings.performance_mode = False
    button = AnimatedButton("Preview")
    button.setStyleSheet("color: #b496ff; background: #121222;")
    button.show()
    QTest.qWait(30)
    for name in (*{tool_icon(tool) for tool in names}, "phone"):
        set_icon(button, name)
        enter(button)
        motion = button._icon_motion
        assert motion.animation.state() == QAbstractAnimation.State.Running
        motion.animation.setCurrentTime(0)
        initial = button.icon().pixmap(48, 48).toImage()
        control_before = button.grab().toImage()
        motion.animation.setCurrentTime(320)
        midway = button.icon().pixmap(48, 48).toImage()
        assert midway != initial, f"{name}: icon is not animated"
        assert button.grab().toImage() != control_before, f"{name}: Qt kept a stale button pixmap"
        motion.animation.setCurrentTime(800)
        assert button.icon().pixmap(48, 48).toImage() == initial, f"{name}: icon failed to return to rest"
        assert motion.original is None
    enter(button)
    button.setEnabled(False)
    assert button._icon_motion.animation.state() == QAbstractAnimation.State.Stopped
    button.setEnabled(True)
    enter(button)
    button.hide()
    assert button._icon_motion.original is None
    button.show()
    enter(button)
    replacement = QIcon(button.icon())
    set_icon(button, "mail", "#ff0000")
    assert button._icon_motion.original is None
    assert not replacement.isNull()
    button.close()
    print(f"PASS {len(names)}_distinct_tool_icons_and_finite_gestures")


def list_gestures():
    dialog = SmartPasteDialog([Entity("phone", "+12025550123"), Entity("email", "demo@example.invalid")])
    dialog.show()
    QTest.qWait(30)
    view = dialog.list
    assert view.item(0).data(ICON_ROLE) == "phone"
    assert view.item(1).data(ICON_ROLE) == "mail"
    view._hover(view.model().index(0, 0))
    assert view.original is not None
    view.animation.setCurrentTime(320)
    assert not view.viewport().grab().isNull()
    view.clear()
    assert view.original is None and not view.hover_index.isValid()
    dialog.close()
    print("PASS phone_and_email_entity_hover_and_model_reset")


def live_policy():
    from laitoxx.interfaces.gui.steganography_window_context import apply_shadow

    host = QWidget()
    layout = QVBoxLayout(host)
    button = AnimatedButton("Email OSINT")
    set_icon(button, "mail")
    layout.addWidget(button)
    output = BufferedPlainTextEdit()
    layout.addWidget(output)
    shadowed = QPushButton("Shadow")
    layout.addWidget(shadowed)
    apply_shadow(shadowed)
    background = BackgroundWidget(host)

    host.show()
    QTest.qWait(30)
    enter(button)
    original_style = {"style_mode": "metallic", "panel_bg_color": "rgba(50,30,70,0.5)"}
    normal = resolved_theme(original_style)
    graph = fixture()
    graph.set_layout_mode("network")
    graph._navigation.zoom(1.2)
    target = graph._navigation._target
    previous = {key: edge.path() for key, edge in graph._edge_items.items()}
    dialog = SettingsWindow(host)
    dialog._chk_perf_mode.setChecked(True)
    assert settings.performance_mode
    assert button._icon_motion.original is None
    assert shadowed.graphicsEffect() is None
    assert output._flush_timer.interval() == 80
    assert output.lineWrapMode() == QPlainTextEdit.LineWrapMode.NoWrap
    assert graph._navigation.animation.state() == QAbstractAnimation.State.Stopped
    assert abs(graph.transform().m11() - target) < 1e-6
    assert graph._power_saving
    assert any(edge.path() != previous[key] for key, edge in graph._edge_items.items())
    simplified = resolved_theme(original_style)
    assert simplified["material"] == "solid"
    assert simplified["surface_raised_color"] == "#321e46"
    assert original_style["panel_bg_color"].startswith("rgba"), "Saving energy must not overwrite themes"
    fresh_button = AnimatedButton("New tool", host)
    set_icon(fresh_button, "phone")
    apply_shadow(fresh_button)
    layout.addWidget(fresh_button)
    fresh_button.show()
    enter(fresh_button)
    assert fresh_button._icon_motion is None and fresh_button._motion is None
    assert fresh_button.graphicsEffect() is None, "New controls must not allocate shadows"
    fresh_output = BufferedPlainTextEdit(host)
    assert fresh_output._flush_timer.interval() == 80
    assert fresh_output.lineWrapMode() == QPlainTextEdit.LineWrapMode.NoWrap
    with patch("laitoxx.interfaces.gui.background_widget.QMovie", side_effect=AssertionError("decoded wallpaper")):
        from laitoxx.core.settings.background import default_background

        assert background.set_source(default_background())
        assert background._movie is None and background._player is None and background._video is None
    output.hide()
    output.append_text("queued while hidden\n")
    assert not output._flush_timer.isActive()
    assert not QPlainTextEdit.toPlainText(output)
    assert output.toPlainText() == "queued while hidden\n", "Export must include buffered output"
    graph._navigation.zoom(1.1)
    assert graph._navigation.animation.state() == QAbstractAnimation.State.Stopped
    dialog._chk_perf_mode.setChecked(False)
    assert shadowed.graphicsEffect() is not None
    assert fresh_button.graphicsEffect() is not None
    assert output._flush_timer.interval() == 16
    assert output.lineWrapMode() == QPlainTextEdit.LineWrapMode.WidgetWidth
    assert not graph._power_saving
    assert resolved_theme(original_style) == normal
    assert background._movie is not None, "Disabling energy saving must restore the wallpaper"
    dialog.close()
    graph.close()
    background.release_media()
    host.close()
    print("PASS live_policy_zoom_shadows_palette_media_and_log_restore")


def log_work():
    runs = []
    for enabled in (False, True):
        settings.performance_mode = enabled
        output = BufferedPlainTextEdit()
        output.show()
        QTest.qWait(30)
        changes = []
        output.document().contentsChanged.connect(lambda changes=changes: changes.append(1))
        for index in range(48):
            output.append_text(f"{index}: result\n")
            QTest.qWait(5)
        output.flush_pending()
        assert output.toPlainText() == "".join(f"{index}: result\n" for index in range(48))
        runs.append(len(changes))
        output.close()
        output.deleteLater()
    assert runs[1] < runs[0], f"Energy saving did not coalesce log layouts: {runs}"
    print(f"PASS log_layout_updates normal={runs[0]} energy_saving={runs[1]}")
    settings.performance_mode = False
    apply_power_saving()


def benchmark():
    graph = fixture(180)
    graph.set_layout_mode("network")
    for enabled in (False, True):
        settings.performance_mode = enabled
        graph.set_power_saving(enabled)
        samples = []
        pixels = QPixmap(graph.viewport().size())
        for n in range(60):
            graph.scale(1.008 if n % 2 else 1 / 1.008, 1.008 if n % 2 else 1 / 1.008)
            start = time.perf_counter()
            graph.viewport().render(pixels)
            samples.append((time.perf_counter() - start) * 1000)
        print(f"graph_scale energy_saving={enabled} median_ms={statistics.median(samples):.2f}")
    graph.close()
    settings.performance_mode = False


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--benchmark", action="store_true")
    args = parser.parse_args()
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    icon_gestures()
    list_gestures()
    live_policy()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    log_work()
    if args.benchmark:
        benchmark()
    print("PASS icon_and_energy_saving_audit")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
