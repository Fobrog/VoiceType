"""Always-on-top, non-focus-stealing animated floating HUD pill with Dot Scope, Wave, Bars & full customization."""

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
    QFontMetrics,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import QApplication, QWidget

from voicetype.i18n import get_language, t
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

HUD_ANIMATIONS = ("dot_scope", "wave", "bars", "none")
HUD_POSITIONS = ("bottom", "top", "cursor", "custom")
HUD_SIZES = ("compact", "medium", "wide")
HUD_SHAPES = ("pill", "rounded", "bar")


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
        hud_options: Optional[dict] = None,
        embedded: bool = False,
        parent: Optional[QWidget] = None,
    ) -> None:
        self._embedded: bool = bool(embedded)
        if self._embedded:
            super().__init__(parent)
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
            self.setMouseTracking(True)
        else:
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

        self._theme: ThemePalette = theme or resolve_theme()
        self._anim_style: str = animation_style if animation_style in HUD_ANIMATIONS else "dot_scope"
        self._position_mode: str = position_mode if position_mode in HUD_POSITIONS else "bottom"
        self._custom_pos: Optional[QPoint] = None

        # Customizable HUD options (defaults match AppConfig)
        self._hud_show_mic: bool = True
        self._hud_show_text: bool = True
        self._hud_show_hotkey: bool = True
        self._hud_show_timer: bool = False
        self._hud_show_lang: bool = False
        self._hud_glow: bool = True
        self._hud_show_border: bool = True
        self._hud_size: str = "medium"
        self._hud_shape: str = "pill"
        self._hud_opacity: int = 95
        self._active_lang: str = ""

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
        self._pending_idle_on_hide: bool = False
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

        if hud_options:
            self.apply_hud_options(hud_options)
        else:
            self._recompute_size()
            if not self._embedded:
                self.setWindowOpacity(self._effective_opacity())
                self._apply_position_mode()

    # --- HUD Customization & Layout Sizing ---

    @staticmethod
    def _clamp_opacity(value) -> int:
        try:
            if isinstance(value, bool):
                return 95
            v = int(value)
        except (TypeError, ValueError):
            return 95
        return max(40, min(100, v))

    def _effective_opacity(self) -> float:
        return max(0.0, min(1.0, self._appear_t * (self._hud_opacity / 100.0)))

    def _display_lang_code(self) -> str:
        if self._active_lang:
            return self._active_lang
        try:
            cur = (get_language() or "en").strip().upper()
            return cur[:2] if cur else "EN"
        except Exception:
            return "EN"

    def _compute_target_size(self) -> tuple[int, int]:
        if self._hud_shape == "bar":
            if self._hud_size == "compact":
                return (140, 14)
            if self._hud_size == "wide":
                return (220, 18)
            return (176, 16)

        if self._hud_size == "compact":
            margin = 4
            if self._hud_show_text and self._hud_show_hotkey:
                h = 48
            elif not self._hud_show_mic and not self._hud_show_text:
                h = 38
            else:
                h = 40
            circle_d = 26 if h >= 44 else 24
            mic_block = (circle_d + 8) if self._hud_show_mic else 0
            pad_l = 7 if self._hud_show_mic else 12
            pad_r = 10 if self._hud_show_mic else 12
        elif self._hud_size == "wide":
            margin = 5
            h = 50 if (not self._hud_show_mic and not self._hud_show_text) else 58
            circle_d = 36
            mic_block = (circle_d + 10) if self._hud_show_mic else 0
            pad_l = 8 if self._hud_show_mic else 16
            pad_r = 14 if self._hud_show_mic else 16
        else:  # medium
            margin = 5
            h = 46 if (not self._hud_show_mic and not self._hud_show_text) else 54
            circle_d = 32
            mic_block = (circle_d + 8) if self._hud_show_mic else 0
            pad_l = 8 if self._hud_show_mic else 14
            pad_r = 12 if self._hud_show_mic else 14

        if self._hud_show_text:
            content_w = {"compact": 116, "medium": 144, "wide": 168}[self._hud_size]
            if self._anim_style == "none":
                f_rec = QFont("Segoe UI")
                f_rec.setPointSizeF(8.5 if self._hud_size == "compact" else (9.5 if self._hud_size == "wide" else 9.0))
                f_rec.setWeight(QFont.Weight.DemiBold)
                rec_txt_w = QFontMetrics(f_rec).horizontalAdvance(t("status_recording"))
                content_w = max(content_w, min(220, int(math.ceil(rec_txt_w)) + 26))
        elif self._anim_style == "none":
            content_w = {"compact": 26, "medium": 30, "wide": 38}[self._hud_size]
        else:
            content_w = {"compact": 96, "medium": 118, "wide": 148}[self._hud_size]

        timer_extra = 0
        if self._hud_show_timer:
            if (not self._hud_show_text) or self._hud_size == "compact" or self._anim_style == "none":
                timer_extra = {"compact": 38, "medium": 42, "wide": 46}[self._hud_size]
            else:
                timer_extra = 20

        lang_extra = 0
        if self._hud_show_lang:
            base_lang = {"compact": 32, "medium": 36, "wide": 40}[self._hud_size]
            if len(self._display_lang_code()) > 2:
                base_lang += 12
            lang_extra = base_lang

        w = margin * 2 + pad_l + mic_block + content_w + timer_extra + lang_extra + pad_r
        return (int(w), int(h))

    def _recompute_size(self) -> bool:
        w, h = self._compute_target_size()
        changed = (w != self.width()) or (h != self.height())
        if changed:
            self.setFixedSize(w, h)
        return changed

    def apply_hud_options(self, opts: dict) -> None:
        """Apply partial or full HUD customization options live, resizing & re-centering cleanly."""
        if not isinstance(opts, dict):
            return
        if "hud_show_mic" in opts:
            self._hud_show_mic = bool(opts["hud_show_mic"])
        if "hud_show_text" in opts:
            self._hud_show_text = bool(opts["hud_show_text"])
        if "hud_show_hotkey" in opts:
            self._hud_show_hotkey = bool(opts["hud_show_hotkey"])
        if "hud_show_timer" in opts:
            self._hud_show_timer = bool(opts["hud_show_timer"])
        if "hud_show_lang" in opts:
            self._hud_show_lang = bool(opts["hud_show_lang"])
        if "hud_glow" in opts:
            self._hud_glow = bool(opts["hud_glow"])
        if "hud_show_border" in opts:
            self._hud_show_border = bool(opts["hud_show_border"])
        if "hud_size" in opts:
            sz = str(opts["hud_size"] or "").strip().lower()
            self._hud_size = sz if sz in HUD_SIZES else "medium"
        if "hud_shape" in opts:
            sh = str(opts["hud_shape"] or "").strip().lower()
            self._hud_shape = sh if sh in HUD_SHAPES else "pill"
        if "hud_opacity" in opts:
            self._hud_opacity = self._clamp_opacity(opts["hud_opacity"])
        if "hud_animation" in opts:
            anim = str(opts["hud_animation"] or "").strip().lower()
            self._anim_style = anim if anim in HUD_ANIMATIONS else "dot_scope"
        if "hud_position" in opts:
            pos = str(opts["hud_position"] or "").strip().lower()
            if pos in HUD_POSITIONS:
                self._position_mode = pos

        self._recompute_size()
        if not self._embedded:
            if not self._hiding_anim:
                self.setWindowOpacity(self._effective_opacity())
            self._apply_position_mode()
        self.update()

    def set_active_language(self, lang_code: str) -> None:
        """Update the compact active language chip (e.g. 'ru' -> 'RU', 'en' -> 'EN', 'uk' -> 'UK')."""
        raw = (lang_code or "").strip().lower()
        if raw in ("", "auto", "keyboard"):
            new_val = ""
        elif raw == "auto_all":
            new_val = "AUTO"
        elif raw in ("ru_en", "ru/en"):
            new_val = "RU/EN"
        else:
            new_val = raw.replace("_", "/").upper()[:5]

        if new_val == self._active_lang:
            return
        self._active_lang = new_val
        if self._hud_show_lang:
            if self._recompute_size():
                self._apply_position_mode()
        self.update()

    def _screen_for_point(self, pt: QPoint):
        for screen in QApplication.screens():
            if screen.availableGeometry().contains(pt):
                return screen
        return QApplication.primaryScreen()

    def _apply_position_mode(self) -> None:
        if self._embedded:
            return
        if self._position_mode == "custom" and self._custom_pos is not None:
            p = self._custom_pos
            for screen in QApplication.screens():
                geo = screen.availableGeometry()
                if geo.contains(p.x() + self.width() // 2, p.y() + self.height() // 2):
                    cx = max(geo.left() + 4, min(p.x(), geo.right() - self.width() - 4))
                    cy = max(geo.top() + 4, min(p.y(), geo.bottom() - self.height() - 4))
                    self.move(int(cx), int(cy))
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
            y = geo.y() + (12 if self._hud_shape == "bar" else 18)
        else:
            y = geo.y() + geo.height() - self.height() - (16 if self._hud_shape == "bar" else 28)
        self.move(x, y)

    def _set_default_position(self) -> None:
        self._apply_position_mode()

    def restore_position(self, x: Optional[int], y: Optional[int]) -> None:
        if x is not None and y is not None:
            self._custom_pos = QPoint(int(x), int(y))
        self._apply_position_mode()

    def set_animation_style(self, style: str) -> None:
        self._anim_style = style if style in HUD_ANIMATIONS else "dot_scope"
        if self._recompute_size():
            self._apply_position_mode()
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
        self._pending_idle_on_hide = False
        self.ensure_on_screen()
        if was_hidden and animate:
            self._appear_t = 0.0
            self._appear_target = 1.0
            self.setWindowOpacity(max(0.02, 0.05 * (self._hud_opacity / 100.0)))
        else:
            self._appear_t = 1.0
            self._appear_target = 1.0
            self.setWindowOpacity(self._effective_opacity())
        if not self.isVisible():
            self.show()
        self.raise_topmost()
        QTimer.singleShot(0, self.raise_topmost)
        self._sync_anim_timer()

    def _reset_to_idle_now(self) -> None:
        """Silently reset internal visual state to IDLE (used once fully hidden)."""
        self._flash_timer.stop()
        self._pending_idle_on_hide = False
        self._recording_preview_active = False
        self._state = self.STATE_IDLE
        self._status_text = ""
        self._level = 0.0
        self._smooth_level = 0.0
        self._locked = False
        self._load_progress = None
        self._state_pulse = 0.0

    def hide_animated(self, *, reset_to_idle: bool = False) -> None:
        """Smoothly fade out the pill and hide once transparent (0% idle CPU).

        When reset_to_idle=True, keeps the current visual state (e.g. red recording
        or green Done) throughout the fade-out so the purple IDLE pill never flashes
        behind it, then resets to STATE_IDLE cleanly once invisible.
        """
        self._flash_timer.stop()
        if not self.isVisible():
            if reset_to_idle:
                self._reset_to_idle_now()
            return
        if reset_to_idle:
            self._pending_idle_on_hide = True
            self._recording_preview_active = False
        self._hiding_anim = True
        self._appear_target = 0.0
        self._sync_anim_timer()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._embedded:
            hwnd = int(self.winId())
            _apply_noactivate_style(hwnd)
            _raise_hwnd_topmost_noactivate(hwnd)
        self._sync_anim_timer()

    def hideEvent(self, event) -> None:
        self._hiding_anim = False
        self._appear_t = 1.0
        self._appear_target = 1.0
        if self._pending_idle_on_hide:
            self._reset_to_idle_now()
        super().hideEvent(event)
        self._sync_anim_timer()

    def nativeEvent(self, eventType, message):
        if (not self._embedded) and eventType in (b"windows_generic_MSG", "windows_generic_MSG"):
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
        """Toggle a gentle synthetic voice animation while previewing recording colors/HUD in Settings."""
        self._recording_preview_active = bool(active)
        if active:
            self._pending_idle_on_hide = False
            self._state = self.STATE_RECORDING
            self._status_text = ""
            self._rec_start_time = time.monotonic() - 4.0
            self._state_pulse = 0.75
            self._level = 0.58
            if self._smooth_level < 0.35:
                self._smooth_level = 0.58
            self._energy_history = [
                0.42 + 0.26 * (0.5 + 0.5 * math.sin(i * 0.45))
                for i in range(len(self._energy_history))
            ]
        elif self._state == self.STATE_RECORDING:
            self._state = self.STATE_IDLE
            self._status_text = ""
            self._level = 0.0
            self._smooth_level = 0.0
        self._sync_anim_timer()
        self.update()

    def set_state(self, state: str, message: str = "", flash_ms: int = 0) -> None:
        self._flash_timer.stop()
        self._recording_preview_active = False
        self._pending_idle_on_hide = False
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
            self.flash_finished.emit()
            if self._hiding_anim:
                return
            if not self.isVisible():
                if self._state in (self.STATE_DONE, self.STATE_ERROR):
                    self._reset_to_idle_now()
                return
            if self._state in (self.STATE_DONE, self.STATE_ERROR):
                self._state = self.STATE_IDLE
                self._status_text = ""
                self._state_pulse = 0.0
                self._sync_anim_timer()
                self.update()

    def _close_button_rect(self) -> QRectF:
        if self._hud_shape == "bar":
            inner_h = max(8.0, self.height() - 4.0)
            d = max(7.0, min(11.0, inner_h - 2.0))
            return QRectF(self.width() - d - 6.0, (self.height() - d) / 2.0, d, d)
        if self.width() < 76:
            d = 18.0 if self.height() >= 38 else 16.0
            return QRectF((self.width() - d) / 2.0, (self.height() - d) / 2.0, d, d)
        if self.width() >= 100 and self.height() >= 44:
            return QRectF(self.width() - 31.0, (self.height() - 20.0) / 2.0, 20.0, 20.0)
        d = 18.0 if self.height() >= 38 else 16.0
        right_inset = 9.0 if self.width() >= 80 else 7.0
        return QRectF(self.width() - d - right_inset, (self.height() - d) / 2.0, d, d)

    def _show_close_button(self) -> bool:
        return (not self._embedded) and self._hovered and self._state == self.STATE_IDLE and not self._dragging

    def _tick_animation(self) -> None:
        self._phase += 0.11

        # Smooth spring-like reveal / fade-out multiplied by user HUD opacity
        if abs(self._appear_t - self._appear_target) > 0.006:
            step = 0.22 if self._appear_target > self._appear_t else 0.26
            self._appear_t += (self._appear_target - self._appear_t) * step
            if abs(self._appear_t - self._appear_target) <= 0.015:
                self._appear_t = self._appear_target
            if not self._embedded:
                self.setWindowOpacity(self._effective_opacity())
        if self._hiding_anim and self._appear_t <= 0.02:
            self._hiding_anim = False
            self.hide()
            return

        if self._state_pulse > 0.005:
            self._state_pulse *= 0.86
            if self._state_pulse < 0.01:
                self._state_pulse = 0.0

        if self._state == self.STATE_RECORDING:
            if self._hiding_anim:
                self._level = 0.0
            elif self._recording_preview_active:
                # Smooth breathing waveform during Settings HUD/color preview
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
        if self._embedded:
            super().mousePressEvent(event)
            return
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
        if self._embedded:
            super().mouseMoveEvent(event)
            return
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
        if self._embedded:
            super().mouseReleaseEvent(event)
            return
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

    def _resolve_state_colors(self):
        th = self._theme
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

        return accent, bg_top, bg_bot, border_color, icon_fg, circle_rim, rec_dark_on_dark, rec_light_on_light

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        if self._embedded:
            painter.setOpacity(self._effective_opacity())

        # Gentle spring scale & vertical slide during reveal/state transitions
        if self._appear_t < 0.999 or self._state_pulse > 0.005:
            t_ease = 1.0 - (1.0 - self._appear_t) ** 3
            scale = 0.86 + 0.14 * t_ease + 0.025 * self._state_pulse
            slide_y = (1.0 - t_ease) * (-5.0 if self._position_mode == "top" else 5.0)
            cx_w, cy_w = self.width() / 2.0, self.height() / 2.0
            painter.translate(cx_w, cy_w + slide_y)
            painter.scale(scale, scale)
            painter.translate(-cx_w, -cy_w)

        if self._hud_shape == "bar":
            self._paint_bar_shape(painter)
            return

        th = self._theme
        margin = 4.0 if self._hud_size == "compact" else 5.0
        rect = QRectF(margin, margin, self.width() - margin * 2.0, self.height() - margin * 2.0)
        radius = rect.height() / 2.0 if self._hud_shape == "pill" else min(12.0, rect.height() / 2.0)

        (
            accent,
            bg_top,
            bg_bot,
            border_color,
            icon_fg,
            circle_rim,
            rec_dark_on_dark,
            rec_light_on_light,
        ) = self._resolve_state_colors()

        # Soft layered ambient glow ring (omitted cleanly when hud_glow=False)
        if self._hud_glow:
            glow_base = (
                border_color
                if (self._state == self.STATE_RECORDING and (rec_dark_on_dark or rec_light_on_light))
                else accent
            )
            for spread, alpha_base in ((2.6, 24), (1.2, 42)):
                glow_path = QPainterPath()
                glow_path.addRoundedRect(
                    rect.adjusted(-spread, -spread, spread, spread),
                    radius + spread,
                    radius + spread,
                )
                glow_col = QColor(glow_base)
                glow_col.setAlpha(alpha_base + (24 if self._state == self.STATE_RECORDING else 0))
                painter.fillPath(glow_path, glow_col)

        # Glass body
        pill_path = QPainterPath()
        pill_path.addRoundedRect(rect, radius, radius)
        grad = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        grad.setColorAt(0.0, bg_top)
        grad.setColorAt(1.0, bg_bot)
        painter.fillPath(pill_path, grad)

        # Subtle top glass specular highlight & crisp outline border (omitted when hud_show_border=False)
        if self._hud_show_border:
            painter.save()
            painter.setClipPath(pill_path)
            hl_col = QColor(255, 255, 255, 42 if th.is_light else 20)
            painter.fillRect(QRectF(rect.left(), rect.top(), rect.width(), 1.5), hl_col)
            painter.restore()

            # Crisp border (1.5px when hud_glow=False for razor-sharp edge definition)
            painter.setPen(QPen(border_color, 1.5 if not self._hud_glow else 1.4))
            painter.drawPath(pill_path)

        # Optional left circular icon badge (reclaims space cleanly when hud_show_mic=False)
        if self._hud_size == "compact":
            circle_d = 26.0 if self.height() >= 44 else 24.0
            pad_l = 7.0 if self._hud_show_mic else 12.0
            pad_r = 10.0 if self._hud_show_mic else 12.0
            mic_gap = 8.0
        elif self._hud_size == "wide":
            circle_d = 36.0
            pad_l = 8.0 if self._hud_show_mic else 16.0
            pad_r = 14.0 if self._hud_show_mic else 16.0
            mic_gap = 10.0
        else:
            circle_d = 32.0
            pad_l = 8.0 if self._hud_show_mic else 14.0
            pad_r = 12.0 if self._hud_show_mic else 14.0
            mic_gap = 8.0

        if self._hud_show_mic:
            cx = rect.left() + pad_l + circle_d / 2.0
            cy = rect.center().y()
            circle_rect = QRectF(cx - circle_d / 2.0, cy - circle_d / 2.0, circle_d, circle_d)

            if self._state == self.STATE_RECORDING and self._hud_glow:
                # Double concentric voice-reactive halo (contrast-safe for black on dark & white on light)
                halo_base = (
                    QColor(228, 228, 231)
                    if rec_dark_on_dark
                    else (QColor(30, 41, 59) if rec_light_on_light else QColor(th.recording))
                )
                for mult, alpha in (
                    (1.0, 62 if not rec_light_on_light else 38),
                    (1.7, 26 if not rec_light_on_light else 18),
                ):
                    halo_r = circle_d / 2.0 + (2.0 + 3.8 * self._smooth_level) * mult
                    halo_col = QColor(halo_base)
                    halo_col.setAlpha(alpha)
                    painter.setBrush(halo_col)
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.drawEllipse(QPointF(cx, cy), halo_r, halo_r)

            painter.setBrush(accent)
            painter.setPen(
                QPen(circle_rim, 1.35)
                if (circle_rim is not None and self._hud_show_border)
                else Qt.PenStyle.NoPen
            )
            painter.drawEllipse(circle_rect)

            self._draw_circle_icon(painter, cx, cy, icon_fg, scale=circle_d / 32.0)
            content_left = rect.left() + pad_l + circle_d + mic_gap
        else:
            content_left = rect.left() + pad_l

        content_right = rect.right() - pad_r

        # Optional language badge chip on the right (temporarily yields to hover close button in idle)
        if self._hud_show_lang and not self._show_close_button():
            lang_txt = self._display_lang_code()
            chip_font = QFont("Segoe UI")
            chip_font.setPointSizeF(6.8 if self._hud_size == "compact" else (7.6 if self._hud_size == "wide" else 7.2))
            chip_font.setWeight(QFont.Weight.Bold)
            fm_chip = QFontMetrics(chip_font)
            base_h = 18.0 if self._hud_size == "compact" else (22.0 if self._hud_size == "wide" else 20.0)
            chip_h = min(rect.height() - 4.0, max(base_h, float(fm_chip.height()) + 4.0))
            min_w = 24.0 if self._hud_size == "compact" else 26.0
            chip_w = max(min_w, float(fm_chip.horizontalAdvance(lang_txt)) + 10.0)
            chip_rect = QRectF(content_right - chip_w, rect.center().y() - chip_h / 2.0, chip_w, chip_h)
            self._draw_lang_chip(painter, chip_rect, lang_txt, chip_font)
            content_right = chip_rect.left() - 6.0

        if self._show_close_button():
            cr = self._close_button_rect()
            if self._hud_show_text:
                content_right = min(content_right, cr.left() - 5.0)

        content_rect = QRectF(
            content_left,
            rect.top(),
            max(12.0, content_right - content_left),
            rect.height(),
        )

        # Draw main content according to state
        if self._state == self.STATE_RECORDING:
            self._draw_recording_visualizer(painter, content_rect)
        elif self._state == self.STATE_TRANSCRIBING:
            self._draw_transcribing_anim(painter, content_rect)
        elif self._state == self.STATE_LOADING:
            self._draw_loading_progress(painter, content_rect)
        elif self._state == self.STATE_DONE:
            done_col = QColor(6, 95, 70) if th.is_light else QColor(167, 243, 208)
            if self._hud_show_text:
                self._draw_label(
                    painter,
                    content_rect,
                    self._status_text or t("float_done"),
                    done_col,
                    centered=(not self._hud_show_mic),
                )
            else:
                self._draw_minimal_state_indicator(painter, content_rect, QColor(16, 185, 129), kind="done")
        elif self._state == self.STATE_ERROR:
            err_col = QColor(154, 52, 18) if th.is_light else QColor(254, 215, 170)
            if self._hud_show_text:
                self._draw_label(
                    painter,
                    content_rect,
                    self._status_text or t("float_error"),
                    err_col,
                    centered=(not self._hud_show_mic),
                )
            else:
                self._draw_minimal_state_indicator(painter, content_rect, QColor(249, 115, 22), kind="error")
        else:  # STATE_IDLE
            self._draw_idle_content(painter, content_rect, accent)

        if self._show_close_button():
            self._draw_close_button(painter)

    def _paint_bar_shape(self, painter: QPainter) -> None:
        """Render the ultra-sleek thin edge glow bar shape with zero mic/text clutter."""
        th = self._theme
        mx, my = 4.0, 2.0
        rect = QRectF(mx, my, self.width() - mx * 2.0, self.height() - my * 2.0)
        radius = rect.height() / 2.0

        (
            accent,
            bg_top,
            bg_bot,
            border_color,
            _icon_fg,
            _circle_rim,
            rec_dark_on_dark,
            rec_light_on_light,
        ) = self._resolve_state_colors()

        if self._hud_glow:
            glow_base = (
                border_color
                if (self._state == self.STATE_RECORDING and (rec_dark_on_dark or rec_light_on_light))
                else accent
            )
            for spread, alpha_base in ((1.9, 28), (0.9, 48)):
                gp = QPainterPath()
                gp.addRoundedRect(rect.adjusted(-spread, -spread, spread, spread), radius + spread, radius + spread)
                gc = QColor(glow_base)
                gc.setAlpha(alpha_base + (30 if self._state == self.STATE_RECORDING else 0))
                painter.fillPath(gp, gc)

        bar_path = QPainterPath()
        bar_path.addRoundedRect(rect, radius, radius)
        base_grad = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        base_grad.setColorAt(0.0, bg_top)
        base_grad.setColorAt(1.0, bg_bot)
        painter.fillPath(bar_path, base_grad)

        painter.save()
        painter.setClipPath(bar_path)

        if self._state == self.STATE_RECORDING:
            self._paint_bar_recording_anim(painter, rect)
        elif self._state == self.STATE_TRANSCRIBING:
            scan = 0.5 + 0.5 * math.sin(self._phase * 1.15)
            seg_w = rect.width() * 0.36
            sx = rect.left() + scan * (rect.width() - seg_w)
            g = QLinearGradient(sx, 0.0, sx + seg_w, 0.0)
            c0 = QColor(th.accent if th.is_light else th.accent_light)
            c0.setAlpha(0)
            c1 = QColor(th.accent if th.is_light else th.accent_light)
            c1.setAlpha(240)
            g.setColorAt(0.0, c0)
            g.setColorAt(0.5, c1)
            g.setColorAt(1.0, c0)
            painter.fillRect(QRectF(sx, rect.top(), seg_w, rect.height()), g)
        elif self._state == self.STATE_LOADING:
            fill_col = QColor(th.accent if th.is_light else th.accent_light)
            if self._load_progress is not None:
                fw = rect.width() * (self._load_progress / 100.0)
                if fw > 0:
                    painter.fillRect(QRectF(rect.left(), rect.top(), fw, rect.height()), fill_col)
            else:
                seg_w = rect.width() * 0.34
                pos = (0.5 + 0.5 * math.sin(self._phase * 0.9)) * (rect.width() - seg_w)
                painter.fillRect(QRectF(rect.left() + pos, rect.top(), seg_w, rect.height()), fill_col)
        elif self._state == self.STATE_DONE:
            painter.fillRect(rect, QColor(16, 185, 129, 225))
        elif self._state == self.STATE_ERROR:
            painter.fillRect(rect, QColor(249, 115, 22, 225))
        else:
            # Calm centered accent line when idle
            core_w = rect.width() * 0.38
            cx = rect.center().x()
            g = QLinearGradient(cx - core_w / 2.0, 0.0, cx + core_w / 2.0, 0.0)
            c_edge = QColor(th.accent if th.is_light else th.accent_light)
            c_edge.setAlpha(0)
            c_mid = QColor(th.accent if th.is_light else th.accent_light)
            c_mid.setAlpha(155 if self._hovered else 110)
            g.setColorAt(0.0, c_edge)
            g.setColorAt(0.5, c_mid)
            g.setColorAt(1.0, c_edge)
            painter.fillRect(QRectF(cx - core_w / 2.0, rect.top(), core_w, rect.height()), g)

        painter.restore()

        if self._hud_show_border:
            painter.setPen(QPen(border_color, 1.5 if not self._hud_glow else 1.2))
            painter.drawPath(bar_path)

        if self._show_close_button():
            self._draw_close_button(painter)

    def _paint_bar_recording_anim(self, painter: QPainter, rect: QRectF) -> None:
        """Draw the selected voice animation style distinctly inside the thin edge bar."""
        th = self._theme
        primary_col, secondary_col = self._recording_viz_colors()
        pad_x = max(7.0, rect.height() * 0.72)
        viz = QRectF(rect.left() + pad_x, rect.top() + 1.2, max(20.0, rect.width() - pad_x * 2.0), max(6.0, rect.height() - 2.4))
        mid_y = viz.center().y()

        # Subtle center ambient wash so the bar feels alive without drowning out the chosen animation
        ambient_w = viz.width() * (0.55 + 0.35 * min(1.0, self._smooth_level))
        ag = QLinearGradient(viz.center().x() - ambient_w / 2.0, 0.0, viz.center().x() + ambient_w / 2.0, 0.0)
        a_edge = QColor(primary_col)
        a_edge.setAlpha(0)
        a_mid = QColor(primary_col)
        a_mid.setAlpha(28 if not th.is_light else 24)
        ag.setColorAt(0.0, a_edge)
        ag.setColorAt(0.5, a_mid)
        ag.setColorAt(1.0, a_edge)
        painter.fillRect(rect, ag)

        if self._anim_style == "wave":
            # Flowing dual harmonic sine wave spanning the bar
            max_amp = max(2.6, viz.height() * 0.43)
            amp = max(1.9, (0.28 + self._smooth_level * 0.85) * max_amp)
            steps = 36
            for layer_idx, (phase_mult, freq_mult, width, alpha, base_qcol) in enumerate(
                [
                    (1.15, 7.5, 1.35, 130, secondary_col),
                    (-1.65, 10.5, 2.0, 250, primary_col),
                ]
            ):
                path = QPainterPath()
                for i in range(steps + 1):
                    u = i / steps
                    env = math.sin(u * math.pi) ** 0.75
                    x = viz.left() + u * viz.width()
                    y = mid_y + math.sin(u * freq_mult + self._phase * phase_mult + layer_idx * 1.1) * amp * env
                    if i == 0:
                        path.moveTo(x, y)
                    else:
                        path.lineTo(x, y)
                col = QColor(base_qcol)
                col.setAlpha(alpha)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(QPen(col, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                painter.drawPath(path)
        elif self._anim_style == "bars":
            # Crisp symmetric vertical mini-equalizer bars across the bar
            n_bars = max(13, min(25, int(round(viz.width() / 6.8))))
            if n_bars % 2 == 0:
                n_bars += 1
            bar_w = 2.6 if self._hud_size == "compact" else (3.2 if self._hud_size == "wide" else 2.9)
            gap = max(2.0, (viz.width() - n_bars * bar_w) / max(1, n_bars - 1))
            total_w = n_bars * bar_w + (n_bars - 1) * gap
            start_x = viz.center().x() - total_w / 2.0
            max_h = max(6.0, viz.height())
            hist_len = len(self._energy_history)
            painter.setPen(Qt.PenStyle.NoPen)
            for i in range(n_bars):
                u = i / max(1, n_bars - 1)
                env = 0.28 + 0.72 * (math.sin(u * math.pi) ** 0.85)
                h_idx = min(hist_len - 1, int(u * (hist_len - 1)))
                wave_mod = 0.52 + 0.48 * abs(math.sin(self._phase * 1.7 + i * 0.72))
                energy = max(self._smooth_level * 0.85, self._energy_history[h_idx])
                lvl = max(0.20, min(1.0, (0.20 + energy * 0.92) * env * wave_mod))
                h = max(2.2, lvl * max_h)
                col = QColor(primary_col if i % 2 == 0 else blend_hex(primary_col.name(), secondary_col.name(), 0.35))
                col.setAlpha(int(175 + 80 * lvl))
                painter.setBrush(col)
                x = start_x + i * (bar_w + gap)
                painter.drawRoundedRect(QRectF(x, mid_y - h / 2.0, bar_w, h), bar_w / 2.0, bar_w / 2.0)
        elif self._anim_style == "none":
            # Minimal calm centered pulsing recording dot inside the sleek bar
            pulse = 0.5 + 0.5 * math.sin(self._phase * 0.85)
            lift = 0.35 * self._smooth_level
            cx = viz.center().x()
            max_r = max(2.6, min(4.2, viz.height() * 0.40))
            painter.setPen(Qt.PenStyle.NoPen)
            if self._hud_glow:
                outer = QColor(secondary_col)
                outer.setAlpha(int(45 + 45 * pulse))
                painter.setBrush(outer)
                painter.drawEllipse(QPointF(cx, mid_y), max_r * (1.75 + 0.35 * pulse + lift), max_r * (1.25 + 0.25 * pulse))
            painter.setBrush(primary_col)
            r = max_r * (0.76 + 0.16 * pulse)
            painter.drawEllipse(QPointF(cx, mid_y), r, r)
        else:
            # dot_scope: 2-row (or 3-row on wide) braided mini oscilloscope dot matrix
            cols = max(15, min(27, int(round(viz.width() / 6.2))))
            rows = 3 if viz.height() >= 10.5 else 2
            dx = viz.width() / max(1, cols - 1)
            row_span = min(viz.height() - 2.6, 5.4 if rows == 2 else 7.2)
            dy = row_span / max(1, rows - 1)
            y0 = mid_y - row_span / 2.0
            dim_alpha = 32 if not th.is_light else 42
            hist_len = len(self._energy_history)
            painter.setPen(Qt.PenStyle.NoPen)
            for c in range(cols):
                u = c / max(1, cols - 1)
                window = 0.35 + 0.65 * (math.sin(u * math.pi) ** 0.75)
                h_idx = min(hist_len - 1, int(u * (hist_len - 1)))
                amp = (0.28 + 0.72 * max(self._smooth_level * 0.80, self._energy_history[h_idx])) * window
                y_a = 0.5 + 0.48 * amp * math.sin(u * 8.5 - self._phase * 1.55)
                y_b = 0.5 + 0.46 * amp * math.sin(u * 6.4 + self._phase * 1.2 + 1.2)
                px = viz.left() + c * dx
                for r in range(rows):
                    v = r / max(1, rows - 1)
                    py = y0 + r * dy
                    b_a = math.exp(-((v - y_a) ** 2) / 0.11)
                    b_b = math.exp(-((v - y_b) ** 2) / 0.13) * 0.88
                    bright = max(b_a, b_b)
                    col = QColor(primary_col if b_a >= b_b else secondary_col)
                    col.setAlpha(int(dim_alpha + (255 - dim_alpha) * min(1.0, bright)))
                    rad = 0.85 + 1.15 * min(1.0, bright)
                    painter.setBrush(col)
                    painter.drawEllipse(QPointF(px, py), rad, rad)

    def _draw_lang_chip(self, painter: QPainter, chip_rect: QRectF, text: str, font: QFont) -> None:
        th = self._theme
        painter.save()
        if th.is_light:
            bg = QColor(15, 23, 42, 16)
            border = QColor(15, 23, 42, 46)
        else:
            bg = QColor(255, 255, 255, 22)
            border = QColor(255, 255, 255, 52)
        chip_r = 5.0 if self._hud_shape == "rounded" else chip_rect.height() / 2.0
        painter.setBrush(bg)
        painter.setPen(QPen(border, 1.0))
        painter.drawRoundedRect(chip_rect, chip_r, chip_r)
        painter.setFont(font)
        painter.setPen(QColor(th.text))
        painter.drawText(chip_rect, Qt.AlignmentFlag.AlignCenter, text)
        painter.restore()

    def _draw_close_button(self, painter: QPainter) -> None:
        th = self._theme
        cr = self._close_button_rect()
        bg_c = QColor(239, 68, 68, 210) if self._close_hovered else QColor(th.text_subtle)
        if not self._close_hovered:
            bg_c.setAlpha(72)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(bg_c)
        painter.drawEllipse(cr)

        x_pen = QPen(
            QColor(255, 255, 255) if self._close_hovered else QColor(th.text),
            1.15 if cr.width() < 12 else (1.4 if cr.width() < 16 else 1.6),
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
        )
        painter.setPen(x_pen)
        cx_btn = cr.center().x()
        cy_btn = cr.center().y()
        d = max(1.8, cr.width() * 0.20)
        painter.drawLine(QPointF(cx_btn - d, cy_btn - d), QPointF(cx_btn + d, cy_btn + d))
        painter.drawLine(QPointF(cx_btn + d, cy_btn - d), QPointF(cx_btn - d, cy_btn + d))

    def _draw_idle_content(self, painter: QPainter, content_rect: QRectF, accent: QColor) -> None:
        th = self._theme
        if not self._hud_show_text:
            # Minimal glowing indicator dot (guarantees the pill is never blank/empty when mic & text are hidden)
            if self._show_close_button() and self.width() < 76:
                return
            self._draw_minimal_state_indicator(painter, content_rect, accent, kind="idle")
            return

        centered = not self._hud_show_mic
        align = (Qt.AlignmentFlag.AlignHCenter if centered else Qt.AlignmentFlag.AlignLeft) | Qt.AlignmentFlag.AlignVCenter
        title_pt = 8.5 if self._hud_size == "compact" else (9.5 if self._hud_size == "wide" else 9.0)
        sub_pt = 6.8 if self._hud_size == "compact" else (7.5 if self._hud_size == "wide" else 7.0)

        f_title = QFont("Segoe UI")
        f_title.setPointSizeF(title_pt)
        f_title.setWeight(QFont.Weight.DemiBold)

        if self._hud_show_hotkey:
            title_h = 17.5 if self._hud_size == "compact" else (19.0 if self._hud_size == "wide" else 17.0)
            sub_h = 14.0 if self._hud_size == "compact" else (16.0 if self._hud_size == "wide" else 15.0)
            total_h = title_h + sub_h
            top_y = content_rect.center().y() - total_h / 2.0
            title_rect = QRectF(content_rect.left(), top_y, content_rect.width(), title_h)
            sub_rect = QRectF(content_rect.left(), top_y + title_h, content_rect.width(), sub_h)

            painter.setFont(f_title)
            painter.setPen(QColor(th.text))
            elided_t = painter.fontMetrics().elidedText(t("float_title"), Qt.TextElideMode.ElideRight, int(title_rect.width()))
            painter.drawText(title_rect, align, elided_t)

            f_sub = QFont("Segoe UI")
            f_sub.setPointSizeF(sub_pt)
            painter.setFont(f_sub)
            painter.setPen(QColor(th.text_subtle))
            elided_s = painter.fontMetrics().elidedText(self._hotkey_label, Qt.TextElideMode.ElideRight, int(sub_rect.width()))
            painter.drawText(sub_rect, align, elided_s)
        else:
            # Vertically center main title cleanly when hotkey hint is hidden
            painter.setFont(f_title)
            painter.setPen(QColor(th.text))
            elided_t = painter.fontMetrics().elidedText(t("float_title"), Qt.TextElideMode.ElideRight, int(content_rect.width()))
            painter.drawText(content_rect, align, elided_t)

    def _draw_minimal_state_indicator(
        self,
        painter: QPainter,
        area: QRectF,
        color: QColor,
        *,
        kind: str = "idle",
    ) -> None:
        painter.save()
        cx, cy = area.center().x(), area.center().y()

        if kind == "done" and not self._hud_show_mic:
            pen = QPen(color, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            path = QPainterPath()
            path.moveTo(cx - 5.5, cy + 0.5)
            path.lineTo(cx - 1.5, cy + 4.5)
            path.lineTo(cx + 6.0, cy - 4.0)
            painter.drawPath(path)
            painter.restore()
            return

        if self._hud_glow:
            outer = QColor(color)
            outer.setAlpha(44)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(outer)
            painter.drawEllipse(QPointF(cx, cy), 8.2, 8.2)

            mid = QColor(color)
            mid.setAlpha(95)
            painter.setBrush(mid)
            painter.drawEllipse(QPointF(cx, cy), 5.6, 5.6)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawEllipse(QPointF(cx, cy), 3.6, 3.6)
        painter.restore()

    def _draw_circle_icon(
        self,
        painter: QPainter,
        cx: float,
        cy: float,
        fg_color: QColor,
        *,
        scale: float = 1.0,
    ) -> None:
        painter.save()
        if abs(scale - 1.0) > 0.01:
            painter.translate(cx, cy)
            painter.scale(scale, scale)
            cx, cy = 0.0, 0.0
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
            painter.drawLine(QPointF(cx, cy + 6.0), QPointF(cx, cy + 8.5))
            painter.drawLine(QPointF(cx - 3.0, cy + 8.5), QPointF(cx + 3.0, cy + 8.5))
        painter.restore()

    def _draw_recording_visualizer(self, painter: QPainter, area: QRectF) -> None:
        vpad = 5.0 if self._hud_size == "compact" else 7.0
        if self._hud_show_timer:
            timer_w = 34.0 if self._hud_size == "compact" else 38.0
            viz_w = max(14.0, area.width() - timer_w - 6.0)
            viz_rect = QRectF(area.left(), area.top() + vpad, viz_w, max(12.0, area.height() - vpad * 2.0))
            timer_rect = QRectF(area.right() - timer_w, area.top(), timer_w, area.height())
        else:
            viz_rect = QRectF(area.left(), area.top() + vpad, area.width(), max(12.0, area.height() - vpad * 2.0))
            timer_rect = None

        if self._anim_style == "wave":
            self._draw_wave_visualizer(painter, viz_rect)
        elif self._anim_style == "bars":
            self._draw_bars_visualizer(painter, viz_rect)
        elif self._anim_style == "none":
            self._draw_none_visualizer(painter, viz_rect)
        else:
            self._draw_dot_scope_visualizer(painter, viz_rect)

        if timer_rect is not None:
            if self._recording_preview_active:
                timer_text = "0:04"
            else:
                elapsed = max(0, int(time.monotonic() - self._rec_start_time))
                mins, secs = divmod(elapsed, 60)
                timer_text = f"{mins}:{secs:02d}"

            font = QFont("Segoe UI")
            font.setPointSizeF(8.0 if self._hud_size == "compact" else 8.5)
            font.setWeight(QFont.Weight.DemiBold)
            try:
                if hasattr(font, "setFeature") and hasattr(QFont, "Tag"):
                    font.setFeature(QFont.Tag(b"tnum"), 1)
            except Exception:
                pass
            painter.setFont(font)
            painter.setPen(QColor(self._theme.text))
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

    def _draw_none_visualizer(self, painter: QPainter, area: QRectF) -> None:
        """Calm glowing recording pulse dot (with optional status label when hud_show_text=True)."""
        primary_col, secondary_col = self._recording_viz_colors()
        pulse = 0.5 + 0.5 * math.sin(self._phase * 0.78)
        lift = 0.3 * self._smooth_level
        show_lbl = self._hud_show_text and area.width() >= 58.0

        cy = area.center().y()
        cx = (area.left() + 7.0) if show_lbl else area.center().x()

        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        if self._hud_glow:
            outer = QColor(secondary_col)
            outer.setAlpha(int(36 + 34 * pulse))
            painter.setBrush(outer)
            painter.drawEllipse(QPointF(cx, cy), 7.5 + 2.6 * pulse + 2.2 * lift, 7.5 + 2.6 * pulse + 2.2 * lift)

            mid = QColor(primary_col)
            mid.setAlpha(int(90 + 45 * pulse))
            painter.setBrush(mid)
            painter.drawEllipse(QPointF(cx, cy), 5.0 + 1.1 * pulse, 5.0 + 1.1 * pulse)

        painter.setBrush(primary_col)
        painter.drawEllipse(QPointF(cx, cy), 3.6 + 0.45 * pulse, 3.6 + 0.45 * pulse)
        painter.restore()

        if show_lbl:
            lbl_left = cx + 10.0
            lbl_rect = QRectF(lbl_left, area.top() - 4.0, max(10.0, area.right() - lbl_left), area.height() + 8.0)
            rec_label = t("status_recording") if (self._recording_preview_active or not self._status_text) else self._status_text
            self._draw_label(
                painter,
                lbl_rect,
                rec_label,
                QColor(self._theme.text),
                centered=False,
            )

    def _draw_dot_scope_visualizer(self, painter: QPainter, area: QRectF) -> None:
        """Hex-inspired 2D Dot Scope: matrix of glowing dots illuminated by braided voice waves."""
        cols = max(8, min(22, int(round(area.width() / 6.2))))
        rows = 4 if area.height() < 20.0 else 5
        r_scale = 0.86 if area.height() < 20.0 else 1.0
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
                rad = (1.15 + 1.15 * min(1.0, bright)) * r_scale
                painter.setBrush(col)
                painter.drawEllipse(QPointF(px, py), rad, rad)

    def _draw_wave_visualizer(self, painter: QPainter, area: QRectF) -> None:
        """Fluid dual harmonic glowing Bezier voice wave."""
        mid_y = area.center().y()
        max_amp = max(3.5, area.height() * 0.44)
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
        """Smooth rounded equalizer with adaptive bar count for compact & wide HUDs."""
        levels = self._bars if area.width() >= 48.0 else self._bars[1:-1]
        n = len(levels)
        bar_w = 3.0 if area.height() < 22.0 else 3.6
        gap = max(2.0, (area.width() - n * bar_w) / max(1, n - 1))
        gap = min(gap, 7.0)
        total_w = n * bar_w + (n - 1) * gap
        start_x = area.left() + max(0.0, (area.width() - total_w) / 2.0)
        max_h = area.height()
        mid_y = area.center().y()

        painter.setPen(Qt.PenStyle.NoPen)
        bar_col, _ = self._recording_viz_colors()
        for i, level in enumerate(levels):
            h = max(4.0, level * max_h)
            x = start_x + i * (bar_w + gap)
            bar_rect = QRectF(x, mid_y - h / 2.0, bar_w, h)
            painter.setBrush(bar_col)
            painter.drawRoundedRect(bar_rect, bar_w / 2.0, bar_w / 2.0)

    def _draw_transcribing_anim(self, painter: QPainter, area: QRectF) -> None:
        centered = not self._hud_show_mic
        if self._hud_show_text:
            text_rect = QRectF(area.left(), area.top() + 5.0, area.width(), 20.0)
            dots_y = area.bottom() - 12.0
            self._draw_label(
                painter,
                text_rect,
                self._status_text or t("float_transcribing"),
                QColor(self._theme.text),
                centered=centered,
            )
        else:
            dots_y = area.center().y()

        # Shimmering scanner wave in theme accent color while transcribing
        n_dots = max(5, min(9, int(max(36.0, area.width()) / 11.0)))
        spacing = min(11.0, max(5.5, (area.width() - 8.0) / max(1, n_dots - 1)))
        total_span = (n_dots - 1) * spacing
        if centered or not self._hud_show_text:
            x0 = area.center().x() - total_span / 2.0
        else:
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
        if self._hud_show_text:
            text_rect = QRectF(area.left(), area.top() + 5.0, area.width(), 22.0)
            bar_rect = QRectF(area.left(), area.bottom() - 13.0, max(12.0, area.width() - 2.0), 4.5)
            lbl_col = QColor(self._theme.text)
            centered = not self._hud_show_mic
            if self._load_progress is not None:
                label = self._status_text or t("float_loading_pct", pct=self._load_progress)
                self._draw_label(painter, text_rect, label, lbl_col, centered=centered)
            else:
                self._draw_spinner_text(painter, text_rect, self._status_text or t("float_loading"), centered=centered)
        else:
            bar_rect = QRectF(area.left(), area.center().y() - 2.25, max(12.0, area.width()), 4.5)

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

    def _draw_spinner_text(self, painter: QPainter, area: QRectF, text: str, *, centered: bool = False) -> None:
        dots = "." * (int(self._phase / 1.8) % 4)
        base = text.rstrip(".")
        shown = f"{base}{dots}"
        self._draw_label(painter, area, shown, QColor(self._theme.text), centered=centered)

    def _draw_label(
        self,
        painter: QPainter,
        area: QRectF,
        text: str,
        color: QColor,
        *,
        centered: bool = False,
    ) -> None:
        font = QFont("Segoe UI")
        font.setPointSizeF(8.5 if self._hud_size == "compact" else (9.5 if self._hud_size == "wide" else 9.0))
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(color)
        elided = painter.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, max(10, int(area.width())))
        align = (Qt.AlignmentFlag.AlignHCenter if centered else Qt.AlignmentFlag.AlignLeft) | Qt.AlignmentFlag.AlignVCenter
        painter.drawText(area, align, elided)
