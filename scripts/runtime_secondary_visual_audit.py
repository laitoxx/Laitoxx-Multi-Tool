from __future__ import annotations

import argparse
from copy import deepcopy
from pathlib import Path

from PyQt6.QtCore import QAbstractAnimation, QCoreApplication, QEvent, QPointF, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QDialog, QLineEdit, QTabWidget, QVBoxLayout, QWidget
from runtime_power_saving_audit import enter

from laitoxx.core.localization.i18n import translator
from laitoxx.core.settings.app_settings import AppSettings, settings
from laitoxx.core.settings.settings_window import SettingsWindow
from laitoxx.core.settings.theme import DEFAULT_THEME, load_theme, save_theme_to_resources
from laitoxx.core.settings.visual_effects import DEFAULT_EFFECTS, effect_enabled
from laitoxx.interfaces.gui.background_widget import BackgroundWidget
from laitoxx.interfaces.gui.graph_editor import GraphEditorWindow
from laitoxx.interfaces.gui.interaction_effects import InteractionPulse, TabSlide
from laitoxx.interfaces.gui.motion import AnimatedButton
from laitoxx.interfaces.gui.power_saving import apply_power_saving
from laitoxx.interfaces.gui.secondary_windows import polish_window
from laitoxx.interfaces.gui.theme_editor import ThemeEditorDialog
from laitoxx.interfaces.gui.tongue_window import TongueWindow
from laitoxx.interfaces.gui.vector_icons import set_icon
from laitoxx.shared.graph.model import Edge, Graph, Node

LIGHT = dict(
    DEFAULT_THEME,
    window_bg_color="#f4f7fa",
    panel_bg_color="#e7eef2",
    sidebar_bg_color="#e7eef2",
    text_area_bg_color="#ffffff",
    text_area_text_color="#172632",
    button_bg_color="#dce7ed",
    button_hover_bg_color="#cadde5",
    accent_color="#146f73",
    button_text_color="#172632",
    semantic_text_primary_color="#172632",
)


def dispose(widget):
    widget.close()
    widget.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QApplication.processEvents()


def set_effect(key, enabled):
    settings.visual_effects = dict(settings.visual_effects, **{key: enabled})
    apply_power_saving()


def graph_fixture():
    graph = Graph(name="Workspace preview")
    for name, kind in (
        ("example.invalid", "Domain"),
        ("192.0.2.10", "IP"),
        ("HTTPS", "Service"),
        ("Public certificate", "Certificate"),
        ("mail@example.invalid", "Email"),
    ):
        graph.add_node(Node(name, node_type=kind, id=kind))
    for source, target in (("Domain", "IP"), ("IP", "Service"), ("Service", "Certificate"), ("Domain", "Email")):
        graph.add_edge(Edge(source, target, label="linked"))
    return graph


def interaction_checks():
    host = QDialog()
    layout = QVBoxLayout(host)
    field = QLineEdit()
    button = AnimatedButton("Try effects")
    set_icon(button, "mail")
    layout.addWidget(field)
    layout.addWidget(button)
    tabs = QTabWidget()
    tabs.addTab(QWidget(), "First")
    tabs.addTab(QWidget(), "Second")
    layout.addWidget(tabs)
    polish_window(host, DEFAULT_THEME)
    host.show()
    QTest.qWait(40)
    hits = []
    button.clicked.connect(lambda: hits.append(True))
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    assert hits == [True], "An overlay must never intercept the click"
    pulse = next(p for p in button.findChildren(InteractionPulse) if p.kind == "click_ripple")
    pulse.animation.setCurrentTime(100)
    first = button.grab().toImage()
    pulse.animation.setCurrentTime(220)
    assert first != button.grab().toImage()
    set_effect("click_ripple", False)
    assert pulse.animation.state() == QAbstractAnimation.State.Stopped
    assert len(host.findChildren(TabSlide)) == 1, "Theme refresh must not allocate duplicate tab overlays"
    button.setFocus()
    field.setFocus(Qt.FocusReason.TabFocusReason)
    QApplication.processEvents()
    assert any(p.kind == "focus_pulse" and p.isVisible() for p in field.findChildren(InteractionPulse))
    QTest.keyClicks(field, "theme")
    assert field.text() == "theme"
    tabs.setCurrentIndex(1)
    slide = tabs.tabBar().findChild(TabSlide)
    assert slide.animation.state() == QAbstractAnimation.State.Running
    set_effect("tab_slide", False)
    assert slide.animation.state() == QAbstractAnimation.State.Stopped
    set_effect("hover_glow", False)
    enter(button)
    assert button._hover == 0 and button._icon_motion.original is not None
    set_effect("icon_motion", False)
    assert button._icon_motion.original is None
    set_effect("enabled", False)
    assert all(not effect_enabled(key) for key in DEFAULT_EFFECTS)
    QTest.qWait(850)
    assert all(a.state() == QAbstractAnimation.State.Stopped for a in host.findChildren(QAbstractAnimation))
    dispose(host)
    settings.visual_effects = DEFAULT_EFFECTS
    print("PASS independent_motion_pixels_input_and_cleanup")


def theme_and_graph_checks():
    parent = SettingsWindow(theme_data=deepcopy(LIGHT), translator=translator)
    original = deepcopy(parent._theme_data)
    editor = ThemeEditorDialog(parent, dict(original))
    editor.show()
    QTest.qWait(120)
    editor._current_key = "accent_color"
    editor._apply_css_string("#9d314f")
    QTest.qWait(120)
    assert editor.get_theme_data()["accent_color"] == "#9d314f"
    assert parent._theme_data["accent_color"] == "#9d314f"
    assert "#9d314f" in editor.styleSheet()
    assert "visual_effects" not in editor.get_theme_data()
    editor.theme_data["custom_note"] = "retain this metadata"
    saved = editor.get_theme_data()
    assert load_theme(save_theme_to_resources("secondary audit palette", saved)) == saved
    editor._invert_theme()
    for key in ("font_size", "font_family", "code_font_family", "style_mode", "custom_note"):
        assert editor.theme_data[key] == saved[key], f"Inversion changed a non-color field: {key}"
    editor.reject()
    assert parent._theme_data == original
    dispose(editor)
    editor = ThemeEditorDialog(parent, dict(original))
    editor._current_key = "panel_bg_color"
    editor._apply_css_string("rgba(22,144,130,0.35)")
    editor.close()
    QTest.qWait(120)
    assert parent._theme_data == original, "Closing with a pending preview must restore the palette"
    dispose(editor)
    graph = GraphEditorWindow(theme_data=deepcopy(LIGHT))
    graph.show()
    graph.set_graph(graph_fixture())
    QTest.qWait(40)
    view = graph._mermaid_view
    item = view._node_items["Domain"]
    item.setPos(item.pos() + QPointF(24, 12))
    item.setSelected(True)
    view.scale(1.1, 1.1)
    position, transform = item.pos(), view.transform()
    raw = deepcopy(graph._theme)
    set_effect("surface_gradients", False)
    assert "qlineargradient" not in graph.styleSheet()
    assert not view._surface_gradients
    set_effect("graph_glow", False)
    assert not view._graph_glow
    settings.performance_mode = True
    saved_choices = settings.visual_effects
    apply_power_saving()
    assert graph._left_panel._alpha == 0.55
    assert "1.00" in graph._left_panel.styleSheet()
    settings.performance_mode = False
    apply_power_saving()
    assert settings.visual_effects == saved_choices
    assert graph._theme == raw
    assert view._node_items["Domain"] is item and item.pos() == position
    assert item.isSelected() and view.transform() == transform
    assert "231, 238, 242" in graph._left_panel.styleSheet(), "Hex panel colors must be respected"
    assert "0.55" in graph._left_panel.styleSheet(), "Panel opacity must survive energy saving"
    settings.visual_effects = DEFAULT_EFFECTS
    dispose(graph)
    dispose(parent)
    print("PASS_live_theme_cancel_and_graph_camera_selection_palette_preserved")


def settings_checks():
    settings.visual_effects = dict(DEFAULT_EFFECTS, focus_pulse=False, surface_gradients=False)
    assert AppSettings().visual_effects == settings.visual_effects
    dialog = SettingsWindow(theme_data=deepcopy(DEFAULT_THEME), translator=translator)
    dialog.show()
    dialog._nav.setCurrentRow(6)
    background = BackgroundWidget(dialog)
    assert background.graphicsEffect() is not None
    dialog._effects_checks["background_blur"].setChecked(False)
    assert background.graphicsEffect() is None
    chosen = settings.visual_effects
    dialog._chk_perf_mode.setChecked(True)
    assert not any(box.isEnabled() for box in dialog._effects_checks.values())
    assert not any(effect_enabled(key) for key in DEFAULT_EFFECTS)
    dialog._chk_perf_mode.setChecked(False)
    assert settings.visual_effects == chosen and not effect_enabled("focus_pulse")
    assert not effect_enabled("surface_gradients") and background.graphicsEffect() is None
    assert dialog._effects_checks["enabled"].isEnabled()
    dispose(dialog)
    settings.visual_effects = DEFAULT_EFFECTS
    print("PASS_persisted_switches_and_energy_override_restore")


def screenshots(folder):
    folder.mkdir(parents=True, exist_ok=True)
    translator.set_language("ru")
    windows = [
        (ThemeEditorDialog(None, dict(DEFAULT_THEME)), "theme-editor-refresh.png"),
        (GraphEditorWindow(theme_data=dict(DEFAULT_THEME)), "graph-editor-refresh.png"),
        (TongueWindow(theme_data=dict(DEFAULT_THEME)), "tongue-refresh.png"),
        (SettingsWindow(theme_data=dict(DEFAULT_THEME), translator=translator), "effects-settings.png"),
        (ThemeEditorDialog(None, deepcopy(LIGHT)), "theme-editor-light.png"),
    ]
    for window, name in windows:
        window.resize(1280, 860)
        window.show()
        if isinstance(window, GraphEditorWindow):
            window.set_graph(graph_fixture())
        if isinstance(window, SettingsWindow):
            window._nav.setCurrentRow(6)
        QTest.qWait(300)
        if isinstance(window, GraphEditorWindow):
            window._mermaid_view.fit_graph()
            QTest.qWait(30)
        assert window.grab().save(str(folder / name))
        dispose(window)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    preferences, performance = settings.visual_effects, settings.performance_mode
    try:
        settings.performance_mode = False
        settings.visual_effects = DEFAULT_EFFECTS
        interaction_checks()
        theme_and_graph_checks()
        settings_checks()
        if args.screenshots:
            screenshots(args.screenshots)
    finally:
        settings.visual_effects = preferences
        settings.performance_mode = performance
    print("PASS secondary_visual_audit")


if __name__ == "__main__":
    main()
