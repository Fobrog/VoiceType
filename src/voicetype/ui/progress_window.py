"""Compact dark floating progress popup shown while downloading or loading Whisper / CUDA."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QPoint, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from voicetype import APP_NAME
from voicetype.i18n import t
from voicetype.ui.icons import make_app_pixmap
from voicetype.ui.theme import ThemePalette, resolve_theme


def _build_popup_style(
    scale_pct: int,
    completed: bool = False,
    failed: bool = False,
    theme: Optional[ThemePalette] = None,
) -> str:
    th = theme or resolve_theme()
    s = max(80, min(150, int(scale_pct or 100))) / 100.0
    base_pt = round(9.2 * s, 1)
    title_pt = round(10.0 * s, 1)
    pct_pt = round(10.5 * s, 1)
    sub_pt = round(8.3 * s, 1)
    bar_h = max(8, int(round(10 * s)))
    if failed:
        chunk_bg = "#EF4444"
        pct_color = "#DC2626" if th.is_light else "#F87171"
        border_col = "#EF4444" if th.is_light else "#7F1D1D"
    elif completed:
        chunk_bg = "#10B981"
        pct_color = "#059669" if th.is_light else "#34D399"
        border_col = "#10B981" if th.is_light else "#065F46"
    else:
        chunk_bg = f"qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {th.accent}, stop:1 {th.accent_light})"
        pct_color = th.accent if th.is_light else th.accent_light
        border_col = th.border_strong
    return f"""
    QFrame#ProgressCard {{
        background-color: {th.surface};
        border: 1px solid {border_col};
        border-radius: 12px;
        font-family: 'Segoe UI';
        font-size: {base_pt}pt;
    }}
    QLabel {{
        color: {th.text_muted};
        background: transparent;
    }}
    QLabel#ProgTitle {{
        color: {th.text};
        font-size: {title_pt}pt;
        font-weight: 700;
    }}
    QLabel#ProgPct {{
        color: {pct_color};
        font-size: {pct_pt}pt;
        font-weight: 700;
    }}
    QLabel#ProgDetail {{
        color: {th.text_subtle};
        font-size: {sub_pt}pt;
    }}
    QPushButton#ProgRetryBtn {{
        background-color: {th.accent};
        color: {th.accent_fg};
        border: 1px solid {th.accent_light};
        border-radius: 6px;
        padding: 4px 12px;
        font-size: {sub_pt}pt;
        font-weight: 600;
    }}
    QPushButton#ProgRetryBtn:hover {{
        background-color: {th.accent_hover};
    }}
    QPushButton#ProgCloseBtn {{
        background: transparent;
        color: {th.text_subtle};
        border: none;
        border-radius: 10px;
        font-size: {title_pt}pt;
        font-weight: 700;
        padding: 0px;
    }}
    QPushButton#ProgCloseBtn:hover {{
        background-color: #EF4444;
        color: #FFFFFF;
    }}
    QProgressBar {{
        background-color: {th.input_bg};
        border: 1px solid {th.border};
        border-radius: {bar_h // 2}px;
        min-height: {bar_h}px;
        max-height: {bar_h}px;
    }}
    QProgressBar::chunk {{
        background: {chunk_bg};
        border-radius: {max(2, bar_h // 2 - 1)}px;
    }}
    """


class ModelProgressWindow(QWidget):
    """Non-focus-stealing bottom-right progress card for model download and GPU/CPU loading."""

    retry_requested = Signal()

    def __init__(self, scale_pct: int = 100, theme: Optional[ThemePalette] = None) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)

        self._theme: ThemePalette = theme or resolve_theme()
        self._scale_pct: int = max(80, min(150, int(scale_pct or 100)))
        self._completed: bool = False
        self._failed: bool = False
        self._dismissed_by_user: bool = False
        self._positioned: bool = False
        self._drag_pos: Optional[QPoint] = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(6, 6, 6, 6)

        self._card = QFrame()
        self._card.setObjectName("ProgressCard")
        outer.addWidget(self._card)

        v = QVBoxLayout(self._card)
        v.setContentsMargins(16, 13, 14, 14)
        v.setSpacing(8)

        # Header row
        top_row = QHBoxLayout()
        top_row.setSpacing(8)
        self._icon_lbl = QLabel()
        self._icon_lbl.setFixedSize(20, 20)
        self._icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._icon_lbl.setPixmap(make_app_pixmap(18, accent_hex=self._theme.accent, fg_hex=self._theme.accent_fg))
        self._title_lbl = QLabel(t("prog_title", app=APP_NAME))
        self._title_lbl.setObjectName("ProgTitle")
        self._close_btn = QPushButton("×")
        self._close_btn.setObjectName("ProgCloseBtn")
        self._close_btn.setFixedSize(22, 22)
        self._close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._close_btn.setToolTip(t("prog_hide_tip"))
        self._close_btn.clicked.connect(self._on_user_dismiss)
        top_row.addWidget(self._icon_lbl)
        top_row.addWidget(self._title_lbl, 1)
        top_row.addWidget(self._close_btn)
        v.addLayout(top_row)

        # Stage + percentage row
        mid_row = QHBoxLayout()
        mid_row.setSpacing(8)
        self._stage_lbl = QLabel(t("float_loading_ai"))
        self._pct_lbl = QLabel("0%")
        self._pct_lbl.setObjectName("ProgPct")
        self._pct_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        mid_row.addWidget(self._stage_lbl, 1)
        mid_row.addWidget(self._pct_lbl)
        v.addLayout(mid_row)

        # Progress bar
        self._bar = QProgressBar()
        self._bar.setRange(0, 100)
        self._bar.setValue(0)
        self._bar.setTextVisible(False)
        v.addWidget(self._bar)

        # Detail label (downloaded MB / total GB or error reason) + Retry button on error
        bot_row = QHBoxLayout()
        bot_row.setSpacing(8)
        self._detail_lbl = QLabel("")
        self._detail_lbl.setObjectName("ProgDetail")
        self._detail_lbl.setWordWrap(True)
        self._detail_lbl.hide()
        self._retry_btn = QPushButton(t("btn_retry"))
        self._retry_btn.setObjectName("ProgRetryBtn")
        self._retry_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._retry_btn.clicked.connect(self.retry_requested.emit)
        self._retry_btn.hide()
        bot_row.addWidget(self._detail_lbl, 1)
        bot_row.addWidget(self._retry_btn)
        v.addLayout(bot_row)

        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.hide)

        self.apply_scale(self._scale_pct)

    def apply_theme(self, theme: ThemePalette) -> None:
        self._theme = theme
        self._icon_lbl.setPixmap(make_app_pixmap(18, accent_hex=theme.accent, fg_hex=theme.accent_fg))
        self._card.setStyleSheet(
            _build_popup_style(self._scale_pct, completed=self._completed, failed=self._failed, theme=self._theme)
        )

    def apply_scale(self, scale_pct: int) -> None:
        self._scale_pct = max(80, min(150, int(scale_pct or 100)))
        s = self._scale_pct / 100.0
        self.setMinimumWidth(int(round(360 * s)))
        self.setMaximumWidth(int(round(460 * s)))
        self._card.setStyleSheet(
            _build_popup_style(self._scale_pct, completed=self._completed, failed=self._failed, theme=self._theme)
        )
        self.adjustSize()

    def retranslate_ui(self) -> None:
        self._title_lbl.setText(t("prog_title", app=APP_NAME))
        self._close_btn.setToolTip(t("prog_hide_tip"))
        self._retry_btn.setText(t("btn_retry"))

    def reveal(self) -> None:
        """Bring the progress card back into view (e.g. if user dismissed it and tries to record)."""
        self._dismissed_by_user = False
        if not self._positioned:
            self._position_bottom_right()
        self.show()
        self.raise_()

    def _position_bottom_right(self) -> None:
        screen = QApplication.primaryScreen()
        if not screen:
            return
        geo = screen.availableGeometry()
        self.adjustSize()
        x = geo.x() + geo.width() - self.width() - 18
        y = geo.y() + geo.height() - self.height() - 18
        self.move(x, y)
        self._positioned = True

    def _on_user_dismiss(self) -> None:
        self._dismissed_by_user = True
        self._hide_timer.stop()
        self.hide()

    def begin_load(self, stage: str, percent: int = 0, detail: str = "") -> None:
        self._hide_timer.stop()
        self._dismissed_by_user = False
        self._completed = False
        self._failed = False
        self._retry_btn.hide()
        self.retranslate_ui()
        self._card.setStyleSheet(
            _build_popup_style(self._scale_pct, completed=False, failed=False, theme=self._theme)
        )
        self.update_progress(stage, percent, detail)
        if not self._positioned:
            self._position_bottom_right()
        if not self.isVisible():
            self.show()

    def show_error(self, err_text: str) -> None:
        self._hide_timer.stop()
        self._dismissed_by_user = False
        self._completed = False
        self._failed = True
        self.retranslate_ui()
        self._card.setStyleSheet(
            _build_popup_style(self._scale_pct, completed=False, failed=True, theme=self._theme)
        )
        self._bar.setRange(0, 100)
        self._bar.setValue(100)
        self._stage_lbl.setText(t("float_model_error"))
        self._pct_lbl.setText("!")
        self._detail_lbl.setText(err_text[:180])
        self._detail_lbl.show()
        self._retry_btn.show()
        self.adjustSize()
        if not self._positioned:
            self._position_bottom_right()
        self.show()
        self.raise_()

    def update_progress(self, stage: str, percent: int, detail: str = "") -> None:
        self._hide_timer.stop()
        self._failed = False
        self._retry_btn.hide()
        self._stage_lbl.setText(stage)
        if percent < 0:
            self._bar.setRange(0, 0)
            self._pct_lbl.setText("...")
        else:
            pct = max(0, min(100, int(percent)))
            if self._bar.maximum() == 0:
                self._bar.setRange(0, 100)
            self._bar.setValue(pct)
            self._pct_lbl.setText(f"{pct}%")

        if detail:
            self._detail_lbl.setText(detail)
            self._detail_lbl.show()
        else:
            self._detail_lbl.hide()

        self.adjustSize()
        if not self._dismissed_by_user:
            if not self._positioned:
                self._position_bottom_right()
            if not self.isVisible():
                self.show()

    def finish_and_close(self, delay_ms: int = 750) -> None:
        if self._dismissed_by_user or not self.isVisible():
            self.hide()
            return
        self._completed = True
        self._failed = False
        self._retry_btn.hide()
        self._card.setStyleSheet(
            _build_popup_style(self._scale_pct, completed=True, failed=False, theme=self._theme)
        )
        self._bar.setRange(0, 100)
        self._bar.setValue(100)
        self._stage_lbl.setText(t("prog_ready"))
        self._pct_lbl.setText("100%")
        self._detail_lbl.hide()
        self.adjustSize()
        self._hide_timer.start(max(100, delay_ms))

    def hide_immediately(self) -> None:
        self._hide_timer.stop()
        self.hide()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event) -> None:
        if self._drag_pos is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            self._positioned = True
            event.accept()

    def mouseReleaseEvent(self, event) -> None:
        self._drag_pos = None
        super().mouseReleaseEvent(event)
