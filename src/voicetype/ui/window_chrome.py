"""Seamless frameless Windows 11/10 dialog chrome (no white Windows titlebar strip)."""

from __future__ import annotations

import ctypes
import sys
from typing import Optional

from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QDialog, QWidget

from voicetype.ui.theme import ThemePalette, hex_to_rgb

# Windows 11 DWM attributes
DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWA_BORDER_COLOR = 34
DWMWA_CAPTION_COLOR = 35
DWMWA_TEXT_COLOR = 36
DWMWCP_ROUND = 2


def _hex_to_colorref(hex_color: str) -> int:
    r, g, b = hex_to_rgb(hex_color)
    return (b << 16) | (g << 8) | r


def apply_windows_chrome(widget: QWidget, theme: Optional[ThemePalette] = None) -> None:
    """Apply native Windows 11 rounded corners, border tint, and dark/light shadow."""
    if sys.platform != "win32":
        return
    try:
        hwnd = int(widget.winId())
        if not hwnd:
            return
        dwmapi = ctypes.windll.dwmapi

        # Native rounded corners (Windows 11)
        corner = ctypes.c_int(DWMWCP_ROUND)
        dwmapi.DwmSetWindowAttribute(
            hwnd,
            DWMWA_WINDOW_CORNER_PREFERENCE,
            ctypes.byref(corner),
            ctypes.sizeof(corner),
        )

        if theme is not None:
            dark_val = ctypes.c_int(0 if theme.is_light else 1)
            dwmapi.DwmSetWindowAttribute(
                hwnd,
                DWMWA_USE_IMMERSIVE_DARK_MODE,
                ctypes.byref(dark_val),
                ctypes.sizeof(dark_val),
            )
            border_ref = ctypes.c_uint32(_hex_to_colorref(theme.border_strong))
            dwmapi.DwmSetWindowAttribute(
                hwnd,
                DWMWA_BORDER_COLOR,
                ctypes.byref(border_ref),
                ctypes.sizeof(border_ref),
            )
            caption_ref = ctypes.c_uint32(_hex_to_colorref(theme.bg))
            dwmapi.DwmSetWindowAttribute(
                hwnd,
                DWMWA_CAPTION_COLOR,
                ctypes.byref(caption_ref),
                ctypes.sizeof(caption_ref),
            )
            text_ref = ctypes.c_uint32(_hex_to_colorref(theme.text))
            dwmapi.DwmSetWindowAttribute(
                hwnd,
                DWMWA_TEXT_COLOR,
                ctypes.byref(text_ref),
                ctypes.sizeof(text_ref),
            )
    except Exception:
        pass


class FramelessDialog(QDialog):
    """Frameless top-level dialog with seamless drag-anywhere top area and native Win11 rounding."""

    def __init__(self, parent=None, *, drag_height: int = 56) -> None:
        super().__init__(
            parent,
            Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint,
        )
        self._drag_height = drag_height
        self._drag_offset: Optional[QPoint] = None
        self._chrome_theme: Optional[ThemePalette] = None

    def set_chrome_theme(self, theme: ThemePalette) -> None:
        self._chrome_theme = theme
        apply_windows_chrome(self, theme)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        apply_windows_chrome(self, self._chrome_theme)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            # Allow dragging from the top seamless header strip (or sidebar top) when not clicking a control
            pos = event.position().toPoint()
            child = self.childAt(pos)
            interactive = (
                child is not None
                and child.focusPolicy() != Qt.FocusPolicy.NoFocus
                and child.objectName() not in ("DragHeader", "Sidebar", "WindowShell")
            )
            if not interactive and pos.y() <= self._drag_height:
                self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._drag_offset is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._drag_offset = None
        super().mouseReleaseEvent(event)
