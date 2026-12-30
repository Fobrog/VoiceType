"""Modern sidebar-navigated multilingual Settings dialog with live color themes, sounds & rules."""

from __future__ import annotations

import copy
from typing import Optional

import numpy as np
import sounddevice as sd
from pynput import keyboard as pynput_kb
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from voicetype import APP_NAME, APP_VERSION
from voicetype.config import AppConfig
from voicetype.core.audio import SOUND_THEMES, list_input_devices, preview_sound_theme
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
    base_pt = round(9.4 * s, 1)
    title_pt = round(13.5 * s, 1)
    page_pt = round(12.0 * s, 1)
    sec_pt = round(8.5 * s, 1)
    sub_pt = round(8.3 * s, 1)
    preset_pt = round(8.1 * s, 1)
    cb_px = max(14, int(round(17 * s)))
    in_min_h = max(18, int(round(20 * s)))
    in_pad_v = max(4, int(round(5 * s)))
    in_pad_h = max(7, int(round(10 * s)))
    btn_pad_v = max(4, int(round(6 * s)))
    btn_pad_h = max(9, int(round(12 * s)))
    pri_pad_v = max(6, int(round(7 * s)))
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
    background-color: transparent;
}}
QFrame#Sidebar {{
    background-color: {th.surface};
    border-right: 1px solid {th.border};
}}
QFrame#FooterBar {{
    background-color: {th.surface};
    border-top: 1px solid {th.border};
}}
QListWidget#NavList {{
    background-color: transparent;
    border: none;
    outline: none;
    padding: 4px 6px;
    font-size: {base_pt}pt;
}}
QListWidget#NavList::item {{
    color: {th.text_muted};
    padding: {max(7, int(round(9 * s)))}px {max(10, int(round(12 * s)))}px;
    margin: 2px 0px;
    border-radius: 8px;
    font-weight: 500;
}}
QListWidget#NavList::item:hover {{
    background-color: {th.btn_bg};
    color: {th.text};
}}
QListWidget#NavList::item:selected {{
    background-color: {th.accent};
    color: {th.accent_fg};
    font-weight: 600;
}}
QListWidget#HistoryList {{
    background-color: {th.surface};
    border: 1px solid {th.border};
    border-radius: 10px;
    padding: 6px;
    outline: none;
    color: {th.text};
    font-size: {base_pt}pt;
}}
QListWidget#HistoryList::item {{
    background-color: {th.input_bg};
    border: 1px solid {th.border};
    border-radius: 8px;
    padding: 9px 11px;
    color: {th.text};
}}
QListWidget#HistoryList::item:selected {{
    background-color: {th.accent_sel_bg};
    border-color: {th.accent};
    color: {th.accent_sel_fg};
}}
QTableWidget {{
    background-color: {th.input_bg};
    color: {th.text};
    gridline-color: {th.border};
    border: 1px solid {th.border_strong};
    border-radius: 8px;
    selection-background-color: {th.accent_sel_bg};
    selection-color: {th.accent_sel_fg};
    font-size: {base_pt}pt;
}}
QHeaderView::section {{
    background-color: {th.surface};
    color: {th.text_muted};
    border: none;
    border-bottom: 1px solid {th.border};
    padding: 6px 8px;
    font-weight: 600;
    font-size: {sub_pt}pt;
}}
QScrollArea {{
    background-color: transparent;
    border: none;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 2px 0px;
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
QLabel#PageTitle {{
    color: {th.text};
    font-size: {page_pt}pt;
    font-weight: 700;
    margin-bottom: 2px;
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
QComboBox, QLineEdit, QSpinBox {{
    background-color: {th.input_bg};
    color: {th.text};
    border: 1px solid {th.border_strong};
    border-radius: 6px;
    padding: {in_pad_v}px {in_pad_h}px;
    min-height: {in_min_h}px;
    font-size: {base_pt}pt;
}}
QComboBox:hover, QLineEdit:hover, QSpinBox:hover {{
    border-color: {th.accent};
}}
QComboBox:disabled, QLineEdit:disabled, QSpinBox:disabled {{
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
QSlider::groove:horizontal {{
    height: 6px;
    background: {th.input_bg};
    border: 1px solid {th.border_strong};
    border-radius: 3px;
}}
QSlider::sub-page:horizontal {{
    background: {th.accent};
    border-radius: 3px;
}}
QSlider::handle:horizontal {{
    background: {th.text};
    border: 2px solid {th.accent};
    width: 14px;
    height: 14px;
    margin: -5px 0px;
    border-radius: 8px;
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
    background-color: {th.btn_bg};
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
    ("gigaam-v3-e2e-rnnt", "model_gigaam_v3", frozenset({"ru"})),
    ("parakeet-tdt-0.6b-v3", "model_parakeet_v3", None),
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
        ("hybrid", t("mode_hybrid")),
        ("hold", t("mode_hold")),
        ("toggle", t("mode_toggle")),
    ]


def _floating_modes_list():
    return [
        ("always", t("float_always")),
        ("recording", t("float_recording")),
        ("hidden", t("float_hidden")),
    ]


def _hud_animations_list():
    return [
        ("dot_scope", t("hud_anim_dot_scope")),
        ("wave", t("hud_anim_wave")),
        ("bars", t("hud_anim_bars")),
    ]


def _hud_positions_list():
    return [
        ("bottom", t("hud_pos_bottom")),
        ("top", t("hud_pos_top")),
        ("cursor", t("hud_pos_cursor")),
        ("custom", t("hud_pos_custom")),
    ]


def _sound_themes_list():
    return [(key, t(f"snd_{key}")) for key in SOUND_THEMES]


def _idle_unload_list():
    return [
        (0, t("idle_0")),
        (1, t("idle_1")),
        (3, t("idle_3")),
        (5, t("idle_5")),
        (10, t("idle_10")),
        (15, t("idle_15")),
    ]


def _history_retention_list():
    return [
        (0, t("hist_ret_0")),
        (1, t("hist_ret_1")),
        (7, t("hist_ret_7")),
        (30, t("hist_ret_30")),
        (-1, t("hist_ret_forever")),
    ]


def _make_combo() -> QComboBox:
    """Create a QComboBox that NEVER overflows its layout width on long labels."""
    cb = QComboBox()
    cb.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    cb.setMinimumContentsLength(14)
    cb.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    return cb


def _make_form(card: QFrame) -> QFormLayout:
    form = QFormLayout(card)
    form.setContentsMargins(16, 13, 16, 13)
    form.setHorizontalSpacing(14)
    form.setVerticalSpacing(10)
    form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
    form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    return form


def _wrap_scroll_page(title_text: str) -> tuple[QWidget, QVBoxLayout]:
    """Create a scrollable settings page with zero horizontal overflow."""
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    content = QWidget()
    content.setObjectName("ScrollContent")
    lay = QVBoxLayout(content)
    lay.setContentsMargins(20, 16, 20, 18)
    lay.setSpacing(10)
    hdr = QLabel(title_text)
    hdr.setObjectName("PageTitle")
    lay.addWidget(hdr)
    scroll.setWidget(content)
    return scroll, lay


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
        note.setWordWrap(True)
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
    """Modern sidebar Settings modal dialog with live theme preview, sound audition, and rules."""

    config_saved = Signal(object)
    theme_preview_changed = Signal(object)
    uninstall_requested = Signal(bool, bool)
    check_updates_requested = Signal()
    open_history_requested = Signal()
    _captured_hotkey_sig = Signal(str)

    def __init__(
        self,
        config: AppConfig,
        backend_label: str,
        parent=None,
        *,
        history_count: int = 0,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("settings_title", app=APP_NAME))
        self.setModal(True)
        self.setSizeGripEnabled(True)
        self.setMinimumSize(640, 460)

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

        self._hotkey_value: str = config.hotkey
        self._paste_last_value: str = getattr(config, "paste_last_hotkey", "ctrl+alt+v") or ""
        self._capturing_target: Optional[str] = None  # "main" or "paste_last"
        self._capture_listener: Optional[pynput_kb.Listener] = None
        self._capture_pressed: set[str] = set()
        self._capture_best: set[str] = set()

        self._test_stream: Optional[sd.InputStream] = None
        self._test_level: float = 0.0
        self._captured_hotkey_sig.connect(self._finish_hotkey_capture)

        # Root layout: [ Sidebar | Stacked Pages ] + Bottom Footer
        root_v = QVBoxLayout(self)
        root_v.setContentsMargins(0, 0, 0, 0)
        root_v.setSpacing(0)

        body_h = QHBoxLayout()
        body_h.setContentsMargins(0, 0, 0, 0)
        body_h.setSpacing(0)

        # --- Left Navigation Sidebar ---
        self._sidebar = QFrame()
        self._sidebar.setObjectName("Sidebar")
        self._sidebar.setFixedWidth(196)
        sb_v = QVBoxLayout(self._sidebar)
        sb_v.setContentsMargins(10, 14, 10, 12)
        sb_v.setSpacing(8)

        brand = QLabel(f"🎙 {APP_NAME}")
        brand.setObjectName("TitleLabel")
        brand.setContentsMargins(6, 0, 4, 0)
        sb_v.addWidget(brand)

        ver_lbl = QLabel(f"v{APP_VERSION}")
        ver_lbl.setObjectName("SubtleLabel")
        ver_lbl.setContentsMargins(6, 0, 4, 4)
        sb_v.addWidget(ver_lbl)

        self._nav = QListWidget()
        self._nav.setObjectName("NavList")
        self._nav.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        for icon_str, key in [
            ("⌨️", "tab_controls"),
            ("🧠", "tab_speech"),
            ("✨", "tab_appearance"),
            ("🔊", "tab_audio"),
            ("📝", "tab_text"),
            ("📜", "tab_history"),
        ]:
            self._nav.addItem(QListWidgetItem(f"{icon_str}  {t(key)}"))
        sb_v.addWidget(self._nav, 1)

        # Compact backend status pill at sidebar bottom
        backend_lbl = QLabel(backend_label)
        backend_lbl.setObjectName("SubtleLabel")
        backend_lbl.setWordWrap(True)
        backend_lbl.setContentsMargins(6, 4, 6, 2)
        sb_v.addWidget(backend_lbl)

        # Compact font scale bar at sidebar bottom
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
        sb_v.addLayout(zoom_row)

        body_h.addWidget(self._sidebar)

        # --- Right Stacked Pages ---
        self._pages = QStackedWidget()
        self._pages.addWidget(self._build_controls_page(config))
        self._pages.addWidget(self._build_speech_page(config))
        self._pages.addWidget(self._build_appearance_page(config))
        self._pages.addWidget(self._build_audio_page(config))
        self._pages.addWidget(self._build_text_page(config))
        self._pages.addWidget(self._build_history_page(config, history_count))
        body_h.addWidget(self._pages, 1)

        self._nav.currentRowChanged.connect(self._pages.setCurrentIndex)
        self._nav.setCurrentRow(0)

        root_v.addLayout(body_h, 1)

        # --- Pinned Footer Bar ---
        footer = QFrame()
        footer.setObjectName("FooterBar")
        btn_row = QHBoxLayout(footer)
        btn_row.setContentsMargins(16, 10, 16, 10)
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
        root_v.addWidget(footer)

        # Keyboard zoom shortcuts
        QShortcut(QKeySequence("Ctrl++"), self, activated=lambda: self.change_font_scale(FONT_SCALE_STEP))
        QShortcut(QKeySequence("Ctrl+="), self, activated=lambda: self.change_font_scale(FONT_SCALE_STEP))
        QShortcut(QKeySequence("Ctrl+-"), self, activated=lambda: self.change_font_scale(-FONT_SCALE_STEP))
        QShortcut(QKeySequence("Ctrl+0"), self, activated=lambda: self.set_font_scale(100))

        # Populate language-aware model list after both Appearance & Speech widgets exist
        self._populate_models(selected_model=config.model_size, preserve_selected=True)

        self._apply_font_scale(adjust_window=False)
        self._apply_initial_geometry()

        self._meter_timer = QTimer(self)
        self._meter_timer.setInterval(40)
        self._meter_timer.timeout.connect(self._update_mic_bar)

    # --- Page 1: Controls & System ---

    def _build_controls_page(self, config: AppConfig) -> QWidget:
        page, lay = _wrap_scroll_page(f"⌨️  {t('tab_controls')}")

        sec1 = QLabel(t("sec_controls"))
        sec1.setObjectName("SectionLabel")
        lay.addWidget(sec1)

        card1 = QFrame()
        card1.setObjectName("Card")
        form1 = _make_form(card1)

        hk_row = QHBoxLayout()
        hk_row.setSpacing(6)
        self._hotkey_btn = QPushButton(format_hotkey(self._hotkey_value))
        self._hotkey_btn.setMinimumWidth(160)
        self._hotkey_btn.clicked.connect(lambda: self._toggle_hotkey_capture("main"))
        hk_row.addWidget(self._hotkey_btn)
        for token, label in [
            ("ctrl_r", t("key_ctrl_r")),
            ("alt_r", t("key_alt_r")),
            ("f9", "F9"),
        ]:
            b = QPushButton(label)
            b.setObjectName("PresetBtn")
            b.clicked.connect(lambda checked=False, tok=token: self._set_hotkey(tok))
            hk_row.addWidget(b)
        hk_row.addStretch(1)
        form1.addRow(t("lbl_hotkey"), hk_row)

        self._mode_combo = _make_combo()
        for val, label in _modes_list():
            self._mode_combo.addItem(label, val)
        self._select_combo_data(self._mode_combo, config.trigger_mode)
        form1.addRow(t("lbl_mode"), self._mode_combo)

        pl_row = QHBoxLayout()
        pl_row.setSpacing(6)
        self._paste_last_btn = QPushButton(format_hotkey(self._paste_last_value))
        self._paste_last_btn.setMinimumWidth(160)
        self._paste_last_btn.clicked.connect(lambda: self._toggle_hotkey_capture("paste_last"))
        clear_pl_btn = QPushButton(t("btn_clear_hk"))
        clear_pl_btn.setObjectName("PresetBtn")
        clear_pl_btn.clicked.connect(self._clear_paste_last_hotkey)
        pl_row.addWidget(self._paste_last_btn)
        pl_row.addWidget(clear_pl_btn)
        pl_row.addStretch(1)
        form1.addRow(t("lbl_paste_last_hk"), pl_row)

        hint_lbl = QLabel(t("hint_esc_cancel"))
        hint_lbl.setObjectName("SubtleLabel")
        hint_lbl.setWordWrap(True)
        form1.addRow("", hint_lbl)

        lay.addWidget(card1)

        # Timing & Insertion card
        sec2 = QLabel(t("sec_system"))
        sec2.setObjectName("SectionLabel")
        lay.addWidget(sec2)

        card2 = QFrame()
        card2.setObjectName("Card")
        v2 = QVBoxLayout(card2)
        v2.setContentsMargins(16, 12, 16, 12)
        v2.setSpacing(8)

        timing_row = QHBoxLayout()
        timing_row.setSpacing(8)
        timing_row.addWidget(QLabel(t("lbl_preroll")))
        self._preroll_spin = QSpinBox()
        self._preroll_spin.setRange(0, 1000)
        self._preroll_spin.setSingleStep(50)
        self._preroll_spin.setSuffix(" ms")
        self._preroll_spin.setFixedWidth(112)
        self._preroll_spin.setValue(int(getattr(config, "audio_preroll_ms", 450)))
        timing_row.addWidget(self._preroll_spin)

        timing_row.addSpacing(8)
        timing_row.addWidget(QLabel(t("lbl_tail")))
        self._tail_spin = QSpinBox()
        self._tail_spin.setRange(0, 500)
        self._tail_spin.setSingleStep(50)
        self._tail_spin.setSuffix(" ms")
        self._tail_spin.setFixedWidth(112)
        self._tail_spin.setValue(int(getattr(config, "audio_tail_ms", 200)))
        timing_row.addWidget(self._tail_spin)
        timing_row.addStretch(1)
        v2.addLayout(timing_row)

        self._keep_mic_warm_cb = QCheckBox(t("cb_keep_mic_warm"))
        self._keep_mic_warm_cb.setChecked(bool(getattr(config, "keep_mic_warm", True)))
        v2.addWidget(self._keep_mic_warm_cb)

        self._auto_enter_cb = QCheckBox(t("cb_auto_enter"))
        self._auto_enter_cb.setChecked(config.auto_enter)
        v2.addWidget(self._auto_enter_cb)

        self._trailing_space_cb = QCheckBox(t("cb_trailing_space"))
        self._trailing_space_cb.setChecked(config.trailing_space)
        v2.addWidget(self._trailing_space_cb)

        self._restore_clip_cb = QCheckBox(t("cb_restore_clip"))
        self._restore_clip_cb.setChecked(config.restore_clipboard)
        v2.addWidget(self._restore_clip_cb)

        self._autostart_cb = QCheckBox(t("cb_autostart"))
        self._autostart_cb.setChecked(is_autostart_enabled())
        v2.addWidget(self._autostart_cb)

        self._updates_cb = QCheckBox(t("cb_updates"))
        self._updates_cb.setChecked(config.auto_check_updates)
        v2.addWidget(self._updates_cb)

        lay.addWidget(card2)
        lay.addStretch(1)
        return page

    # --- Page 2: Speech & Models ---

    def _build_speech_page(self, config: AppConfig) -> QWidget:
        page, lay = _wrap_scroll_page(f"🧠  {t('tab_speech')}")

        sec = QLabel(t("sec_whisper"))
        sec.setObjectName("SectionLabel")
        lay.addWidget(sec)

        card = QFrame()
        card.setObjectName("Card")
        form = _make_form(card)

        self._model_combo = _make_combo()
        form.addRow(t("lbl_model"), self._model_combo)

        self._device_combo = _make_combo()
        for val, label in _devices_list():
            self._device_combo.addItem(label, val)
        self._select_combo_data(self._device_combo, config.device)
        form.addRow(t("lbl_device"), self._device_combo)

        self._lang_combo = _make_combo()
        self._populate_speech_languages(
            ui_lang=config.ui_language or "auto",
            selected_code=config.language,
            preserve_selected=True,
        )
        self._lang_combo.currentIndexChanged.connect(self._on_speech_language_changed)
        form.addRow(t("lbl_speech_lang"), self._lang_combo)

        self._prio_lang_combo = _make_combo()
        for val, label in priority_language_choices():
            self._prio_lang_combo.addItem(label, val)
        self._select_combo_data(self._prio_lang_combo, config.priority_language or "auto")
        self._prio_lang_combo.currentIndexChanged.connect(self._on_priority_language_changed)
        self._sync_priority_lang_enabled()
        form.addRow(t("lbl_priority_lang"), self._prio_lang_combo)

        self._prompt_edit = QLineEdit(config.initial_prompt)
        self._prompt_edit.setPlaceholderText(t("placeholder_prompt"))
        form.addRow(t("lbl_prompt"), self._prompt_edit)

        self._idle_unload_combo = _make_combo()
        for mins, label in _idle_unload_list():
            self._idle_unload_combo.addItem(label, mins)
        self._select_combo_data(self._idle_unload_combo, config.idle_unload_minutes)
        form.addRow(t("lbl_idle_unload"), self._idle_unload_combo)

        lay.addWidget(card)
        lay.addStretch(1)
        return page

    # --- Page 3: Appearance, Colors & HUD ---

    def _build_appearance_page(self, config: AppConfig) -> QWidget:
        page, lay = _wrap_scroll_page(f"✨  {t('tab_appearance')}")

        sec1 = QLabel(t("sec_appearance"))
        sec1.setObjectName("SectionLabel")
        lay.addWidget(sec1)

        card1 = QFrame()
        card1.setObjectName("Card")
        form1 = _make_form(card1)

        self._ui_lang_combo = _make_combo()
        for val, label in ui_language_choices():
            self._ui_lang_combo.addItem(label, val)
        self._select_combo_data(self._ui_lang_combo, config.ui_language or "auto")
        self._ui_lang_combo.currentIndexChanged.connect(self._on_ui_language_changed)
        form1.addRow(t("lbl_ui_lang"), self._ui_lang_combo)

        theme_row = QHBoxLayout()
        theme_row.setSpacing(6)
        self._theme_combo = _make_combo()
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
        form1.addRow(t("lbl_theme_preset"), theme_row)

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
        form1.addRow(t("lbl_custom_colors"), swatches_row)

        lay.addWidget(card1)

        sec2 = QLabel(t("sec_hud"))
        sec2.setObjectName("SectionLabel")
        lay.addWidget(sec2)

        card2 = QFrame()
        card2.setObjectName("Card")
        form2 = _make_form(card2)

        self._floating_mode_combo = _make_combo()
        for val, label in _floating_modes_list():
            self._floating_mode_combo.addItem(label, val)
        cur_fmode = config.floating_mode or ("always" if config.show_floating_button else "hidden")
        self._select_combo_data(self._floating_mode_combo, cur_fmode)
        form2.addRow(t("lbl_floating"), self._floating_mode_combo)

        self._hud_anim_combo = _make_combo()
        for val, label in _hud_animations_list():
            self._hud_anim_combo.addItem(label, val)
        self._select_combo_data(self._hud_anim_combo, getattr(config, "hud_animation", "dot_scope") or "dot_scope")
        form2.addRow(t("lbl_hud_anim"), self._hud_anim_combo)

        self._hud_pos_combo = _make_combo()
        for val, label in _hud_positions_list():
            self._hud_pos_combo.addItem(label, val)
        self._select_combo_data(self._hud_pos_combo, getattr(config, "hud_position", "bottom") or "bottom")
        form2.addRow(t("lbl_hud_pos"), self._hud_pos_combo)

        lay.addWidget(card2)
        lay.addStretch(1)
        return page

    # --- Page 4: Sound Cues & Microphone ---

    def _build_audio_page(self, config: AppConfig) -> QWidget:
        page, lay = _wrap_scroll_page(f"🔊  {t('tab_audio')}")

        sec1 = QLabel(t("sec_mic"))
        sec1.setObjectName("SectionLabel")
        lay.addWidget(sec1)

        card1 = QFrame()
        card1.setObjectName("Card")
        form1 = _make_form(card1)

        mic_row = QHBoxLayout()
        mic_row.setSpacing(6)
        self._mic_combo = _make_combo()
        self._populate_mics()
        self._refresh_mic_btn = QPushButton("↻")
        self._refresh_mic_btn.setFixedWidth(36)
        self._refresh_mic_btn.setToolTip(t("tip_refresh_mics"))
        self._refresh_mic_btn.clicked.connect(self._populate_mics)
        mic_row.addWidget(self._mic_combo, 1)
        mic_row.addWidget(self._refresh_mic_btn)
        form1.addRow(t("lbl_input_dev"), mic_row)

        test_row = QHBoxLayout()
        test_row.setSpacing(8)
        self._mic_bar = QProgressBar()
        self._mic_bar.setRange(0, 100)
        self._mic_bar.setValue(0)
        self._mic_bar.setTextVisible(False)
        self._mic_test_btn = QPushButton(t("btn_test"))
        self._mic_test_btn.setFixedWidth(104)
        self._mic_test_btn.clicked.connect(self._toggle_mic_test)
        test_row.addWidget(self._mic_bar, 1)
        test_row.addWidget(self._mic_test_btn)
        form1.addRow(t("lbl_sound_lvl"), test_row)

        lay.addWidget(card1)

        # Sound cues customization card
        sec2 = QLabel(t("sec_sounds"))
        sec2.setObjectName("SectionLabel")
        lay.addWidget(sec2)

        card2 = QFrame()
        card2.setObjectName("Card")
        form2 = _make_form(card2)

        self._sounds_cb = QCheckBox(t("cb_sounds"))
        self._sounds_cb.setChecked(config.sound_effects)
        self._sounds_cb.toggled.connect(self._sync_sound_controls_enabled)
        form2.addRow("", self._sounds_cb)

        snd_row = QHBoxLayout()
        snd_row.setSpacing(6)
        self._sound_theme_combo = _make_combo()
        for val, label in _sound_themes_list():
            self._sound_theme_combo.addItem(label, val)
        self._select_combo_data(self._sound_theme_combo, getattr(config, "sound_theme", "thock") or "thock")
        self._sound_theme_combo.currentIndexChanged.connect(self._on_sound_theme_changed)

        self._sound_preview_btn = QPushButton(t("btn_sound_preview"))
        self._sound_preview_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._sound_preview_btn.clicked.connect(self._preview_current_sound)
        snd_row.addWidget(self._sound_theme_combo, 1)
        snd_row.addWidget(self._sound_preview_btn)
        form2.addRow(t("lbl_sound_theme"), snd_row)

        vol_row = QHBoxLayout()
        vol_row.setSpacing(10)
        self._sound_vol_slider = QSlider(Qt.Orientation.Horizontal)
        self._sound_vol_slider.setRange(0, 100)
        self._sound_vol_slider.setSingleStep(5)
        self._sound_vol_slider.setValue(max(0, min(100, int(getattr(config, "sound_volume", 65)))))
        self._sound_vol_lbl = QLabel(f"{self._sound_vol_slider.value()}%")
        self._sound_vol_lbl.setMinimumWidth(38)
        self._sound_vol_slider.valueChanged.connect(lambda v: self._sound_vol_lbl.setText(f"{v}%"))
        vol_row.addWidget(self._sound_vol_slider, 1)
        vol_row.addWidget(self._sound_vol_lbl)
        form2.addRow(t("lbl_sound_vol"), vol_row)

        # Custom .wav pickers (enabled when sound_theme == "custom")
        self._custom_start_edit = QLineEdit(getattr(config, "custom_start_sound", "") or "")
        self._custom_start_browse = QPushButton(t("btn_browse"))
        self._custom_start_browse.setObjectName("PresetBtn")
        self._custom_start_browse.clicked.connect(lambda: self._browse_wav(self._custom_start_edit))
        cs_row = QHBoxLayout()
        cs_row.setSpacing(6)
        cs_row.addWidget(self._custom_start_edit, 1)
        cs_row.addWidget(self._custom_start_browse)
        self._custom_start_row_w = QWidget()
        self._custom_start_row_w.setLayout(cs_row)
        cs_row.setContentsMargins(0, 0, 0, 0)
        self._custom_start_lbl = QLabel(t("lbl_custom_start_wav"))
        form2.addRow(self._custom_start_lbl, self._custom_start_row_w)

        self._custom_stop_edit = QLineEdit(getattr(config, "custom_stop_sound", "") or "")
        self._custom_stop_browse = QPushButton(t("btn_browse"))
        self._custom_stop_browse.setObjectName("PresetBtn")
        self._custom_stop_browse.clicked.connect(lambda: self._browse_wav(self._custom_stop_edit))
        ce_row = QHBoxLayout()
        ce_row.setSpacing(6)
        ce_row.addWidget(self._custom_stop_edit, 1)
        ce_row.addWidget(self._custom_stop_browse)
        self._custom_stop_row_w = QWidget()
        self._custom_stop_row_w.setLayout(ce_row)
        ce_row.setContentsMargins(0, 0, 0, 0)
        self._custom_stop_lbl = QLabel(t("lbl_custom_stop_wav"))
        form2.addRow(self._custom_stop_lbl, self._custom_stop_row_w)

        self._sync_sound_controls_enabled()
        lay.addWidget(card2)
        lay.addStretch(1)
        return page

    # --- Page 5: Text Cleanup & Word Replacements ---

    def _build_text_page(self, config: AppConfig) -> QWidget:
        page, lay = _wrap_scroll_page(f"📝  {t('tab_text')}")

        sec1 = QLabel(t("sec_text_rules"))
        sec1.setObjectName("SectionLabel")
        lay.addWidget(sec1)

        card1 = QFrame()
        card1.setObjectName("Card")
        form1 = _make_form(card1)

        self._clean_fillers_cb = QCheckBox(t("cb_clean_fillers"))
        self._clean_fillers_cb.setChecked(bool(getattr(config, "clean_filler_words", False)))
        form1.addRow("", self._clean_fillers_cb)

        self._auto_enter_apps_edit = QLineEdit(getattr(config, "auto_enter_apps", "") or "")
        self._auto_enter_apps_edit.setPlaceholderText(t("placeholder_auto_enter_apps"))
        form1.addRow(t("lbl_auto_enter_apps"), self._auto_enter_apps_edit)
        lay.addWidget(card1)

        sec2 = QLabel(t("sec_replacements"))
        sec2.setObjectName("SectionLabel")
        lay.addWidget(sec2)

        card2 = QFrame()
        card2.setObjectName("Card")
        v2 = QVBoxLayout(card2)
        v2.setContentsMargins(14, 12, 14, 12)
        v2.setSpacing(8)

        self._repl_table = QTableWidget(0, 3)
        self._repl_table.setHorizontalHeaderLabels([t("col_find"), t("col_replace"), t("col_app")])
        self._repl_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self._repl_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self._repl_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        self._repl_table.setColumnWidth(2, 130)
        self._repl_table.verticalHeader().setVisible(False)
        self._repl_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._repl_table.setMinimumHeight(170)

        for rule in getattr(config, "word_replacements", None) or []:
            if isinstance(rule, dict):
                self._add_replacement_row(
                    str(rule.get("find") or ""),
                    str(rule.get("replace") or ""),
                    str(rule.get("app") or ""),
                )
        v2.addWidget(self._repl_table)

        tbtns = QHBoxLayout()
        tbtns.setSpacing(8)
        add_btn = QPushButton(t("btn_add_rule"))
        add_btn.setObjectName("PresetBtn")
        add_btn.clicked.connect(lambda: self._add_replacement_row("", "", ""))
        del_btn = QPushButton(t("btn_del_rule"))
        del_btn.setObjectName("PresetBtn")
        del_btn.clicked.connect(self._remove_selected_replacement_row)
        tbtns.addWidget(add_btn)
        tbtns.addWidget(del_btn)
        tbtns.addStretch(1)
        v2.addLayout(tbtns)

        hint = QLabel(t("hint_replacements"))
        hint.setObjectName("SubtleLabel")
        hint.setWordWrap(True)
        v2.addWidget(hint)

        lay.addWidget(card2)
        lay.addStretch(1)
        return page

    # --- Page 6: Dictation History ---

    def _build_history_page(self, config: AppConfig, history_count: int) -> QWidget:
        page, lay = _wrap_scroll_page(f"📜  {t('tab_history')}")

        sec = QLabel(t("sec_history"))
        sec.setObjectName("SectionLabel")
        lay.addWidget(sec)

        card = QFrame()
        card.setObjectName("Card")
        form = _make_form(card)

        self._hist_retention_combo = _make_combo()
        for days, label in _history_retention_list():
            self._hist_retention_combo.addItem(label, days)
        self._select_combo_data(self._hist_retention_combo, int(getattr(config, "history_retention_days", 7)))
        form.addRow(t("lbl_hist_retention"), self._hist_retention_combo)

        count_lbl = QLabel(t("lbl_hist_count", n=history_count))
        count_lbl.setObjectName("SubtleLabel")
        form.addRow("", count_lbl)

        open_hist_btn = QPushButton(f"🔍  {t('btn_open_history')}")
        open_hist_btn.setObjectName("PrimaryBtn")
        open_hist_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        open_hist_btn.clicked.connect(self.open_history_requested.emit)
        row_b = QHBoxLayout()
        row_b.addWidget(open_hist_btn)
        row_b.addStretch(1)
        form.addRow("", row_b)

        lay.addWidget(card)
        lay.addStretch(1)
        return page

    # --- Geometry, Font Scale & Live Theme ---

    def _apply_initial_geometry(self) -> None:
        s = self._font_scale / 100.0
        default_w = int(round(880 * s))
        default_h = int(round(630 * s))
        w = int(self._config.settings_width) if self._config.settings_width else default_w
        h = int(self._config.settings_height) if self._config.settings_height else default_h
        # Upgrade legacy narrow saved sizes from pre-sidebar layout automatically
        w = max(w, int(round(840 * s)))
        h = max(h, int(round(580 * s)))

        screen = QApplication.primaryScreen()
        if screen:
            geo = screen.availableGeometry()
            w = min(max(640, w), int(geo.width() * 0.92))
            h = min(max(460, h), int(geo.height() * 0.90))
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
        self._sidebar.setFixedWidth(max(170, int(round(196 * s))))
        self._hotkey_btn.setMinimumWidth(int(round(150 * s)))
        self._paste_last_btn.setMinimumWidth(int(round(150 * s)))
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
                target_w = min(max(640, target_w), int(geo.width() * 0.92))
                target_h = min(max(460, target_h), int(geo.height() * 0.90))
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

    # --- Language / Model Sync ---

    @staticmethod
    def _select_combo_data(combo: QComboBox, value) -> bool:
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

    # --- Sound Cues Controls ---

    def _sync_sound_controls_enabled(self) -> None:
        on = self._sounds_cb.isChecked()
        self._sound_theme_combo.setEnabled(on)
        self._sound_vol_slider.setEnabled(on)
        self._sound_preview_btn.setEnabled(on)
        is_custom = on and (self._sound_theme_combo.currentData() == "custom")
        for w in (
            self._custom_start_lbl,
            self._custom_start_row_w,
            self._custom_stop_lbl,
            self._custom_stop_row_w,
        ):
            w.setVisible(self._sound_theme_combo.currentData() == "custom")
            w.setEnabled(is_custom)

    def _on_sound_theme_changed(self) -> None:
        self._sync_sound_controls_enabled()

    def _preview_current_sound(self) -> None:
        preview_sound_theme(
            self._sound_theme_combo.currentData() or "thock",
            self._sound_vol_slider.value(),
            custom_start=self._custom_start_edit.text().strip(),
            custom_stop=self._custom_stop_edit.text().strip(),
        )

    def _browse_wav(self, target_edit: QLineEdit) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            t("dlg_pick_wav"),
            target_edit.text().strip() or "",
            "WAV Audio (*.wav)",
        )
        if path:
            target_edit.setText(path)

    # --- Replacements Table ---

    def _add_replacement_row(self, find_txt: str, repl_txt: str, app_txt: str) -> None:
        row = self._repl_table.rowCount()
        self._repl_table.insertRow(row)
        self._repl_table.setItem(row, 0, QTableWidgetItem(find_txt))
        self._repl_table.setItem(row, 1, QTableWidgetItem(repl_txt))
        self._repl_table.setItem(row, 2, QTableWidgetItem(app_txt))

    def _remove_selected_replacement_row(self) -> None:
        rows = sorted({idx.row() for idx in self._repl_table.selectedIndexes()}, reverse=True)
        for r in rows:
            self._repl_table.removeRow(r)

    def _collect_replacements(self) -> list[dict[str, str]]:
        rules: list[dict[str, str]] = []
        for r in range(self._repl_table.rowCount()):
            f_it = self._repl_table.item(r, 0)
            rep_it = self._repl_table.item(r, 1)
            app_it = self._repl_table.item(r, 2)
            find_s = f_it.text().strip() if f_it else ""
            if not find_s:
                continue
            rules.append(
                {
                    "find": find_s,
                    "replace": rep_it.text() if rep_it else "",
                    "app": app_it.text().strip() if app_it else "",
                }
            )
        return rules

    # --- Microphones ---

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

    # --- Hotkey Capture ---

    def _set_hotkey(self, token: str) -> None:
        self._stop_hotkey_capture()
        self._hotkey_value = token
        self._hotkey_btn.setText(format_hotkey(token))

    def _clear_paste_last_hotkey(self) -> None:
        self._stop_hotkey_capture()
        self._paste_last_value = ""
        self._paste_last_btn.setText(format_hotkey(""))

    @staticmethod
    def _refresh_widget_style(widget) -> None:
        style = widget.style()
        if style is not None:
            style.unpolish(widget)
            style.polish(widget)
        widget.update()

    def _toggle_hotkey_capture(self, target: str = "main") -> None:
        if self._capturing_target is not None:
            was_same = self._capturing_target == target
            self._stop_hotkey_capture()
            self._hotkey_btn.setText(format_hotkey(self._hotkey_value))
            self._paste_last_btn.setText(format_hotkey(self._paste_last_value))
            if was_same:
                return

        self._capturing_target = target
        self._capture_pressed.clear()
        self._capture_best.clear()
        active_btn = self._hotkey_btn if target == "main" else self._paste_last_btn
        active_btn.setObjectName("CaptureActive")
        self._refresh_widget_style(active_btn)
        active_btn.setText(t("capture_prompt"))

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
                chosen = set(self._capture_best)
                if len(chosen) > 1:
                    norm = set()
                    for tok_i in chosen:
                        if tok_i in ("ctrl_l", "ctrl_r"):
                            norm.add("ctrl")
                        elif tok_i in ("alt_l", "alt_r"):
                            norm.add("alt")
                        elif tok_i in ("shift_l", "shift_r"):
                            norm.add("shift")
                        else:
                            norm.add(tok_i)
                    chosen = norm
                combo = "+".join(sorted(chosen))
                self._captured_hotkey_sig.emit(combo)

        self._capture_listener = pynput_kb.Listener(on_press=on_press, on_release=on_release)
        self._capture_listener.daemon = True
        self._capture_listener.start()

    def _finish_hotkey_capture(self, combo: str) -> None:
        target = self._capturing_target or "main"
        self._stop_hotkey_capture()
        if combo:
            if target == "paste_last":
                self._paste_last_value = combo
            else:
                self._hotkey_value = combo
        self._hotkey_btn.setText(format_hotkey(self._hotkey_value))
        self._paste_last_btn.setText(format_hotkey(self._paste_last_value))

    def _stop_hotkey_capture(self) -> None:
        self._capturing_target = None
        for btn in (self._hotkey_btn, self._paste_last_btn):
            if btn.objectName() == "CaptureActive":
                btn.setObjectName("")
                self._refresh_widget_style(btn)
        if self._capture_listener is not None:
            try:
                self._capture_listener.stop()
            except Exception:
                pass
            self._capture_listener = None

    # --- Mic Live Test ---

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

    # --- Uninstall & Save ---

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
        self._config.paste_last_hotkey = self._paste_last_value
        self._config.floating_mode = self._floating_mode_combo.currentData()
        self._config.show_floating_button = self._config.floating_mode != "hidden"
        self._config.hud_animation = self._hud_anim_combo.currentData() or "dot_scope"
        self._config.hud_position = self._hud_pos_combo.currentData() or "bottom"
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
        self._config.keep_mic_warm = self._keep_mic_warm_cb.isChecked()
        self._config.audio_preroll_ms = int(self._preroll_spin.value())
        self._config.audio_tail_ms = int(self._tail_spin.value())
        self._config.sound_effects = self._sounds_cb.isChecked()
        self._config.sound_theme = self._sound_theme_combo.currentData() or "thock"
        self._config.sound_volume = int(self._sound_vol_slider.value())
        self._config.custom_start_sound = self._custom_start_edit.text().strip()
        self._config.custom_stop_sound = self._custom_stop_edit.text().strip()
        self._config.model_size = self._model_combo.currentData()
        self._config.device = self._device_combo.currentData()
        self._config.language = self._lang_combo.currentData()
        self._config.priority_language = self._prio_lang_combo.currentData() or "auto"
        self._config.initial_prompt = self._prompt_edit.text().strip()
        self._config.idle_unload_minutes = int(self._idle_unload_combo.currentData() or 0)
        self._config.auto_enter = self._auto_enter_cb.isChecked()
        self._config.auto_enter_apps = self._auto_enter_apps_edit.text().strip()
        self._config.trailing_space = self._trailing_space_cb.isChecked()
        self._config.restore_clipboard = self._restore_clip_cb.isChecked()
        self._config.clean_filler_words = self._clean_fillers_cb.isChecked()
        self._config.word_replacements = self._collect_replacements()
        self._config.history_retention_days = int(self._hist_retention_combo.currentData())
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
