"""Global Windows hotkey listener supporting hold (push-to-talk), toggle, and capture."""

from __future__ import annotations

import ctypes
import sys
import threading
import time
from typing import Callable, Optional, Set

from pynput import keyboard

from voicetype.i18n import t

# Mapping from pynput Key enum to stable canonical token names
_SPECIAL_KEY_MAP = {
    keyboard.Key.ctrl: "ctrl",
    keyboard.Key.ctrl_l: "ctrl_l",
    keyboard.Key.ctrl_r: "ctrl_r",
    keyboard.Key.alt: "alt",
    keyboard.Key.alt_l: "alt_l",
    keyboard.Key.alt_r: "alt_r",
    keyboard.Key.alt_gr: "alt_r",
    keyboard.Key.shift: "shift",
    keyboard.Key.shift_l: "shift_l",
    keyboard.Key.shift_r: "shift_r",
    keyboard.Key.cmd: "win",
    keyboard.Key.cmd_l: "win",
    keyboard.Key.cmd_r: "win",
    keyboard.Key.space: "space",
    keyboard.Key.tab: "tab",
    keyboard.Key.enter: "enter",
    keyboard.Key.backspace: "backspace",
    keyboard.Key.up: "up",
    keyboard.Key.down: "down",
    keyboard.Key.left: "left",
    keyboard.Key.right: "right",
    keyboard.Key.caps_lock: "caps_lock",
    keyboard.Key.esc: "esc",
    keyboard.Key.insert: "insert",
    keyboard.Key.delete: "delete",
    keyboard.Key.home: "home",
    keyboard.Key.end: "end",
    keyboard.Key.page_up: "page_up",
    keyboard.Key.page_down: "page_down",
    keyboard.Key.pause: "pause",
    keyboard.Key.scroll_lock: "scroll_lock",
    keyboard.Key.print_screen: "print_screen",
    keyboard.Key.f1: "f1",
    keyboard.Key.f2: "f2",
    keyboard.Key.f3: "f3",
    keyboard.Key.f4: "f4",
    keyboard.Key.f5: "f5",
    keyboard.Key.f6: "f6",
    keyboard.Key.f7: "f7",
    keyboard.Key.f8: "f8",
    keyboard.Key.f9: "f9",
    keyboard.Key.f10: "f10",
    keyboard.Key.f11: "f11",
    keyboard.Key.f12: "f12",
}

# Windows VK codes for non-letter punctuation keys (layout-independent!)
_VK_PUNCT_MAP = {
    0xC0: "`",
    0xBD: "-",
    0xBB: "=",
    0xDB: "[",
    0xDD: "]",
    0xDC: "\\",
    0xBA: ";",
    0xDE: "'",
    0xBC: ",",
    0xBE: ".",
    0xBF: "/",
    0x60: "num0",
    0x61: "num1",
    0x62: "num2",
    0x63: "num3",
    0x64: "num4",
    0x65: "num5",
    0x66: "num6",
    0x67: "num7",
    0x68: "num8",
    0x69: "num9",
}

_MODIFIER_TOKENS = {"ctrl", "ctrl_l", "ctrl_r", "alt", "alt_l", "alt_r", "shift", "shift_l", "shift_r", "win"}

_DISPLAY_KEY_I18N = {
    "ctrl_l": "key_ctrl_l",
    "ctrl_r": "key_ctrl_r",
    "alt_l": "key_alt_l",
    "alt_r": "key_alt_r",
    "shift_l": "key_shift_l",
    "shift_r": "key_shift_r",
    "space": "key_space",
    "up": "key_up",
    "down": "key_down",
    "left": "key_left",
    "right": "key_right",
}

_DISPLAY_NAMES = {
    "ctrl": "Ctrl",
    "alt": "Alt",
    "shift": "Shift",
    "win": "Win",
    "tab": "Tab",
    "enter": "Enter",
    "backspace": "Backspace",
    "caps_lock": "Caps Lock",
    "esc": "Esc",
    "insert": "Insert",
    "delete": "Delete",
    "pause": "Pause",
    "scroll_lock": "Scroll Lock",
    "print_screen": "Print Screen",
    "`": "~ (`)",
}


_TOKEN_TO_VK = {
    "ctrl": 0x11,
    "ctrl_l": 0xA2,
    "ctrl_r": 0xA3,
    "alt": 0x12,
    "alt_l": 0xA4,
    "alt_r": 0xA5,
    "shift": 0x10,
    "shift_l": 0xA0,
    "shift_r": 0xA1,
    "win": 0x5B,
    "space": 0x20,
    "tab": 0x09,
    "enter": 0x0D,
    "backspace": 0x08,
    "esc": 0x1B,
    "caps_lock": 0x14,
    "insert": 0x2D,
    "delete": 0x2E,
    "f1": 0x70,
    "f2": 0x71,
    "f3": 0x72,
    "f4": 0x73,
    "f5": 0x74,
    "f6": 0x75,
    "f7": 0x76,
    "f8": 0x77,
    "f9": 0x78,
    "f10": 0x79,
    "f11": 0x7A,
    "f12": 0x7B,
}


def key_to_token(key) -> Optional[str]:
    """Normalize a pynput key event to a layout-independent canonical string token."""
    if key in _SPECIAL_KEY_MAP:
        return _SPECIAL_KEY_MAP[key]

    vk = getattr(key, "vk", None)
    if vk is not None:
        if 0x41 <= vk <= 0x5A:  # A..Z
            return chr(vk).lower()
        if 0x30 <= vk <= 0x39:  # 0..9
            return chr(vk)
        if 0x70 <= vk <= 0x7B:  # F1..F12
            return f"f{vk - 0x6F}"
        if vk in _VK_PUNCT_MAP:
            return _VK_PUNCT_MAP[vk]

    ch = getattr(key, "char", None)
    if ch and ch.isprintable():
        return ch.lower()
    if vk is not None:
        return f"vk_{vk}"
    return None


def _generic_modifier(token: str) -> str:
    if token in ("ctrl_l", "ctrl_r"):
        return "ctrl"
    if token in ("alt_l", "alt_r"):
        return "alt"
    if token in ("shift_l", "shift_r"):
        return "shift"
    return token


def parse_hotkey(hotkey_str: str) -> Set[str]:
    parts = [p.strip().lower() for p in hotkey_str.split("+") if p.strip()]
    return set(parts)


def format_hotkey(hotkey_str: str) -> str:
    parts = [p.strip().lower() for p in hotkey_str.split("+") if p.strip()]
    if not parts:
        return t("key_not_set")
    order = {"ctrl": 0, "ctrl_l": 0, "ctrl_r": 0, "alt": 1, "alt_l": 1, "alt_r": 1, "shift": 2, "shift_l": 2, "shift_r": 2, "win": 3}
    parts.sort(key=lambda k: (order.get(k, 10), k))
    pretty = [
        t(_DISPLAY_KEY_I18N[p]) if p in _DISPLAY_KEY_I18N else _DISPLAY_NAMES.get(p, p.upper())
        for p in parts
    ]
    return " + ".join(pretty)


def _matches_target(pressed: Set[str], target: Set[str]) -> bool:
    """Check whether all keys in `target` are currently pressed.

    Supports both side-specific modifiers (e.g. `ctrl_r`) and generic modifiers (`ctrl`).
    """
    if not target:
        return False
    generic_pressed = {_generic_modifier(k) for k in pressed}
    for req in target:
        if req in ("ctrl", "alt", "shift"):
            if req not in generic_pressed:
                return False
        else:
            if req not in pressed:
                return False
    # For single-key hotkeys (like ctrl_r), make sure no OTHER key is held (avoid triggering on Ctrl+C!)
    if len(target) == 1:
        only = next(iter(target))
        allowed = {only}
        if only in ("ctrl_l", "ctrl_r"):
            allowed.add("ctrl")
        elif only in ("alt_l", "alt_r"):
            allowed.add("alt")
        elif only in ("shift_l", "shift_r"):
            allowed.add("shift")
        if not pressed.issubset(allowed):
            return False
    return True


class GlobalHotkeyManager:
    """Listens globally for dictation hotkey (hybrid/hold/toggle), Esc cancel, and paste-last."""

    QUICK_TAP_MAX_SEC = 0.26
    DOUBLE_TAP_WINDOW_SEC = 0.34

    def __init__(
        self,
        hotkey: str,
        mode: str,
        on_press_start: Callable[[], None],
        on_release_stop: Callable[[], None],
        on_toggle: Callable[[], None],
        on_cancel: Optional[Callable[[], None]] = None,
        on_lock_changed: Optional[Callable[[bool], None]] = None,
        paste_last_hotkey: str = "",
        on_paste_last: Optional[Callable[[], None]] = None,
        is_recording_cb: Optional[Callable[[], bool]] = None,
        verify_win32_state: bool = True,
    ) -> None:
        self._lock = threading.Lock()
        self._target: Set[str] = parse_hotkey(hotkey)
        self._paste_last_target: Set[str] = parse_hotkey(paste_last_hotkey)
        self._mode: str = mode  # "hybrid", "hold", or "toggle"
        self._on_press_start = on_press_start
        self._on_release_stop = on_release_stop
        self._on_toggle = on_toggle
        self._on_cancel = on_cancel
        self._on_lock_changed = on_lock_changed
        self._on_paste_last = on_paste_last
        self._is_recording_cb = is_recording_cb
        self._verify_win32_state = verify_win32_state

        self._pressed: Set[str] = set()
        self._token_vks: dict[str, int] = {}
        self._active: bool = False
        self._paste_last_active: bool = False
        self._locked: bool = False
        self._just_unlocked: bool = False
        self._press_started_at: float = 0.0
        self._last_quick_tap_at: float = 0.0
        self._tap_timer: Optional[threading.Timer] = None
        self._pending_tap_stop: bool = False
        self._paused: bool = False
        self._listener: Optional[keyboard.Listener] = None

    @property
    def is_locked(self) -> bool:
        return self._locked

    def _cancel_tap_timer_locked(self) -> None:
        if self._tap_timer is not None:
            self._tap_timer.cancel()
            self._tap_timer = None
        self._pending_tap_stop = False

    def clear_lock(self) -> None:
        with self._lock:
            self._cancel_tap_timer_locked()
            was_locked = self._locked
            self._locked = False
            self._just_unlocked = False
            self._active = False
        if was_locked and self._on_lock_changed:
            self._on_lock_changed(False)

    def update(self, hotkey: str, mode: str, paste_last_hotkey: Optional[str] = None) -> None:
        with self._lock:
            self._cancel_tap_timer_locked()
            self._target = parse_hotkey(hotkey)
            if paste_last_hotkey is not None:
                self._paste_last_target = parse_hotkey(paste_last_hotkey)
            self._mode = mode
            self._pressed.clear()
            self._token_vks.clear()
            self._active = False
            self._paste_last_active = False
            self._locked = False

    def set_paused(self, paused: bool) -> None:
        with self._lock:
            self._cancel_tap_timer_locked()
            self._paused = paused
            self._pressed.clear()
            self._token_vks.clear()
            self._active = False
            self._paste_last_active = False
            self._locked = False

    def start(self) -> None:
        if self._listener is not None:
            return
        self._listener = keyboard.Listener(
            on_press=self._handle_press,
            on_release=self._handle_release,
        )
        self._listener.daemon = True
        self._listener.start()

    def stop(self) -> None:
        with self._lock:
            self._cancel_tap_timer_locked()
        if self._listener is not None:
            try:
                self._listener.stop()
            except Exception:
                pass
            self._listener = None

    def _prune_stale_keys(self) -> None:
        """Drop keys whose release event was lost by Windows (UAC / Win+L / elevated apps)."""
        if not self._verify_win32_state or sys.platform != "win32":
            return
        user32 = ctypes.windll.user32
        for tok in list(self._pressed):
            vk = self._token_vks.get(tok)
            if vk is not None and not (user32.GetAsyncKeyState(vk) & 0x8000):
                self._pressed.discard(tok)
                self._token_vks.pop(tok, None)
        if self._active and not _matches_target(self._pressed, self._target):
            self._active = False
        if self._paste_last_active and not _matches_target(self._pressed, self._paste_last_target):
            self._paste_last_active = False

    def _on_deferred_tap_timeout(self) -> None:
        fire_stop = False
        with self._lock:
            self._tap_timer = None
            if self._pending_tap_stop and not self._locked and not self._paused:
                self._pending_tap_stop = False
                fire_stop = True
        if fire_stop:
            self._on_release_stop()

    def _handle_press(self, key) -> None:
        token = key_to_token(key)
        if not token:
            return

        vk = getattr(key, "vk", None)
        if vk is None:
            vk = _TOKEN_TO_VK.get(token)

        fire_start = False
        fire_stop = False
        fire_toggle = False
        fire_cancel = False
        fire_paste_last = False
        lock_state_evt: Optional[bool] = None
        now = time.monotonic()

        with self._lock:
            if self._paused:
                return
            self._prune_stale_keys()

            # Esc immediately cancels any active or locked dictation
            if token == "esc" and "esc" not in self._target:
                rec_now = self._active or self._locked or self._pending_tap_stop or (
                    bool(self._is_recording_cb()) if self._is_recording_cb else False
                )
                if rec_now:
                    self._cancel_tap_timer_locked()
                    if self._locked:
                        lock_state_evt = False
                    self._locked = False
                    self._active = False
                    fire_cancel = True
            else:
                self._pressed.add(token)
                if vk is not None:
                    self._token_vks[token] = int(vk)

                # Secondary shortcut: Paste last dictation
                if (
                    self._paste_last_target
                    and not self._paste_last_active
                    and _matches_target(self._pressed, self._paste_last_target)
                ):
                    self._paste_last_active = True
                    fire_paste_last = True
                elif not self._active and _matches_target(self._pressed, self._target):
                    self._active = True
                    self._press_started_at = now
                    if self._mode == "hybrid":
                        if self._locked:
                            # Single press while locked -> unlock and stop recording
                            self._cancel_tap_timer_locked()
                            self._locked = False
                            self._just_unlocked = True
                            lock_state_evt = False
                            fire_stop = True
                        elif self._pending_tap_stop and (now - self._last_quick_tap_at) <= self.DOUBLE_TAP_WINDOW_SEC:
                            # Quick second press -> lock continuous hands-free dictation!
                            self._cancel_tap_timer_locked()
                            self._locked = True
                            lock_state_evt = True
                        else:
                            self._cancel_tap_timer_locked()
                            fire_start = True
                    elif self._mode == "hold":
                        fire_start = True
                    else:
                        fire_toggle = True
                elif (
                    self._active
                    and self._mode in ("hold", "hybrid")
                    and not self._locked
                    and len(self._target) == 1
                    and not _matches_target(self._pressed, self._target)
                ):
                    self._cancel_tap_timer_locked()
                    self._active = False
                    fire_cancel = True

        if lock_state_evt is not None and self._on_lock_changed:
            self._on_lock_changed(lock_state_evt)
        if fire_paste_last and self._on_paste_last:
            self._on_paste_last()
        elif fire_start:
            self._on_press_start()
        elif fire_stop:
            self._on_release_stop()
        elif fire_toggle:
            self._on_toggle()
        elif fire_cancel and self._on_cancel:
            self._on_cancel()

    def _handle_release(self, key) -> None:
        token = key_to_token(key)
        if not token:
            return

        fire_stop = False
        now = time.monotonic()

        with self._lock:
            self._pressed.discard(token)
            self._token_vks.pop(token, None)
            if token == "ctrl":
                for twin in ("ctrl_l", "ctrl_r"):
                    self._pressed.discard(twin)
                    self._token_vks.pop(twin, None)
            elif token == "alt":
                for twin in ("alt_l", "alt_r"):
                    self._pressed.discard(twin)
                    self._token_vks.pop(twin, None)
            elif token == "shift":
                for twin in ("shift_l", "shift_r"):
                    self._pressed.discard(twin)
                    self._token_vks.pop(twin, None)

            if self._paste_last_active and not _matches_target(self._pressed, self._paste_last_target):
                self._paste_last_active = False

            if self._active and not _matches_target(self._pressed, self._target):
                self._active = False
                if self._just_unlocked:
                    self._just_unlocked = False
                elif not self._paused:
                    if self._mode == "hold":
                        fire_stop = True
                    elif self._mode == "hybrid" and not self._locked:
                        held_for = now - self._press_started_at
                        if held_for <= self.QUICK_TAP_MAX_SEC:
                            self._last_quick_tap_at = now
                            self._cancel_tap_timer_locked()
                            self._pending_tap_stop = True
                            t = threading.Timer(self.DOUBLE_TAP_WINDOW_SEC, self._on_deferred_tap_timeout)
                            t.daemon = True
                            self._tap_timer = t
                            t.start()
                        else:
                            fire_stop = True

        if fire_stop:
            self._on_release_stop()
