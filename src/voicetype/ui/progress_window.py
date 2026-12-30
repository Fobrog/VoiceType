"""Compact dark floating progress popup shown while downloading or loading Whisper / CUDA."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QPoint, Qt, QTimer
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


def _build_popup_style(scale_pct: int, completed: bool = False) -> str:
    s = max(80, min(150, int(scale_pct or 100))) / 100.0
    base_pt = round(9.2 * s, 1)
    title_pt = round(10.0 * s, 1)
    pct_pt = round(10.5 * s, 1)
    sub_pt = round(8.3 * s, 1)
    bar_h = max(8, int(round(10 * s)))
    chunk_bg = (
        "#10B981"
        if completed
        else "qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #F59E0B, stop:1 #6366F1)"
    )
    return f"""
    QFrame#ProgressCard {{
        background-color: #151928;
        border: 1px solid #334155;
        border-radius: 12px;
        font-family: 'Segoe UI';
        font-size: {base_pt}pt;
    }}
    QLabel {{
        color: #E2E8F0;
        background: transparent;
    }}
    QLabel#ProgTitle {{
        color: #F8FAFC;
        font-size: {title_pt}pt;
        font-weight: 700;
    }}
    QLabel#ProgPct {{
        color: {'#34D399' if completed else '#FBBF24'};
        font-size: {pct_pt}pt;
        font-weight: 700;
    }}
    QLabel#ProgDetail {{
        color: #94A3B8;
        font-size: {sub_pt}pt;
    }}
    QPushButton#ProgCloseBtn {{
        background: transparent;
        color: #94A3B8;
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
        background-color: #0B0E17;
        border: 1px solid #263049;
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

    def __init__(self, scale_pct: int = 100) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)

        self._scale_pct: int = max(80, min(150, int(scale_pct or 100)))
        self._completed: bool = False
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
        self._title_lbl = QLabel(f"🎙 {t('prog_title', app=APP_NAME)}")
        self._title_lbl.setObjectName("ProgTitle")
        self._close_btn = QPushButton("×")
        self._close_btn.setObjectName("ProgCloseBtn")
        self._close_btn.setFixedSize(22, 22)
        self._close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._close_btn.setToolTip(t("prog_hide_tip"))
        self._close_btn.clicked.connect(self._on_user_dismiss)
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

        # Detail label (downloaded MB / total GB)
        self._detail_lbl = QLabel("")
        self._detail_lbl.setObjectName("ProgDetail")
        self._detail_lbl.hide()
        v.addWidget(self._detail_lbl)

        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.hide)

        self.apply_scale(self._scale_pct)

    def apply_scale(self, scale_pct: int) -> None:
        self._scale_pct = max(80, min(150, int(scale_pct or 100)))
        s = self._scale_pct / 100.0
        self.setMinimumWidth(int(round(360 * s)))
        self.setMaximumWidth(int(round(460 * s)))
        self._card.setStyleSheet(_build_popup_style(self._scale_pct, completed=self._completed))
        self.adjustSize()

    def retranslate_ui(self) -> None:
        self._title_lbl.setText(f"🎙 {t('prog_title', app=APP_NAME)}")
        self._close_btn.setToolTip(t("prog_hide_tip"))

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
        self.retranslate_ui()
        self._card.setStyleSheet(_build_popup_style(self._scale_pct, completed=False))
        self.update_progress(stage, percent, detail)
        if not self._positioned:
            self._position_bottom_right()
        if not self.isVisible():
            self.show()

    def update_progress(self, stage: str, percent: int, detail: str = "") -> None:
        self._hide_timer.stop()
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
        self._card.setStyleSheet(_build_popup_style(self._scale_pct, completed=True))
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
