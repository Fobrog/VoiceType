"""Modern dark-themed multilingual Settings dialog with hotkey capture and live mic tester."""

from __future__ import annotations

import copy
from typing import Optional

import numpy as np
import sounddevice as sd
from pynput import keyboard as pynput_kb
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from voicetype import APP_NAME, APP_VERSION
from voicetype.core.audio import list_input_devices
from voicetype.config import AppConfig
from voicetype.i18n import (
    get_language,
    priority_language_choices,
    resolve_ui_language,
    speech_language_choices,
    t,
    ui_language_choices,
)
from voicetype.system.hotkeys import format_hotkey, key_to_token
from voicetype.system.text_input import is_autostart_enabled
from voicetype.system.uninstall import format_size, get_cleanup_sizes
from voicetype.ui.theme import (
    DEFAULT_THEME_PRESET,
    THEME_PRESETS,
    ThemePalette,
    contrast_text,
    detect_matching_preset,
    normalize_hex,
    resolve_theme,
    theme_from_config,
    theme_preset_choices,
)

MIN_FONT_SCALE = 80
MAX_FONT_SCALE = 150
FONT_SCALE_STEP = 10


def clamp_font_scale(scale_pct: int) -> int:
    try:
        val = int(scale_pct)
    except (TypeError, ValueError):
        val = 100
    return max(MIN_FONT_SCALE, min(MAX_FONT_SCALE, val))


def build_dark_style(scale_pct: int = 100, theme: Optional[ThemePalette] = None) -> str:
    th = theme or resolve_theme()
    s = clamp_font_scale(scale_pct) / 100.0
    base_pt = round(9.5 * s, 1)
    title_pt = round(14.0 * s, 1)
    sec_pt = round(9.0 * s, 1)
    sub_pt = round(8.5 * s, 1)
    preset_pt = round(8.0 * s, 1)
    cb_px = max(14, int(round(17 * s)))
    in_min_h = max(18, int(round(20 * s)))
    in_pad_v = max(4, int(round(6 * s)))
    in_pad_h = max(7, int(round(10 * s)))
    btn_pad_v = max(4, int(round(6 * s)))
    btn_pad_h = max(9, int(round(12 * s)))
    pri_pad_v = max(6, int(round(8 * s)))
    pri_pad_h = max(14, int(round(20 * s)))
    bar_h = max(8, int(round(10 * s)))

    return f"""
QDialog {{
    background-color: {th.bg};
    color: {th.text};
    font-family: 'Segoe UI';
    font-size: {base_pt}pt;
}}
QWidget#ScrollContent {{
    background-color: {th.bg};
}}
QScrollArea {{
    background-color: transparent;
    border: none;
}}
QScrollBar:vertical {{
    background: {th.bg};
    width: 9px;
    margin: 2px 0px 2px 0px;
}}
QScrollBar::handle:vertical {{
    background: {th.scroll_handle};
    min-height: 28px;
    border-radius: 4px;
}}
QScrollBar::handle:vertical:hover {{
    background: {th.accent};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}
QLabel {{
    color: {th.text_muted};
    font-size: {base_pt}pt;
}}
QLabel#TitleLabel {{
    color: {th.text};
    font-size: {title_pt}pt;
    font-weight: 700;
}}
QLabel#SectionLabel {{
    color: {th.accent_light};
    font-size: {sec_pt}pt;
    font-weight: 700;
    margin-top: 6px;
}}
QLabel#SubtleLabel {{
    color: {th.text_subtle};
    font-size: {sub_pt}pt;
}}
QFrame#Card {{
    background-color: {th.surface};
    border: 1px solid {th.border};
    border-radius: 10px;
}}
QComboBox, QLineEdit {{
    background-color: {th.input_bg};
    color: {th.text};
    border: 1px solid {th.border_strong};
    border-radius: 6px;
    padding: {in_pad_v}px {in_pad_h}px;
    min-height: {in_min_h}px;
    font-size: {base_pt}pt;
}}
QComboBox:hover, QLineEdit:hover {{
    border-color: {th.accent};
}}
QComboBox:disabled {{
    background-color: {th.disabled_bg};
    color: {th.text_subtle};
    border-color: {th.border};
}}
QComboBox QAbstractItemView {{
    background-color: {th.surface};
    color: {th.text};
    selection-background-color: {th.accent_sel_bg};
    selection-color: {th.accent_sel_fg};
    border: 1px solid {th.border_strong};
    font-size: {base_pt}pt;
}}
QPushButton {{
    background-color: {th.btn_bg};
    color: {th.text};
    border: 1px solid {th.border_strong};
    border-radius: 7px;
    padding: {btn_pad_v}px {btn_pad_h}px;
    font-weight: 600;
    font-size: {base_pt}pt;
}}
QPushButton:hover {{
    background-color: {th.btn_hover};
    border-color: {th.accent};
}}
QPushButton:disabled {{
    background-color: {th.btn_disabled_bg};
    color: {th.text_subtle};
    border-color: {th.border};
}}
QPushButton#PrimaryBtn {{
    background-color: {th.accent};
    border-color: {th.accent_light};
    color: {th.accent_fg};
    padding: {pri_pad_v}px {pri_pad_h}px;
}}
QPushButton#PrimaryBtn:hover {{
    background-color: {th.accent_hover};
}}
QPushButton#CaptureActive {{
    background-color: {th.recording};
    border-color: {th.recording};
    color: {contrast_text(th.recording)};
}}
QPushButton#DangerBtn {{
    background-color: {th.danger_bg};
    border-color: {th.danger_border};
    color: {th.danger_text};
}}
QPushButton#DangerBtn:hover {{
    background-color: {th.danger_hover_bg};
    border-color: #EF4444;
    color: #FFFFFF;
}}
QPushButton#PresetBtn {{
    padding: 3px 9px;
    font-size: {preset_pt}pt;
    font-weight: 500;
    border-radius: 5px;
}}
QPushButton#ZoomBtn {{
    background-color: {th.surface};
    border: 1px solid {th.border_strong};
    border-radius: 6px;
    padding: 3px 8px;
    font-size: {sub_pt}pt;
    font-weight: 600;
    color: {th.text};
}}
QPushButton#ZoomBtn:hover {{
    background-color: {th.btn_hover};
    border-color: {th.accent};
}}
QCheckBox {{
    spacing: 8px;
    color: {th.text};
    font-size: {base_pt}pt;
}}
QCheckBox::indicator {{
    width: {cb_px}px;
    height: {cb_px}px;
    border-radius: 4px;
    border: 1px solid {th.border_strong};
    background: {th.input_bg};
}}
QCheckBox::indicator:checked {{
    background: {th.accent};
    border-color: {th.accent_light};
}}
QProgressBar {{
    background-color: {th.input_bg};
    border: 1px solid {th.border_strong};
    border-radius: 5px;
    height: {bar_h}px;
    text-align: center;
}}
QProgressBar::chunk {{
    background-color: {th.accent};
    border-radius: 4px;
}}
"""


DARK_STYLE = build_dark_style(100)

# (model_key, i18n_label_key, allowed_languages or None for universal models)
MODEL_CATALOG: list[tuple[str, str, Optional[frozenset[str]]]] = [
    ("large-v3-turbo-int8", "model_turbo_int8", None),
    ("large-v3-turbo-ru", "model_turbo_ru", frozenset({"ru"})),
    ("large-v3-turbo", "model_turbo", None),
    ("large-v3", "model_large_v3", None),
    ("distil-large-v3.5", "model_distil_en", frozenset({"en"})),
    ("medium", "model_medium", None),
    ("small", "model_small", None),
    ("base", "model_base", None),
    ("tiny", "model_tiny", None),
]


def _models_list(
    ui_lang: Optional[str] = None,
    *,
    speech_lang: Optional[str] = None,
    priority_lang: Optional[str] = None,
    include_model: Optional[str] = None,
    include_all: bool = False,
) -> list[tuple[str, str]]:
    """Return localized (model_key, label) choices filtered by UI/speech language."""
    if include_all:
        return [(key, t(lbl_key)) for key, lbl_key, _ in MODEL_CATALOG]

    eff_ui = resolve_ui_language(ui_lang) if ui_lang is not None else get_language()
    relevant_langs = {eff_ui}

    sl = (speech_lang or "").strip().lower()
    if sl == "ru_en":
        relevant_langs.update({"ru", "en"})
    elif sl == "auto":
        pl = (priority_lang or "").strip().lower()
        if pl and pl != "auto":
            relevant_langs.add(pl)
    elif sl and sl not in ("keyboard", "auto_all"):
        relevant_langs.add(sl)

    return [
        (key, t(lbl_key))
        for key, lbl_key, allowed_langs in MODEL_CATALOG
        if allowed_langs is None or (allowed_langs & relevant_langs) or key == include_model
    ]


def _devices_list():
    return [
        ("auto", t("dev_auto")),
        ("cuda", t("dev_cuda")),
        ("vulkan", t("dev_vulkan")),
        ("cpu", t("dev_cpu")),
    ]


def _modes_list():
    return [
        ("hold", t("mode_hold")),
        ("toggle", t("mode_toggle")),
    ]


def _floating_modes_list():
    return [
        ("always", t("float_always")),
        ("recording", t("float_recording")),
        ("hidden", t("float_hidden")),
    ]


def _idle_unload_list():
    return [
        (0, t("idle_0")),
        (1, t("idle_1")),
        (3, t("idle_3")),
        (5, t("idle_5")),
        (10, t("idle_10")),
        (15, t("idle_15")),
    ]


class UninstallConfirmDialog(QDialog):
    """Confirmation dialog letting the user choose what to remove."""

    def __init__(self, parent=None, scale_pct: int = 100, theme: Optional[ThemePalette] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("uninst_title", app=APP_NAME))
        self.setModal(True)
        self.setMinimumWidth(int(round(420 * clamp_font_scale(scale_pct) / 100.0)))
        self.setStyleSheet(build_dark_style(scale_pct, theme=theme))

        app_bytes, models_bytes = get_cleanup_sizes()

        root = QVBoxLayout(self)
        root.setSpacing(12)
        root.setContentsMargins(18, 16, 18, 16)

        title = QLabel(t("uninst_heading", app=APP_NAME))
        title.setObjectName("TitleLabel")
        root.addWidget(title)

        desc = QLabel(t("uninst_desc"))
        desc.setWordWrap(True)
        root.addWidget(desc)

        card = QFrame()
        card.setObjectName("Card")
        v = QVBoxLayout(card)
        v.setContentsMargins(14, 12, 14, 12)
        v.setSpacing(8)

        self.remove_app_cb = QCheckBox(t("uninst_rm_app", size=format_size(app_bytes)))
        self.remove_app_cb.setChecked(True)
        v.addWidget(self.remove_app_cb)

        self.remove_models_cb = QCheckBox(t("uninst_rm_models", size=format_size(models_bytes)))
        self.remove_models_cb.setChecked(True)
        v.addWidget(self.remove_models_cb)

        root.addWidget(card)

        note = QLabel(t("uninst_note"))
        note.setObjectName("SubtleLabel")
        root.addWidget(note)

        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel_btn = QPushButton(t("btn_cancel"))
        cancel_btn.clicked.connect(self.reject)
        del_btn = QPushButton(t("uninst_confirm"))
        del_btn.setObjectName("DangerBtn")
        del_btn.clicked.connect(self.accept)
        btns.addWidget(cancel_btn)
        btns.addWidget(del_btn)
        root.addLayout(btns)


class SettingsDialog(QDialog):
    """Settings modal dialog. Emits `config_saved` when user clicks Save."""

    config_saved = Signal(object)
    theme_preview_changed = Signal(object)
    uninstall_requested = Signal(bool, bool)  # (remove_models, remove_app_dir)
    check_updates_requested = Signal()
    _captured_hotkey_sig = Signal(str)

    def __init__(self, config: AppConfig, backend_label: str, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("settings_title", app=APP_NAME))
        self.setModal(True)
        self.setSizeGripEnabled(True)
        self.setMinimumSize(460, 420)

        self._config = copy.deepcopy(config)
        self._font_scale: int = clamp_font_scale(getattr(config, "ui_font_scale", 100))
        init_theme = theme_from_config(config)
        self._theme_preset: str = detect_matching_preset(
            init_theme.accent, init_theme.bg, init_theme.text, init_theme.recording
        )
        self._theme_colors: dict[str, str] = {
            "accent": init_theme.accent,
            "bg": init_theme.bg,
            "text": init_theme.text,
            "recording": init_theme.recording,
        }
        self._theme: ThemePalette = init_theme
        self._color_btns: dict[str, QPushButton] = {}
        self._hotkey_value = config.hotkey
        self._capturing = False
        self._capture_listener: Optional[pynput_kb.Listener] = None
        self._capture_pressed: set[str] = set()
        self._capture_best: set[str] = set()

        # Live mic test stream
        self._test_stream: Optional[sd.InputStream] = None
        self._test_level: float = 0.0

        self._captured_hotkey_sig.connect(self._finish_hotkey_capture)

        outer = QVBoxLayout(self)
        outer.setSpacing(10)
        outer.setContentsMargins(16, 14, 16, 14)

        # Pinned Header with Title + Version + Live Font Scale Controls (A- / 100% / A+)
        header_row = QHBoxLayout()
        header_row.setSpacing(8)
        title_box = QVBoxLayout()
        title_box.setSpacing(1)
        title = QLabel(f"🎙 {APP_NAME}")
        title.setObjectName("TitleLabel")
        ver = QLabel(f"v{APP_VERSION}  •  {backend_label}")
        ver.setObjectName("SubtleLabel")
        title_box.addWidget(title)
        title_box.addWidget(ver)
        header_row.addLayout(title_box, 1)

        zoom_row = QHBoxLayout()
        zoom_row.setSpacing(4)
        self._zoom_out_btn = QPushButton("A−")
        self._zoom_out_btn.setObjectName("ZoomBtn")
        self._zoom_out_btn.setToolTip(t("tip_font_dec"))
        self._zoom_out_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._zoom_out_btn.clicked.connect(lambda: self.change_font_scale(-FONT_SCALE_STEP))

        self._zoom_reset_btn = QPushButton(f"{self._font_scale}%")
        self._zoom_reset_btn.setObjectName("ZoomBtn")
        self._zoom_reset_btn.setToolTip(t("tip_font_reset"))
        self._zoom_reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._zoom_reset_btn.clicked.connect(lambda: self.set_font_scale(100))

        self._zoom_in_btn = QPushButton("A+")
        self._zoom_in_btn.setObjectName("ZoomBtn")
        self._zoom_in_btn.setToolTip(t("tip_font_inc"))
        self._zoom_in_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._zoom_in_btn.clicked.connect(lambda: self.change_font_scale(FONT_SCALE_STEP))

        zoom_row.addWidget(self._zoom_out_btn)
        zoom_row.addWidget(self._zoom_reset_btn)
        zoom_row.addWidget(self._zoom_in_btn)
        header_row.addLayout(zoom_row)
        outer.addLayout(header_row)

        # Scrollable content area so window is freely resizable at any font scale
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("ScrollContent")
        root = QVBoxLayout(content)
        root.setSpacing(10)
        root.setContentsMargins(0, 2, 6, 4)
        scroll.setWidget(content)
        outer.addWidget(scroll, 1)

        # --- Section 1: Controls ---
        sec1 = QLabel(t("sec_controls"))
        sec1.setObjectName("SectionLabel")
        root.addWidget(sec1)

        card1 = QFrame()
        card1.setObjectName("Card")
        form1 = QFormLayout(card1)
        form1.setContentsMargins(14, 12, 14, 12)
        form1.setSpacing(9)

        hk_row = QHBoxLayout()
        self._hotkey_btn = QPushButton(format_hotkey(self._hotkey_value))
        self._hotkey_btn.setMinimumWidth(190)
        self._hotkey_btn.clicked.connect(self._toggle_hotkey_capture)
        hk_row.addWidget(self._hotkey_btn)
        hk_row.addStretch(1)
        form1.addRow(t("lbl_hotkey"), hk_row)

        presets_row = QHBoxLayout()
        presets_row.setSpacing(6)
        for token, label in [
            ("ctrl_r", t("key_ctrl_r")),
            ("alt_r", t("key_alt_r")),
            ("f9", "F9"),
            ("ctrl+shift+space", t("preset_ctrl_shift_space")),
        ]:
            b = QPushButton(label)
            b.setObjectName("PresetBtn")
            b.clicked.connect(lambda checked=False, tok=token: self._set_hotkey(tok))
            presets_row.addWidget(b)
        presets_row.addStretch(1)
        form1.addRow(t("lbl_presets"), presets_row)

        self._mode_combo = QComboBox()
        for val, label in _modes_list():
            self._mode_combo.addItem(label, val)
        self._select_combo_data(self._mode_combo, config.trigger_mode)
        form1.addRow(t("lbl_mode"), self._mode_combo)

        self._floating_mode_combo = QComboBox()
        for val, label in _floating_modes_list():
            self._floating_mode_combo.addItem(label, val)
        cur_fmode = config.floating_mode or ("always" if config.show_floating_button else "hidden")
        self._select_combo_data(self._floating_mode_combo, cur_fmode)
        form1.addRow(t("lbl_floating"), self._floating_mode_combo)

        self._ui_lang_combo = QComboBox()
        for val, label in ui_language_choices():
            self._ui_lang_combo.addItem(label, val)
        self._select_combo_data(self._ui_lang_combo, config.ui_language or "auto")
        self._ui_lang_combo.currentIndexChanged.connect(self._on_ui_language_changed)
        form1.addRow(t("lbl_ui_lang"), self._ui_lang_combo)

        root.addWidget(card1)

        # --- Section 1b: Appearance & Colors ---
        sec_app = QLabel(t("sec_appearance"))
        sec_app.setObjectName("SectionLabel")
        root.addWidget(sec_app)

        card_app = QFrame()
        card_app.setObjectName("Card")
        form_app = QFormLayout(card_app)
        form_app.setContentsMargins(14, 12, 14, 12)
        form_app.setSpacing(9)

        theme_row = QHBoxLayout()
        theme_row.setSpacing(6)
        self._theme_combo = QComboBox()
        for val, label in theme_preset_choices(t):
            self._theme_combo.addItem(label, val)
        self._select_combo_data(self._theme_combo, self._theme_preset)
        self._theme_combo.currentIndexChanged.connect(self._on_theme_preset_changed)
        self._reset_colors_btn = QPushButton(t("btn_reset_colors"))
        self._reset_colors_btn.setObjectName("PresetBtn")
        self._reset_colors_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._reset_colors_btn.clicked.connect(self._reset_theme_colors)
        theme_row.addWidget(self._theme_combo, 1)
        theme_row.addWidget(self._reset_colors_btn)
        form_app.addRow(t("lbl_theme_preset"), theme_row)

        swatches_row = QHBoxLayout()
        swatches_row.setSpacing(6)
        for key, lbl_key in [
            ("accent", "color_accent"),
            ("bg", "color_bg"),
            ("text", "color_text"),
            ("recording", "color_recording"),
        ]:
            btn = QPushButton(t(lbl_key))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda checked=False, k=key, lk=lbl_key: self._pick_custom_color(k, t(lk)))
            self._color_btns[key] = btn
            swatches_row.addWidget(btn)
        form_app.addRow(t("lbl_custom_colors"), swatches_row)

        root.addWidget(card_app)

        # --- Section 2: Microphone ---
        sec2 = QLabel(t("sec_mic"))
        sec2.setObjectName("SectionLabel")
        root.addWidget(sec2)

        card2 = QFrame()
        card2.setObjectName("Card")
        form2 = QFormLayout(card2)
        form2.setContentsMargins(14, 12, 14, 12)
        form2.setSpacing(9)

        mic_row = QHBoxLayout()
        self._mic_combo = QComboBox()
        self._populate_mics()
        self._refresh_mic_btn = QPushButton("↻")
        self._refresh_mic_btn.setFixedWidth(34)
        self._refresh_mic_btn.setToolTip(t("tip_refresh_mics"))
        self._refresh_mic_btn.clicked.connect(self._populate_mics)
        mic_row.addWidget(self._mic_combo, 1)
        mic_row.addWidget(self._refresh_mic_btn)
        form2.addRow(t("lbl_input_dev"), mic_row)

        test_row = QHBoxLayout()
        self._mic_bar = QProgressBar()
        self._mic_bar.setRange(0, 100)
        self._mic_bar.setValue(0)
        self._mic_bar.setTextVisible(False)
        self._mic_test_btn = QPushButton(t("btn_test"))
        self._mic_test_btn.setFixedWidth(100)
        self._mic_test_btn.clicked.connect(self._toggle_mic_test)
        test_row.addWidget(self._mic_bar, 1)
        test_row.addWidget(self._mic_test_btn)
        form2.addRow(t("lbl_sound_lvl"), test_row)

        root.addWidget(card2)

        # --- Section 3: Whisper Recognition ---
        sec3 = QLabel(t("sec_whisper"))
        sec3.setObjectName("SectionLabel")
        root.addWidget(sec3)

        card3 = QFrame()
        card3.setObjectName("Card")
        form3 = QFormLayout(card3)
        form3.setContentsMargins(14, 12, 14, 12)
        form3.setSpacing(9)

        self._model_combo = QComboBox()
        form3.addRow(t("lbl_model"), self._model_combo)

        self._device_combo = QComboBox()
        for val, label in _devices_list():
            self._device_combo.addItem(label, val)
        self._select_combo_data(self._device_combo, config.device)
        form3.addRow(t("lbl_device"), self._device_combo)

        self._lang_combo = QComboBox()
        self._populate_speech_languages(
            ui_lang=config.ui_language or "auto",
            selected_code=config.language,
            preserve_selected=True,
        )
        self._lang_combo.currentIndexChanged.connect(self._on_speech_language_changed)
        form3.addRow(t("lbl_speech_lang"), self._lang_combo)

        self._prio_lang_combo = QComboBox()
        for val, label in priority_language_choices():
            self._prio_lang_combo.addItem(label, val)
        self._select_combo_data(self._prio_lang_combo, config.priority_language or "auto")
        self._prio_lang_combo.currentIndexChanged.connect(self._on_priority_language_changed)
        self._sync_priority_lang_enabled()
        form3.addRow(t("lbl_priority_lang"), self._prio_lang_combo)

        self._populate_models(
            selected_model=config.model_size,
            preserve_selected=True,
        )

        self._prompt_edit = QLineEdit(config.initial_prompt)
        self._prompt_edit.setPlaceholderText(t("placeholder_prompt"))
        form3.addRow(t("lbl_prompt"), self._prompt_edit)

        self._idle_unload_combo = QComboBox()
        for mins, label in _idle_unload_list():
            self._idle_unload_combo.addItem(label, mins)
        self._select_combo_data(self._idle_unload_combo, config.idle_unload_minutes)
        form3.addRow(t("lbl_idle_unload"), self._idle_unload_combo)

        root.addWidget(card3)

        # --- Section 4: Insertion & System ---
        sec4 = QLabel(t("sec_system"))
        sec4.setObjectName("SectionLabel")
        root.addWidget(sec4)

        card4 = QFrame()
        card4.setObjectName("Card")
        v4 = QVBoxLayout(card4)
        v4.setContentsMargins(14, 10, 14, 10)
        v4.setSpacing(7)

        self._auto_enter_cb = QCheckBox(t("cb_auto_enter"))
        self._auto_enter_cb.setChecked(config.auto_enter)
        v4.addWidget(self._auto_enter_cb)

        self._trailing_space_cb = QCheckBox(t("cb_trailing_space"))
        self._trailing_space_cb.setChecked(config.trailing_space)
        v4.addWidget(self._trailing_space_cb)

        self._restore_clip_cb = QCheckBox(t("cb_restore_clip"))
        self._restore_clip_cb.setChecked(config.restore_clipboard)
        v4.addWidget(self._restore_clip_cb)

        self._sounds_cb = QCheckBox(t("cb_sounds"))
        self._sounds_cb.setChecked(config.sound_effects)
        v4.addWidget(self._sounds_cb)

        self._autostart_cb = QCheckBox(t("cb_autostart"))
        self._autostart_cb.setChecked(is_autostart_enabled())
        v4.addWidget(self._autostart_cb)

        self._updates_cb = QCheckBox(t("cb_updates"))
        self._updates_cb.setChecked(config.auto_check_updates)
        v4.addWidget(self._updates_cb)

        root.addWidget(card4)

        # Pinned footer action buttons
        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        uninstall_btn = QPushButton(t("btn_uninstall"))
        uninstall_btn.setObjectName("DangerBtn")
        uninstall_btn.clicked.connect(self._on_uninstall_clicked)
        update_btn = QPushButton(t("btn_updates"))
        update_btn.clicked.connect(self.check_updates_requested.emit)
        btn_row.addWidget(uninstall_btn)
        btn_row.addWidget(update_btn)
        btn_row.addStretch(1)
        cancel_btn = QPushButton(t("btn_cancel"))
        cancel_btn.clicked.connect(self.reject)
        save_btn = QPushButton(t("btn_save"))
        save_btn.setObjectName("PrimaryBtn")
        save_btn.clicked.connect(self._on_save)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(save_btn)
        outer.addLayout(btn_row)

        # Keyboard zoom shortcuts (Ctrl++, Ctrl+-, Ctrl+0)
        QShortcut(QKeySequence("Ctrl++"), self, activated=lambda: self.change_font_scale(FONT_SCALE_STEP))
        QShortcut(QKeySequence("Ctrl+="), self, activated=lambda: self.change_font_scale(FONT_SCALE_STEP))
        QShortcut(QKeySequence("Ctrl+-"), self, activated=lambda: self.change_font_scale(-FONT_SCALE_STEP))
        QShortcut(QKeySequence("Ctrl+0"), self, activated=lambda: self.set_font_scale(100))

        # Apply initial scale & restore saved window size
        self._apply_font_scale(adjust_window=False)
        self._apply_initial_geometry()

        # Timer for mic level UI bar
        self._meter_timer = QTimer(self)
        self._meter_timer.setInterval(40)
        self._meter_timer.timeout.connect(self._update_mic_bar)

    def _apply_initial_geometry(self) -> None:
        s = self._font_scale / 100.0
        default_w = int(round(600 * s))
        default_h = int(round(720 * s))
        w = int(self._config.settings_width) if self._config.settings_width else default_w
        h = int(self._config.settings_height) if self._config.settings_height else default_h

        screen = QApplication.primaryScreen()
        if screen:
            geo = screen.availableGeometry()
            w = min(max(460, w), int(geo.width() * 0.92))
            h = min(max(420, h), int(geo.height() * 0.90))
        self.resize(w, h)

    def change_font_scale(self, delta: int) -> None:
        self.set_font_scale(self._font_scale + delta)

    def set_font_scale(self, new_scale: int) -> None:
        clamped = clamp_font_scale(new_scale)
        if clamped == self._font_scale:
            return
        old_scale = self._font_scale
        self._font_scale = clamped
        self._apply_font_scale(adjust_window=True, old_scale=old_scale)

    def _apply_font_scale(self, *, adjust_window: bool = False, old_scale: int = 100) -> None:
        s = self._font_scale / 100.0
        self.setStyleSheet(build_dark_style(self._font_scale, theme=self._theme))
        self._refresh_color_buttons()
        self._hotkey_btn.setMinimumWidth(int(round(190 * s)))
        self._refresh_mic_btn.setFixedWidth(max(30, int(round(36 * s))))
        self._mic_test_btn.setFixedWidth(max(86, int(round(104 * s))))
        self._zoom_reset_btn.setText(f"{self._font_scale}%")
        self._zoom_out_btn.setEnabled(self._font_scale > MIN_FONT_SCALE)
        self._zoom_in_btn.setEnabled(self._font_scale < MAX_FONT_SCALE)

        if adjust_window and old_scale > 0:
            ratio = self._font_scale / float(old_scale)
            target_w = int(round(self.width() * ratio))
            target_h = int(round(self.height() * ratio))
            screen = QApplication.primaryScreen()
            if screen:
                geo = screen.availableGeometry()
                target_w = min(max(460, target_w), int(geo.width() * 0.92))
                target_h = min(max(420, target_h), int(geo.height() * 0.90))
            self.resize(target_w, target_h)

    def _refresh_color_buttons(self) -> None:
        s = self._font_scale / 100.0
        pt = round(8.3 * s, 1)
        pad_v = max(4, int(round(5 * s)))
        pad_h = max(6, int(round(8 * s)))
        border = self._theme.border_strong
        for key, btn in self._color_btns.items():
            hex_col = self._theme_colors[key]
            fg_col = contrast_text(hex_col)
            btn.setToolTip(hex_col)
            btn.setStyleSheet(
                f"QPushButton {{ background-color: {hex_col}; color: {fg_col}; "
                f"border: 1px solid {border}; border-radius: 6px; "
                f"padding: {pad_v}px {pad_h}px; font-size: {pt}pt; font-weight: 600; }}"
                f"QPushButton:hover {{ border: 2px solid {self._theme.accent}; }}"
            )

    def _apply_live_theme(self, *, emit_preview: bool = True) -> None:
        self._theme = resolve_theme(
            self._theme_preset,
            accent=self._theme_colors["accent"],
            bg=self._theme_colors["bg"],
            text=self._theme_colors["text"],
            recording=self._theme_colors["recording"],
        )
        self.setStyleSheet(build_dark_style(self._font_scale, theme=self._theme))
        self._refresh_color_buttons()
        if emit_preview:
            self.theme_preview_changed.emit(self._theme)

    def apply_theme_preset(self, preset_key: str) -> None:
        """Select a built-in theme preset and live-preview it immediately."""
        if preset_key not in THEME_PRESETS:
            return
        self._theme_preset = preset_key
        preset = THEME_PRESETS[preset_key]
        for k in ("accent", "bg", "text", "recording"):
            self._theme_colors[k] = preset[k].upper()
        was_blocked = self._theme_combo.blockSignals(True)
        try:
            self._select_combo_data(self._theme_combo, preset_key)
        finally:
            self._theme_combo.blockSignals(was_blocked)
        self._apply_live_theme(emit_preview=True)

    def set_custom_color(self, key: str, hex_color: str) -> None:
        """Update one custom theme color (accent/bg/text/recording) and live-preview."""
        if key not in self._theme_colors:
            return
        self._theme_colors[key] = normalize_hex(hex_color, self._theme_colors[key])
        self._theme_preset = detect_matching_preset(
            self._theme_colors["accent"],
            self._theme_colors["bg"],
            self._theme_colors["text"],
            self._theme_colors["recording"],
        )
        was_blocked = self._theme_combo.blockSignals(True)
        try:
            self._select_combo_data(self._theme_combo, self._theme_preset)
        finally:
            self._theme_combo.blockSignals(was_blocked)
        self._apply_live_theme(emit_preview=True)

    def _on_theme_preset_changed(self) -> None:
        key = self._theme_combo.currentData() or DEFAULT_THEME_PRESET
        if key in THEME_PRESETS:
            self.apply_theme_preset(key)

    def _pick_custom_color(self, key: str, display_name: str) -> None:
        initial = QColor(self._theme_colors[key])
        chosen = QColorDialog.getColor(initial, self, t("dlg_pick_color", name=display_name))
        if chosen.isValid():
            self.set_custom_color(key, chosen.name().upper())

    def _reset_theme_colors(self) -> None:
        self.apply_theme_preset(DEFAULT_THEME_PRESET)

    def wheelEvent(self, event) -> None:
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            delta = event.angleDelta().y()
            if delta > 0:
                self.change_font_scale(FONT_SCALE_STEP)
            elif delta < 0:
                self.change_font_scale(-FONT_SCALE_STEP)
            event.accept()
            return
        super().wheelEvent(event)

    @staticmethod
    def _select_combo_data(combo: QComboBox, value: str) -> bool:
        for i in range(combo.count()):
            if combo.itemData(i) == value:
                combo.setCurrentIndex(i)
                return True
        return False

    def _sync_priority_lang_enabled(self) -> None:
        is_auto = (self._lang_combo.currentData() or "auto") == "auto"
        self._prio_lang_combo.setEnabled(is_auto)

    def _populate_speech_languages(
        self,
        *,
        ui_lang: Optional[str] = None,
        selected_code: Optional[str] = None,
        preserve_selected: bool = False,
    ) -> None:
        eff_ui_code = ui_lang if ui_lang is not None else (self._ui_lang_combo.currentData() or "auto")
        target = selected_code if selected_code is not None else (self._lang_combo.currentData() or self._config.language)
        include_code = target if preserve_selected else None

        was_blocked = self._lang_combo.blockSignals(True)
        try:
            self._lang_combo.clear()
            for val, label in speech_language_choices(ui_lang=eff_ui_code, include_code=include_code):
                self._lang_combo.addItem(label, val)
            if not self._select_combo_data(self._lang_combo, target):
                self._select_combo_data(self._lang_combo, "keyboard")
        finally:
            self._lang_combo.blockSignals(was_blocked)

    def _populate_models(
        self,
        *,
        selected_model: Optional[str] = None,
        preserve_selected: bool = False,
    ) -> None:
        ui_lang = self._ui_lang_combo.currentData() or "auto"
        speech_lang = self._lang_combo.currentData() or ""
        prio_lang = self._prio_lang_combo.currentData() or "auto"
        target = selected_model if selected_model is not None else (self._model_combo.currentData() or self._config.model_size)
        include_model = target if preserve_selected else None

        was_blocked = self._model_combo.blockSignals(True)
        try:
            self._model_combo.clear()
            for val, label in _models_list(
                ui_lang=ui_lang,
                speech_lang=speech_lang,
                priority_lang=prio_lang,
                include_model=include_model,
            ):
                self._model_combo.addItem(label, val)
            if not self._select_combo_data(self._model_combo, target):
                self._select_combo_data(self._model_combo, "large-v3-turbo-int8")
        finally:
            self._model_combo.blockSignals(was_blocked)

    def _on_ui_language_changed(self) -> None:
        if not hasattr(self, "_model_combo") or not hasattr(self, "_lang_combo"):
            return
        self._populate_speech_languages(preserve_selected=False)
        self._sync_priority_lang_enabled()
        self._populate_models(preserve_selected=False)

    def _on_speech_language_changed(self) -> None:
        self._sync_priority_lang_enabled()
        if hasattr(self, "_model_combo"):
            self._populate_models(preserve_selected=False)

    def _on_priority_language_changed(self) -> None:
        if hasattr(self, "_model_combo"):
            self._populate_models(preserve_selected=False)

    def _populate_mics(self) -> None:
        self._mic_combo.clear()
        self._mic_combo.addItem(t("mic_default"), (None, ""))
        devices = list_input_devices()
        selected_idx = 0
        for dev in devices:
            suffix = t("mic_default_suffix") if dev.is_default else ""
            self._mic_combo.addItem(f"{dev.name}{suffix}", (dev.index, dev.name))
            if self._config.input_device_name and dev.name == self._config.input_device_name:
                selected_idx = self._mic_combo.count() - 1
            elif self._config.input_device is not None and dev.index == self._config.input_device and selected_idx == 0:
                selected_idx = self._mic_combo.count() - 1
        self._mic_combo.setCurrentIndex(selected_idx)

    # --- Hotkey capture ---

    def _set_hotkey(self, token: str) -> None:
        self._stop_hotkey_capture()
        self._hotkey_value = token
        self._hotkey_btn.setText(format_hotkey(token))

    @staticmethod
    def _refresh_widget_style(widget) -> None:
        style = widget.style()
        if style is not None:
            style.unpolish(widget)
            style.polish(widget)
        widget.update()

    def _toggle_hotkey_capture(self) -> None:
        if self._capturing:
            self._stop_hotkey_capture()
            self._hotkey_btn.setText(format_hotkey(self._hotkey_value))
            return

        self._capturing = True
        self._capture_pressed.clear()
        self._capture_best.clear()
        self._hotkey_btn.setObjectName("CaptureActive")
        self._refresh_widget_style(self._hotkey_btn)
        self._hotkey_btn.setText(t("capture_prompt"))

        def on_press(key):
            tok = key_to_token(key)
            if not tok:
                return
            if tok == "esc":
                self._captured_hotkey_sig.emit("")
                return
            self._capture_pressed.add(tok)
            if len(self._capture_pressed) >= len(self._capture_best):
                self._capture_best = set(self._capture_pressed)

        def on_release(key):
            tok = key_to_token(key)
            if tok:
                self._capture_pressed.discard(tok)
            if not self._capture_pressed and self._capture_best:
                # Normalize side-specific modifiers to generic if part of a combo
                chosen = set(self._capture_best)
                if len(chosen) > 1:
                    norm = set()
                    for t in chosen:
                        if t in ("ctrl_l", "ctrl_r"):
                            norm.add("ctrl")
                        elif t in ("alt_l", "alt_r"):
                            norm.add("alt")
                        elif t in ("shift_l", "shift_r"):
                            norm.add("shift")
                        else:
                            norm.add(t)
                    chosen = norm
                combo = "+".join(sorted(chosen))
                self._captured_hotkey_sig.emit(combo)

        self._capture_listener = pynput_kb.Listener(on_press=on_press, on_release=on_release)
        self._capture_listener.daemon = True
        self._capture_listener.start()

    def _finish_hotkey_capture(self, combo: str) -> None:
        self._stop_hotkey_capture()
        if combo:
            self._hotkey_value = combo
        self._hotkey_btn.setText(format_hotkey(self._hotkey_value))

    def _stop_hotkey_capture(self) -> None:
        self._capturing = False
        self._hotkey_btn.setObjectName("")
        self._refresh_widget_style(self._hotkey_btn)
        if self._capture_listener is not None:
            try:
                self._capture_listener.stop()
            except Exception:
                pass
            self._capture_listener = None

    # --- Mic live test ---

    def _toggle_mic_test(self) -> None:
        if self._test_stream is not None:
            self._stop_mic_test()
            return

        dev_idx, _ = self._mic_combo.currentData() or (None, "")
        self._test_level = 0.0

        def cb(indata, frames, time_info, status):
            rms = float(np.sqrt(np.mean(indata[:, 0] ** 2))) if indata.size else 0.0
            self._test_level = min(1.0, rms * 9.0)

        try:
            self._test_stream = sd.InputStream(
                device=dev_idx,
                channels=1,
                dtype="float32",
                blocksize=512,
                callback=cb,
            )
            self._test_stream.start()
            self._mic_test_btn.setText(t("btn_stop"))
            self._meter_timer.start()
        except Exception as exc:
            self._stop_mic_test()
            QMessageBox.warning(
                self,
                t("mic_err_title", app=APP_NAME),
                t("mic_err_body", err=exc),
            )

    def _update_mic_bar(self) -> None:
        self._mic_bar.setValue(int(self._test_level * 100))

    def _stop_mic_test(self) -> None:
        self._meter_timer.stop()
        if self._test_stream is not None:
            try:
                self._test_stream.stop()
                self._test_stream.close()
            except Exception:
                pass
            self._test_stream = None
        self._mic_bar.setValue(0)
        self._mic_test_btn.setText(t("btn_test"))

    def _on_uninstall_clicked(self) -> None:
        self._stop_hotkey_capture()
        self._stop_mic_test()
        dlg = UninstallConfirmDialog(self, scale_pct=self._font_scale, theme=self._theme)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            rm_models = dlg.remove_models_cb.isChecked()
            rm_app = dlg.remove_app_cb.isChecked()
            if rm_models or rm_app:
                self.accept()
                self.uninstall_requested.emit(rm_models, rm_app)

    def _on_save(self) -> None:
        self._stop_hotkey_capture()
        self._stop_mic_test()

        dev_idx, dev_name = self._mic_combo.currentData() or (None, "")
        self._config.hotkey = self._hotkey_value
        self._config.trigger_mode = self._mode_combo.currentData()
        self._config.floating_mode = self._floating_mode_combo.currentData()
        self._config.show_floating_button = self._config.floating_mode != "hidden"
        self._config.ui_language = self._ui_lang_combo.currentData() or "auto"
        self._config.ui_font_scale = self._font_scale
        self._config.theme_preset = self._theme_preset
        self._config.theme_accent = self._theme_colors["accent"]
        self._config.theme_bg = self._theme_colors["bg"]
        self._config.theme_text = self._theme_colors["text"]
        self._config.theme_recording = self._theme_colors["recording"]
        self._config.settings_width = int(self.width())
        self._config.settings_height = int(self.height())
        self._config.input_device = dev_idx
        self._config.input_device_name = dev_name
        self._config.model_size = self._model_combo.currentData()
        self._config.device = self._device_combo.currentData()
        self._config.language = self._lang_combo.currentData()
        self._config.priority_language = self._prio_lang_combo.currentData() or "auto"
        self._config.initial_prompt = self._prompt_edit.text().strip()
        self._config.idle_unload_minutes = int(self._idle_unload_combo.currentData() or 0)
        self._config.auto_enter = self._auto_enter_cb.isChecked()
        self._config.trailing_space = self._trailing_space_cb.isChecked()
        self._config.restore_clipboard = self._restore_clip_cb.isChecked()
        self._config.sound_effects = self._sounds_cb.isChecked()
        self._config.autostart = self._autostart_cb.isChecked()
        self._config.auto_check_updates = self._updates_cb.isChecked()

        self.config_saved.emit(self._config)
        self.accept()

    def closeEvent(self, event) -> None:
        self._stop_hotkey_capture()
        self._stop_mic_test()
        super().closeEvent(event)

    def reject(self) -> None:
        self._stop_hotkey_capture()
        self._stop_mic_test()
        super().reject()
