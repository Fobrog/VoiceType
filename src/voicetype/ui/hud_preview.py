"""Live interactive desktop-style HUD preview stage embedded inside Settings."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from voicetype.i18n import t
from voicetype.ui.floating_button import FloatingMicButton
from voicetype.ui.theme import ThemePalette, blend_hex, resolve_theme


class HudPreviewStage(QFrame):
    """Simulated app backdrop with live state switcher and real embedded FloatingMicButton."""

    preview_state_changed = Signal(str)

    _STATES: tuple[tuple[str, str], ...] = (
        ("idle", "hud_st_idle"),
        ("recording", "hud_st_recording"),
        ("transcribing", "hud_st_transcribing"),
        ("done", "hud_st_done"),
    )

    def __init__(
        self,
        *,
        hotkey_label: str = "",
        theme: Optional[ThemePalette] = None,
        hud_options: Optional[dict] = None,
        active_lang: str = "",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("HudPreviewStage")
        self._theme: ThemePalette = theme or resolve_theme()
        self._preview_state: str = "recording"
        self._state_btns: dict[str, QPushButton] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 12, 16, 12)
        root.setSpacing(10)

        # Top bar: subtle window dots + header + 4 live state pills
        top_row = QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.setSpacing(6)

        for dot_col in ("#F43F5E", "#FBBF24", "#34D399"):
            dot = QLabel()
            dot.setFixedSize(9, 9)
            dot.setStyleSheet(f"background-color: {dot_col}; border-radius: 4px;")
            top_row.addWidget(dot, 0, Qt.AlignmentFlag.AlignVCenter)

        top_row.addSpacing(4)
        self._header_lbl = QLabel(t("hud_preview_header"))
        self._header_lbl.setObjectName("HudStageSub")
        top_row.addWidget(self._header_lbl, 1, Qt.AlignmentFlag.AlignVCenter)

        for st_key, i18n_key in self._STATES:
            btn = QPushButton(t(i18n_key))
            btn.setObjectName("HudStateBtn")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda checked=False, k=st_key: self.set_preview_state(k))
            self._state_btns[st_key] = btn
            top_row.addWidget(btn)

        root.addLayout(top_row)

        # Subtle mock chat input strip so user sees how the pill floats over a real app
        self._mock_input = QFrame()
        self._mock_input.setObjectName("HudMockInput")
        mi_row = QHBoxLayout(self._mock_input)
        mi_row.setContentsMargins(12, 7, 12, 7)
        mi_row.setSpacing(8)
        self._mock_text_lbl = QLabel(t("hud_preview_chat_sample"))
        self._mock_text_lbl.setObjectName("HudMockText")
        self._mock_lang_lbl = QLabel((active_lang or "RU").upper()[:4])
        self._mock_lang_lbl.setObjectName("HudStageMeta")
        mi_row.addWidget(self._mock_text_lbl, 1)
        mi_row.addWidget(self._mock_lang_lbl)
        root.addWidget(self._mock_input)

        # Center live FloatingMicButton stage
        pill_holder = QWidget()
        pill_holder.setMinimumHeight(68)
        pill_holder.setStyleSheet("background: transparent;")
        ph_lay = QHBoxLayout(pill_holder)
        ph_lay.setContentsMargins(0, 4, 0, 2)
        ph_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._pill = FloatingMicButton(
            hotkey_label=hotkey_label,
            theme=self._theme,
            hud_options=hud_options,
            embedded=True,
            parent=pill_holder,
        )
        if active_lang:
            self._pill.set_active_language(active_lang)
        ph_lay.addWidget(self._pill, 0, Qt.AlignmentFlag.AlignCenter)
        root.addWidget(pill_holder)

        # Bottom live readout (dimensions + opacity + active options)
        self._meta_lbl = QLabel("")
        self._meta_lbl.setObjectName("HudStageMeta")
        self._meta_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(self._meta_lbl)

        self.apply_theme(self._theme)
        self.set_preview_state("recording")
        self._refresh_meta()

    @property
    def preview_pill(self) -> FloatingMicButton:
        return self._pill

    @property
    def preview_state(self) -> str:
        return self._preview_state

    def set_hotkey_label(self, label: str) -> None:
        self._pill.set_hotkey_label(label)

    def set_active_language(self, lang_code: str) -> None:
        self._pill.set_active_language(lang_code)
        disp = self._pill._display_lang_code()
        self._mock_lang_lbl.setText(disp)
        self._refresh_meta()

    def apply_hud_options(self, opts: dict) -> None:
        self._pill.apply_hud_options(opts)
        self._refresh_meta()

    def set_preview_state(self, state_key: str) -> None:
        if state_key not in ("idle", "recording", "transcribing", "done"):
            state_key = "recording"
        self._preview_state = state_key
        for k, btn in self._state_btns.items():
            was_blocked = btn.blockSignals(True)
            try:
                btn.setChecked(k == state_key)
            finally:
                btn.blockSignals(was_blocked)

        if state_key == "recording":
            self._pill.set_recording_preview(True)
        else:
            self._pill._recording_preview_active = False
            if state_key == "idle":
                self._pill.set_state(FloatingMicButton.STATE_IDLE)
            elif state_key == "transcribing":
                self._pill.set_state(FloatingMicButton.STATE_TRANSCRIBING, t("float_transcribing"))
            elif state_key == "done":
                self._pill.set_state(FloatingMicButton.STATE_DONE, t("float_done"))

        self._refresh_meta()
        self.preview_state_changed.emit(state_key)

    def _refresh_meta(self) -> None:
        p = self._pill
        shape_lbl = t(f"hud_short_{p._hud_shape}")
        size_lbl = t(f"hud_short_{p._hud_size}")
        self._meta_lbl.setText(
            f"{shape_lbl}  •  {size_lbl}  •  {p.width()}×{p.height()} px  •  {p._hud_opacity}%"
        )

    def apply_theme(self, theme: ThemePalette) -> None:
        self._theme = theme
        self._pill.apply_theme(theme)
        if theme.is_light:
            bg_top = blend_hex(theme.bg, "#CBD5E1", 0.35)
            bg_bot = blend_hex(theme.bg, "#94A3B8", 0.25)
            mock_bg = "rgba(255, 255, 255, 0.72)"
            mock_border = theme.border_strong
            sub_col = theme.text_muted
            meta_col = theme.text_subtle
            btn_bg = "rgba(255, 255, 255, 0.78)"
            btn_fg = theme.text_muted
        else:
            bg_top = blend_hex(theme.bg, "#060812", 0.45)
            bg_bot = blend_hex(theme.bg, "#0B1020", 0.35)
            mock_bg = "rgba(255, 255, 255, 0.04)"
            mock_border = theme.border
            sub_col = theme.text_subtle
            meta_col = theme.text_subtle
            btn_bg = "rgba(255, 255, 255, 0.06)"
            btn_fg = theme.text_muted

        self.setStyleSheet(
            f"""
            QFrame#HudPreviewStage {{
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {bg_top}, stop:1 {bg_bot});
                border: 1px solid {theme.border_strong};
                border-radius: 13px;
            }}
            QFrame#HudMockInput {{
                background-color: {mock_bg};
                border: 1px solid {mock_border};
                border-radius: 8px;
            }}
            QLabel#HudMockText {{
                color: {theme.text_muted};
                font-size: 8.6pt;
                background: transparent;
            }}
            QLabel#HudStageSub {{
                color: {sub_col};
                font-size: 8.2pt;
                font-weight: 500;
                background: transparent;
            }}
            QLabel#HudStageMeta {{
                color: {meta_col};
                font-family: 'Consolas', 'Segoe UI';
                font-size: 8.0pt;
                background: transparent;
            }}
            QPushButton#HudStateBtn {{
                background-color: {btn_bg};
                color: {btn_fg};
                border: 1px solid {theme.border};
                border-radius: 7px;
                padding: 3px 9px;
                font-size: 8.0pt;
                font-weight: 600;
            }}
            QPushButton#HudStateBtn:hover {{
                border-color: {theme.accent};
                color: {theme.text};
            }}
            QPushButton#HudStateBtn:checked {{
                background-color: {theme.accent};
                color: {theme.accent_fg};
                border-color: {theme.accent};
            }}
            """
        )
