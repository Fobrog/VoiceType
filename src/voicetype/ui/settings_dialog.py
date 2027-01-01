"""Modern frameless sidebar Settings dialog inspired by clean native desktop apps."""

from __future__ import annotations

import copy
import datetime
import threading
from typing import Optional

import numpy as np
import sounddevice as sd
from pynput import keyboard as pynput_kb
from PySide6.QtCore import QPoint, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QIcon, QKeySequence, QPainter, QPen, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QColorDialog,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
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
    QSizeGrip,
    QSizePolicy,
    QStackedWidget,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from voicetype import APP_NAME, APP_VERSION
from voicetype.config import AppConfig
from voicetype.core.audio import SOUND_THEMES, list_input_devices, preview_sound_theme
from voicetype.core.history import DictationHistoryStore, HistoryEntry
from voicetype.core.speech import (
    delete_single_model,
    download_model_only,
    get_model_approx_size_mb,
    get_model_download_status,
)
from voicetype.i18n import (
    get_language,
    priority_language_choices,
    resolve_ui_language,
    speech_language_choices,
    t,
    ui_language_choices,
)
from voicetype.system.hotkeys import format_hotkey, key_to_token
from voicetype.system.text_input import is_autostart_enabled, set_clipboard_text
from voicetype.system.uninstall import format_size, get_cleanup_sizes
from voicetype.ui.hud_preview import HudPreviewStage
from voicetype.ui.icons import make_app_icon, make_app_pixmap, make_line_icon, make_line_pixmap
from voicetype.ui.theme import (
    DEFAULT_THEME_PRESET,
    RECORDING_COLOR_PRESETS,
    THEME_PRESET_ORDER,
    THEME_PRESETS,
    ThemePalette,
    contrast_text,
    detect_matching_preset,
    normalize_hex,
    resolve_theme,
    theme_from_config,
    theme_preset_choices,
)
from voicetype.ui.widgets import (
    ChevronComboBox,
    ColorDotButton,
    SettingCard,
    SettingRow,
    SliderValueControl,
    ThemeSwatchCard,
    ToggleSwitch,
)
from voicetype.ui.window_chrome import FramelessDialog

MIN_FONT_SCALE = 80
MAX_FONT_SCALE = 150
FONT_SCALE_STEP = 10


def clamp_font_scale(scale_pct: int) -> int:
    try:
        val = int(scale_pct)
    except (TypeError, ValueError):
        val = 100
    return max(MIN_FONT_SCALE, min(MAX_FONT_SCALE, val))


def _clean_lbl(i18n_key: str) -> str:
    return t(i18n_key).rstrip(":：").strip()


def build_dark_style(scale_pct: int = 100, theme: Optional[ThemePalette] = None) -> str:
    th = theme or resolve_theme()
    s = clamp_font_scale(scale_pct) / 100.0
    base_pt = round(9.4 * s, 1)
    brand_pt = round(11.0 * s, 1)
    page_pt = round(14.0 * s, 1)
    sec_pt = round(8.8 * s, 1)
    sub_pt = round(8.2 * s, 1)
    pill_pt = round(8.4 * s, 1)
    in_min_h = max(20, int(round(22 * s)))
    in_pad_v = max(4, int(round(5 * s)))
    in_pad_h = max(9, int(round(11 * s)))
    btn_pad_v = max(5, int(round(6 * s)))
    btn_pad_h = max(10, int(round(13 * s)))
    pri_pad_v = max(6, int(round(7 * s)))
    pri_pad_h = max(15, int(round(20 * s)))
    bar_h = max(6, int(round(7 * s)))

    return f"""
QDialog {{
    background-color: {th.bg};
    color: {th.text};
    font-family: 'Segoe UI';
    font-size: {base_pt}pt;
}}
QFrame#WindowShell {{
    background-color: {th.bg};
    border: 1px solid {th.border_strong};
}}
QWidget#ScrollContent {{
    background-color: transparent;
}}
QFrame#Sidebar {{
    background-color: {th.sidebar_bg};
    border-right: 1px solid {th.border};
}}
QFrame#DragHeader {{
    background-color: transparent;
    border-bottom: 1px solid {th.divider};
}}
QFrame#FooterBar {{
    background-color: {th.bg};
    border-top: 1px solid {th.divider};
}}
QLineEdit#SidebarSearch {{
    background-color: {th.input_bg};
    color: {th.text};
    border: 1px solid {th.border};
    border-radius: 8px;
    padding: 5px 10px;
    min-height: {max(18, int(round(20 * s)))}px;
    font-size: {sub_pt}pt;
}}
QLineEdit#SidebarSearch:focus {{
    border-color: {th.accent};
}}
QListWidget#NavList {{
    background-color: transparent;
    border: none;
    outline: none;
    padding: 2px 0px;
    font-size: {base_pt}pt;
}}
QListWidget#NavList::item {{
    color: {th.text_muted};
    padding: {max(7, int(round(8 * s)))}px {max(10, int(round(11 * s)))}px;
    margin: 1px 0px;
    border-radius: 8px;
    font-weight: 500;
}}
QListWidget#NavList::item:hover {{
    background-color: {th.btn_bg};
    color: {th.text};
}}
QListWidget#NavList::item:selected {{
    background-color: {th.nav_active_bg};
    color: {th.nav_active_fg};
    font-weight: 600;
}}
QListWidget#HistoryList {{
    background-color: {th.surface};
    border: 1px solid {th.border};
    border-radius: 11px;
    padding: 6px;
    outline: none;
    color: {th.text};
    font-size: {base_pt}pt;
}}
QListWidget#HistoryList::item {{
    background-color: transparent;
    border: 1px solid transparent;
    border-bottom: 1px solid {th.divider};
    border-radius: 7px;
    padding: 9px 11px;
    color: {th.text};
}}
QListWidget#HistoryList::item:hover {{
    background-color: {th.btn_bg};
}}
QListWidget#HistoryList::item:selected {{
    background-color: {th.nav_active_bg};
    border: 1px solid {th.accent};
    color: {th.text};
}}
QTableWidget {{
    background-color: {th.surface};
    color: {th.text};
    gridline-color: {th.divider};
    border: 1px solid {th.border};
    border-radius: 10px;
    selection-background-color: {th.nav_active_bg};
    selection-color: {th.text};
    font-size: {base_pt}pt;
}}
QHeaderView::section {{
    background-color: {th.sidebar_bg};
    color: {th.text_subtle};
    border: none;
    border-bottom: 1px solid {th.border};
    padding: 7px 10px;
    font-weight: 600;
    font-size: {sub_pt}pt;
}}
QScrollArea {{
    background-color: transparent;
    border: none;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 7px;
    margin: 4px 2px;
}}
QScrollBar::handle:vertical {{
    background: {th.scroll_handle};
    min-height: 28px;
    border-radius: 3px;
}}
QScrollBar::handle:vertical:hover {{
    background: {th.accent};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: transparent;
}}
QLabel {{
    color: {th.text_muted};
    font-size: {base_pt}pt;
    background: transparent;
}}
QLabel#BrandTitle {{
    color: {th.text};
    font-size: {brand_pt}pt;
    font-weight: 700;
}}
QLabel#TitleLabel {{
    color: {th.text};
    font-size: {page_pt}pt;
    font-weight: 700;
}}
QLabel#PageTitle {{
    color: {th.text};
    font-size: {page_pt}pt;
    font-weight: 700;
}}
QLabel#SectionLabel {{
    color: {th.text_subtle};
    font-size: {sec_pt}pt;
    font-weight: 600;
    margin-top: 6px;
    margin-left: 2px;
}}
QLabel#RowTitle {{
    color: {th.text};
    font-size: {base_pt}pt;
    font-weight: 500;
}}
QLabel#RowSub {{
    color: {th.text_subtle};
    font-size: {sub_pt}pt;
}}
QLabel#SubtleLabel {{
    color: {th.text_subtle};
    font-size: {sub_pt}pt;
}}
QLabel#StatusBadge {{
    background-color: {th.input_bg};
    color: {th.text_muted};
    border: 1px solid {th.border};
    border-radius: 7px;
    padding: 4px 10px;
    font-size: {sub_pt}pt;
    font-weight: 600;
}}
QLabel#ValueBadge {{
    background-color: {th.input_bg};
    color: {th.text};
    border: 1px solid {th.border};
    border-radius: 6px;
    padding: 3px 8px;
    font-size: {sub_pt}pt;
    font-weight: 600;
}}
QFrame#Card {{
    background-color: {th.surface};
    border: 1px solid {th.border};
    border-radius: 12px;
}}
QFrame#RowDivider {{
    background-color: {th.divider};
    border: none;
    margin-left: 16px;
    margin-right: 16px;
}}
QComboBox, QLineEdit {{
    background-color: {th.input_bg};
    color: {th.text};
    border: 1px solid {th.border};
    border-radius: 8px;
    padding: {in_pad_v}px {in_pad_h}px;
    min-height: {in_min_h}px;
    font-size: {base_pt}pt;
}}
QComboBox {{
    padding-right: 26px;
}}
QComboBox::drop-down {{
    border: none;
    width: 24px;
    background: transparent;
}}
QComboBox::down-arrow {{
    image: none;
    width: 0px;
    height: 0px;
}}
QComboBox:hover, QLineEdit:hover {{
    border-color: {th.border_strong};
}}
QComboBox:focus, QLineEdit:focus {{
    border-color: {th.accent};
}}
QComboBox:disabled, QLineEdit:disabled {{
    background-color: {th.disabled_bg};
    color: {th.text_subtle};
    border-color: {th.border};
}}
QComboBox QAbstractItemView {{
    background-color: {th.surface};
    color: {th.text};
    selection-background-color: {th.nav_active_bg};
    selection-color: {th.text};
    border: 1px solid {th.border_strong};
    border-radius: 8px;
    padding: 4px;
    outline: none;
    font-size: {base_pt}pt;
}}
QSlider::groove:horizontal {{
    height: 5px;
    background: {th.input_bg};
    border: 1px solid {th.border};
    border-radius: 3px;
}}
QSlider::sub-page:horizontal {{
    background: {th.accent};
    border-radius: 3px;
}}
QSlider::handle:horizontal {{
    background: {th.text};
    border: 2px solid {th.accent};
    width: 12px;
    height: 12px;
    margin: -6px 0px;
    border-radius: 8px;
}}
QPushButton {{
    background-color: {th.btn_bg};
    color: {th.text};
    border: 1px solid {th.border};
    border-radius: 8px;
    padding: {btn_pad_v}px {btn_pad_h}px;
    font-weight: 500;
    font-size: {base_pt}pt;
}}
QPushButton:hover {{
    background-color: {th.btn_hover};
    border-color: {th.border_strong};
}}
QPushButton:disabled {{
    background-color: {th.btn_disabled_bg};
    color: {th.text_subtle};
    border-color: {th.border};
}}
QPushButton#KeycapBtn {{
    background-color: {th.input_bg};
    color: {th.text};
    border: 1px solid {th.border_strong};
    border-radius: 8px;
    padding: 5px 14px;
    font-weight: 600;
    font-size: {base_pt}pt;
}}
QPushButton#KeycapBtn:hover {{
    border-color: {th.accent};
    background-color: {th.btn_hover};
}}
QPushButton#PrimaryBtn {{
    background-color: {th.accent};
    border: 1px solid {th.accent};
    color: {th.accent_fg};
    font-weight: 600;
    padding: {pri_pad_v}px {pri_pad_h}px;
}}
QPushButton#PrimaryBtn:hover {{
    background-color: {th.accent_hover};
    border-color: {th.accent_hover};
}}
QPushButton#CaptureActive {{
    background-color: {th.recording};
    border: 1px solid {th.recording};
    color: {contrast_text(th.recording)};
    font-weight: 600;
    padding: 5px 14px;
}}
QPushButton#DangerBtn {{
    background-color: {th.danger_bg};
    border: 1px solid {th.danger_border};
    color: {th.danger_text};
    font-weight: 600;
}}
QPushButton#DangerBtn:hover {{
    background-color: {th.danger_hover_bg};
    border-color: #EF4444;
    color: #FFFFFF;
}}
QPushButton#PresetBtn {{
    background-color: transparent;
    border: 1px solid {th.border};
    color: {th.text_muted};
    padding: 4px 9px;
    font-size: {pill_pt}pt;
    font-weight: 500;
    border-radius: 7px;
}}
QPushButton#PresetBtn:hover {{
    background-color: {th.btn_bg};
    color: {th.text};
    border-color: {th.border_strong};
}}
QPushButton#PresetBtn:checked {{
    background-color: {th.nav_active_bg};
    border: 1.5px solid {th.accent};
    color: {th.text};
    font-weight: 600;
}}
QPushButton#SoundChip {{
    background-color: {th.input_bg};
    border: 1px solid {th.border};
    color: {th.text_muted};
    padding: 7px 10px;
    border-radius: 9px;
    font-size: {pill_pt}pt;
    font-weight: 500;
}}
QPushButton#SoundChip:hover {{
    background-color: {th.btn_hover};
    color: {th.text};
}}
QPushButton#SoundChip:checked {{
    background-color: {th.nav_active_bg};
    border: 1.5px solid {th.accent};
    color: {th.text};
    font-weight: 600;
}}
QPushButton#ZoomBtn {{
    background-color: transparent;
    border: 1px solid {th.border};
    border-radius: 6px;
    padding: 3px 7px;
    font-size: {sub_pt}pt;
    font-weight: 600;
    color: {th.text_muted};
}}
QPushButton#ZoomBtn:hover {{
    background-color: {th.btn_bg};
    color: {th.text};
    border-color: {th.border_strong};
}}
QPushButton#WinCtrlBtn {{
    background-color: transparent;
    border: none;
    border-radius: 7px;
    padding: 0px;
}}
QPushButton#WinCtrlBtn:hover {{
    background-color: {th.btn_hover};
}}
QPushButton#WinCloseBtn {{
    background-color: transparent;
    border: none;
    border-radius: 7px;
    padding: 0px;
}}
QPushButton#WinCloseBtn:hover {{
    background-color: #EF4444;
}}
QProgressBar {{
    background-color: {th.input_bg};
    border: none;
    border-radius: {bar_h // 2}px;
    min-height: {bar_h}px;
    max-height: {bar_h}px;
    text-align: center;
}}
QProgressBar::chunk {{
    background-color: {th.accent};
    border-radius: {bar_h // 2}px;
}}
"""


DARK_STYLE = build_dark_style(100)

_MODEL_ROLE_BASE_LABEL = Qt.ItemDataRole.UserRole + 1
_MODEL_ROLE_DOWNLOADED = Qt.ItemDataRole.UserRole + 2
_MODEL_ROLE_SIZE_BYTES = Qt.ItemDataRole.UserRole + 3
_MODEL_ROLE_DOWNLOADING = Qt.ItemDataRole.UserRole + 4
_MODEL_ROLE_DL_PCT = Qt.ItemDataRole.UserRole + 5


class _ModelComboBox(ChevronComboBox):
    """ChevronComboBox whose wide model popup aligns cleanly to the right edge of the combo."""

    def showPopup(self) -> None:
        super().showPopup()
        popup = self.view().window()
        if popup is None or popup is self.window():
            return
        pop_w = max(popup.width(), self.view().minimumWidth())
        if pop_w <= self.width():
            return
        top_left = self.mapToGlobal(QPoint(self.width() - pop_w, self.height() + 2))
        screen = QApplication.screenAt(self.mapToGlobal(QPoint(0, 0))) or QApplication.primaryScreen()
        if screen is not None:
            geo = screen.availableGeometry()
            x = max(geo.left() + 8, min(top_left.x(), geo.right() - pop_w - 8))
            y = top_left.y()
            if y + popup.height() > geo.bottom() - 8:
                above_y = self.mapToGlobal(QPoint(0, 0)).y() - popup.height() - 2
                if above_y >= geo.top() + 8:
                    y = above_y
                else:
                    y = max(geo.top() + 8, geo.bottom() - popup.height() - 8)
            popup.move(x, y)
        else:
            popup.move(top_left)


class _ModelComboDelegate(QStyledItemDelegate):
    """Crisp Hex-style model dropdown renderer with left status icon and right-aligned downloaded pill."""

    def __init__(self, dialog: "SettingsDialog", parent=None) -> None:
        super().__init__(parent)
        self._dialog = dialog

    def sizeHint(self, option: QStyleOptionViewItem, index) -> QSize:
        s = self._dialog._font_scale / 100.0
        w_scale = min(1.22, max(0.85, s))
        row_h = max(31, int(round(33 * s)))
        return QSize(max(option.rect.width(), int(round(676 * w_scale))), row_h)

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        th = self._dialog._theme
        s = self._dialog._font_scale / 100.0
        is_dl = bool(index.data(_MODEL_ROLE_DOWNLOADED))
        is_dl_active = bool(index.data(_MODEL_ROLE_DOWNLOADING))
        dl_pct = int(index.data(_MODEL_ROLE_DL_PCT) or 0)
        base_label = str(
            index.data(_MODEL_ROLE_BASE_LABEL) or index.data(Qt.ItemDataRole.DisplayRole) or ""
        )

        is_selected = bool(option.state & QStyle.StateFlag.State_Selected)
        is_hover = bool(option.state & QStyle.StateFlag.State_MouseOver)

        r = QRectF(option.rect).adjusted(2.0, 1.5, -2.0, -1.5)
        if is_selected:
            painter.setBrush(QColor(th.nav_active_bg))
            acc_border = QColor(th.accent)
            acc_border.setAlpha(175)
            painter.setPen(QPen(acc_border, 1.0))
            painter.drawRoundedRect(r, 6.0, 6.0)
        elif is_hover:
            painter.setBrush(QColor(th.btn_bg))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(r, 6.0, 6.0)
        elif is_dl:
            tint = QColor(16, 185, 129, 18 if th.is_light else 22)
            painter.setBrush(tint)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(r, 6.0, 6.0)

        icon_sz = max(14, int(round(16 * min(1.25, max(0.9, s)))))
        icon_x = int(round(r.left() + 9.0))
        icon_y = int(round(r.center().y() - icon_sz / 2.0))
        icon = index.data(Qt.ItemDataRole.DecorationRole)
        if isinstance(icon, QIcon) and not icon.isNull():
            icon.paint(painter, QRect(icon_x, icon_y, icon_sz, icon_sz))

        pill_text = ""
        pill_bg = QColor()
        pill_border = QColor()
        pill_fg = QColor()
        if is_dl_active:
            pill_text = t("float_downloading", pct=dl_pct)
            pill_bg = QColor(th.accent)
            pill_bg.setAlpha(36)
            pill_border = QColor(th.accent)
            pill_border.setAlpha(140)
            pill_fg = QColor(th.accent if th.is_light else th.accent_light)
        elif is_dl:
            pill_text = f"✓ {t('model_tag_downloaded')}"
            if th.is_light:
                pill_bg = QColor("#DCFCE7")
                pill_border = QColor("#86EFAC")
                pill_fg = QColor("#047857")
            else:
                pill_bg = QColor(16, 185, 129, 40)
                pill_border = QColor(52, 211, 153, 125)
                pill_fg = QColor("#34D399")

        if pill_text:
            pill_font = QFont(option.font)
            pill_font.setPointSizeF(round(8.0 * s, 1))
            pill_font.setWeight(QFont.Weight.DemiBold)
            fm_pill = QFontMetrics(pill_font)
            pad_h = max(7, int(round(8 * s)))
            pill_w = fm_pill.horizontalAdvance(pill_text) + 2 * pad_h
            pill_h = max(19, int(round(20 * s)))
            pill_rect = QRectF(
                r.right() - 9.0 - pill_w,
                r.center().y() - pill_h / 2.0,
                pill_w,
                pill_h,
            )
            painter.setBrush(pill_bg)
            painter.setPen(QPen(pill_border, 1.0))
            painter.drawRoundedRect(pill_rect, pill_h / 2.0, pill_h / 2.0)
            painter.setFont(pill_font)
            painter.setPen(pill_fg)
            painter.drawText(pill_rect, Qt.AlignmentFlag.AlignCenter, pill_text)
            text_right = pill_rect.left() - 10.0
        else:
            text_right = r.right() - 10.0

        text_left = float(icon_x + icon_sz + 9)
        avail_w = max(40, int(text_right - text_left))
        if "—" in base_label:
            name_part, desc_part = (p.strip() for p in base_label.split("—", 1))
        else:
            name_part, desc_part = base_label, ""

        name_font = QFont(option.font)
        name_font.setWeight(QFont.Weight.DemiBold if (is_dl or is_selected) else QFont.Weight.Normal)
        fm_name = QFontMetrics(name_font)
        name_col = QColor(th.text if (is_dl or is_selected) else th.text_muted)
        align_l = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter

        if not desc_part:
            elided = fm_name.elidedText(name_part, Qt.TextElideMode.ElideRight, avail_w)
            painter.setFont(name_font)
            painter.setPen(name_col)
            painter.drawText(QRectF(text_left, r.top(), avail_w, r.height()), align_l, elided)
        else:
            name_w = fm_name.horizontalAdvance(name_part)
            if name_w >= avail_w - 24:
                elided = fm_name.elidedText(name_part, Qt.TextElideMode.ElideRight, avail_w)
                painter.setFont(name_font)
                painter.setPen(name_col)
                painter.drawText(QRectF(text_left, r.top(), avail_w, r.height()), align_l, elided)
            else:
                painter.setFont(name_font)
                painter.setPen(name_col)
                painter.drawText(QRectF(text_left, r.top(), name_w + 2, r.height()), align_l, name_part)

                desc_font = QFont(option.font)
                desc_font.setWeight(QFont.Weight.Normal)
                fm_desc = QFontMetrics(desc_font)
                desc_text = f" — {desc_part}"
                desc_avail = max(12, avail_w - name_w)
                elided_desc = fm_desc.elidedText(desc_text, Qt.TextElideMode.ElideRight, desc_avail)
                painter.setFont(desc_font)
                painter.setPen(QColor(th.text_muted if (is_dl or is_selected) else th.text_subtle))
                painter.drawText(
                    QRectF(text_left + name_w, r.top(), desc_avail, r.height()),
                    align_l,
                    elided_desc,
                )

        painter.restore()


# (model_key, i18n_label_key, allowed_languages or None for universal models)
MODEL_CATALOG: list[tuple[str, str, Optional[frozenset[str]]]] = [
    ("tinyasr-en-ru-uk", "model_tinyasr_en_ru_uk", frozenset({"ru", "uk"})),
    ("tinyasr-en-es-it-pt", "model_tinyasr_en_es_it_pt", frozenset({"en", "es", "it", "pt"})),
    ("tinyasr-fr-de", "model_tinyasr_fr_de", frozenset({"fr", "de"})),
    ("gigaam-v4-e2e-rnnt", "model_gigaam_v4", frozenset({"ru", "uk"})),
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
    elif sl in ("auto", "keyboard"):
        pl = (priority_lang or "").strip().lower()
        if pl and pl != "auto":
            relevant_langs.add(pl)
    elif sl and sl != "auto_all":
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


HUD_PRESET_ORDER: tuple[str, ...] = (
    "standard",
    "no_mic",
    "wave_only",
    "thin_bar",
    "pro_hud",
)

HUD_PRESETS: dict[str, dict[str, object]] = {
    "standard": {
        "hud_show_mic": True,
        "hud_show_text": True,
        "hud_show_hotkey": True,
        "hud_show_timer": False,
        "hud_show_lang": False,
        "hud_glow": True,
        "hud_show_border": True,
        "hud_size": "medium",
        "hud_shape": "pill",
        "hud_animation": "dot_scope",
        "hud_opacity": 95,
    },
    "no_mic": {
        "hud_show_mic": False,
        "hud_show_text": True,
        "hud_show_hotkey": True,
        "hud_show_timer": False,
        "hud_show_lang": False,
        "hud_glow": True,
        "hud_show_border": True,
        "hud_size": "medium",
        "hud_shape": "pill",
        "hud_animation": "dot_scope",
        "hud_opacity": 95,
    },
    "wave_only": {
        "hud_show_mic": False,
        "hud_show_text": False,
        "hud_show_hotkey": False,
        "hud_show_timer": False,
        "hud_show_lang": False,
        "hud_glow": True,
        "hud_show_border": True,
        "hud_size": "compact",
        "hud_shape": "pill",
        "hud_animation": "wave",
        "hud_opacity": 95,
    },
    "thin_bar": {
        "hud_show_mic": False,
        "hud_show_text": False,
        "hud_show_hotkey": False,
        "hud_show_timer": False,
        "hud_show_lang": False,
        "hud_glow": True,
        "hud_show_border": True,
        "hud_size": "compact",
        "hud_shape": "bar",
        "hud_animation": "wave",
        "hud_opacity": 90,
    },
    "pro_hud": {
        "hud_show_mic": True,
        "hud_show_text": True,
        "hud_show_hotkey": True,
        "hud_show_timer": True,
        "hud_show_lang": True,
        "hud_glow": True,
        "hud_show_border": True,
        "hud_size": "wide",
        "hud_shape": "rounded",
        "hud_animation": "dot_scope",
        "hud_opacity": 95,
    },
}


def _hud_animations_list():
    return [
        ("dot_scope", t("hud_anim_dot_scope")),
        ("wave", t("hud_anim_wave")),
        ("bars", t("hud_anim_bars")),
        ("none", t("hud_anim_none")),
    ]


def _hud_sizes_list():
    return [
        ("compact", t("hud_size_compact")),
        ("medium", t("hud_size_medium")),
        ("wide", t("hud_size_wide")),
    ]


def _hud_shapes_list():
    return [
        ("pill", t("hud_shape_pill")),
        ("rounded", t("hud_shape_rounded")),
        ("bar", t("hud_shape_bar")),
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


def _wrap_scroll_page() -> tuple[QScrollArea, QVBoxLayout]:
    """Create a clean vertically scrollable settings page with zero horizontal overflow."""
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    content = QWidget()
    content.setObjectName("ScrollContent")
    lay = QVBoxLayout(content)
    lay.setContentsMargins(24, 14, 24, 22)
    lay.setSpacing(10)
    scroll.setWidget(content)
    return scroll, lay


class UninstallConfirmDialog(FramelessDialog):
    """Frameless confirmation dialog letting the user choose what to remove."""

    def __init__(self, parent=None, scale_pct: int = 100, theme: Optional[ThemePalette] = None) -> None:
        super().__init__(parent, drag_height=48)
        th = theme or resolve_theme()
        self.setWindowTitle(t("uninst_title", app=APP_NAME))
        self.setModal(True)
        self.setMinimumWidth(int(round(440 * clamp_font_scale(scale_pct) / 100.0)))
        self.setStyleSheet(build_dark_style(scale_pct, theme=th))
        self.set_chrome_theme(th)

        app_bytes, models_bytes = get_cleanup_sizes()

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        shell = QFrame()
        shell.setObjectName("WindowShell")
        outer.addWidget(shell)

        root = QVBoxLayout(shell)
        root.setSpacing(12)
        root.setContentsMargins(20, 16, 20, 18)

        hdr = QHBoxLayout()
        title = QLabel(t("uninst_heading", app=APP_NAME))
        title.setObjectName("TitleLabel")
        close_btn = QPushButton()
        close_btn.setObjectName("WinCloseBtn")
        close_btn.setFixedSize(28, 28)
        close_btn.setIcon(make_line_icon("close", th.text_muted, 14))
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self.reject)
        hdr.addWidget(title, 1)
        hdr.addWidget(close_btn)
        root.addLayout(hdr)

        desc = QLabel(t("uninst_desc"))
        desc.setWordWrap(True)
        root.addWidget(desc)

        card = SettingCard()
        self.remove_app_cb = ToggleSwitch(theme=th)
        self.remove_app_cb.setChecked(True)
        card.add_row(SettingRow(t("uninst_rm_app", size=format_size(app_bytes)), self.remove_app_cb))

        self.remove_models_cb = ToggleSwitch(theme=th)
        self.remove_models_cb.setChecked(True)
        card.add_row(SettingRow(t("uninst_rm_models", size=format_size(models_bytes)), self.remove_models_cb))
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


class SettingsDialog(FramelessDialog):
    """Modern frameless sidebar Settings dialog with search, toggle switches, theme grid & live history."""

    config_saved = Signal(object)
    theme_preview_changed = Signal(object)
    recording_preview_changed = Signal(object)
    hud_preview_changed = Signal(dict)
    hotkey_capture_changed = Signal(bool)
    uninstall_requested = Signal(bool, bool)
    check_updates_requested = Signal()
    open_history_requested = Signal()
    paste_history_requested = Signal(str)
    history_changed = Signal()
    _captured_hotkey_sig = Signal(str)
    _model_dl_progress_sig = Signal(str, str, int, str)  # (model_key, stage, pct, detail)
    _model_dl_done_sig = Signal(str)
    _model_dl_error_sig = Signal(str, str)

    _TAB_META: list[tuple[str, str]] = [
        ("sliders", "tab_general"),
        ("palette", "tab_appearance"),
        ("volume", "tab_sound"),
        ("text", "tab_text"),
        ("history", "tab_history"),
        ("cpu", "tab_system"),
    ]

    def __init__(
        self,
        config: AppConfig,
        backend_label: str,
        parent=None,
        *,
        history_count: int = 0,
        history_store: Optional[DictationHistoryStore] = None,
    ) -> None:
        super().__init__(parent, drag_height=54)
        self.setWindowTitle(t("settings_title", app=APP_NAME))
        self.setModal(False)
        self.setMinimumSize(680, 480)

        self._config = copy.deepcopy(config)
        self._backend_label = backend_label
        self._history_store = history_store
        self._font_scale: int = clamp_font_scale(getattr(config, "ui_font_scale", 100))

        init_theme = theme_from_config(config)
        self._recording_follow_theme: bool = bool(getattr(config, "recording_follow_theme", False))
        raw_rec = normalize_hex(getattr(config, "theme_recording", None), init_theme.recording)
        self._theme_preset: str = detect_matching_preset(
            init_theme.accent, init_theme.bg, init_theme.text, raw_rec
        )
        self._theme_colors: dict[str, str] = {
            "accent": init_theme.accent,
            "bg": init_theme.bg,
            "text": init_theme.text,
            "recording": raw_rec,
        }
        self._recording_custom_explicit: bool = (
            (not self._recording_follow_theme)
            and self._theme_preset == "custom"
            and any(
                (init_theme.accent, init_theme.bg, init_theme.text)
                == (p["accent"].upper(), p["bg"].upper(), p["text"].upper())
                for p in THEME_PRESETS.values()
            )
        )
        self._theme: ThemePalette = init_theme
        self.setWindowIcon(make_app_icon(init_theme.accent, init_theme.accent_fg))
        self.set_chrome_theme(init_theme)

        self._color_btns: dict[str, QPushButton] = {}
        self._theme_cards: dict[str, ThemeSwatchCard] = {}
        self._rec_color_dots: dict[str, ColorDotButton] = {}
        self._hud_rec_dots: dict[str, ColorDotButton] = {}
        self._hud_preset_btns: dict[str, QPushButton] = {}
        self._hud_seg_btns: dict[str, dict[str, QPushButton]] = {
            "hud_size": {},
            "hud_shape": {},
            "hud_animation": {},
        }
        self._hud_rows: list[SettingRow] = []
        self._suppress_hud_preview: bool = False
        self._sound_chips: dict[str, QPushButton] = {}
        self._all_toggles: list[ToggleSwitch] = []
        self._all_combos: list[ChevronComboBox] = []
        self._all_cards: list[SettingCard] = []
        self._page_rows: dict[int, list[SettingRow]] = {i: [] for i in range(6)}

        self._hotkey_value: str = config.hotkey
        self._paste_last_value: str = getattr(config, "paste_last_hotkey", "ctrl+alt+v") or ""
        self._capturing_target: Optional[str] = None
        self._capture_listener: Optional[pynput_kb.Listener] = None
        self._capture_pressed: set[str] = set()
        self._capture_best: set[str] = set()

        self._test_stream: Optional[sd.InputStream] = None
        self._test_level: float = 0.0
        self._downloading_model: Optional[str] = None
        self._downloading_pct: int = 0
        self._downloading_detail: str = ""
        self._downloading_indeterminate: bool = False
        self._model_dl_errors: dict[str, str] = {}
        self._model_status_cache: dict[str, tuple[bool, int]] = {}
        self._captured_hotkey_sig.connect(self._finish_hotkey_capture)
        self._model_dl_progress_sig.connect(self._on_model_dl_progress)
        self._model_dl_done_sig.connect(self._on_model_dl_done)
        self._model_dl_error_sig.connect(self._on_model_dl_error)

        # Frameless outer shell (crisp 1px border + native Windows 11 rounded corners)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self._shell = QFrame()
        self._shell.setObjectName("WindowShell")
        outer.addWidget(self._shell)

        body_h = QHBoxLayout(self._shell)
        body_h.setContentsMargins(0, 0, 0, 0)
        body_h.setSpacing(0)

        # --- Left Navigation Sidebar ---
        self._sidebar = QFrame()
        self._sidebar.setObjectName("Sidebar")
        self._sidebar.setFixedWidth(212)
        sb_v = QVBoxLayout(self._sidebar)
        sb_v.setContentsMargins(12, 14, 12, 12)
        sb_v.setSpacing(10)

        # Brand header (crisp custom squircle icon + VoiceType — no emoji, no top stripe!)
        brand_row = QHBoxLayout()
        brand_row.setContentsMargins(4, 2, 4, 2)
        brand_row.setSpacing(9)
        self._brand_icon_lbl = QLabel()
        self._brand_icon_lbl.setFixedSize(24, 24)
        self._brand_icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        brand_lbl = QLabel(APP_NAME)
        brand_lbl.setObjectName("BrandTitle")
        brand_row.addWidget(self._brand_icon_lbl)
        brand_row.addWidget(brand_lbl)
        brand_row.addStretch(1)
        sb_v.addLayout(brand_row)

        # Quick settings search (Ctrl+K, just like Hex)
        self._search_edit = QLineEdit()
        self._search_edit.setObjectName("SidebarSearch")
        self._search_edit.setPlaceholderText(f"{t('search_settings')}  Ctrl+K")
        self._search_edit.setClearButtonEnabled(True)
        self._search_edit.textChanged.connect(self._on_search_changed)
        sb_v.addWidget(self._search_edit)

        # Sidebar nav with crisp monochrome vector line icons
        self._nav = QListWidget()
        self._nav.setObjectName("NavList")
        self._nav.setIconSize(QSize(16, 16))
        self._nav.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        for _icon_name, i18n_key in self._TAB_META:
            item = QListWidgetItem(f"  {t(i18n_key)}")
            self._nav.addItem(item)
        sb_v.addWidget(self._nav, 1)

        # Quiet version + compact zoom controls at sidebar bottom
        ver_lbl = QLabel(f"v{APP_VERSION}")
        ver_lbl.setObjectName("SubtleLabel")
        ver_lbl.setContentsMargins(4, 2, 4, 0)
        sb_v.addWidget(ver_lbl)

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

        # --- Right Main Column: Seamless Top Header + Stacked Pages + Slim Footer ---
        right_col = QVBoxLayout()
        right_col.setContentsMargins(0, 0, 0, 0)
        right_col.setSpacing(0)

        # Seamless integrated top header (draggable, clean page title + minimal window controls)
        self._header = QFrame()
        self._header.setObjectName("DragHeader")
        self._header.setFixedHeight(52)
        hdr_lay = QHBoxLayout(self._header)
        hdr_lay.setContentsMargins(24, 0, 12, 0)
        hdr_lay.setSpacing(6)

        self._page_title_lbl = QLabel(t(self._TAB_META[0][1]))
        self._page_title_lbl.setObjectName("PageTitle")
        hdr_lay.addWidget(self._page_title_lbl)
        hdr_lay.addStretch(1)

        self._min_btn = QPushButton()
        self._min_btn.setObjectName("WinCtrlBtn")
        self._min_btn.setFixedSize(30, 30)
        self._min_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._min_btn.clicked.connect(self.showMinimized)

        self._close_btn = QPushButton()
        self._close_btn.setObjectName("WinCloseBtn")
        self._close_btn.setFixedSize(30, 30)
        self._close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._close_btn.clicked.connect(self.reject)

        hdr_lay.addWidget(self._min_btn)
        hdr_lay.addWidget(self._close_btn)
        right_col.addWidget(self._header)

        # Stacked content pages
        self._pages = QStackedWidget()
        self._pages.addWidget(self._build_general_page(config))
        self._pages.addWidget(self._build_appearance_page(config))
        self._pages.addWidget(self._build_sound_page(config))
        self._pages.addWidget(self._build_text_page(config))
        self._pages.addWidget(self._build_history_page(config, history_count))
        self._pages.addWidget(self._build_system_page(config))
        right_col.addWidget(self._pages, 1)

        self._nav.currentRowChanged.connect(self._on_nav_changed)
        self._nav.setCurrentRow(0)

        # Clean slim footer (right column only — zero alarming red button clutter!)
        footer = QFrame()
        footer.setObjectName("FooterBar")
        btn_row = QHBoxLayout(footer)
        btn_row.setContentsMargins(24, 10, 14, 10)
        btn_row.setSpacing(8)

        hint_footer = QLabel(t("hint_esc_cancel"))
        hint_footer.setObjectName("SubtleLabel")
        hint_footer.setWordWrap(True)
        btn_row.addWidget(hint_footer, 1)

        cancel_btn = QPushButton(t("btn_cancel"))
        cancel_btn.setAutoDefault(False)
        cancel_btn.setDefault(False)
        cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel_btn.clicked.connect(self.reject)
        save_btn = QPushButton(t("btn_save"))
        save_btn.setObjectName("PrimaryBtn")
        save_btn.setAutoDefault(False)
        save_btn.setDefault(False)
        save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        save_btn.clicked.connect(self._on_save)
        grip = QSizeGrip(self)
        grip.setFixedSize(14, 14)

        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(save_btn)
        btn_row.addWidget(grip, 0, Qt.AlignmentFlag.AlignBottom)
        right_col.addWidget(footer)

        body_h.addLayout(right_col, 1)

        # Shortcuts
        QShortcut(QKeySequence("Ctrl+K"), self, activated=self._focus_search)
        QShortcut(QKeySequence("Ctrl++"), self, activated=lambda: self.change_font_scale(FONT_SCALE_STEP))
        QShortcut(QKeySequence("Ctrl+="), self, activated=lambda: self.change_font_scale(FONT_SCALE_STEP))
        QShortcut(QKeySequence("Ctrl+-"), self, activated=lambda: self.change_font_scale(-FONT_SCALE_STEP))
        QShortcut(QKeySequence("Ctrl+0"), self, activated=lambda: self.set_font_scale(100))

        # Populate language-filtered models after both Appearance & General combos exist
        self._populate_models(selected_model=config.model_size, preserve_selected=True)
        self._update_status_banner()

        self._apply_font_scale(adjust_window=False)
        self._apply_initial_geometry()
        self._nav.setFocus()

        self._meter_timer = QTimer(self)
        self._meter_timer.setInterval(40)
        self._meter_timer.timeout.connect(self._update_mic_bar)

    # --- Widget Factories ---

    def _new_combo(self, width: int = 320) -> ChevronComboBox:
        cb = ChevronComboBox(theme=self._theme)
        cb.setFixedWidth(width)
        cb._base_width = width  # type: ignore[attr-defined]
        self._all_combos.append(cb)
        return cb

    def _new_toggle(self, checked: bool) -> ToggleSwitch:
        sw = ToggleSwitch(theme=self._theme)
        sw.setChecked(bool(checked))
        self._all_toggles.append(sw)
        return sw

    def _new_card(self) -> SettingCard:
        card = SettingCard()
        self._all_cards.append(card)
        return card

    def _add_row(
        self,
        page_idx: int,
        card: SettingCard,
        title: str,
        control: QWidget,
        *,
        subtitle: str = "",
        icon_name: str = "",
        search_tags: str = "",
    ) -> SettingRow:
        row = SettingRow(
            title,
            control,
            subtitle=subtitle,
            icon_name=icon_name,
            search_tags=search_tags,
        )
        card.add_row(row)
        self._page_rows[page_idx].append(row)
        return row

    def _make_section_lbl(self, text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setObjectName("SectionLabel")
        return lbl

    # --- Page 0: General (Hex-style essentials up front!) ---

    def _build_general_page(self, config: AppConfig) -> QWidget:
        page, lay = _wrap_scroll_page()

        # Status banner card (just like Hex's clean status card at top)
        status_card = self._new_card()
        status_inner = QWidget()
        st_h = QHBoxLayout(status_inner)
        st_h.setContentsMargins(16, 13, 16, 13)
        st_h.setSpacing(12)

        dot = QLabel("●")
        dot.setStyleSheet("color: #10B981; font-size: 11pt;")
        dot.setFixedWidth(16)
        st_text = QVBoxLayout()
        st_text.setContentsMargins(0, 0, 0, 0)
        st_text.setSpacing(2)
        self._status_title_lbl = QLabel(t("status_card_title"))
        self._status_title_lbl.setObjectName("RowTitle")
        self._status_sub_lbl = QLabel("")
        self._status_sub_lbl.setObjectName("RowSub")
        self._status_sub_lbl.setWordWrap(True)
        st_text.addWidget(self._status_title_lbl)
        st_text.addWidget(self._status_sub_lbl)

        self._backend_badge = QLabel(self._backend_label)
        self._backend_badge.setObjectName("StatusBadge")

        st_h.addWidget(dot, 0, Qt.AlignmentFlag.AlignVCenter)
        st_h.addLayout(st_text, 1)
        st_h.addWidget(self._backend_badge, 0, Qt.AlignmentFlag.AlignVCenter)
        status_card.add_row(status_inner)
        lay.addWidget(status_card)

        # Core Dictation card (Hotkey, Trigger Mode, Language, Priority Language, Speech Model)
        lay.addWidget(self._make_section_lbl(t("sec_dictation")))
        dict_card = self._new_card()

        hk_box = QWidget()
        hk_row = QHBoxLayout(hk_box)
        hk_row.setContentsMargins(0, 0, 0, 0)
        hk_row.setSpacing(6)
        for token, label in [
            ("ctrl_r", "R.Ctrl"),
            ("alt_r", "R.Alt"),
            ("f9", "F9"),
        ]:
            b = QPushButton(label)
            b.setObjectName("PresetBtn")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda checked=False, tok=token: self._set_hotkey(tok))
            hk_row.addWidget(b)
        self._hotkey_btn = QPushButton(format_hotkey(self._hotkey_value))
        self._hotkey_btn.setObjectName("KeycapBtn")
        self._hotkey_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._hotkey_btn.setMinimumWidth(116)
        self._hotkey_btn.clicked.connect(lambda: self._toggle_hotkey_capture("main"))
        hk_row.addWidget(self._hotkey_btn)
        self._add_row(
            0,
            dict_card,
            _clean_lbl("lbl_hotkey"),
            hk_box,
            icon_name="keyboard",
            search_tags="hotkey shortcut key ctrl alt",
        )

        self._mode_combo = self._new_combo(330)
        for val, label in _modes_list():
            self._mode_combo.addItem(label, val)
        self._select_combo_data(self._mode_combo, config.trigger_mode)
        self._mode_combo.currentIndexChanged.connect(self._update_status_banner)
        self._add_row(
            0,
            dict_card,
            _clean_lbl("lbl_mode"),
            self._mode_combo,
            icon_name="mode",
            search_tags="hold toggle hybrid trigger",
        )

        self._lang_combo = self._new_combo(330)
        self._populate_speech_languages(
            ui_lang=config.ui_language or "auto",
            selected_code=config.language,
            preserve_selected=True,
        )
        self._lang_combo.currentIndexChanged.connect(self._on_speech_language_changed)
        self._add_row(
            0,
            dict_card,
            _clean_lbl("lbl_speech_lang"),
            self._lang_combo,
            icon_name="globe",
            search_tags="language speech keyboard layout russian english",
        )

        self._prio_lang_combo = self._new_combo(330)
        for val, label in priority_language_choices():
            self._prio_lang_combo.addItem(label, val)
        self._select_combo_data(self._prio_lang_combo, config.priority_language or "auto")
        self._prio_lang_combo.currentIndexChanged.connect(self._on_priority_language_changed)
        self._sync_priority_lang_enabled()
        self._prio_row = self._add_row(
            0,
            dict_card,
            _clean_lbl("lbl_priority_lang"),
            self._prio_lang_combo,
            icon_name="globe",
            search_tags="priority fallback language",
        )

        self._model_box = QWidget()
        model_v = QVBoxLayout(self._model_box)
        model_v.setContentsMargins(0, 0, 0, 0)
        model_v.setSpacing(6)

        self._model_combo = _ModelComboBox(theme=self._theme)
        self._model_combo.setFixedWidth(330)
        self._model_combo._base_width = 330  # type: ignore[attr-defined]
        self._all_combos.append(self._model_combo)
        self._model_combo.setIconSize(QSize(16, 16))
        self._model_combo.setMaxVisibleItems(15)
        self._model_combo.view().setMinimumWidth(676)
        self._model_combo.view().setUniformItemSizes(True)
        self._model_combo.setItemDelegate(_ModelComboDelegate(self, self._model_combo))
        self._model_combo.currentIndexChanged.connect(self._on_model_selection_changed)
        model_v.addWidget(self._model_combo)

        self._model_act_row = QHBoxLayout()
        self._model_act_row.setContentsMargins(0, 0, 0, 0)
        self._model_act_row.setSpacing(8)
        self._model_status_lbl = QLabel("")
        self._model_status_lbl.setObjectName("RowSub")
        self._model_status_lbl.setWordWrap(True)
        self._model_act_row.addWidget(self._model_status_lbl, 0, Qt.AlignmentFlag.AlignVCenter)
        self._model_act_row.addStretch(1)

        self._model_dl_btn = QPushButton(t("btn_download_model"))
        self._model_dl_btn.setObjectName("PresetBtn")
        self._model_dl_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._model_dl_btn.clicked.connect(self._on_download_model_clicked)
        self._model_act_row.addWidget(self._model_dl_btn)

        self._model_del_btn = QPushButton()
        self._model_del_btn.setObjectName("PresetBtn")
        self._model_del_btn.setFixedSize(28, 26)
        self._model_del_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._model_del_btn.setToolTip(t("tip_delete_model"))
        self._model_del_btn.clicked.connect(self._on_delete_model_clicked)
        self._model_del_btn.hide()
        self._model_act_row.addWidget(self._model_del_btn)
        model_v.addLayout(self._model_act_row)

        self._model_dl_bar = QProgressBar()
        self._model_dl_bar.setRange(0, 100)
        self._model_dl_bar.setValue(0)
        self._model_dl_bar.setTextVisible(False)
        self._model_dl_bar.setFixedHeight(6)
        self._model_dl_bar.hide()
        model_v.addWidget(self._model_dl_bar)

        self._model_row = self._add_row(
            0,
            dict_card,
            _clean_lbl("lbl_model"),
            self._model_box,
            subtitle=t("model_downloaded_summary", n=0, total=0),
            icon_name="sparkles",
            search_tags="whisper gigaam gigachat telegram tinyasr parakeet model ai onnx download",
        )
        lay.addWidget(dict_card)

        # Microphone card right on General (just like Hex's Sound/Mic section!)
        lay.addWidget(self._make_section_lbl(t("sec_mic").capitalize()))
        mic_card = self._new_card()

        mic_box = QWidget()
        mic_row = QHBoxLayout(mic_box)
        mic_row.setContentsMargins(0, 0, 0, 0)
        mic_row.setSpacing(6)
        self._mic_combo = self._new_combo(292)
        self._populate_mics()
        self._refresh_mic_btn = QPushButton()
        self._refresh_mic_btn.setFixedSize(32, 32)
        self._refresh_mic_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._refresh_mic_btn.setToolTip(t("tip_refresh_mics"))
        self._refresh_mic_btn.clicked.connect(self._populate_mics)
        mic_row.addWidget(self._mic_combo, 1)
        mic_row.addWidget(self._refresh_mic_btn)
        self._add_row(
            0,
            mic_card,
            _clean_lbl("lbl_input_dev"),
            mic_box,
            icon_name="mic",
            search_tags="microphone input audio device",
        )

        test_box = QWidget()
        test_row = QHBoxLayout(test_box)
        test_row.setContentsMargins(0, 0, 0, 0)
        test_row.setSpacing(10)
        self._mic_bar = QProgressBar()
        self._mic_bar.setRange(0, 100)
        self._mic_bar.setValue(0)
        self._mic_bar.setTextVisible(False)
        self._mic_bar.setFixedWidth(180)
        self._mic_test_btn = QPushButton(t("btn_test"))
        self._mic_test_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._mic_test_btn.setFixedWidth(100)
        self._mic_test_btn.clicked.connect(self._toggle_mic_test)
        test_row.addWidget(self._mic_bar)
        test_row.addWidget(self._mic_test_btn)
        self._add_row(
            0,
            mic_card,
            _clean_lbl("lbl_sound_lvl"),
            test_box,
            icon_name="wave",
            search_tags="microphone test level meter",
        )

        lay.addWidget(mic_card)
        lay.addStretch(1)
        return page

    # --- Page 1: Visual Bottom HUD Constructor, Interactive Theme Grid & Interface ---

    def _make_hud_seg_group(
        self,
        opt_key: str,
        items: list[tuple[str, str]],
        combo: ChevronComboBox,
    ) -> QWidget:
        wrap = QWidget()
        v = QVBoxLayout(wrap)
        v.setContentsMargins(14, 8, 14, 8)
        v.setSpacing(6)
        lbl_map = {
            "hud_size": "lbl_hud_size",
            "hud_shape": "lbl_hud_shape",
            "hud_animation": "lbl_hud_anim",
        }
        hdr = QLabel(_clean_lbl(lbl_map[opt_key]))
        hdr.setObjectName("RowSub")
        v.addWidget(hdr)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(5)
        for val, short_lbl in items:
            btn = QPushButton(short_lbl)
            btn.setObjectName("PresetBtn")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            btn.clicked.connect(
                lambda checked=False, c=combo, v_val=val: self._select_combo_data(c, v_val)
            )
            self._hud_seg_btns[opt_key][val] = btn
            row.addWidget(btn)
        v.addLayout(row)
        return wrap

    def _build_appearance_page(self, config: AppConfig) -> QWidget:
        page, lay = _wrap_scroll_page()

        # === Visual Bottom HUD Constructor (Live Preview Stage + Presets + 2-Column Studio) ===
        lay.addWidget(self._make_section_lbl(t("sec_hud").capitalize().replace(" hud", " HUD")))

        init_hud_opts = {
            "hud_show_mic": bool(getattr(config, "hud_show_mic", True)),
            "hud_show_text": bool(getattr(config, "hud_show_text", True)),
            "hud_show_hotkey": bool(getattr(config, "hud_show_hotkey", True)),
            "hud_show_timer": bool(getattr(config, "hud_show_timer", False)),
            "hud_show_lang": bool(getattr(config, "hud_show_lang", False)),
            "hud_glow": bool(getattr(config, "hud_glow", True)),
            "hud_show_border": bool(getattr(config, "hud_show_border", True)),
            "hud_size": getattr(config, "hud_size", "medium") or "medium",
            "hud_shape": getattr(config, "hud_shape", "pill") or "pill",
            "hud_opacity": max(40, min(100, int(getattr(config, "hud_opacity", 95) or 95))),
            "hud_animation": getattr(config, "hud_animation", "dot_scope") or "dot_scope",
            "hud_position": getattr(config, "hud_position", "bottom") or "bottom",
        }
        init_lang = resolve_ui_language(config.ui_language or "auto").upper()
        self._hud_preview_stage = HudPreviewStage(
            hotkey_label=format_hotkey(self._hotkey_value),
            theme=self._theme,
            hud_options=init_hud_opts,
            active_lang=init_lang,
        )
        lay.addWidget(self._hud_preview_stage)

        # Quick HUD preset chips strip right under the live preview stage
        self._hud_presets_wrap = QWidget()
        hp_v = QVBoxLayout(self._hud_presets_wrap)
        hp_v.setContentsMargins(2, 2, 2, 2)
        hp_v.setSpacing(6)
        hp_chips_row = QHBoxLayout()
        hp_chips_row.setContentsMargins(0, 0, 0, 0)
        hp_chips_row.setSpacing(6)
        self._hud_presets_icon_lbl = QLabel()
        self._hud_presets_icon_lbl.setFixedSize(16, 16)
        self._hud_presets_icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hp_chips_row.addWidget(self._hud_presets_icon_lbl, 0, Qt.AlignmentFlag.AlignVCenter)
        self._hud_preset_search_text = " ".join(
            [
                t("lbl_hud_presets"),
                t("hud_preview_header"),
                t("lbl_hud_size"),
                t("lbl_hud_shape"),
                t("lbl_hud_anim"),
                t("lbl_floating"),
                t("lbl_hud_pos"),
                t("color_recording"),
                "preset standard no mic wave only thin bar pro hud",
                "floating visibility position top bottom cursor screen",
                "shape size animation dot scope wave bars capsule card mini compact wide",
            ]
        ).lower()
        for pkey in HUD_PRESET_ORDER:
            plabel = t(f"hud_preset_{pkey}")
            self._hud_preset_search_text += f" {plabel.lower()}"
            chip = QPushButton(plabel)
            chip.setObjectName("PresetBtn")
            chip.setCheckable(True)
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            chip.clicked.connect(lambda checked=False, k=pkey: self.apply_hud_preset(k))
            self._hud_preset_btns[pkey] = chip
            hp_chips_row.addWidget(chip)
        hp_v.addLayout(hp_chips_row)
        lay.addWidget(self._hud_presets_wrap)

        # Hidden-but-synced combos preserve full programmatic API & test compatibility
        self._hud_shape_combo = self._new_combo(190)
        for val, label in _hud_shapes_list():
            self._hud_shape_combo.addItem(label, val)
        self._select_combo_data(self._hud_shape_combo, init_hud_opts["hud_shape"])
        self._hud_shape_combo.currentIndexChanged.connect(self._on_hud_option_changed)
        self._hud_shape_combo.hide()

        self._hud_size_combo = self._new_combo(190)
        for val, label in _hud_sizes_list():
            self._hud_size_combo.addItem(label, val)
        self._select_combo_data(self._hud_size_combo, init_hud_opts["hud_size"])
        self._hud_size_combo.currentIndexChanged.connect(self._on_hud_option_changed)
        self._hud_size_combo.hide()

        self._hud_anim_combo = self._new_combo(190)
        for val, label in _hud_animations_list():
            self._hud_anim_combo.addItem(label, val)
        self._select_combo_data(self._hud_anim_combo, init_hud_opts["hud_animation"])
        self._hud_anim_combo.currentIndexChanged.connect(self._on_hud_option_changed)
        self._hud_anim_combo.hide()

        # 2-Column Visual Constructor Grid: Left = Panel Elements, Right = Shape/Size/Style
        hud_cols_wrap = QWidget()
        hud_cols = QHBoxLayout(hud_cols_wrap)
        hud_cols.setContentsMargins(0, 0, 0, 0)
        hud_cols.setSpacing(10)

        # Left column card: Panel Elements (6 toggles)
        hud_elem_card = self._new_card()
        elem_hdr = QLabel(t("hud_col_elements"))
        elem_hdr.setObjectName("SectionLabel")
        elem_hdr.setContentsMargins(14, 10, 14, 4)
        hud_elem_card.add_row(elem_hdr)

        self._hud_show_mic_cb = self._new_toggle(bool(init_hud_opts["hud_show_mic"]))
        self._hud_show_mic_cb.toggled.connect(self._on_hud_option_changed)
        self._hud_rows.append(
            self._add_row(
                1,
                hud_elem_card,
                t("cb_hud_show_mic"),
                self._hud_show_mic_cb,
                subtitle=t("sub_hud_show_mic"),
                icon_name="mic",
                search_tags="hud show hide microphone icon badge no mic",
            )
        )

        self._hud_show_text_cb = self._new_toggle(bool(init_hud_opts["hud_show_text"]))
        self._hud_show_text_cb.toggled.connect(self._on_hud_option_changed)
        self._hud_rows.append(
            self._add_row(
                1,
                hud_elem_card,
                t("cb_hud_show_text"),
                self._hud_show_text_cb,
                subtitle=t("sub_hud_show_text"),
                icon_name="text",
                search_tags="hud show hide status text label wave only",
            )
        )

        self._hud_show_hotkey_cb = self._new_toggle(bool(init_hud_opts["hud_show_hotkey"]))
        self._hud_show_hotkey_cb.toggled.connect(self._on_hud_option_changed)
        self._hud_rows.append(
            self._add_row(
                1,
                hud_elem_card,
                t("cb_hud_show_hotkey"),
                self._hud_show_hotkey_cb,
                subtitle=t("sub_hud_show_hotkey"),
                icon_name="keyboard",
                search_tags="hud show hide hotkey shortcut hint",
            )
        )

        self._hud_show_timer_cb = self._new_toggle(bool(init_hud_opts["hud_show_timer"]))
        self._hud_show_timer_cb.toggled.connect(self._on_hud_option_changed)
        self._hud_rows.append(
            self._add_row(
                1,
                hud_elem_card,
                t("cb_hud_show_timer"),
                self._hud_show_timer_cb,
                subtitle=t("sub_hud_show_timer"),
                icon_name="clock",
                search_tags="hud show recording timer elapsed seconds clock pro hud",
            )
        )

        self._hud_show_lang_cb = self._new_toggle(bool(init_hud_opts["hud_show_lang"]))
        self._hud_show_lang_cb.toggled.connect(self._on_hud_option_changed)
        self._hud_rows.append(
            self._add_row(
                1,
                hud_elem_card,
                t("cb_hud_show_lang"),
                self._hud_show_lang_cb,
                subtitle=t("sub_hud_show_lang"),
                icon_name="globe",
                search_tags="hud show language badge chip ru en pro hud",
            )
        )

        self._hud_glow_cb = self._new_toggle(bool(init_hud_opts["hud_glow"]))
        self._hud_glow_cb.toggled.connect(self._on_hud_option_changed)
        self._hud_rows.append(
            self._add_row(
                1,
                hud_elem_card,
                t("cb_hud_glow"),
                self._hud_glow_cb,
                subtitle=t("sub_hud_glow"),
                icon_name="sparkles",
                search_tags="hud border glow halo ambient",
            )
        )

        self._hud_show_border_cb = self._new_toggle(bool(init_hud_opts["hud_show_border"]))
        self._hud_show_border_cb.toggled.connect(self._on_hud_option_changed)
        self._hud_rows.append(
            self._add_row(
                1,
                hud_elem_card,
                t("cb_hud_show_border"),
                self._hud_show_border_cb,
                subtitle=t("sub_hud_show_border"),
                icon_name="shapes",
                search_tags="hud border outline stroke frame edge обводка рамка контур",
            )
        )
        hud_cols.addWidget(hud_elem_card, 1, Qt.AlignmentFlag.AlignTop)

        # Right column card: Shape, Size, Animation, Opacity, Recording Color & Position
        hud_style_card = self._new_card()
        style_hdr = QLabel(t("hud_col_style"))
        style_hdr.setObjectName("SectionLabel")
        style_hdr.setContentsMargins(14, 10, 14, 4)
        hud_style_card.add_row(style_hdr)

        hud_style_card.add_row(
            self._make_hud_seg_group(
                "hud_size",
                [
                    ("compact", t("hud_short_compact")),
                    ("medium", t("hud_short_medium")),
                    ("wide", t("hud_short_wide")),
                ],
                self._hud_size_combo,
            )
        )
        hud_style_card.add_row(
            self._make_hud_seg_group(
                "hud_shape",
                [
                    ("pill", t("hud_short_pill")),
                    ("rounded", t("hud_short_rounded")),
                    ("bar", t("hud_short_bar")),
                ],
                self._hud_shape_combo,
            )
        )
        hud_style_card.add_row(
            self._make_hud_seg_group(
                "hud_animation",
                [
                    ("dot_scope", t("hud_short_dot_scope")),
                    ("wave", t("hud_short_wave")),
                    ("bars", t("hud_short_bars")),
                    ("none", t("hud_short_none")),
                ],
                self._hud_anim_combo,
            )
        )

        # Opacity slider
        try:
            init_opacity = max(40, min(100, int(getattr(config, "hud_opacity", 95))))
        except (TypeError, ValueError):
            init_opacity = 95
        self._hud_opacity_ctrl = SliderValueControl(
            40,
            100,
            init_opacity,
            step=5,
            suffix="%",
            slider_width=155,
        )
        self._hud_opacity_ctrl.valueChanged.connect(self._on_hud_option_changed)
        self._hud_rows.append(
            self._add_row(
                1,
                hud_style_card,
                _clean_lbl("lbl_hud_opacity"),
                self._hud_opacity_ctrl,
                icon_name="opacity",
                search_tags="hud opacity transparency alpha glass",
            )
        )

        # Quick recording color dots right inside the HUD constructor
        hud_col_wrap = QWidget()
        hc_v = QVBoxLayout(hud_col_wrap)
        hc_v.setContentsMargins(14, 8, 14, 8)
        hc_v.setSpacing(6)
        hc_lbl = QLabel(t("color_recording"))
        hc_lbl.setObjectName("RowSub")
        hc_v.addWidget(hc_lbl)
        hc_dots = QHBoxLayout()
        hc_dots.setContentsMargins(0, 0, 0, 0)
        hc_dots.setSpacing(6)
        for _key, hex_val, lbl_key in RECORDING_COLOR_PRESETS:
            hdot = ColorDotButton(hex_val, tooltip=f"{t(lbl_key)} ({hex_val})")
            hdot.clicked.connect(lambda checked=False, h=hex_val: self.set_recording_color(h))
            self._hud_rec_dots[hex_val.upper()] = hdot
            hc_dots.addWidget(hdot)
        hc_dots.addStretch(1)
        hc_v.addLayout(hc_dots)
        hud_style_card.add_row(hud_col_wrap)

        # Visibility mode & screen position combos (label-above-combo for clean full width inside half-card)
        self._floating_mode_combo = self._new_combo(255)
        self._floating_mode_combo.setMinimumWidth(140)
        self._floating_mode_combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        for val, label in _floating_modes_list():
            self._floating_mode_combo.addItem(label, val)
        cur_fmode = config.floating_mode or ("always" if config.show_floating_button else "hidden")
        self._select_combo_data(self._floating_mode_combo, cur_fmode)
        fmode_wrap = QWidget()
        fm_v = QVBoxLayout(fmode_wrap)
        fm_v.setContentsMargins(14, 8, 14, 8)
        fm_v.setSpacing(5)
        fm_lbl = QLabel(_clean_lbl("lbl_floating"))
        fm_lbl.setObjectName("RowSub")
        fm_v.addWidget(fm_lbl)
        fm_v.addWidget(self._floating_mode_combo)
        hud_style_card.add_row(fmode_wrap)

        self._hud_pos_combo = self._new_combo(255)
        self._hud_pos_combo.setMinimumWidth(140)
        self._hud_pos_combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        for val, label in _hud_positions_list():
            self._hud_pos_combo.addItem(label, val)
        self._select_combo_data(self._hud_pos_combo, init_hud_opts["hud_position"])
        self._hud_pos_combo.currentIndexChanged.connect(self._on_hud_option_changed)
        hpos_wrap = QWidget()
        hp2_v = QVBoxLayout(hpos_wrap)
        hp2_v.setContentsMargins(14, 8, 14, 10)
        hp2_v.setSpacing(5)
        hp2_lbl = QLabel(_clean_lbl("lbl_hud_pos"))
        hp2_lbl.setObjectName("RowSub")
        hp2_v.addWidget(hp2_lbl)
        hp2_v.addWidget(self._hud_pos_combo)
        hud_style_card.add_row(hpos_wrap)

        hud_cols.addWidget(hud_style_card, 1, Qt.AlignmentFlag.AlignTop)
        lay.addWidget(hud_cols_wrap)
        self._hud_constructor_cols = hud_cols_wrap
        self._sync_hud_preset_chips()
        self._sync_hud_seg_buttons()

        # === Color Theme Card ===
        lay.addWidget(self._make_section_lbl(t("sec_appearance").capitalize()))
        theme_card = self._new_card()

        # Visual 3x3 Theme Swatch Grid
        swatch_container = QWidget()
        sg_v = QVBoxLayout(swatch_container)
        sg_v.setContentsMargins(16, 12, 16, 12)
        sg_v.setSpacing(10)

        grid = QGridLayout()
        grid.setSpacing(8)
        for idx, preset_key in enumerate(THEME_PRESET_ORDER):
            short_lbl = t(f"theme_{preset_key}").split(" (")[0].strip()
            card_btn = ThemeSwatchCard(preset_key, short_lbl)
            card_btn.clicked.connect(lambda checked=False, k=preset_key: self.apply_theme_preset(k))
            self._theme_cards[preset_key] = card_btn
            grid.addWidget(card_btn, idx // 3, idx % 3)
        sg_v.addLayout(grid)
        theme_card.add_row(swatch_container)

        # Synced Preset Dropdown + Reset
        preset_box = QWidget()
        preset_row = QHBoxLayout(preset_box)
        preset_row.setContentsMargins(0, 0, 0, 0)
        preset_row.setSpacing(6)
        self._theme_combo = self._new_combo(245)
        for val, label in theme_preset_choices(t):
            self._theme_combo.addItem(label, val)
        self._select_combo_data(self._theme_combo, self._matching_base_preset())
        self._theme_combo.currentIndexChanged.connect(self._on_theme_preset_changed)
        self._reset_colors_btn = QPushButton(t("btn_reset_colors"))
        self._reset_colors_btn.setObjectName("PresetBtn")
        self._reset_colors_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._reset_colors_btn.clicked.connect(self._reset_theme_colors)
        preset_row.addWidget(self._theme_combo, 1)
        preset_row.addWidget(self._reset_colors_btn)
        self._add_row(
            1,
            theme_card,
            _clean_lbl("lbl_theme_preset"),
            preset_box,
            icon_name="palette",
            search_tags="theme dark light obsidian graphite color",
        )

        # 4 Custom Color Pills
        swatches_box = QWidget()
        swatches_row = QHBoxLayout(swatches_box)
        swatches_row.setContentsMargins(0, 0, 0, 0)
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
        self._add_row(
            1,
            theme_card,
            _clean_lbl("lbl_custom_colors"),
            swatches_box,
            icon_name="palette",
            search_tags="custom hex color accent background",
        )
        lay.addWidget(theme_card)

        # Dedicated Recording Color card (Red, Black, White, presets, custom picker, or Match theme!)
        lay.addWidget(self._make_section_lbl(t("sec_rec_color")))
        rec_card = self._new_card()

        self._rec_follow_theme_cb = self._new_toggle(self._recording_follow_theme)
        self._rec_follow_theme_cb.toggled.connect(self._on_recording_follow_toggled)
        self._add_row(
            1,
            rec_card,
            t("cb_rec_follow_theme"),
            self._rec_follow_theme_cb,
            subtitle=t("sub_rec_follow_theme"),
            icon_name="sparkles",
            search_tags="recording color match theme accent auto",
        )

        rec_palette_box = QWidget()
        rec_palette_row = QHBoxLayout(rec_palette_box)
        rec_palette_row.setContentsMargins(0, 0, 0, 0)
        rec_palette_row.setSpacing(6)
        for key, hex_val, lbl_key in RECORDING_COLOR_PRESETS:
            dot = ColorDotButton(hex_val, tooltip=f"{t(lbl_key)} ({hex_val})")
            dot.clicked.connect(lambda checked=False, h=hex_val: self.set_recording_color(h))
            self._rec_color_dots[hex_val.upper()] = dot
            rec_palette_row.addWidget(dot)

        self._rec_custom_btn = QPushButton(t("btn_rec_custom_color"))
        self._rec_custom_btn.setObjectName("PresetBtn")
        self._rec_custom_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._rec_custom_btn.clicked.connect(self._pick_recording_color)
        rec_palette_row.addSpacing(4)
        rec_palette_row.addWidget(self._rec_custom_btn)

        self._add_row(
            1,
            rec_card,
            t("lbl_rec_color_palette"),
            rec_palette_box,
            subtitle=t("sub_rec_color_palette"),
            icon_name="mic",
            search_tags="recording color red black white green blue purple amber pink custom",
        )
        lay.addWidget(rec_card)

        # Interface card (UI Language + Font Scale)
        ui_card = self._new_card()
        self._ui_lang_combo = self._new_combo(260)
        for val, label in ui_language_choices():
            self._ui_lang_combo.addItem(label, val)
        self._select_combo_data(self._ui_lang_combo, config.ui_language or "auto")
        self._ui_lang_combo.currentIndexChanged.connect(self._on_ui_language_changed)
        self._add_row(
            1,
            ui_card,
            _clean_lbl("lbl_ui_lang"),
            self._ui_lang_combo,
            icon_name="globe",
            search_tags="interface language ui locale",
        )

        scale_box = QWidget()
        scale_h = QHBoxLayout(scale_box)
        scale_h.setContentsMargins(0, 0, 0, 0)
        scale_h.setSpacing(6)
        b_dec = QPushButton("A−")
        b_dec.setObjectName("PresetBtn")
        b_dec.setCursor(Qt.CursorShape.PointingHandCursor)
        b_dec.clicked.connect(lambda: self.change_font_scale(-FONT_SCALE_STEP))
        self._scale_val_lbl = QLabel(f"{self._font_scale}%")
        self._scale_val_lbl.setObjectName("ValueBadge")
        self._scale_val_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._scale_val_lbl.setMinimumWidth(52)
        b_inc = QPushButton("A+")
        b_inc.setObjectName("PresetBtn")
        b_inc.setCursor(Qt.CursorShape.PointingHandCursor)
        b_inc.clicked.connect(lambda: self.change_font_scale(FONT_SCALE_STEP))
        scale_h.addWidget(b_dec)
        scale_h.addWidget(self._scale_val_lbl)
        scale_h.addWidget(b_inc)
        self._add_row(
            1,
            ui_card,
            t("lbl_font_scale"),
            scale_box,
            icon_name="text",
            search_tags="font scale zoom size",
        )
        lay.addWidget(ui_card)
        lay.addStretch(1)
        return page

    # --- Page 2: Sound Studio ---

    def _build_sound_page(self, config: AppConfig) -> QWidget:
        page, lay = _wrap_scroll_page()

        lay.addWidget(self._make_section_lbl(t("sec_sounds").capitalize()))
        self._sound_card = self._new_card()

        self._sounds_cb = self._new_toggle(config.sound_effects)
        self._sounds_cb.toggled.connect(self._sync_sound_controls_enabled)
        self._add_row(
            2,
            self._sound_card,
            t("cb_sounds"),
            self._sounds_cb,
            icon_name="volume",
            search_tags="sound audio beep cue effects",
        )

        self._sound_vol_ctrl = SliderValueControl(
            0,
            100,
            max(0, min(100, int(getattr(config, "sound_volume", 65)))),
            step=5,
            suffix="%",
            slider_width=170,
        )
        self._sound_vol_slider = self._sound_vol_ctrl.slider
        self._add_row(
            2,
            self._sound_card,
            _clean_lbl("lbl_sound_vol"),
            self._sound_vol_ctrl,
            icon_name="volume",
            search_tags="volume loudness",
        )

        # Sound pack selector + Preview button
        snd_box = QWidget()
        snd_row = QHBoxLayout(snd_box)
        snd_row.setContentsMargins(0, 0, 0, 0)
        snd_row.setSpacing(6)
        self._sound_theme_combo = self._new_combo(255)
        for val, label in _sound_themes_list():
            self._sound_theme_combo.addItem(label, val)
        self._select_combo_data(self._sound_theme_combo, getattr(config, "sound_theme", "thock") or "thock")
        self._sound_theme_combo.currentIndexChanged.connect(self._on_sound_theme_changed)

        self._sound_preview_btn = QPushButton(t("btn_sound_preview"))
        self._sound_preview_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._sound_preview_btn.clicked.connect(self._preview_current_sound)
        snd_row.addWidget(self._sound_theme_combo, 1)
        snd_row.addWidget(self._sound_preview_btn)
        self._add_row(
            2,
            self._sound_card,
            _clean_lbl("lbl_sound_theme"),
            snd_box,
            icon_name="wave",
            search_tags="sound pack thock chime click wood pop analog",
        )

        # Interactive Sound Pack Grid (click any chip to select AND preview instantly!)
        chips_wrap = QWidget()
        chips_grid = QGridLayout(chips_wrap)
        chips_grid.setContentsMargins(16, 12, 16, 12)
        chips_grid.setSpacing(8)
        cur_snd = getattr(config, "sound_theme", "thock") or "thock"
        for idx, snd_key in enumerate(SOUND_THEMES):
            short_name = t(f"snd_{snd_key}").split(" — ")[0].strip()
            chip = QPushButton(short_name)
            chip.setObjectName("SoundChip")
            chip.setCheckable(True)
            chip.setChecked(snd_key == cur_snd)
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.clicked.connect(lambda checked=False, k=snd_key: self._select_sound_chip(k))
            self._sound_chips[snd_key] = chip
            chips_grid.addWidget(chip, idx // 3, idx % 3)
        self._sound_card.add_row(chips_wrap)

        # Custom .wav rows (shown cleanly when "custom" pack is chosen)
        self._custom_start_edit = QLineEdit(getattr(config, "custom_start_sound", "") or "")
        self._custom_start_edit.setMinimumWidth(190)
        cs_browse = QPushButton(t("btn_browse"))
        cs_browse.setObjectName("PresetBtn")
        cs_browse.setCursor(Qt.CursorShape.PointingHandCursor)
        cs_browse.clicked.connect(lambda: self._browse_wav(self._custom_start_edit))
        cs_box = QWidget()
        cs_h = QHBoxLayout(cs_box)
        cs_h.setContentsMargins(0, 0, 0, 0)
        cs_h.setSpacing(6)
        cs_h.addWidget(self._custom_start_edit, 1)
        cs_h.addWidget(cs_browse)
        self._custom_start_row = self._add_row(
            2,
            self._sound_card,
            _clean_lbl("lbl_custom_start_wav"),
            cs_box,
            icon_name="volume",
            search_tags="custom wav start sound file",
        )

        self._custom_stop_edit = QLineEdit(getattr(config, "custom_stop_sound", "") or "")
        self._custom_stop_edit.setMinimumWidth(190)
        ce_browse = QPushButton(t("btn_browse"))
        ce_browse.setObjectName("PresetBtn")
        ce_browse.setCursor(Qt.CursorShape.PointingHandCursor)
        ce_browse.clicked.connect(lambda: self._browse_wav(self._custom_stop_edit))
        ce_box = QWidget()
        ce_h = QHBoxLayout(ce_box)
        ce_h.setContentsMargins(0, 0, 0, 0)
        ce_h.setSpacing(6)
        ce_h.addWidget(self._custom_stop_edit, 1)
        ce_h.addWidget(ce_browse)
        self._custom_stop_row = self._add_row(
            2,
            self._sound_card,
            _clean_lbl("lbl_custom_stop_wav"),
            ce_box,
            icon_name="volume",
            search_tags="custom wav stop sound file",
        )

        self._sync_sound_controls_enabled()
        lay.addWidget(self._sound_card)
        lay.addStretch(1)
        return page

    # --- Page 3: Text Output & Replacements ---

    def _build_text_page(self, config: AppConfig) -> QWidget:
        page, lay = _wrap_scroll_page()

        lay.addWidget(self._make_section_lbl(t("sec_output")))
        out_card = self._new_card()

        self._auto_enter_cb = self._new_toggle(config.auto_enter)
        self._add_row(
            3,
            out_card,
            t("cb_auto_enter"),
            self._auto_enter_cb,
            subtitle=t("sub_auto_enter"),
            icon_name="enter",
            search_tags="enter send message auto",
        )

        self._auto_enter_apps_edit = QLineEdit(getattr(config, "auto_enter_apps", "") or "")
        self._auto_enter_apps_edit.setPlaceholderText(t("placeholder_auto_enter_apps"))
        self._auto_enter_apps_edit.setFixedWidth(250)
        self._add_row(
            3,
            out_card,
            _clean_lbl("lbl_auto_enter_apps"),
            self._auto_enter_apps_edit,
            icon_name="enter",
            search_tags="telegram discord apps auto enter",
        )

        self._trailing_space_cb = self._new_toggle(config.trailing_space)
        self._add_row(
            3,
            out_card,
            t("cb_trailing_space"),
            self._trailing_space_cb,
            icon_name="text",
            search_tags="space trailing",
        )

        self._clean_fillers_cb = self._new_toggle(bool(getattr(config, "clean_filler_words", False)))
        self._add_row(
            3,
            out_card,
            t("cb_clean_fillers"),
            self._clean_fillers_cb,
            subtitle=t("sub_clean_fillers"),
            icon_name="sparkles",
            search_tags="filler words uh um cleanup",
        )

        self._restore_clip_cb = self._new_toggle(config.restore_clipboard)
        self._add_row(
            3,
            out_card,
            t("cb_restore_clip"),
            self._restore_clip_cb,
            subtitle=t("sub_restore_clip"),
            icon_name="clipboard",
            search_tags="clipboard paste restore",
        )

        pl_box = QWidget()
        pl_row = QHBoxLayout(pl_box)
        pl_row.setContentsMargins(0, 0, 0, 0)
        pl_row.setSpacing(6)
        self._paste_last_btn = QPushButton(format_hotkey(self._paste_last_value))
        self._paste_last_btn.setObjectName("KeycapBtn")
        self._paste_last_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._paste_last_btn.setMinimumWidth(130)
        self._paste_last_btn.clicked.connect(lambda: self._toggle_hotkey_capture("paste_last"))
        clear_pl_btn = QPushButton(t("btn_clear_hk"))
        clear_pl_btn.setObjectName("PresetBtn")
        clear_pl_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        clear_pl_btn.clicked.connect(self._clear_paste_last_hotkey)
        pl_row.addWidget(self._paste_last_btn)
        pl_row.addWidget(clear_pl_btn)
        self._add_row(
            3,
            out_card,
            _clean_lbl("lbl_paste_last_hk"),
            pl_box,
            icon_name="keyboard",
            search_tags="paste last phrase hotkey ctrl alt v",
        )
        lay.addWidget(out_card)

        lay.addWidget(self._make_section_lbl(t("sec_replacements").capitalize()))
        repl_card = self._new_card()
        repl_wrap = QWidget()
        v2 = QVBoxLayout(repl_wrap)
        v2.setContentsMargins(16, 12, 16, 12)
        v2.setSpacing(8)

        self._repl_table = QTableWidget(0, 3)
        self._repl_table.setHorizontalHeaderLabels([t("col_find"), t("col_replace"), t("col_app")])
        self._repl_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self._repl_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self._repl_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        self._repl_table.setColumnWidth(2, 130)
        self._repl_table.verticalHeader().setVisible(False)
        self._repl_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._repl_table.setMinimumHeight(150)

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
        add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        add_btn.clicked.connect(lambda: self._add_replacement_row("", "", ""))
        del_btn = QPushButton(t("btn_del_rule"))
        del_btn.setObjectName("PresetBtn")
        del_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        del_btn.clicked.connect(self._remove_selected_replacement_row)
        tbtns.addWidget(add_btn)
        tbtns.addWidget(del_btn)
        tbtns.addStretch(1)
        v2.addLayout(tbtns)

        hint = QLabel(t("hint_replacements"))
        hint.setObjectName("SubtleLabel")
        hint.setWordWrap(True)
        v2.addWidget(hint)
        repl_card.add_row(repl_wrap)
        lay.addWidget(repl_card)
        lay.addStretch(1)
        return page

    # --- Page 4: Embedded Live Searchable History (Hex-style!) ---

    def _build_history_page(self, config: AppConfig, history_count: int) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(24, 14, 24, 18)
        lay.setSpacing(10)

        ret_card = self._new_card()
        self._hist_retention_combo = self._new_combo(240)
        for days, label in _history_retention_list():
            self._hist_retention_combo.addItem(label, days)
        self._select_combo_data(self._hist_retention_combo, int(getattr(config, "history_retention_days", 7)))
        self._add_row(
            4,
            ret_card,
            _clean_lbl("lbl_hist_retention"),
            self._hist_retention_combo,
            icon_name="history",
            search_tags="history retention days storage",
        )
        lay.addWidget(ret_card)

        # Embedded live history browser when store is connected
        self._hist_search = QLineEdit()
        self._hist_search.setPlaceholderText(t("hist_search_placeholder"))
        self._hist_search.setClearButtonEnabled(True)
        self._hist_search.textChanged.connect(self._refresh_embedded_history)
        lay.addWidget(self._hist_search)

        self._hist_list = QListWidget()
        self._hist_list.setObjectName("HistoryList")
        self._hist_list.setWordWrap(True)
        self._hist_list.setSpacing(2)
        self._hist_list.itemDoubleClicked.connect(self._on_hist_paste_clicked)
        self._hist_list.currentRowChanged.connect(self._sync_embedded_hist_buttons)
        lay.addWidget(self._hist_list, 1)

        self._hist_empty_lbl = QLabel(t("hist_empty"))
        self._hist_empty_lbl.setObjectName("SubtleLabel")
        self._hist_empty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self._hist_empty_lbl)

        hbar = QHBoxLayout()
        hbar.setSpacing(8)
        self._hist_count_lbl = QLabel(t("lbl_hist_count", n=history_count))
        self._hist_count_lbl.setObjectName("SubtleLabel")
        hbar.addWidget(self._hist_count_lbl)
        hbar.addStretch(1)

        self._hist_clear_btn = QPushButton(t("hist_btn_clear"))
        self._hist_clear_btn.setObjectName("PresetBtn")
        self._hist_clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._hist_clear_btn.clicked.connect(self._on_hist_clear_clicked)
        self._hist_del_btn = QPushButton(t("hist_btn_delete"))
        self._hist_del_btn.setObjectName("PresetBtn")
        self._hist_del_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._hist_del_btn.clicked.connect(self._on_hist_delete_clicked)
        self._hist_copy_btn = QPushButton(t("hist_btn_copy"))
        self._hist_copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._hist_copy_btn.clicked.connect(self._on_hist_copy_clicked)
        self._hist_paste_btn = QPushButton(t("hist_btn_paste"))
        self._hist_paste_btn.setObjectName("PrimaryBtn")
        self._hist_paste_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._hist_paste_btn.clicked.connect(self._on_hist_paste_clicked)

        hbar.addWidget(self._hist_clear_btn)
        hbar.addWidget(self._hist_del_btn)
        hbar.addWidget(self._hist_copy_btn)
        hbar.addWidget(self._hist_paste_btn)
        lay.addLayout(hbar)

        self._refresh_embedded_history()
        return page

    # --- Page 5: System, Engine & Maintenance ---

    def _build_system_page(self, config: AppConfig) -> QWidget:
        page, lay = _wrap_scroll_page()

        # AI Engine card
        lay.addWidget(self._make_section_lbl(t("tab_speech")))
        eng_card = self._new_card()

        self._device_combo = self._new_combo(330)
        for val, label in _devices_list():
            self._device_combo.addItem(label, val)
        self._select_combo_data(self._device_combo, config.device)
        self._add_row(
            5,
            eng_card,
            _clean_lbl("lbl_device"),
            self._device_combo,
            icon_name="cpu",
            search_tags="gpu cuda vulkan cpu nvidia amd intel device",
        )

        self._idle_unload_combo = self._new_combo(330)
        for mins, label in _idle_unload_list():
            self._idle_unload_combo.addItem(label, mins)
        self._select_combo_data(self._idle_unload_combo, config.idle_unload_minutes)
        self._add_row(
            5,
            eng_card,
            _clean_lbl("lbl_idle_unload"),
            self._idle_unload_combo,
            icon_name="cpu",
            search_tags="vram memory unload sleep idle",
        )

        self._prompt_edit = QLineEdit(config.initial_prompt)
        self._prompt_edit.setPlaceholderText(t("placeholder_prompt"))
        self._prompt_edit.setFixedWidth(280)
        self._add_row(
            5,
            eng_card,
            _clean_lbl("lbl_prompt"),
            self._prompt_edit,
            icon_name="text",
            search_tags="vocabulary prompt names terms dictionary",
        )
        lay.addWidget(eng_card)

        # Recording Buffer card (clean sliders instead of invisible-arrow QSpinBox!)
        lay.addWidget(self._make_section_lbl(t("sec_buffer")))
        buf_card = self._new_card()

        self._keep_mic_warm_cb = self._new_toggle(bool(getattr(config, "keep_mic_warm", True)))
        self._add_row(
            5,
            buf_card,
            t("cb_keep_mic_warm"),
            self._keep_mic_warm_cb,
            subtitle=t("sub_keep_warm"),
            icon_name="mic",
            search_tags="warm microphone ring buffer first syllable",
        )

        self._preroll_ctrl = SliderValueControl(
            0,
            1000,
            int(getattr(config, "audio_preroll_ms", 450)),
            step=50,
            suffix=" ms",
            slider_width=155,
        )
        self._add_row(
            5,
            buf_card,
            _clean_lbl("lbl_preroll"),
            self._preroll_ctrl,
            subtitle=t("sub_preroll"),
            icon_name="wave",
            search_tags="preroll buffer ms",
        )

        self._tail_ctrl = SliderValueControl(
            0,
            500,
            int(getattr(config, "audio_tail_ms", 200)),
            step=50,
            suffix=" ms",
            slider_width=155,
        )
        self._add_row(
            5,
            buf_card,
            _clean_lbl("lbl_tail"),
            self._tail_ctrl,
            subtitle=t("sub_tail"),
            icon_name="wave",
            search_tags="tail release ms",
        )
        lay.addWidget(buf_card)

        # Windows & Maintenance card
        lay.addWidget(self._make_section_lbl(t("sec_maintenance")))
        sys_card = self._new_card()

        self._autostart_cb = self._new_toggle(is_autostart_enabled())
        self._add_row(
            5,
            sys_card,
            t("cb_autostart"),
            self._autostart_cb,
            subtitle=t("sub_autostart"),
            icon_name="monitor",
            search_tags="windows startup autostart login",
        )

        self._updates_cb = self._new_toggle(config.auto_check_updates)
        self._add_row(
            5,
            sys_card,
            t("cb_updates"),
            self._updates_cb,
            subtitle=t("sub_updates"),
            icon_name="update",
            search_tags="updates github auto check",
        )

        update_btn = QPushButton(t("btn_check_now"))
        update_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        update_btn.clicked.connect(self.check_updates_requested.emit)
        self._add_row(
            5,
            sys_card,
            t("lbl_updates_row"),
            update_btn,
            subtitle=f"{APP_NAME} v{APP_VERSION}",
            icon_name="update",
            search_tags="check update version github",
        )

        uninstall_btn = QPushButton(t("btn_uninstall"))
        uninstall_btn.setObjectName("DangerBtn")
        uninstall_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        uninstall_btn.clicked.connect(self._on_uninstall_clicked)
        self._add_row(
            5,
            sys_card,
            t("lbl_uninstall_row"),
            uninstall_btn,
            subtitle=t("sub_uninstall_row"),
            icon_name="trash",
            search_tags="uninstall remove delete app",
        )
        lay.addWidget(sys_card)
        lay.addStretch(1)
        return page

    # --- Navigation, Status Banner & Search ---

    def _on_nav_changed(self, idx: int) -> None:
        if 0 <= idx < len(self._TAB_META):
            self._pages.setCurrentIndex(idx)
            self._page_title_lbl.setText(t(self._TAB_META[idx][1]))
            self._refresh_nav_icons()
            if idx == 4:
                self._refresh_embedded_history()

    def _focus_search(self) -> None:
        self._search_edit.setFocus()
        self._search_edit.selectAll()

    def _on_search_changed(self, query: str) -> None:
        q = (query or "").strip().lower()
        first_matching_tab: Optional[int] = None
        for tab_idx, rows in self._page_rows.items():
            tab_has_match = False
            for r in rows:
                matched = r.matches_query(q)
                # Keep custom WAV rows hidden unless custom sound pack is active
                if r in (getattr(self, "_custom_start_row", None), getattr(self, "_custom_stop_row", None)):
                    matched = matched and (self._sound_theme_combo.currentData() == "custom")
                r.setVisible(matched)
                if matched:
                    tab_has_match = True
            if q and tab_has_match and first_matching_tab is None:
                first_matching_tab = tab_idx
        if hasattr(self, "_hud_presets_wrap"):
            any_hud_row = any(not r.isHidden() for r in self._hud_rows)
            preset_hit = (not q) or (q in getattr(self, "_hud_preset_search_text", ""))
            show_hud_studio = any_hud_row or preset_hit
            self._hud_presets_wrap.setVisible(show_hud_studio)
            if hasattr(self, "_hud_preview_stage"):
                self._hud_preview_stage.setVisible(show_hud_studio)
            if hasattr(self, "_hud_constructor_cols"):
                self._hud_constructor_cols.setVisible(show_hud_studio)
            if q and preset_hit and first_matching_tab is None:
                first_matching_tab = 1
        for card in self._all_cards:
            card.sync_dividers()
        if q and first_matching_tab is not None and self._nav.currentRow() != first_matching_tab:
            self._nav.setCurrentRow(first_matching_tab)

    def _update_status_banner(self) -> None:
        hk = format_hotkey(self._hotkey_value)
        if hasattr(self, "_hud_preview_stage"):
            self._hud_preview_stage.set_hotkey_label(hk)
        mode = self._mode_combo.currentData() or "hybrid"
        if mode == "toggle":
            self._status_sub_lbl.setText(t("status_card_sub_toggle", hk=hk))
        elif mode == "hold":
            self._status_sub_lbl.setText(t("status_card_sub", hk=hk))
        else:
            self._status_sub_lbl.setText(t("status_card_sub_hybrid", hk=hk))

    # --- Embedded History ---

    def _selected_hist_entry(self) -> Optional[HistoryEntry]:
        item = self._hist_list.currentItem()
        if item is None:
            return None
        return item.data(Qt.ItemDataRole.UserRole)

    def _sync_embedded_hist_buttons(self) -> None:
        has_sel = self._selected_hist_entry() is not None
        self._hist_copy_btn.setEnabled(has_sel)
        self._hist_paste_btn.setEnabled(has_sel)
        self._hist_del_btn.setEnabled(has_sel)
        self._hist_clear_btn.setEnabled(self._hist_list.count() > 0)

    def _refresh_embedded_history(self) -> None:
        if self._history_store is None:
            self._hist_list.clear()
            self._hist_list.setVisible(False)
            self._hist_empty_lbl.setVisible(True)
            self._sync_embedded_hist_buttons()
            return
        entries = self._history_store.search(self._hist_search.text())
        self._hist_list.clear()
        self._hist_count_lbl.setText(t("lbl_hist_count", n=len(entries)))
        for entry in entries:
            ts = datetime.datetime.fromtimestamp(entry.timestamp).strftime("%d.%m %H:%M") if entry.timestamp else ""
            meta = "  •  ".join(p for p in (ts, entry.app_name, entry.language.upper() if entry.language else "") if p)
            display = f"{entry.text}\n{meta}" if meta else entry.text
            item = QListWidgetItem(display)
            item.setData(Qt.ItemDataRole.UserRole, entry)
            self._hist_list.addItem(item)
        is_empty = self._hist_list.count() == 0
        self._hist_empty_lbl.setVisible(is_empty)
        self._hist_list.setVisible(not is_empty)
        if not is_empty:
            self._hist_list.setCurrentRow(0)
        self._sync_embedded_hist_buttons()

    def _on_hist_copy_clicked(self) -> None:
        entry = self._selected_hist_entry()
        if entry is None:
            return
        set_clipboard_text(entry.text)
        self._hist_copy_btn.setText(f"✓ {t('hist_copied')}")
        QTimer.singleShot(1400, lambda: self._hist_copy_btn.setText(t("hist_btn_copy")))

    def _on_hist_paste_clicked(self) -> None:
        entry = self._selected_hist_entry()
        if entry is None:
            return
        self.hide()
        self.paste_history_requested.emit(entry.text)

    def _on_hist_delete_clicked(self) -> None:
        entry = self._selected_hist_entry()
        if entry is None or self._history_store is None:
            return
        self._history_store.delete(entry.id)
        self.history_changed.emit()
        self._refresh_embedded_history()

    def _on_hist_clear_clicked(self) -> None:
        if self._history_store is None:
            return
        ans = QMessageBox.question(
            self,
            t("hist_title", app=APP_NAME),
            t("hist_clear_confirm"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if ans == QMessageBox.StandardButton.Yes:
            self._history_store.clear()
            self.history_changed.emit()
            self._refresh_embedded_history()

    # --- Geometry, Font Scale & Live Theme ---

    def _apply_initial_geometry(self) -> None:
        s = self._font_scale / 100.0
        default_w = int(round(920 * s))
        default_h = int(round(695 * s))
        w = int(self._config.settings_width) if self._config.settings_width else default_w
        h = int(self._config.settings_height) if self._config.settings_height else default_h
        w = max(w, int(round(880 * s)))
        h = max(h, int(round(675 * s)))
        # Keep default height sane if an older session saved an overly tall window
        if h > int(round(800 * s)):
            h = default_h

        screen = QApplication.primaryScreen()
        if screen:
            geo = screen.availableGeometry()
            w = min(max(680, w), int(geo.width() * 0.90))
            h = min(max(480, h), int(geo.height() * 0.88))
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

    def _refresh_nav_icons(self) -> None:
        cur = self._nav.currentRow()
        th = self._theme
        for idx, (icon_name, _) in enumerate(self._TAB_META):
            item = self._nav.item(idx)
            if item is not None:
                col = th.accent if idx == cur else th.text_subtle
                item.setIcon(make_line_icon(icon_name, col, 16))

    def _refresh_themed_widgets(self) -> None:
        th = self._theme
        self.setWindowIcon(make_app_icon(th.accent, th.accent_fg))
        self.set_chrome_theme(th)
        self._brand_icon_lbl.setPixmap(make_app_pixmap(22, accent_hex=th.accent, fg_hex=th.accent_fg))
        self._min_btn.setIcon(make_line_icon("minimize", th.text_muted, 14))
        self._close_btn.setIcon(make_line_icon("close", th.text_muted, 14))
        self._refresh_mic_btn.setIcon(make_line_icon("refresh", th.text_muted, 15))
        if hasattr(self, "_model_dl_btn"):
            self._model_dl_btn.setIcon(make_line_icon("download", th.accent, 14))
            self._model_del_btn.setIcon(make_line_icon("trash", th.text_muted, 14))
            self._refresh_all_model_items(requery=False)
            self._refresh_model_download_status(requery_selected=False)
        if hasattr(self, "_hud_presets_icon_lbl"):
            self._hud_presets_icon_lbl.setPixmap(make_line_pixmap("sparkles", th.text_subtle, size=16))
        if hasattr(self, "_hud_preview_stage"):
            self._hud_preview_stage.apply_theme(th)
        self._refresh_nav_icons()

        for sw in self._all_toggles:
            sw.apply_theme(th, self._font_scale)
        for cb in self._all_combos:
            cb.apply_theme(th)
        for card in self._all_cards:
            card.apply_theme(th)
        matched_base = self._matching_base_preset()
        for key, swatch in self._theme_cards.items():
            swatch.set_selected(key == matched_base, th)
        self._refresh_recording_color_dots()
        self._refresh_color_buttons()

    def _apply_font_scale(self, *, adjust_window: bool = False, old_scale: int = 100) -> None:
        s = self._font_scale / 100.0
        w_scale = min(1.22, max(0.85, s))
        self.setStyleSheet(build_dark_style(self._font_scale, theme=self._theme))
        self._sidebar.setFixedWidth(max(186, int(round(212 * s))))
        for cb in self._all_combos:
            base_w = getattr(cb, "_base_width", 300)
            cb.setFixedWidth(int(round(base_w * w_scale)))
        if hasattr(self, "_model_box") and hasattr(self, "_model_combo"):
            self._model_box.setFixedWidth(self._model_combo.width())
            icon_sz = max(14, int(round(16 * min(1.25, max(0.9, s)))))
            self._model_combo.setIconSize(QSize(icon_sz, icon_sz))
            self._model_combo.view().setMinimumWidth(int(round(676 * w_scale)))
        self._refresh_themed_widgets()
        self._zoom_reset_btn.setText(f"{self._font_scale}%")
        if hasattr(self, "_scale_val_lbl"):
            self._scale_val_lbl.setText(f"{self._font_scale}%")
        self._zoom_out_btn.setEnabled(self._font_scale > MIN_FONT_SCALE)
        self._zoom_in_btn.setEnabled(self._font_scale < MAX_FONT_SCALE)

        if adjust_window and old_scale > 0:
            ratio = self._font_scale / float(old_scale)
            target_w = int(round(self.width() * ratio))
            target_h = int(round(self.height() * ratio))
            screen = QApplication.primaryScreen()
            if screen:
                geo = screen.availableGeometry()
                target_w = min(max(680, target_w), int(geo.width() * 0.90))
                target_h = min(max(480, target_h), int(geo.height() * 0.88))
            self.resize(target_w, target_h)

    def _matching_base_preset(self) -> str:
        """Return matching built-in theme preset by (accent, bg, text) even when recording color is customized."""
        cur = (
            self._theme_colors["accent"].upper(),
            self._theme_colors["bg"].upper(),
            self._theme_colors["text"].upper(),
        )
        for key in THEME_PRESET_ORDER:
            p = THEME_PRESETS[key]
            if cur == (p["accent"].upper(), p["bg"].upper(), p["text"].upper()):
                return key
        return "custom"

    def _refresh_recording_color_dots(self) -> None:
        if not hasattr(self, "_rec_color_dots"):
            return
        cur_rec = self._theme.recording.upper()
        follow = self._recording_follow_theme
        matched_dot = False
        for hex_val, dot in self._rec_color_dots.items():
            is_sel = (not follow) and (hex_val == cur_rec)
            dot.set_selected(is_sel, self._theme)
            if is_sel:
                matched_dot = True
        for hex_val, dot in getattr(self, "_hud_rec_dots", {}).items():
            dot.set_selected((not follow) and (hex_val == cur_rec), self._theme)
        if hasattr(self, "_rec_custom_btn"):
            if not follow and not matched_dot:
                fg = contrast_text(cur_rec)
                self._rec_custom_btn.setStyleSheet(
                    f"QPushButton {{ background-color: {cur_rec}; color: {fg}; "
                    f"border: 1.5px solid {self._theme.accent}; border-radius: 7px; "
                    f"padding: 4px 10px; font-weight: 600; }}"
                )
            else:
                self._rec_custom_btn.setStyleSheet("")

    def _refresh_color_buttons(self) -> None:
        s = self._font_scale / 100.0
        pt = round(8.2 * s, 1)
        pad_v = max(4, int(round(5 * s)))
        pad_h = max(7, int(round(9 * s)))
        border = self._theme.border_strong
        for key, btn in self._color_btns.items():
            hex_col = self._theme.recording if (key == "recording" and self._recording_follow_theme) else self._theme_colors[key]
            fg_col = contrast_text(hex_col)
            btn.setToolTip(hex_col)
            btn.setStyleSheet(
                f"QPushButton {{ background-color: {hex_col}; color: {fg_col}; "
                f"border: 1px solid {border}; border-radius: 7px; "
                f"padding: {pad_v}px {pad_h}px; font-size: {pt}pt; font-weight: 600; }}"
                f"QPushButton:hover {{ border: 2px solid {self._theme.accent}; }}"
            )

    def _apply_live_theme(self, *, emit_preview: bool = True, preview_recording: bool = False) -> None:
        self._theme = resolve_theme(
            self._theme_preset,
            accent=self._theme_colors["accent"],
            bg=self._theme_colors["bg"],
            text=self._theme_colors["text"],
            recording=self._theme_colors["recording"],
            recording_follow_theme=self._recording_follow_theme,
        )
        self.setStyleSheet(build_dark_style(self._font_scale, theme=self._theme))
        self._refresh_themed_widgets()
        if emit_preview:
            if preview_recording:
                self.recording_preview_changed.emit(self._theme)
            else:
                self.theme_preview_changed.emit(self._theme)

    def apply_theme_preset(self, preset_key: str) -> None:
        if preset_key not in THEME_PRESETS:
            return
        self._theme_preset = preset_key
        preset = THEME_PRESETS[preset_key]
        for k in ("accent", "bg", "text"):
            self._theme_colors[k] = preset[k].upper()
        if not self._recording_follow_theme and not self._recording_custom_explicit:
            self._theme_colors["recording"] = preset["recording"].upper()
        was_blocked = self._theme_combo.blockSignals(True)
        try:
            self._select_combo_data(self._theme_combo, preset_key)
        finally:
            self._theme_combo.blockSignals(was_blocked)
        self._apply_live_theme(emit_preview=True, preview_recording=False)

    def set_recording_follow_theme(self, follow: bool) -> None:
        self._recording_follow_theme = bool(follow)
        if follow:
            self._recording_custom_explicit = False
        if hasattr(self, "_rec_follow_theme_cb"):
            was_blocked = self._rec_follow_theme_cb.blockSignals(True)
            try:
                self._rec_follow_theme_cb.setChecked(self._recording_follow_theme)
            finally:
                self._rec_follow_theme_cb.blockSignals(was_blocked)
        self._apply_live_theme(emit_preview=True, preview_recording=True)

    def _on_recording_follow_toggled(self, checked: bool) -> None:
        self.set_recording_follow_theme(checked)

    def set_recording_color(self, hex_color: str) -> None:
        self._recording_follow_theme = False
        self._recording_custom_explicit = True
        if hasattr(self, "_rec_follow_theme_cb"):
            was_blocked = self._rec_follow_theme_cb.blockSignals(True)
            try:
                self._rec_follow_theme_cb.setChecked(False)
            finally:
                self._rec_follow_theme_cb.blockSignals(was_blocked)
        self._theme_colors["recording"] = normalize_hex(hex_color, self._theme_colors["recording"])
        self._theme_preset = detect_matching_preset(
            self._theme_colors["accent"],
            self._theme_colors["bg"],
            self._theme_colors["text"],
            self._theme_colors["recording"],
        )
        was_blocked = self._theme_combo.blockSignals(True)
        try:
            self._select_combo_data(self._theme_combo, self._matching_base_preset())
        finally:
            self._theme_combo.blockSignals(was_blocked)
        self._apply_live_theme(emit_preview=True, preview_recording=True)

    def _pick_recording_color(self) -> None:
        initial = QColor(self._theme.recording)
        chosen = QColorDialog.getColor(initial, self, t("dlg_pick_color", name=t("color_recording")))
        if chosen.isValid():
            self.set_recording_color(chosen.name().upper())

    def set_custom_color(self, key: str, hex_color: str) -> None:
        if key not in self._theme_colors:
            return
        if key == "recording":
            self.set_recording_color(hex_color)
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
        self._apply_live_theme(emit_preview=True, preview_recording=False)

    def _on_theme_preset_changed(self) -> None:
        key = self._theme_combo.currentData() or DEFAULT_THEME_PRESET
        if key in THEME_PRESETS:
            self.apply_theme_preset(key)

    def _pick_custom_color(self, key: str, display_name: str) -> None:
        initial = QColor(self._theme.recording if key == "recording" else self._theme_colors[key])
        chosen = QColorDialog.getColor(initial, self, t("dlg_pick_color", name=display_name))
        if chosen.isValid():
            self.set_custom_color(key, chosen.name().upper())

    def _reset_theme_colors(self) -> None:
        self._recording_follow_theme = False
        self._recording_custom_explicit = False
        if hasattr(self, "_rec_follow_theme_cb"):
            was_blocked = self._rec_follow_theme_cb.blockSignals(True)
            try:
                self._rec_follow_theme_cb.setChecked(False)
            finally:
                self._rec_follow_theme_cb.blockSignals(was_blocked)
        self._theme_colors["recording"] = THEME_PRESETS[DEFAULT_THEME_PRESET]["recording"].upper()
        self.apply_theme_preset(DEFAULT_THEME_PRESET)

    # --- Live Floating HUD Customization & Quick Presets ---

    def current_hud_options(self) -> dict[str, object]:
        return {
            "hud_show_mic": bool(self._hud_show_mic_cb.isChecked()),
            "hud_show_text": bool(self._hud_show_text_cb.isChecked()),
            "hud_show_hotkey": bool(self._hud_show_hotkey_cb.isChecked()),
            "hud_show_timer": bool(self._hud_show_timer_cb.isChecked()),
            "hud_show_lang": bool(self._hud_show_lang_cb.isChecked()),
            "hud_glow": bool(self._hud_glow_cb.isChecked()),
            "hud_show_border": bool(self._hud_show_border_cb.isChecked()),
            "hud_size": self._hud_size_combo.currentData() or "medium",
            "hud_shape": self._hud_shape_combo.currentData() or "pill",
            "hud_opacity": max(40, min(100, int(self._hud_opacity_ctrl.value()))),
            "hud_animation": self._hud_anim_combo.currentData() or "dot_scope",
            "hud_position": self._hud_pos_combo.currentData() or "bottom",
        }

    def _matching_hud_preset(self) -> Optional[str]:
        opts = self.current_hud_options()
        for key in HUD_PRESET_ORDER:
            preset = HUD_PRESETS[key]
            if all(opts.get(k) == v for k, v in preset.items()):
                return key
        return None

    def _sync_hud_preset_chips(self) -> None:
        if not self._hud_preset_btns:
            return
        matched = self._matching_hud_preset()
        for key, btn in self._hud_preset_btns.items():
            was_blocked = btn.blockSignals(True)
            try:
                btn.setChecked(key == matched)
            finally:
                btn.blockSignals(was_blocked)

    def _sync_hud_seg_buttons(self) -> None:
        opts = self.current_hud_options()
        for opt_key, mapping in self._hud_seg_btns.items():
            cur_val = opts.get(opt_key)
            for val, btn in mapping.items():
                was_blocked = btn.blockSignals(True)
                try:
                    btn.setChecked(val == cur_val)
                finally:
                    btn.blockSignals(was_blocked)

    def _sync_hud_preview_stage(self) -> None:
        if hasattr(self, "_hud_preview_stage"):
            self._hud_preview_stage.apply_hud_options(self.current_hud_options())

    def apply_hud_preset(self, preset_key: str) -> None:
        preset = HUD_PRESETS.get(preset_key)
        if not preset:
            return
        self._suppress_hud_preview = True
        try:
            self._hud_show_mic_cb.setChecked(bool(preset["hud_show_mic"]))
            self._hud_show_text_cb.setChecked(bool(preset["hud_show_text"]))
            self._hud_show_hotkey_cb.setChecked(bool(preset["hud_show_hotkey"]))
            self._hud_show_timer_cb.setChecked(bool(preset["hud_show_timer"]))
            self._hud_show_lang_cb.setChecked(bool(preset["hud_show_lang"]))
            self._hud_glow_cb.setChecked(bool(preset["hud_glow"]))
            self._hud_show_border_cb.setChecked(bool(preset.get("hud_show_border", True)))
            self._select_combo_data(self._hud_size_combo, str(preset["hud_size"]))
            self._select_combo_data(self._hud_shape_combo, str(preset["hud_shape"]))
            self._select_combo_data(self._hud_anim_combo, str(preset["hud_animation"]))
            self._hud_opacity_ctrl.setValue(int(preset["hud_opacity"]))
        finally:
            self._suppress_hud_preview = False
        self._sync_hud_preset_chips()
        self._sync_hud_seg_buttons()
        self._sync_hud_preview_stage()
        self.hud_preview_changed.emit(self.current_hud_options())

    def _on_hud_option_changed(self, *_args) -> None:
        if self._suppress_hud_preview:
            return
        self._sync_hud_preset_chips()
        self._sync_hud_seg_buttons()
        self._sync_hud_preview_stage()
        self.hud_preview_changed.emit(self.current_hud_options())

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

    def _model_status_icons(self) -> tuple[QIcon, QIcon, QIcon]:
        th = self._theme
        s = self._font_scale / 100.0
        icon_sz = max(14, int(round(16 * min(1.25, max(0.9, s)))))
        ok_col = "#059669" if th.is_light else "#34D399"
        return (
            make_line_icon("check_circle", ok_col, icon_sz),
            make_line_icon("download", th.text_subtle, icon_sz),
            make_line_icon("download", th.accent, icon_sz),
        )

    def _apply_model_item_visual(
        self,
        idx: int,
        *,
        icons: Optional[tuple[QIcon, QIcon, QIcon]] = None,
    ) -> None:
        if idx < 0 or idx >= self._model_combo.count():
            return
        model_key = self._model_combo.itemData(idx) or ""
        base_label = str(
            self._model_combo.itemData(idx, _MODEL_ROLE_BASE_LABEL) or self._model_combo.itemText(idx)
        )
        is_dl, size_bytes = self._model_status_cache.get(model_key, (False, 0))
        is_active = bool(model_key and self._downloading_model == model_key)
        dl_icon, not_dl_icon, active_icon = icons or self._model_status_icons()

        self._model_combo.setItemData(idx, is_dl, _MODEL_ROLE_DOWNLOADED)
        self._model_combo.setItemData(idx, size_bytes, _MODEL_ROLE_SIZE_BYTES)
        self._model_combo.setItemData(idx, is_active, _MODEL_ROLE_DOWNLOADING)
        self._model_combo.setItemData(idx, self._downloading_pct if is_active else 0, _MODEL_ROLE_DL_PCT)

        if is_active:
            self._model_combo.setItemIcon(idx, active_icon)
            self._model_combo.setItemText(idx, f"{base_label}  [{t('float_downloading', pct=self._downloading_pct)}]")
            self._model_combo.setItemData(
                idx,
                f"{base_label}\n{t('float_downloading', pct=self._downloading_pct)}",
                Qt.ItemDataRole.ToolTipRole,
            )
        elif is_dl:
            size_txt = (
                format_size(size_bytes)
                if size_bytes > 0
                else format_size(get_model_approx_size_mb(model_key) * 1024 * 1024)
            )
            self._model_combo.setItemIcon(idx, dl_icon)
            self._model_combo.setItemText(idx, f"{base_label}  [{t('model_tag_downloaded')}]")
            self._model_combo.setItemData(
                idx,
                f"{base_label}\n✓ {t('model_status_installed', size=size_txt)}",
                Qt.ItemDataRole.ToolTipRole,
            )
        else:
            approx_txt = format_size(get_model_approx_size_mb(model_key) * 1024 * 1024)
            self._model_combo.setItemIcon(idx, not_dl_icon)
            self._model_combo.setItemText(idx, base_label)
            self._model_combo.setItemData(
                idx,
                f"{base_label}\n{t('model_status_not_downloaded', size=approx_txt)}",
                Qt.ItemDataRole.ToolTipRole,
            )

    def _update_model_summary_label(self) -> None:
        row = getattr(self, "_model_row", None)
        sub_lbl = getattr(row, "_sub_lbl", None) if row is not None else None
        if sub_lbl is None:
            return
        total = self._model_combo.count()
        dl_count = sum(
            1
            for i in range(total)
            if self._model_status_cache.get(self._model_combo.itemData(i) or "", (False, 0))[0]
        )
        sub_lbl.setText(t("model_downloaded_summary", n=dl_count, total=total))

    def _refresh_all_model_items(self, *, requery: bool = False) -> None:
        if not hasattr(self, "_model_combo"):
            return
        icons = self._model_status_icons()
        was_blocked = self._model_combo.blockSignals(True)
        try:
            for i in range(self._model_combo.count()):
                key = self._model_combo.itemData(i) or ""
                if requery and key:
                    self._model_status_cache[key] = get_model_download_status(key)
                self._apply_model_item_visual(i, icons=icons)
        finally:
            self._model_combo.blockSignals(was_blocked)
        self._update_model_summary_label()
        view = self._model_combo.view()
        if view is not None and view.viewport() is not None:
            view.viewport().update()
        self._model_combo.update()

    def _find_model_combo_index(self, model_key: str) -> int:
        for i in range(self._model_combo.count()):
            if self._model_combo.itemData(i) == model_key:
                return i
        return -1

    def _populate_models(
        self,
        *,
        selected_model: Optional[str] = None,
        preserve_selected: bool = False,
    ) -> None:
        ui_lang = self._ui_lang_combo.currentData() or "auto"
        speech_lang = self._lang_combo.currentData() or ""
        prio_lang = self._prio_lang_combo.currentData() or "auto"
        raw_target = (
            selected_model
            if selected_model is not None
            else (self._model_combo.currentData() or self._config.model_size)
        )
        target = str(raw_target or "").strip()
        include_model = target if (preserve_selected and target) else None
        icons = self._model_status_icons()

        was_blocked = self._model_combo.blockSignals(True)
        try:
            self._model_combo.clear()
            for val, label in _models_list(
                ui_lang=ui_lang,
                speech_lang=speech_lang,
                priority_lang=prio_lang,
                include_model=include_model,
            ):
                self._model_status_cache[val] = get_model_download_status(val)
                idx = self._model_combo.count()
                self._model_combo.addItem(label, val)
                self._model_combo.setItemData(idx, label, _MODEL_ROLE_BASE_LABEL)
                self._apply_model_item_visual(idx, icons=icons)
            if target and not self._select_combo_data(self._model_combo, target):
                if preserve_selected:
                    # Never silently drop a user's previously saved or custom model_size on open/save
                    self._model_status_cache[target] = get_model_download_status(target)
                    idx = self._model_combo.count()
                    self._model_combo.addItem(target, target)
                    self._model_combo.setItemData(idx, target, _MODEL_ROLE_BASE_LABEL)
                    self._apply_model_item_visual(idx, icons=icons)
                    self._model_combo.setCurrentIndex(idx)
                else:
                    self._select_combo_data(self._model_combo, "large-v3-turbo-int8")
            elif not target:
                self._select_combo_data(self._model_combo, "large-v3-turbo-int8")
        finally:
            self._model_combo.blockSignals(was_blocked)
        self._update_model_summary_label()
        self._refresh_model_download_status(requery_selected=False)

    def _on_model_selection_changed(self) -> None:
        self._refresh_model_download_status(requery_selected=True)

    def _refresh_model_download_status(self, *, requery_selected: bool = True) -> None:
        if not hasattr(self, "_model_status_lbl"):
            return
        model_key = self._model_combo.currentData() or ""
        if not model_key:
            self._model_status_lbl.setStyleSheet("")
            self._model_status_lbl.setText("")
            self._model_dl_btn.hide()
            self._model_del_btn.hide()
            self._model_dl_bar.hide()
            return

        th = self._theme
        s = self._font_scale / 100.0
        sub_pt = round(8.2 * s, 1)

        if self._downloading_model == model_key:
            det_suffix = f"  •  {self._downloading_detail}" if self._downloading_detail else ""
            self._model_act_row.setStretch(0, 1)
            self._model_act_row.setStretch(1, 0)
            self._model_status_lbl.setWordWrap(True)
            self._model_status_lbl.setStyleSheet(
                f"color: {th.accent}; font-size: {sub_pt}pt; font-weight: 600;"
            )
            self._model_status_lbl.setText(
                t("model_status_downloading", pct=self._downloading_pct, detail=det_suffix)
            )
            self._model_dl_btn.hide()
            self._model_del_btn.hide()
            if self._downloading_indeterminate:
                self._model_dl_bar.setRange(0, 0)
            else:
                if self._model_dl_bar.maximum() == 0:
                    self._model_dl_bar.setRange(0, 100)
                self._model_dl_bar.setValue(self._downloading_pct)
            self._model_dl_bar.show()
            return

        self._model_dl_bar.hide()
        if requery_selected or model_key not in self._model_status_cache:
            self._model_status_cache[model_key] = get_model_download_status(model_key)
            cur_idx = self._model_combo.currentIndex()
            if cur_idx >= 0:
                was_blocked = self._model_combo.blockSignals(True)
                try:
                    self._apply_model_item_visual(cur_idx)
                finally:
                    self._model_combo.blockSignals(was_blocked)
                self._update_model_summary_label()

        is_dl, size_bytes = self._model_status_cache.get(model_key, (False, 0))
        if is_dl:
            size_txt = format_size(size_bytes) if size_bytes > 0 else format_size(get_model_approx_size_mb(model_key) * 1024 * 1024)
            if th.is_light:
                pill_css = (
                    f"background-color: #DCFCE7; color: #047857; border: 1px solid #86EFAC; "
                    f"border-radius: 7px; padding: 3px 9px; font-size: {sub_pt}pt; font-weight: 600;"
                )
            else:
                pill_css = (
                    f"background-color: rgba(16, 185, 129, 0.16); color: #34D399; "
                    f"border: 1px solid rgba(52, 211, 153, 0.45); border-radius: 7px; "
                    f"padding: 3px 9px; font-size: {sub_pt}pt; font-weight: 600;"
                )
            self._model_act_row.setStretch(0, 0)
            self._model_act_row.setStretch(1, 1)
            self._model_status_lbl.setWordWrap(False)
            self._model_status_lbl.setStyleSheet(pill_css)
            self._model_status_lbl.setText(f"✓ {t('model_status_installed', size=size_txt)}")
            self._model_dl_btn.hide()
            self._model_del_btn.setEnabled(self._downloading_model is None)
            self._model_del_btn.show()
        else:
            err = self._model_dl_errors.get(model_key, "")
            if err:
                err_col = "#DC2626" if th.is_light else "#F87171"
                self._model_act_row.setStretch(0, 1)
                self._model_act_row.setStretch(1, 0)
                self._model_status_lbl.setWordWrap(True)
                self._model_status_lbl.setStyleSheet(f"color: {err_col}; font-size: {sub_pt}pt;")
                self._model_status_lbl.setText(t("err_model_download_failed", err=err[:90]))
            else:
                approx_txt = format_size(get_model_approx_size_mb(model_key) * 1024 * 1024)
                txt = f"↓ {t('model_status_not_downloaded', size=approx_txt)}"
                pill_css = (
                    f"background-color: {th.input_bg}; color: {th.text_muted}; "
                    f"border: 1px solid {th.border}; border-radius: 7px; "
                    f"padding: 3px 9px; font-size: {sub_pt}pt; font-weight: 500;"
                )
                self._model_status_lbl.setStyleSheet(pill_css)
                self._model_status_lbl.setText(txt)
                # Keep pill snug on one line when it fits alongside the Download button, wrap only if cramped
                btn_w = max(84, self._model_dl_btn.sizeHint().width())
                avail = max(120, self._model_combo.width() - btn_w - 12)
                need_wrap = self._model_status_lbl.sizeHint().width() > avail
                self._model_status_lbl.setWordWrap(need_wrap)
                self._model_act_row.setStretch(0, 1 if need_wrap else 0)
                self._model_act_row.setStretch(1, 0 if need_wrap else 1)
            self._model_dl_btn.setText(t("btn_download_model"))
            self._model_dl_btn.setEnabled(self._downloading_model is None)
            self._model_dl_btn.show()
            self._model_del_btn.hide()

    def _on_download_model_clicked(self) -> None:
        model_key = self._model_combo.currentData() or ""
        if not model_key or self._downloading_model is not None:
            return
        self._downloading_model = model_key
        self._downloading_pct = 0
        self._downloading_detail = ""
        self._downloading_indeterminate = False
        self._model_dl_errors.pop(model_key, None)
        self._refresh_all_model_items(requery=False)
        self._refresh_model_download_status(requery_selected=False)

        def worker() -> None:
            def _on_prog(stage: str, pct: int, detail: str) -> None:
                try:
                    self._model_dl_progress_sig.emit(model_key, stage, pct, detail)
                except RuntimeError:
                    pass

            try:
                download_model_only(model_key, on_progress=_on_prog)
                try:
                    self._model_dl_done_sig.emit(model_key)
                except RuntimeError:
                    pass
            except Exception as exc:
                try:
                    self._model_dl_error_sig.emit(model_key, str(exc))
                except RuntimeError:
                    pass

        threading.Thread(target=worker, daemon=True).start()

    def _on_model_dl_progress(self, model_key: str, _stage: str, pct: int, detail: str) -> None:
        if self._downloading_model != model_key:
            return
        pct_show = 0 if pct < 0 else max(0, min(100, int(pct)))
        pct_changed = pct_show != self._downloading_pct
        self._downloading_pct = pct_show
        self._downloading_detail = detail or ""
        self._downloading_indeterminate = pct < 0
        idx = self._find_model_combo_index(model_key)
        if idx >= 0 and (pct_changed or not self._model_combo.itemData(idx, _MODEL_ROLE_DOWNLOADING)):
            was_blocked = self._model_combo.blockSignals(True)
            try:
                self._apply_model_item_visual(idx)
            finally:
                self._model_combo.blockSignals(was_blocked)
        if (self._model_combo.currentData() or "") != model_key:
            return
        self._refresh_model_download_status(requery_selected=False)

    def _on_model_dl_done(self, model_key: str) -> None:
        if self._downloading_model == model_key:
            self._downloading_model = None
            self._downloading_pct = 0
            self._downloading_detail = ""
            self._downloading_indeterminate = False
        self._model_dl_errors.pop(model_key, None)
        if model_key:
            self._model_status_cache[model_key] = get_model_download_status(model_key)
        self._refresh_all_model_items(requery=False)
        self._refresh_model_download_status(requery_selected=True)

    def _on_model_dl_error(self, model_key: str, err: str) -> None:
        if self._downloading_model == model_key:
            self._downloading_model = None
            self._downloading_pct = 0
            self._downloading_detail = ""
            self._downloading_indeterminate = False
        self._model_dl_errors[model_key] = err
        self._refresh_all_model_items(requery=False)
        self._refresh_model_download_status(requery_selected=True)

    def _on_delete_model_clicked(self) -> None:
        model_key = self._model_combo.currentData() or ""
        if not model_key or self._downloading_model is not None:
            return
        is_dl, size_bytes = get_model_download_status(model_key)
        if not is_dl:
            self._model_status_cache[model_key] = (False, 0)
            self._refresh_all_model_items(requery=False)
            self._refresh_model_download_status(requery_selected=False)
            return
        size_txt = format_size(size_bytes) if size_bytes > 0 else format_size(get_model_approx_size_mb(model_key) * 1024 * 1024)
        ans = QMessageBox.question(
            self,
            t("settings_title", app=APP_NAME),
            t("msg_delete_model_confirm", model=model_key, size=size_txt),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if ans == QMessageBox.StandardButton.Yes:
            delete_single_model(model_key)
            self._model_status_cache[model_key] = get_model_download_status(model_key)
            self._refresh_all_model_items(requery=False)
            self._refresh_model_download_status(requery_selected=False)

    def _on_ui_language_changed(self) -> None:
        if not hasattr(self, "_model_combo") or not hasattr(self, "_lang_combo"):
            return
        self._populate_speech_languages(preserve_selected=False)
        self._sync_priority_lang_enabled()
        self._populate_models(preserve_selected=False)

    def _on_speech_language_changed(self) -> None:
        self._sync_priority_lang_enabled()
        if hasattr(self, "_model_combo"):
            self._populate_models(preserve_selected=True)

    def _on_priority_language_changed(self) -> None:
        if hasattr(self, "_model_combo"):
            self._populate_models(preserve_selected=True)

    # --- Sound Cues Controls ---

    def _sync_sound_controls_enabled(self) -> None:
        on = self._sounds_cb.isChecked()
        self._sound_theme_combo.setEnabled(on)
        self._sound_vol_ctrl.setEnabled(on)
        self._sound_preview_btn.setEnabled(on)
        cur_snd = self._sound_theme_combo.currentData() or "thock"
        for k, chip in self._sound_chips.items():
            chip.setEnabled(on)
            chip.setChecked(k == cur_snd)
        is_custom = cur_snd == "custom"
        self._custom_start_row.setVisible(is_custom)
        self._custom_stop_row.setVisible(is_custom)
        self._custom_start_row.setEnabled(on and is_custom)
        self._custom_stop_row.setEnabled(on and is_custom)
        self._sound_card.sync_dividers()

    def _select_sound_chip(self, sound_key: str) -> None:
        was_blocked = self._sound_theme_combo.blockSignals(True)
        try:
            self._select_combo_data(self._sound_theme_combo, sound_key)
        finally:
            self._sound_theme_combo.blockSignals(was_blocked)
        self._sync_sound_controls_enabled()
        if self._sounds_cb.isChecked() and sound_key != "custom":
            self._preview_current_sound()

    def _on_sound_theme_changed(self) -> None:
        self._sync_sound_controls_enabled()

    def _preview_current_sound(self) -> None:
        preview_sound_theme(
            self._sound_theme_combo.currentData() or "thock",
            self._sound_vol_ctrl.value(),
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
        self._update_status_banner()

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
        self.hotkey_capture_changed.emit(True)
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
        self._update_status_banner()

    def _stop_hotkey_capture(self) -> None:
        was_capturing = self._capturing_target is not None
        self._capturing_target = None
        for btn in (self._hotkey_btn, self._paste_last_btn):
            if btn.objectName() == "CaptureActive":
                btn.setObjectName("KeycapBtn")
                self._refresh_widget_style(btn)
        if self._capture_listener is not None:
            try:
                self._capture_listener.stop()
            except Exception:
                pass
            self._capture_listener = None
        if was_capturing:
            self.hotkey_capture_changed.emit(False)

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
        self._config.trigger_mode = self._mode_combo.currentData() or self._config.trigger_mode or "hybrid"
        self._config.paste_last_hotkey = self._paste_last_value
        self._config.floating_mode = self._floating_mode_combo.currentData() or self._config.floating_mode or "always"
        self._config.show_floating_button = self._config.floating_mode != "hidden"
        self._config.hud_animation = self._hud_anim_combo.currentData() or "dot_scope"
        self._config.hud_position = self._hud_pos_combo.currentData() or "bottom"
        self._config.hud_show_mic = self._hud_show_mic_cb.isChecked()
        self._config.hud_show_text = self._hud_show_text_cb.isChecked()
        self._config.hud_show_hotkey = self._hud_show_hotkey_cb.isChecked()
        self._config.hud_show_timer = self._hud_show_timer_cb.isChecked()
        self._config.hud_show_lang = self._hud_show_lang_cb.isChecked()
        self._config.hud_glow = self._hud_glow_cb.isChecked()
        self._config.hud_show_border = self._hud_show_border_cb.isChecked()
        self._config.hud_size = self._hud_size_combo.currentData() or "medium"
        self._config.hud_shape = self._hud_shape_combo.currentData() or "pill"
        self._config.hud_opacity = max(40, min(100, int(self._hud_opacity_ctrl.value())))
        self._config.ui_language = self._ui_lang_combo.currentData() or "auto"
        self._config.ui_font_scale = self._font_scale
        self._config.theme_preset = self._theme_preset
        self._config.theme_accent = self._theme_colors["accent"]
        self._config.theme_bg = self._theme_colors["bg"]
        self._config.theme_text = self._theme_colors["text"]
        self._config.theme_recording = self._theme_colors["recording"]
        self._config.recording_follow_theme = self._recording_follow_theme
        self._config.settings_width = int(self.width())
        self._config.settings_height = int(self.height())
        self._config.input_device = dev_idx
        self._config.input_device_name = dev_name
        self._config.keep_mic_warm = self._keep_mic_warm_cb.isChecked()
        self._config.audio_preroll_ms = int(self._preroll_ctrl.value())
        self._config.audio_tail_ms = int(self._tail_ctrl.value())
        self._config.sound_effects = self._sounds_cb.isChecked()
        self._config.sound_theme = self._sound_theme_combo.currentData() or "thock"
        self._config.sound_volume = int(self._sound_vol_ctrl.value())
        self._config.custom_start_sound = self._custom_start_edit.text().strip()
        self._config.custom_stop_sound = self._custom_stop_edit.text().strip()
        chosen_model = str(self._model_combo.currentData() or "").strip()
        if chosen_model:
            self._config.model_size = chosen_model
        elif not str(self._config.model_size or "").strip():
            self._config.model_size = "large-v3-turbo-int8"
        self._config.device = self._device_combo.currentData() or self._config.device or "auto"
        self._config.language = self._lang_combo.currentData() or self._config.language or "keyboard"
        self._config.priority_language = self._prio_lang_combo.currentData() or "auto"
        self._config.initial_prompt = self._prompt_edit.text().strip()
        self._config.idle_unload_minutes = int(self._idle_unload_combo.currentData() or 0)
        self._config.auto_enter = self._auto_enter_cb.isChecked()
        self._config.auto_enter_apps = self._auto_enter_apps_edit.text().strip()
        self._config.trailing_space = self._trailing_space_cb.isChecked()
        self._config.restore_clipboard = self._restore_clip_cb.isChecked()
        self._config.clean_filler_words = self._clean_fillers_cb.isChecked()
        self._config.word_replacements = self._collect_replacements()
        hist_ret = self._hist_retention_combo.currentData()
        self._config.history_retention_days = (
            int(hist_ret) if hist_ret is not None else int(getattr(self._config, "history_retention_days", 7))
        )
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
