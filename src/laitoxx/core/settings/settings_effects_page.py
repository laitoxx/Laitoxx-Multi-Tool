from PyQt6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from laitoxx.core.localization.i18n import translator
from laitoxx.interfaces.gui.motion import AnimatedButton
from laitoxx.interfaces.gui.power_saving import apply_power_saving
from laitoxx.interfaces.gui.secondary_windows import WindowHeader
from laitoxx.interfaces.gui.vector_icons import set_icon

from .app_settings import settings


class SettingsEffectsMixin:
    def _build_page_effects(self):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)
        layout.addWidget(WindowHeader(translator.get("fx_title"), translator.get("fx_description"), "settings"))
        self._effects_checks = {}
        values = settings.visual_effects
        master = QCheckBox(translator.get("fx_enabled"))
        master.setChecked(values["enabled"])
        master.toggled.connect(lambda checked: self._effect_changed("enabled", checked))
        self._effects_checks["enabled"] = master
        layout.addWidget(master)
        self._effects_note = QLabel(translator.get("fx_energy_note"))
        self._effects_note.setObjectName("Muted")
        self._effects_note.setWordWrap(True)
        layout.addWidget(self._effects_note)
        for title, keys in (
            (
                "fx_interaction",
                ("icon_motion", "hover_glow", "click_ripple", "focus_pulse", "tab_slide", "entrance_fade"),
            ),
            ("fx_surfaces", ("surface_gradients", "shadows", "background_blur", "graph_motion", "graph_glow")),
        ):
            panel = QFrame()
            panel.setObjectName("ToolOptions")
            group = QVBoxLayout(panel)
            group.setContentsMargins(14, 12, 14, 12)
            label = QLabel(translator.get(title))
            label.setObjectName("PanelTitle")
            group.addWidget(label)
            for key in keys:
                box = QCheckBox(translator.get("fx_" + key))
                box.setChecked(values[key])
                box.toggled.connect(lambda checked, key=key: self._effect_changed(key, checked))
                self._effects_checks[key] = box
                group.addWidget(box)
            layout.addWidget(panel)
        preview = QTabWidget()
        first = QWidget()
        row = QHBoxLayout(first)
        field = QLineEdit()
        field.setPlaceholderText(translator.get("fx_preview_focus"))
        row.addWidget(field, 1)
        self._effects_preview_button = AnimatedButton(translator.get("fx_preview_click"))
        set_icon(self._effects_preview_button, "mail")
        row.addWidget(self._effects_preview_button)
        second = QWidget()
        second_layout = QVBoxLayout(second)
        note = QLabel(translator.get("fx_preview_hint"))
        note.setWordWrap(True)
        second_layout.addWidget(note)
        preview.addTab(first, translator.get("fx_preview"))
        preview.addTab(second, translator.get("fx_tab_slide"))
        layout.addWidget(preview)
        layout.addStretch()
        scroll.setWidget(page)
        self._sync_effects_page()
        return scroll

    def _sync_effects_page(self):
        if not hasattr(self, "_effects_checks"):
            return
        values = settings.visual_effects
        for key, checkbox in self._effects_checks.items():
            checkbox.blockSignals(True)
            checkbox.setChecked(values[key])
            checkbox.blockSignals(False)
            checkbox.setEnabled(not settings.performance_mode and (key == "enabled" or values["enabled"]))

    def _effect_changed(self, key, checked):
        values = settings.visual_effects
        values[key] = checked
        settings.visual_effects = values
        apply_power_saving()
        self._sync_effects_page()
        self.effects_changed.emit()
