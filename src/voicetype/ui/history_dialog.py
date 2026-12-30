"""Searchable frameless 7-day dictation history dialog with quick Copy, Paste, and Delete."""

from __future__ import annotations

import datetime
from typing import Callable, Optional

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSizeGrip,
    QVBoxLayout,
)

from voicetype import APP_NAME
from voicetype.core.history import DictationHistoryStore, HistoryEntry
from voicetype.i18n import t
from voicetype.system.text_input import set_clipboard_text
from voicetype.ui.icons import make_app_icon, make_line_icon, make_line_pixmap
from voicetype.ui.settings_dialog import build_dark_style, clamp_font_scale
from voicetype.ui.theme import ThemePalette, resolve_theme
from voicetype.ui.window_chrome import FramelessDialog


class HistoryDialog(FramelessDialog):
    """Frameless themed searchable dictation history browser (no white Windows bar)."""

    paste_requested = Signal(str)

    def __init__(
        self,
        store: DictationHistoryStore,
        *,
        scale_pct: int = 100,
        theme: Optional[ThemePalette] = None,
        on_changed: Optional[Callable[[], None]] = None,
        parent=None,
    ) -> None:
        super().__init__(parent, drag_height=52)
        self._store = store
        self._scale = clamp_font_scale(scale_pct)
        self._theme = theme or resolve_theme()
        self._on_changed = on_changed

        self.setWindowTitle(t("hist_title", app=APP_NAME))
        self.setWindowIcon(make_app_icon(self._theme.accent, self._theme.accent_fg))
        self.set_chrome_theme(self._theme)
        self.setMinimumSize(520, 400)
        s = self._scale / 100.0
        w = int(round(680 * s))
        h = int(round(520 * s))
        screen = QApplication.primaryScreen()
        if screen:
            geo = screen.availableGeometry()
            w = min(w, int(geo.width() * 0.85))
            h = min(h, int(geo.height() * 0.85))
        self.resize(w, h)
        self.setStyleSheet(build_dark_style(self._scale, theme=self._theme))

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        shell = QFrame()
        shell.setObjectName("WindowShell")
        outer.addWidget(shell)

        root = QVBoxLayout(shell)
        root.setContentsMargins(18, 14, 14, 14)
        root.setSpacing(10)

        # Seamless draggable header with crisp icon + count + close button
        hdr = QHBoxLayout()
        hdr.setSpacing(8)
        self._icon_lbl = QLabel()
        self._icon_lbl.setPixmap(make_line_pixmap("history", self._theme.accent, 18))
        title = QLabel(t("tab_history"))
        title.setObjectName("TitleLabel")
        self._count_lbl = QLabel("")
        self._count_lbl.setObjectName("SubtleLabel")
        self._close_btn = QPushButton()
        self._close_btn.setObjectName("WinCloseBtn")
        self._close_btn.setFixedSize(28, 28)
        self._close_btn.setIcon(make_line_icon("close", self._theme.text_muted, 14))
        self._close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._close_btn.clicked.connect(self.close)
        hdr.addWidget(self._icon_lbl)
        hdr.addWidget(title)
        hdr.addStretch(1)
        hdr.addWidget(self._count_lbl)
        hdr.addSpacing(8)
        hdr.addWidget(self._close_btn)
        root.addLayout(hdr)

        self._search_edit = QLineEdit()
        self._search_edit.setPlaceholderText(t("hist_search_placeholder"))
        self._search_edit.setClearButtonEnabled(True)
        self._search_edit.textChanged.connect(self.refresh)
        root.addWidget(self._search_edit)

        self._list = QListWidget()
        self._list.setObjectName("HistoryList")
        self._list.setWordWrap(True)
        self._list.setSpacing(2)
        self._list.itemDoubleClicked.connect(self._on_paste_clicked)
        self._list.currentRowChanged.connect(self._sync_buttons)
        root.addWidget(self._list, 1)

        self._empty_lbl = QLabel(t("hist_empty"))
        self._empty_lbl.setObjectName("SubtleLabel")
        self._empty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(self._empty_lbl)

        bar = QHBoxLayout()
        bar.setSpacing(8)
        self._clear_btn = QPushButton(t("hist_btn_clear"))
        self._clear_btn.setObjectName("PresetBtn")
        self._clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._clear_btn.clicked.connect(self._on_clear_clicked)
        self._del_btn = QPushButton(t("hist_btn_delete"))
        self._del_btn.setObjectName("PresetBtn")
        self._del_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._del_btn.clicked.connect(self._on_delete_clicked)
        bar.addWidget(self._clear_btn)
        bar.addWidget(self._del_btn)
        bar.addStretch(1)

        self._copy_btn = QPushButton(t("hist_btn_copy"))
        self._copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._copy_btn.clicked.connect(self._on_copy_clicked)
        self._paste_btn = QPushButton(t("hist_btn_paste"))
        self._paste_btn.setObjectName("PrimaryBtn")
        self._paste_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._paste_btn.clicked.connect(self._on_paste_clicked)
        grip = QSizeGrip(self)
        grip.setFixedSize(14, 14)

        bar.addWidget(self._copy_btn)
        bar.addWidget(self._paste_btn)
        bar.addWidget(grip, 0, Qt.AlignmentFlag.AlignBottom)
        root.addLayout(bar)

        self.refresh()

    def apply_theme(self, theme: ThemePalette) -> None:
        self._theme = theme
        self.setWindowIcon(make_app_icon(theme.accent, theme.accent_fg))
        self.set_chrome_theme(theme)
        self.setStyleSheet(build_dark_style(self._scale, theme=theme))
        self._icon_lbl.setPixmap(make_line_pixmap("history", theme.accent, 18))
        self._close_btn.setIcon(make_line_icon("close", theme.text_muted, 14))
        self.update()

    def _selected_entry(self) -> Optional[HistoryEntry]:
        item = self._list.currentItem()
        if item is None:
            return None
        return item.data(Qt.ItemDataRole.UserRole)

    def _sync_buttons(self) -> None:
        has_sel = self._selected_entry() is not None
        self._copy_btn.setEnabled(has_sel)
        self._paste_btn.setEnabled(has_sel)
        self._del_btn.setEnabled(has_sel)
        self._clear_btn.setEnabled(self._list.count() > 0)

    def refresh(self) -> None:
        query = self._search_edit.text()
        entries = self._store.search(query)
        self._list.clear()
        self._count_lbl.setText(t("lbl_hist_count", n=len(entries)))

        for entry in entries:
            ts = datetime.datetime.fromtimestamp(entry.timestamp).strftime("%d.%m %H:%M") if entry.timestamp else ""
            meta_parts = [p for p in (ts, entry.app_name, entry.language.upper() if entry.language else "") if p]
            meta = "  •  ".join(meta_parts)
            display = f"{entry.text}\n{meta}" if meta else entry.text
            item = QListWidgetItem(display)
            item.setData(Qt.ItemDataRole.UserRole, entry)
            self._list.addItem(item)

        is_empty = self._list.count() == 0
        self._empty_lbl.setVisible(is_empty)
        self._list.setVisible(not is_empty)
        if not is_empty:
            self._list.setCurrentRow(0)
        self._sync_buttons()

    def _on_copy_clicked(self) -> None:
        entry = self._selected_entry()
        if entry is None:
            return
        set_clipboard_text(entry.text)
        self._copy_btn.setText(f"✓ {t('hist_copied')}")
        QTimer.singleShot(1400, lambda: self._copy_btn.setText(t("hist_btn_copy")))

    def _on_paste_clicked(self) -> None:
        entry = self._selected_entry()
        if entry is None:
            return
        self.hide()
        self.paste_requested.emit(entry.text)

    def _on_delete_clicked(self) -> None:
        entry = self._selected_entry()
        if entry is None:
            return
        self._store.delete(entry.id)
        if self._on_changed:
            self._on_changed()
        self.refresh()

    def _on_clear_clicked(self) -> None:
        ans = QMessageBox.question(
            self,
            t("hist_title", app=APP_NAME),
            t("hist_clear_confirm"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if ans == QMessageBox.StandardButton.Yes:
            self._store.clear()
            if self._on_changed:
                self._on_changed()
            self.refresh()
