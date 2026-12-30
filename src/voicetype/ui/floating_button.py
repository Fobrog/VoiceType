"""Always-on-top, non-focus-stealing floating microphone pill with live voice visualizer."""

from __future__ import annotations

import ctypes
import math
import time
from ctypes import wintypes
from typing import Optional

from PySide6.QtCore import QPoint, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QCursor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import QApplication, QWidget

from voicetype.i18n import t

# Win32 constants for non-activating floating overlay
GWL_EXSTYLE = -20
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
WM_MOUSEACTIVATE = 0x0021
MA_NOACTIVATE = 3
HWND_TOPMOST = -1
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020
SWP_SHOWWINDOW = 0x0040


class MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", wintypes.WPARAM),
        ("lParam", wintypes.LPARAM),
        ("time", wintypes.DWORD),
        ("pt", wintypes.POINT),
    ]


def _apply_noactivate_style(hwnd: int) -> None:
    try:
        user32 = ctypes.windll.user32
        get_fn = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
        set_fn = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
        get_fn.argtypes = [wintypes.HWND, ctypes.c_int]
        get_fn.restype = ctypes.c_ssize_t
        set_fn.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
        set_fn.restype = ctypes.c_ssize_t

        style = get_fn(hwnd, GWL_EXSTYLE)
        new_style = style | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST
        set_fn(hwnd, GWL_EXSTYLE, new_style)
    except Exception:
        pass


def _raise_hwnd_topmost_noactivate(hwnd: int) -> None:
    """Explicitly promote window to HWND_TOPMOST without stealing focus (fixes ShowWindow behind active apps)."""
    try:
        user32 = ctypes.windll.user32
        user32.SetWindowPos.argtypes = [
            wintypes.HWND,
            wintypes.HWND,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            wintypes.UINT,
        ]
        user32.SetWindowPos.restype = wintypes.BOOL
        user32.SetWindowPos(
            hwnd,
            wintypes.HWND(HWND_TOPMOST),
            0,
            0,
            0,
            0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW | SWP_FRAMECHANGED,
        )
    except Exception:
        pass


class FloatingMicButton(QWidget):
    """Glassmorphic floating pill that never steals keyboard focus from active text fields."""

    clicked = Signal()
    hide_requested = Signal()
    flash_finished = Signal()
    right_clicked = Signal(QPoint)
    position_changed = Signal(int, int)

    STATE_LOADING = "loading"
    STATE_IDLE = "idle"
    STATE_RECORDING = "recording"
    STATE_TRANSCRIBING = "transcribing"
    STATE_DONE = "done"
    STATE_ERROR = "error"

    def __init__(self, hotkey_label: str = "") -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setMouseTracking(True)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setFixedSize(196, 52)

        self._state: str = self.STATE_LOADING
        self._hotkey_label: str = hotkey_label or t("key_ctrl_r")
        self._status_text: str = t("float_loading")
        self._load_progress: Optional[int] = None
        self._level: float = 0.0
        self._smooth_level: float = 0.0
        self._bars: list[float] = [0.15, 0.25, 0.35, 0.25, 0.15]
        self._phase: float = 0.0
        self._hovered: bool = False
        self._close_hovered: bool = False
        self._rec_start_time: float = 0.0

        # Drag vs click tracking
        self._press_global: Optional[QPoint] = None
        self._drag_origin: Optional[QPoint] = None
        self._dragging: bool = False
        self._left_pressed_on_body: bool = False

        # Animation timer (30 FPS — runs ONLY while visible & in an animated state)
        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(33)
        self._anim_timer.timeout.connect(self._tick_animation)

        # Auto-reset timer for DONE / ERROR flashes
        self._flash_timer = QTimer(self)
        self._flash_timer.setSingleShot(True)
        self._flash_timer.timeout.connect(self._end_flash)

        self._set_default_position()

    def _set_default_position(self) -> None:
        screen = QApplication.primaryScreen()
        if screen:
            geo = screen.availableGeometry()
            x = geo.x() + (geo.width() - self.width()) // 2
            y = geo.y() + geo.height() - self.height() - 28
            self.move(x, y)

    def restore_position(self, x: Optional[int], y: Optional[int]) -> None:
        if x is None or y is None:
            self._set_default_position()
            return
        # Ensure position is visible on at least one monitor
        for screen in QApplication.screens():
            geo = screen.availableGeometry()
            if geo.contains(x + self.width() // 2, y + self.height() // 2):
                self.move(x, y)
                return
        self._set_default_position()

    def _sync_anim_timer(self) -> None:
        needs_anim = self.isVisible() and self._state in (
            self.STATE_RECORDING,
            self.STATE_TRANSCRIBING,
            self.STATE_LOADING,
        )
        if needs_anim and not self._anim_timer.isActive():
            self._anim_timer.start()
        elif not needs_anim and self._anim_timer.isActive():
            self._anim_timer.stop()

    def ensure_on_screen(self) -> None:
        """Make sure the floating pill stays inside an active monitor even after resolution/DPI changes."""
        p = self.pos()
        cx = p.x() + self.width() // 2
        cy = p.y() + self.height() // 2
        for screen in QApplication.screens():
            if screen.availableGeometry().contains(cx, cy):
                return
        self._set_default_position()

    def raise_topmost(self) -> None:
        """Ensure the overlay stays above all active windows without taking keyboard focus."""
        if not self.isVisible():
            return
        hwnd = int(self.winId())
        _apply_noactivate_style(hwnd)
        _raise_hwnd_topmost_noactivate(hwnd)

    def show_without_focus(self) -> None:
        """Reliably pop up the pill on top of foreground apps (e.g. in 'recording' auto-hide mode)."""
        self.ensure_on_screen()
        if not self.isVisible():
            self.show()
        self.raise_topmost()
        QTimer.singleShot(0, self.raise_topmost)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        hwnd = int(self.winId())
        _apply_noactivate_style(hwnd)
        _raise_hwnd_topmost_noactivate(hwnd)
        self._sync_anim_timer()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self._sync_anim_timer()

    def nativeEvent(self, eventType, message):
        # Prevent Windows from activating our overlay when clicked or dragged
        if eventType in (b"windows_generic_MSG", "windows_generic_MSG"):
            try:
                msg = MSG.from_address(int(message))
                if msg.message == WM_MOUSEACTIVATE:
                    return True, MA_NOACTIVATE
            except Exception:
                pass
        return super().nativeEvent(eventType, message)

    def set_hotkey_label(self, label: str) -> None:
        self._hotkey_label = label
        if self._state == self.STATE_IDLE:
            self.update()

    def set_audio_level(self, level: float) -> None:
        self._level = max(0.0, min(1.0, float(level)))

    def set_load_progress(self, percent: Optional[int], message: Optional[str] = None) -> None:
        if percent is None or percent < 0:
            self._load_progress = None
        else:
            self._load_progress = max(0, min(100, int(percent)))
        if message is not None:
            self._status_text = message
        if self._state == self.STATE_LOADING:
            self.update()

    def set_state(self, state: str, message: str = "", flash_ms: int = 0) -> None:
        self._flash_timer.stop()
        self._state = state
        self._status_text = message
        if state == self.STATE_RECORDING:
            self._rec_start_time = time.monotonic()
        elif state != self.STATE_RECORDING:
            self._level = 0.0
        if state != self.STATE_LOADING:
            self._load_progress = None
        if flash_ms > 0:
            self._flash_timer.start(flash_ms)
        self._sync_anim_timer()
        self.update()

    def _end_flash(self) -> None:
        if self._state in (self.STATE_DONE, self.STATE_ERROR):
            self._state = self.STATE_IDLE
            self._status_text = ""
            self._sync_anim_timer()
            self.update()
            self.flash_finished.emit()

    def _close_button_rect(self) -> QRectF:
        return QRectF(self.width() - 30.0, (self.height() - 20.0) / 2.0, 20.0, 20.0)

    def _show_close_button(self) -> bool:
        return self._hovered and self._state == self.STATE_IDLE and not self._dragging

    def _tick_animation(self) -> None:
        self._phase += 0.18
        if self._state == self.STATE_RECORDING:
            self._smooth_level = self._smooth_level * 0.55 + self._level * 0.45
            weights = [0.65, 0.92, 1.0, 0.88, 0.62]
            for i, w in enumerate(weights):
                wave_mod = 0.72 + 0.28 * math.sin(self._phase * 1.4 + i * 1.1)
                target = max(0.14, min(1.0, (0.14 + self._smooth_level * 0.95) * w * wave_mod))
                self._bars[i] = self._bars[i] * 0.45 + target * 0.55
            self.update()
        elif self._state in (self.STATE_TRANSCRIBING, self.STATE_LOADING):
            self.update()

    # --- Mouse events (click = toggle, drag = reposition, right-click = menu) ---

    def enterEvent(self, event) -> None:
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self._close_hovered = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            if self._show_close_button() and self._close_button_rect().contains(event.position()):
                self._press_global = None
                self._drag_origin = None
                self._dragging = False
                self._left_pressed_on_body = False
                self._hovered = False
                self._close_hovered = False
                self.hide_requested.emit()
                event.accept()
                return
            self._press_global = event.globalPosition().toPoint()
            self._drag_origin = self.pos()
            self._dragging = False
            self._left_pressed_on_body = True
            event.accept()
        elif event.button() == Qt.MouseButton.RightButton:
            self.right_clicked.emit(event.globalPosition().toPoint())
            event.accept()

    def mouseMoveEvent(self, event) -> None:
        if self._press_global is not None and self._drag_origin is not None:
            delta = event.globalPosition().toPoint() - self._press_global
            if not self._dragging and (abs(delta.x()) > 6 or abs(delta.y()) > 6):
                self._dragging = True
                self._close_hovered = False
                self.setCursor(QCursor(Qt.CursorShape.ClosedHandCursor))
            if self._dragging:
                self.move(self._drag_origin + delta)
            event.accept()
            return

        over_close = self._show_close_button() and self._close_button_rect().contains(event.position())
        if over_close != self._close_hovered:
            self._close_hovered = over_close
            self.setToolTip(t("float_hide_tooltip") if over_close else "")
            self.update()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            if not self._left_pressed_on_body:
                self._press_global = None
                self._drag_origin = None
                self._dragging = False
                event.accept()
                return
            self._left_pressed_on_body = False
            was_dragging = self._dragging
            self._press_global = None
            self._drag_origin = None
            self._dragging = False
            self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            if was_dragging:
                p = self.pos()
                self.position_changed.emit(p.x(), p.y())
            else:
                self.clicked.emit()
            event.accept()

    # --- Custom vector painting ---

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        margin = 4
        rect = QRectF(margin, margin, self.width() - margin * 2, self.height() - margin * 2)
        radius = rect.height() / 2.0

        # State palette
        if self._state == self.STATE_RECORDING:
            accent = QColor(239, 68, 68)        # Crimson red
            bg_top = QColor(38, 16, 22, 238)
            bg_bot = QColor(24, 12, 16, 242)
            pulse = 0.55 + 0.45 * math.sin(self._phase * 0.9)
            border_color = QColor(248, 113, 113, int(150 + 95 * pulse))
        elif self._state == self.STATE_TRANSCRIBING:
            accent = QColor(168, 85, 247)       # Violet
            bg_top = QColor(28, 20, 44, 238)
            bg_bot = QColor(18, 14, 30, 242)
            border_color = QColor(192, 132, 252, 200)
        elif self._state == self.STATE_LOADING:
            accent = QColor(245, 158, 11)       # Amber
            bg_top = QColor(34, 26, 16, 235)
            bg_bot = QColor(22, 18, 12, 240)
            border_color = QColor(251, 191, 36, 180)
        elif self._state == self.STATE_DONE:
            accent = QColor(16, 185, 129)       # Emerald
            bg_top = QColor(14, 36, 28, 238)
            bg_bot = QColor(10, 24, 20, 242)
            border_color = QColor(52, 211, 153, 210)
        elif self._state == self.STATE_ERROR:
            accent = QColor(249, 115, 22)       # Orange
            bg_top = QColor(42, 22, 14, 238)
            bg_bot = QColor(28, 16, 12, 242)
            border_color = QColor(251, 146, 60, 210)
        else:  # IDLE
            accent = QColor(99, 102, 241)       # Indigo
            bg_top = QColor(26, 29, 42, 228 if not self._hovered else 244)
            bg_bot = QColor(16, 18, 28, 234 if not self._hovered else 248)
            border_color = QColor(129, 140, 248, 115 if not self._hovered else 200)

        # Outer soft shadow/glow ring
        glow_path = QPainterPath()
        glow_path.addRoundedRect(rect.adjusted(-1.5, -1.5, 1.5, 1.5), radius + 1.5, radius + 1.5)
        glow_col = QColor(accent)
        glow_col.setAlpha(48 if self._state == self.STATE_RECORDING else 22)
        painter.fillPath(glow_path, glow_col)

        # Pill background
        pill_path = QPainterPath()
        pill_path.addRoundedRect(rect, radius, radius)
        grad = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        grad.setColorAt(0.0, bg_top)
        grad.setColorAt(1.0, bg_bot)
        painter.fillPath(pill_path, grad)

        # Pill border
        painter.setPen(QPen(border_color, 1.4))
        painter.drawPath(pill_path)

        # Left circular icon badge
        circle_d = 32.0
        cx = rect.left() + 8.0 + circle_d / 2.0
        cy = rect.center().y()
        circle_rect = QRectF(cx - circle_d / 2.0, cy - circle_d / 2.0, circle_d, circle_d)

        if self._state == self.STATE_RECORDING:
            # Pulsing halo behind mic button
            halo_r = circle_d / 2.0 + 2.5 + 3.0 * self._smooth_level
            halo_col = QColor(239, 68, 68, 70)
            painter.setBrush(halo_col)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(QPoint(int(cx), int(cy)), int(halo_r), int(halo_r))

        painter.setBrush(accent)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(circle_rect)

        # Draw crisp vector icon inside circle
        self._draw_circle_icon(painter, cx, cy)

        # Right area: waveform or text
        content_left = rect.left() + 48.0
        content_right = rect.right() - 12.0
        content_rect = QRectF(content_left, rect.top(), content_right - content_left, rect.height())

        if self._state == self.STATE_RECORDING:
            self._draw_waveform_and_timer(painter, content_rect)
        elif self._state == self.STATE_TRANSCRIBING:
            self._draw_spinner_text(painter, content_rect, self._status_text or t("float_transcribing"))
        elif self._state == self.STATE_LOADING:
            self._draw_loading_progress(painter, content_rect)
        elif self._state == self.STATE_DONE:
            self._draw_label(painter, content_rect, self._status_text or t("float_done"), QColor(167, 243, 208))
        elif self._state == self.STATE_ERROR:
            self._draw_label(painter, content_rect, self._status_text or t("float_error"), QColor(254, 215, 170))
        else:
            # Idle: two clean lines (localized title + subtle hotkey hint)
            title_rect = QRectF(content_rect.left(), content_rect.top() + 6, content_rect.width(), 17)
            sub_rect = QRectF(content_rect.left(), content_rect.top() + 23, content_rect.width(), 15)

            f_title = QFont("Segoe UI", 9)
            f_title.setWeight(QFont.Weight.DemiBold)
            painter.setFont(f_title)
            painter.setPen(QColor(241, 245, 249))
            painter.drawText(title_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, t("float_title"))

            f_sub = QFont("Segoe UI", 7)
            painter.setFont(f_sub)
            painter.setPen(QColor(148, 163, 184))
            painter.drawText(
                sub_rect,
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                self._hotkey_label,
            )

            # Subtle hover close (hide) button on the right edge
            if self._show_close_button():
                cr = self._close_button_rect()
                bg_c = QColor(239, 68, 68, 190) if self._close_hovered else QColor(148, 163, 184, 55)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(bg_c)
                painter.drawEllipse(cr)

                x_pen = QPen(
                    QColor(255, 255, 255) if self._close_hovered else QColor(203, 213, 225),
                    1.6,
                    Qt.PenStyle.SolidLine,
                    Qt.PenCapStyle.RoundCap,
                )
                painter.setPen(x_pen)
                cx_btn = cr.center().x()
                cy_btn = cr.center().y()
                d = 3.8
                painter.drawLine(int(cx_btn - d), int(cy_btn - d), int(cx_btn + d), int(cy_btn + d))
                painter.drawLine(int(cx_btn + d), int(cy_btn - d), int(cx_btn - d), int(cy_btn + d))

    def _draw_circle_icon(self, painter: QPainter, cx: float, cy: float) -> None:
        painter.save()
        if self._state == self.STATE_RECORDING:
            # White rounded stop square
            painter.setBrush(QColor(255, 255, 255))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(QRectF(cx - 5.2, cy - 5.2, 10.4, 10.4), 2.5, 2.5)
        elif self._state == self.STATE_DONE:
            # Crisp checkmark
            pen = QPen(QColor(255, 255, 255), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            path = QPainterPath()
            path.moveTo(cx - 5.5, cy + 0.5)
            path.lineTo(cx - 1.5, cy + 4.5)
            path.lineTo(cx + 6.0, cy - 4.0)
            painter.drawPath(path)
        else:
            # Crisp microphone vector glyph
            pen = QPen(QColor(255, 255, 255), 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255))
            painter.drawRoundedRect(QRectF(cx - 3.2, cy - 7.5, 6.4, 10.2), 3.2, 3.2)

            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            arc_rect = QRectF(cx - 6.0, cy - 3.5, 12.0, 9.5)
            painter.drawArc(arc_rect, 180 * 16, 180 * 16)
            painter.drawLine(int(cx), int(cy + 6.0), int(cx), int(cy + 8.5))
            painter.drawLine(int(cx - 3.0), int(cy + 8.5), int(cx + 3.0), int(cy + 8.5))
        painter.restore()

    def _draw_waveform_and_timer(self, painter: QPainter, area: QRectF) -> None:
        # 5 animated audio bars on the left + timer on the right
        bar_w = 3.5
        gap = 3.5
        start_x = area.left() + 4.0
        max_h = 24.0
        mid_y = area.center().y()

        painter.setPen(Qt.PenStyle.NoPen)
        for i, level in enumerate(self._bars):
            h = max(4.0, level * max_h)
            x = start_x + i * (bar_w + gap)
            bar_rect = QRectF(x, mid_y - h / 2.0, bar_w, h)
            painter.setBrush(QColor(254, 202, 202))
            painter.drawRoundedRect(bar_rect, bar_w / 2.0, bar_w / 2.0)

        elapsed = max(0, int(time.monotonic() - self._rec_start_time))
        mins, secs = divmod(elapsed, 60)
        timer_text = f"{mins}:{secs:02d}"

        font = QFont("Segoe UI", 9)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor(254, 226, 226))
        timer_rect = QRectF(start_x + 5 * (bar_w + gap) + 6, area.top(), area.width() - 48, area.height())
        painter.drawText(timer_rect, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, timer_text)

    def _draw_loading_progress(self, painter: QPainter, area: QRectF) -> None:
        text_rect = QRectF(area.left(), area.top() + 5.0, area.width(), 22.0)
        bar_rect = QRectF(area.left(), area.bottom() - 13.0, area.width() - 2.0, 4.5)

        if self._load_progress is not None:
            label = self._status_text or t("float_loading_pct", pct=self._load_progress)
            self._draw_label(painter, text_rect, label, QColor(241, 245, 249))
        else:
            self._draw_spinner_text(painter, text_rect, self._status_text or t("float_loading"))

        # Track
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 36))
        painter.drawRoundedRect(bar_rect, 2.2, 2.2)

        # Fill
        painter.setBrush(QColor(251, 191, 36))
        if self._load_progress is not None:
            fill_w = max(4.0 if self._load_progress > 0 else 0.0, bar_rect.width() * (self._load_progress / 100.0))
            if fill_w > 0:
                painter.drawRoundedRect(QRectF(bar_rect.left(), bar_rect.top(), fill_w, bar_rect.height()), 2.2, 2.2)
        else:
            # Smooth indeterminate sliding indicator
            seg_w = bar_rect.width() * 0.34
            pos = (0.5 + 0.5 * math.sin(self._phase * 0.9)) * (bar_rect.width() - seg_w)
            painter.drawRoundedRect(QRectF(bar_rect.left() + pos, bar_rect.top(), seg_w, bar_rect.height()), 2.2, 2.2)

    def _draw_spinner_text(self, painter: QPainter, area: QRectF, text: str) -> None:
        dots = "." * (int(self._phase / 1.5) % 4)
        base = text.rstrip(".")
        shown = f"{base}{dots}"
        self._draw_label(painter, area, shown, QColor(241, 245, 249))

    def _draw_label(self, painter: QPainter, area: QRectF, text: str, color: QColor) -> None:
        font = QFont("Segoe UI", 9)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(color)
        elided = painter.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, int(area.width()))
        painter.drawText(area, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, elided)
