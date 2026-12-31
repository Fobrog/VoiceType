"""Always-on-top, non-focus-stealing animated floating HUD pill with Dot Scope, Wave & Bars."""

from __future__ import annotations

import ctypes
import math
import time
from ctypes import wintypes
from typing import Optional

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer, Signal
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
from voicetype.ui.theme import (
    ThemePalette,
    blend_hex,
    contrast_text,
    relative_luminance,
    resolve_theme,
)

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

HUD_ANIMATIONS = ("dot_scope", "wave", "bars")
HUD_POSITIONS = ("bottom", "top", "cursor", "custom")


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
    """Explicitly promote window to HWND_TOPMOST without stealing focus."""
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
    """Glassmorphic animated floating HUD pill that never steals focus from active text fields."""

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

    def __init__(
        self,
        hotkey_label: str = "",
        theme: Optional[ThemePalette] = None,
        *,
        animation_style: str = "dot_scope",
        position_mode: str = "bottom",
    ) -> None:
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
        self.setFixedSize(214, 54)

        self._theme: ThemePalette = theme or resolve_theme()
        self._anim_style: str = animation_style if animation_style in HUD_ANIMATIONS else "dot_scope"
        self._position_mode: str = position_mode if position_mode in HUD_POSITIONS else "bottom"
        self._custom_pos: Optional[QPoint] = None

        self._state: str = self.STATE_LOADING
        self._locked: bool = False
        self._hotkey_label: str = hotkey_label or t("key_ctrl_r")
        self._status_text: str = t("float_loading")
        self._load_progress: Optional[int] = None
        self._level: float = 0.0
        self._smooth_level: float = 0.0
        self._bars: list[float] = [0.16, 0.24, 0.34, 0.40, 0.32, 0.24, 0.16]
        self._energy_history: list[float] = [0.12] * 24
        self._phase: float = 0.0
        self._hovered: bool = False
        self._close_hovered: bool = False
        self._rec_start_time: float = 0.0
        self._recording_preview_active: bool = False

        # Spring reveal / hide animation state (1.0 = fully revealed)
        self._appear_t: float = 1.0
        self._appear_target: float = 1.0
        self._hiding_anim: bool = False
        self._state_pulse: float = 0.0

        # Drag vs click tracking
        self._press_global: Optional[QPoint] = None
        self._drag_origin: Optional[QPoint] = None
        self._dragging: bool = False
        self._left_pressed_on_body: bool = False

        # Smooth 60 FPS animation timer (active ONLY while visible & animating -> 0% idle CPU!)
        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(16)
        self._anim_timer.timeout.connect(self._tick_animation)

        # Auto-reset timer for DONE / ERROR flashes
        self._flash_timer = QTimer(self)
        self._flash_timer.setSingleShot(True)
        self._flash_timer.timeout.connect(self._end_flash)

        self._apply_position_mode()

    def _screen_for_point(self, pt: QPoint):
        for screen in QApplication.screens():
            if screen.availableGeometry().contains(pt):
                return screen
        return QApplication.primaryScreen()

    def _apply_position_mode(self) -> None:
        if self._position_mode == "custom" and self._custom_pos is not None:
            p = self._custom_pos
            for screen in QApplication.screens():
                geo = screen.availableGeometry()
                if geo.contains(p.x() + self.width() // 2, p.y() + self.height() // 2):
                    self.move(p)
                    return

        if self._position_mode == "cursor":
            cur = QCursor.pos()
            screen = self._screen_for_point(cur)
            if screen:
                geo = screen.availableGeometry()
                x = cur.x() - self.width() // 2
                y = cur.y() + 26
                if y + self.height() > geo.bottom() - 10:
                    y = cur.y() - self.height() - 20
                x = max(geo.left() + 8, min(x, geo.right() - self.width() - 8))
                y = max(geo.top() + 8, min(y, geo.bottom() - self.height() - 8))
                self.move(int(x), int(y))
                return

        screen = QApplication.primaryScreen()
        if not screen:
            return
        geo = screen.availableGeometry()
        x = geo.x() + (geo.width() - self.width()) // 2
        if self._position_mode == "top":
            y = geo.y() + 18
        else:
            y = geo.y() + geo.height() - self.height() - 28
        self.move(x, y)

    def _set_default_position(self) -> None:
        self._apply_position_mode()

    def restore_position(self, x: Optional[int], y: Optional[int]) -> None:
        if x is not None and y is not None:
            self._custom_pos = QPoint(int(x), int(y))
        self._apply_position_mode()

    def set_animation_style(self, style: str) -> None:
        self._anim_style = style if style in HUD_ANIMATIONS else "dot_scope"
        self.update()

    def set_position_mode(self, mode: str, x: Optional[int] = None, y: Optional[int] = None) -> None:
        self._position_mode = mode if mode in HUD_POSITIONS else "bottom"
        if x is not None and y is not None:
            self._custom_pos = QPoint(int(x), int(y))
        self._apply_position_mode()

    def set_locked(self, locked: bool) -> None:
        self._locked = bool(locked)
        self.update()

    def _needs_animation(self) -> bool:
        if not self.isVisible():
            return False
        if self._hiding_anim or abs(self._appear_t - self._appear_target) > 0.008:
            return True
        if self._state_pulse > 0.01:
            return True
        return self._state in (
            self.STATE_RECORDING,
            self.STATE_TRANSCRIBING,
            self.STATE_LOADING,
        )

    def _sync_anim_timer(self) -> None:
        if self._needs_animation():
            if not self._anim_timer.isActive():
                self._anim_timer.start()
        else:
            if self._anim_timer.isActive():
                self._anim_timer.stop()

    def ensure_on_screen(self) -> None:
        """Make sure the floating pill stays inside an active monitor even after resolution/DPI changes."""
        if self._position_mode in ("bottom", "top", "cursor"):
            self._apply_position_mode()
            return
        p = self.pos()
        cx = p.x() + self.width() // 2
        cy = p.y() + self.height() // 2
        for screen in QApplication.screens():
            if screen.availableGeometry().contains(cx, cy):
                return
        self._set_default_position()

    def raise_topmost(self) -> None:
        if not self.isVisible():
            return
        hwnd = int(self.winId())
        _apply_noactivate_style(hwnd)
        _raise_hwnd_topmost_noactivate(hwnd)

    def show_without_focus(self, *, animate: bool = True) -> None:
        """Reliably pop up the pill on top of foreground apps with smooth spring reveal."""
        was_hidden = not self.isVisible() or self._hiding_anim
        self._hiding_anim = False
        self.ensure_on_screen()
        if was_hidden and animate:
            self._appear_t = 0.0
            self._appear_target = 1.0
            self.setWindowOpacity(0.05)
        else:
            self._appear_t = 1.0
            self._appear_target = 1.0
            self.setWindowOpacity(1.0)
        if not self.isVisible():
            self.show()
        self.raise_topmost()
        QTimer.singleShot(0, self.raise_topmost)
        self._sync_anim_timer()

    def hide_animated(self) -> None:
        """Smoothly fade out the pill and hide once transparent (0% idle CPU)."""
        if not self.isVisible():
            return
        self._hiding_anim = True
        self._appear_target = 0.0
        self._sync_anim_timer()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        hwnd = int(self.winId())
        _apply_noactivate_style(hwnd)
        _raise_hwnd_topmost_noactivate(hwnd)
        self._sync_anim_timer()

    def hideEvent(self, event) -> None:
        self._hiding_anim = False
        self._appear_t = 1.0
        self._appear_target = 1.0
        self.setWindowOpacity(1.0)
        super().hideEvent(event)
        self._sync_anim_timer()

    def nativeEvent(self, eventType, message):
        if eventType in (b"windows_generic_MSG", "windows_generic_MSG"):
            try:
                msg = MSG.from_address(int(message))
                if msg.message == WM_MOUSEACTIVATE:
                    return True, MA_NOACTIVATE
            except Exception:
                pass
        return super().nativeEvent(eventType, message)

    def apply_theme(self, theme: ThemePalette) -> None:
        self._theme = theme
        self.update()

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

    def set_recording_preview(self, active: bool) -> None:
        """Toggle a gentle synthetic voice animation while previewing recording colors in Settings."""
        self._recording_preview_active = bool(active)
        if active:
            self._state = self.STATE_RECORDING
            self._rec_start_time = time.monotonic()
            self._state_pulse = 0.75
            self._level = 0.55
        elif self._state == self.STATE_RECORDING:
            self._state = self.STATE_IDLE
            self._level = 0.0
            self._smooth_level = 0.0
        self._sync_anim_timer()
        self.update()

    def set_state(self, state: str, message: str = "", flash_ms: int = 0) -> None:
        self._flash_timer.stop()
        self._recording_preview_active = False
        prev_state = self._state
        self._state = state
        self._status_text = message
        if state == self.STATE_RECORDING:
            if prev_state != self.STATE_RECORDING:
                self._rec_start_time = time.monotonic()
                self._state_pulse = 1.0
        else:
            self._level = 0.0
            self._locked = False
            if state in (self.STATE_DONE, self.STATE_ERROR) and prev_state != state:
                self._state_pulse = 0.85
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
            self._state_pulse = 0.0
            self._sync_anim_timer()
            self.update()
            self.flash_finished.emit()

    def _close_button_rect(self) -> QRectF:
        return QRectF(self.width() - 31.0, (self.height() - 20.0) / 2.0, 20.0, 20.0)

    def _show_close_button(self) -> bool:
        return self._hovered and self._state == self.STATE_IDLE and not self._dragging

    def _tick_animation(self) -> None:
        self._phase += 0.11

        # Smooth spring-like reveal / fade-out
        if abs(self._appear_t - self._appear_target) > 0.006:
            step = 0.22 if self._appear_target > self._appear_t else 0.26
            self._appear_t += (self._appear_target - self._appear_t) * step
            if abs(self._appear_t - self._appear_target) <= 0.015:
                self._appear_t = self._appear_target
            self.setWindowOpacity(max(0.0, min(1.0, self._appear_t)))
            if self._hiding_anim and self._appear_t <= 0.02:
                self._hiding_anim = False
                self.hide()
                return

        if self._state_pulse > 0.005:
            self._state_pulse *= 0.86
            if self._state_pulse < 0.01:
                self._state_pulse = 0.0

        if self._state == self.STATE_RECORDING:
            if self._recording_preview_active:
                # Smooth breathing waveform during Settings color preview
                self._level = 0.34 + 0.36 * (0.5 + 0.5 * math.sin(self._phase * 0.85))
            self._smooth_level = self._smooth_level * 0.62 + self._level * 0.38
            # Push into rolling energy buffer for Dot Scope & Wave visualizers
            self._energy_history.pop(0)
            self._energy_history.append(self._smooth_level)
            weights = [0.55, 0.78, 0.94, 1.0, 0.92, 0.76, 0.54]
            for i, w in enumerate(weights):
                wave_mod = 0.72 + 0.28 * math.sin(self._phase * 1.5 + i * 0.95)
                target = max(0.14, min(1.0, (0.14 + self._smooth_level * 0.96) * w * wave_mod))
                self._bars[i] = self._bars[i] * 0.52 + target * 0.48

        self.update()
        self._sync_anim_timer()

    # --- Mouse events ---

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
                self._custom_pos = QPoint(p.x(), p.y())
                self._position_mode = "custom"
                self.position_changed.emit(p.x(), p.y())
            else:
                self.clicked.emit()
            event.accept()

    # --- Custom vector painting ---

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        # Gentle spring scale & vertical slide during reveal/state transitions
        if self._appear_t < 0.999 or self._state_pulse > 0.005:
            t_ease = 1.0 - (1.0 - self._appear_t) ** 3
            scale = 0.86 + 0.14 * t_ease + 0.025 * self._state_pulse
            slide_y = (1.0 - t_ease) * (-5.0 if self._position_mode == "top" else 5.0)
            cx_w, cy_w = self.width() / 2.0, self.height() / 2.0
            painter.translate(cx_w, cy_w + slide_y)
            painter.scale(scale, scale)
            painter.translate(-cx_w, -cy_w)

        margin = 5
        rect = QRectF(margin, margin, self.width() - margin * 2, self.height() - margin * 2)
        radius = rect.height() / 2.0
        th = self._theme

        # State palette — EVERY state honors the user's selected theme palette!
        rec_lum = relative_luminance(th.recording)
        rec_dark_on_dark = (not th.is_light) and rec_lum < 0.16
        rec_light_on_light = th.is_light and rec_lum > 0.86
        circle_rim: Optional[QColor] = None

        if self._state == self.STATE_RECORDING:
            accent = QColor(th.recording)
            if rec_dark_on_dark:
                # Stealth black recording on dark theme: deep obsidian body + crisp metallic silver rim
                bg_top = QColor(blend_hex(th.pill_bg_top, "#000000", 0.38))
                bg_bot = QColor(blend_hex(th.pill_bg_bot, "#000000", 0.45))
                pulse = 0.55 + 0.45 * math.sin(self._phase * 0.9)
                border_color = QColor(228, 228, 231, int(120 + 95 * pulse))
                circle_rim = QColor(255, 255, 255, 130)
            elif rec_light_on_light:
                # Pure white recording on light theme: frosted white body + crisp slate rim
                bg_top = QColor("#FFFFFF")
                bg_bot = QColor(blend_hex(th.pill_bg_bot, "#FFFFFF", 0.45))
                pulse = 0.55 + 0.45 * math.sin(self._phase * 0.9)
                border_color = QColor(30, 41, 59, int(95 + 85 * pulse))
                circle_rim = QColor(15, 23, 42, 95)
            else:
                bg_top = QColor(blend_hex(th.pill_bg_top, th.recording, 0.08 if th.is_light else 0.12))
                bg_bot = QColor(blend_hex(th.pill_bg_bot, th.recording, 0.06 if th.is_light else 0.09))
                pulse = 0.55 + 0.45 * math.sin(self._phase * 0.9)
                border_color = QColor(th.recording)
                border_color.setAlpha(int(165 + 90 * pulse))
            bg_top.setAlpha(244)
            bg_bot.setAlpha(248)
            icon_fg = QColor(contrast_text(th.recording))
        elif self._state == self.STATE_TRANSCRIBING:
            accent = QColor(th.accent)
            bg_top = QColor(blend_hex(th.pill_bg_top, th.accent, 0.08 if th.is_light else 0.12))
            bg_top.setAlpha(244)
            bg_bot = QColor(blend_hex(th.pill_bg_bot, th.accent, 0.06 if th.is_light else 0.08))
            bg_bot.setAlpha(248)
            border_color = QColor(th.accent_light)
            border_color.setAlpha(215)
            icon_fg = QColor(th.accent_fg)
        elif self._state == self.STATE_LOADING:
            accent = QColor(th.accent)
            bg_top = QColor(th.pill_bg_top)
            bg_top.setAlpha(242)
            bg_bot = QColor(th.pill_bg_bot)
            bg_bot.setAlpha(246)
            border_color = QColor(th.accent_light)
            border_color.setAlpha(195)
            icon_fg = QColor(th.accent_fg)
        elif self._state == self.STATE_DONE:
            accent = QColor(16, 185, 129)
            bg_top = QColor(blend_hex(th.pill_bg_top, "#10B981", 0.05 if th.is_light else 0.06))
            bg_top.setAlpha(244)
            bg_bot = QColor(blend_hex(th.pill_bg_bot, "#10B981", 0.04 if th.is_light else 0.05))
            bg_bot.setAlpha(248)
            border_color = QColor(16, 185, 129, 215)
            icon_fg = QColor(255, 255, 255)
        elif self._state == self.STATE_ERROR:
            accent = QColor(249, 115, 22)
            bg_top = QColor(blend_hex(th.pill_bg_top, "#F97316", 0.10 if th.is_light else 0.14))
            bg_top.setAlpha(244)
            bg_bot = QColor(blend_hex(th.pill_bg_bot, "#F97316", 0.08 if th.is_light else 0.10))
            bg_bot.setAlpha(248)
            border_color = QColor(249, 115, 22, 215)
            icon_fg = QColor(255, 255, 255)
        else:  # IDLE
            accent = QColor(th.accent)
            bg_top = QColor(th.pill_bg_top)
            bg_top.setAlpha(240 if not self._hovered else 250)
            bg_bot = QColor(th.pill_bg_bot)
            bg_bot.setAlpha(244 if not self._hovered else 252)
            border_color = QColor(th.accent_light)
            border_color.setAlpha(155 if not self._hovered else 225)
            icon_fg = QColor(th.accent_fg)

        # Soft layered ambient glow ring
        glow_base = border_color if (self._state == self.STATE_RECORDING and (rec_dark_on_dark or rec_light_on_light)) else accent
        for spread, alpha_base in ((2.6, 24), (1.2, 42)):
            glow_path = QPainterPath()
            glow_path.addRoundedRect(rect.adjusted(-spread, -spread, spread, spread), radius + spread, radius + spread)
            glow_col = QColor(glow_base)
            glow_col.setAlpha(alpha_base + (24 if self._state == self.STATE_RECORDING else 0))
            painter.fillPath(glow_path, glow_col)

        # Pill glass body
        pill_path = QPainterPath()
        pill_path.addRoundedRect(rect, radius, radius)
        grad = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        grad.setColorAt(0.0, bg_top)
        grad.setColorAt(1.0, bg_bot)
        painter.fillPath(pill_path, grad)

        # Subtle top glass specular highlight
        painter.save()
        painter.setClipPath(pill_path)
        hl_col = QColor(255, 255, 255, 42 if th.is_light else 20)
        painter.fillRect(QRectF(rect.left(), rect.top(), rect.width(), 1.5), hl_col)
        painter.restore()

        # Pill border
        painter.setPen(QPen(border_color, 1.4))
        painter.drawPath(pill_path)

        # Left circular icon badge
        circle_d = 32.0
        cx = rect.left() + 8.0 + circle_d / 2.0
        cy = rect.center().y()
        circle_rect = QRectF(cx - circle_d / 2.0, cy - circle_d / 2.0, circle_d, circle_d)

        if self._state == self.STATE_RECORDING:
            # Double concentric voice-reactive halo (contrast-safe for black on dark & white on light)
            halo_base = (
                QColor(228, 228, 231)
                if rec_dark_on_dark
                else (QColor(30, 41, 59) if rec_light_on_light else QColor(th.recording))
            )
            for mult, alpha in ((1.0, 62 if not rec_light_on_light else 38), (1.7, 26 if not rec_light_on_light else 18)):
                halo_r = circle_d / 2.0 + (2.4 + 4.2 * self._smooth_level) * mult
                halo_col = QColor(halo_base)
                halo_col.setAlpha(alpha)
                painter.setBrush(halo_col)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawEllipse(QPointF(cx, cy), halo_r, halo_r)

        painter.setBrush(accent)
        painter.setPen(QPen(circle_rim, 1.35) if circle_rim is not None else Qt.PenStyle.NoPen)
        painter.drawEllipse(circle_rect)

        self._draw_circle_icon(painter, cx, cy, icon_fg)

        # Right area: animated visualizer or text
        content_left = rect.left() + 48.0
        content_right = rect.right() - 12.0
        content_rect = QRectF(content_left, rect.top(), content_right - content_left, rect.height())

        if self._state == self.STATE_RECORDING:
            self._draw_recording_visualizer(painter, content_rect)
        elif self._state == self.STATE_TRANSCRIBING:
            self._draw_transcribing_anim(painter, content_rect)
        elif self._state == self.STATE_LOADING:
            self._draw_loading_progress(painter, content_rect)
        elif self._state == self.STATE_DONE:
            done_col = QColor(6, 95, 70) if th.is_light else QColor(167, 243, 208)
            self._draw_label(painter, content_rect, self._status_text or t("float_done"), done_col)
        elif self._state == self.STATE_ERROR:
            err_col = QColor(154, 52, 18) if th.is_light else QColor(254, 215, 170)
            self._draw_label(painter, content_rect, self._status_text or t("float_error"), err_col)
        else:
            title_rect = QRectF(content_rect.left(), content_rect.top() + 6, content_rect.width(), 17)
            sub_rect = QRectF(content_rect.left(), content_rect.top() + 23, content_rect.width(), 15)

            f_title = QFont("Segoe UI", 9)
            f_title.setWeight(QFont.Weight.DemiBold)
            painter.setFont(f_title)
            painter.setPen(QColor(th.text))
            painter.drawText(title_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, t("float_title"))

            f_sub = QFont("Segoe UI", 7)
            painter.setFont(f_sub)
            painter.setPen(QColor(th.text_subtle))
            painter.drawText(
                sub_rect,
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                self._hotkey_label,
            )

            if self._show_close_button():
                cr = self._close_button_rect()
                bg_c = QColor(239, 68, 68, 195) if self._close_hovered else QColor(th.text_subtle)
                if not self._close_hovered:
                    bg_c.setAlpha(60)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(bg_c)
                painter.drawEllipse(cr)

                x_pen = QPen(
                    QColor(255, 255, 255) if self._close_hovered else QColor(th.text),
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

    def _draw_circle_icon(self, painter: QPainter, cx: float, cy: float, fg_color: QColor) -> None:
        painter.save()
        if self._state == self.STATE_RECORDING:
            if self._locked:
                # Crisp mini padlock icon indicating hands-free locked dictation
                pen = QPen(fg_color, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
                painter.setPen(pen)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawArc(QRectF(cx - 3.6, cy - 7.5, 7.2, 7.5), 0, 180 * 16)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(fg_color)
                painter.drawRoundedRect(QRectF(cx - 5.2, cy - 2.0, 10.4, 8.2), 2.2, 2.2)
            else:
                painter.setBrush(fg_color)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawRoundedRect(QRectF(cx - 5.0, cy - 5.0, 10.0, 10.0), 2.6, 2.6)
        elif self._state == self.STATE_DONE:
            pen = QPen(fg_color, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            path = QPainterPath()
            path.moveTo(cx - 5.5, cy + 0.5)
            path.lineTo(cx - 1.5, cy + 4.5)
            path.lineTo(cx + 6.0, cy - 4.0)
            painter.drawPath(path)
        else:
            pen = QPen(fg_color, 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(fg_color)
            painter.drawRoundedRect(QRectF(cx - 3.2, cy - 7.5, 6.4, 10.2), 3.2, 3.2)

            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            arc_rect = QRectF(cx - 6.0, cy - 3.5, 12.0, 9.5)
            painter.drawArc(arc_rect, 180 * 16, 180 * 16)
            painter.drawLine(int(cx), int(cy + 6.0), int(cx), int(cy + 8.5))
            painter.drawLine(int(cx - 3.0), int(cy + 8.5), int(cx + 3.0), int(cy + 8.5))
        painter.restore()

    def _draw_recording_visualizer(self, painter: QPainter, area: QRectF) -> None:
        # Reserve right ~38 px for timer
        viz_rect = QRectF(area.left() + 2.0, area.top() + 7.0, area.width() - 44.0, area.height() - 14.0)
        timer_rect = QRectF(viz_rect.right() + 4.0, area.top(), 40.0, area.height())

        if self._anim_style == "wave":
            self._draw_wave_visualizer(painter, viz_rect)
        elif self._anim_style == "bars":
            self._draw_bars_visualizer(painter, viz_rect)
        else:
            self._draw_dot_scope_visualizer(painter, viz_rect)

        elapsed = max(0, int(time.monotonic() - self._rec_start_time))
        mins, secs = divmod(elapsed, 60)
        timer_text = f"{mins}:{secs:02d}"

        font = QFont("Segoe UI", 8.5)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        th = self._theme
        painter.setPen(QColor(th.text))
        painter.drawText(timer_rect, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, timer_text)

    def _recording_viz_colors(self) -> tuple[QColor, QColor]:
        """Return (primary, secondary) high-contrast visualizer colors derived from recording color."""
        th = self._theme
        rec_lum = relative_luminance(th.recording)
        if not th.is_light and rec_lum < 0.16:
            # Stealth black on dark theme -> crisp silver-white + subtle smoke
            return QColor("#F4F4F5"), QColor("#A1A1AA")
        if th.is_light and rec_lum > 0.86:
            # Pure white on light theme -> sleek slate + theme accent
            return QColor("#1E293B"), QColor(th.accent)
        primary = QColor(th.recording if th.is_light else blend_hex(th.recording, "#FFFFFF", 0.18))
        secondary = QColor(
            blend_hex(th.recording, th.accent, 0.45)
            if th.is_light
            else blend_hex(th.recording, "#FFFFFF", 0.48)
        )
        return primary, secondary

    def _draw_dot_scope_visualizer(self, painter: QPainter, area: QRectF) -> None:
        """Hex-inspired 2D Dot Scope: matrix of glowing dots illuminated by braided voice waves."""
        cols, rows = 18, 5
        dx = area.width() / max(1, cols - 1)
        dy = area.height() / max(1, rows - 1)
        th = self._theme
        rec_col, secondary_col = self._recording_viz_colors()
        dim_alpha = 26 if not th.is_light else 34

        painter.setPen(Qt.PenStyle.NoPen)
        hist_len = len(self._energy_history)

        for c in range(cols):
            u = c / max(1, cols - 1)
            # Soft bell window so edges taper smoothly
            window = math.sin(u * math.pi) ** 0.7
            h_idx = min(hist_len - 1, int(u * (hist_len - 1)))
            amp = (0.14 + 0.86 * max(self._smooth_level * 0.75, self._energy_history[h_idx])) * window

            # Two braided oscilloscope traces
            y_a = 0.5 + 0.44 * amp * math.sin(u * 7.2 - self._phase * 1.45)
            y_b = 0.5 + 0.42 * amp * math.sin(u * 5.6 + self._phase * 1.15 + 1.3)

            px = area.left() + c * dx
            for r in range(rows):
                v = r / max(1, rows - 1)
                py = area.top() + r * dy
                d_a = abs(v - y_a)
                d_b = abs(v - y_b)
                b_a = math.exp(-(d_a * d_a) / 0.042)
                b_b = math.exp(-(d_b * d_b) / 0.052) * 0.85
                bright = max(b_a, b_b)

                if b_a >= b_b:
                    col = QColor(rec_col)
                else:
                    col = QColor(secondary_col)

                alpha = int(dim_alpha + (255 - dim_alpha) * min(1.0, bright))
                col.setAlpha(alpha)
                rad = 1.15 + 1.15 * min(1.0, bright)
                painter.setBrush(col)
                painter.drawEllipse(QPointF(px, py), rad, rad)

    def _draw_wave_visualizer(self, painter: QPainter, area: QRectF) -> None:
        """Fluid dual harmonic glowing Bezier voice wave."""
        mid_y = area.center().y()
        max_amp = area.height() * 0.46
        amp = max(2.2, (0.16 + self._smooth_level * 0.92) * max_amp)
        steps = 28
        primary_col, secondary_col = self._recording_viz_colors()

        for layer_idx, (phase_mult, freq_mult, width, alpha, base_qcol) in enumerate(
            [
                (1.1, 4.5, 1.8, 130, secondary_col),
                (-1.55, 6.2, 2.3, 245, primary_col),
            ]
        ):
            path = QPainterPath()
            for i in range(steps + 1):
                u = i / steps
                env = math.sin(u * math.pi) ** 1.1
                x = area.left() + u * area.width()
                y = mid_y + math.sin(u * freq_mult + self._phase * phase_mult + layer_idx) * amp * env
                if i == 0:
                    path.moveTo(x, y)
                else:
                    path.lineTo(x, y)
            col = QColor(base_qcol)
            col.setAlpha(alpha)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(col, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            painter.drawPath(path)

    def _draw_bars_visualizer(self, painter: QPainter, area: QRectF) -> None:
        """Smooth 7-bar rounded equalizer with glow."""
        n = len(self._bars)
        bar_w = 3.6
        gap = max(2.5, (area.width() - n * bar_w) / max(1, n - 1))
        gap = min(gap, 7.0)
        total_w = n * bar_w + (n - 1) * gap
        start_x = area.left() + max(0.0, (area.width() - total_w) / 2.0)
        max_h = area.height()
        mid_y = area.center().y()

        painter.setPen(Qt.PenStyle.NoPen)
        bar_col, _ = self._recording_viz_colors()
        for i, level in enumerate(self._bars):
            h = max(4.0, level * max_h)
            x = start_x + i * (bar_w + gap)
            bar_rect = QRectF(x, mid_y - h / 2.0, bar_w, h)
            painter.setBrush(bar_col)
            painter.drawRoundedRect(bar_rect, bar_w / 2.0, bar_w / 2.0)

    def _draw_transcribing_anim(self, painter: QPainter, area: QRectF) -> None:
        text_rect = QRectF(area.left(), area.top() + 5.0, area.width(), 20.0)
        dots_y = area.bottom() - 12.0
        self._draw_label(painter, text_rect, self._status_text or t("float_transcribing"), QColor(self._theme.text))

        # Shimmering 9-dot scanner wave in theme accent color while transcribing
        n_dots = 9
        spacing = min(11.0, (area.width() - 8.0) / max(1, n_dots - 1))
        x0 = area.left() + 4.0
        scan = (math.sin(self._phase * 1.15) * 0.5 + 0.5) * (n_dots - 1)
        painter.setPen(Qt.PenStyle.NoPen)
        dot_base = QColor(self._theme.accent if self._theme.is_light else self._theme.accent_light)
        for i in range(n_dots):
            dist = abs(i - scan)
            glow = math.exp(-(dist * dist) / 2.4)
            col = QColor(dot_base)
            col.setAlpha(int(55 + 200 * glow))
            painter.setBrush(col)
            r = 1.6 + 1.3 * glow
            painter.drawEllipse(QPointF(x0 + i * spacing, dots_y), r, r)

    def _draw_loading_progress(self, painter: QPainter, area: QRectF) -> None:
        text_rect = QRectF(area.left(), area.top() + 5.0, area.width(), 22.0)
        bar_rect = QRectF(area.left(), area.bottom() - 13.0, area.width() - 2.0, 4.5)
        lbl_col = QColor(self._theme.text)

        if self._load_progress is not None:
            label = self._status_text or t("float_loading_pct", pct=self._load_progress)
            self._draw_label(painter, text_rect, label, lbl_col)
        else:
            self._draw_spinner_text(painter, text_rect, self._status_text or t("float_loading"))

        painter.setPen(Qt.PenStyle.NoPen)
        track_col = QColor(0, 0, 0, 32) if self._theme.is_light else QColor(255, 255, 255, 36)
        painter.setBrush(track_col)
        painter.drawRoundedRect(bar_rect, 2.2, 2.2)

        painter.setBrush(QColor(self._theme.accent if self._theme.is_light else self._theme.accent_light))
        if self._load_progress is not None:
            fill_w = max(4.0 if self._load_progress > 0 else 0.0, bar_rect.width() * (self._load_progress / 100.0))
            if fill_w > 0:
                painter.drawRoundedRect(QRectF(bar_rect.left(), bar_rect.top(), fill_w, bar_rect.height()), 2.2, 2.2)
        else:
            seg_w = bar_rect.width() * 0.34
            pos = (0.5 + 0.5 * math.sin(self._phase * 0.9)) * (bar_rect.width() - seg_w)
            painter.drawRoundedRect(QRectF(bar_rect.left() + pos, bar_rect.top(), seg_w, bar_rect.height()), 2.2, 2.2)

    def _draw_spinner_text(self, painter: QPainter, area: QRectF, text: str) -> None:
        dots = "." * (int(self._phase / 1.8) % 4)
        base = text.rstrip(".")
        shown = f"{base}{dots}"
        self._draw_label(painter, area, shown, QColor(self._theme.text))

    def _draw_label(self, painter: QPainter, area: QRectF, text: str, color: QColor) -> None:
        font = QFont("Segoe UI", 9)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(color)
        elided = painter.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, int(area.width()))
        painter.drawText(area, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, elided)
