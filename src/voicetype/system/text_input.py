"""Win32 clipboard & SendInput text injection (keyboard-layout independent) + autostart."""

from __future__ import annotations

import ctypes
import os
import sys
import threading
import time
from ctypes import wintypes
from pathlib import Path
from typing import Optional

import win32clipboard
import win32con

user32 = ctypes.windll.user32

# Virtual-key codes
VK_RETURN = 0x0D
VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_MENU = 0x12  # Alt
VK_LSHIFT = 0xA0
VK_RSHIFT = 0xA1
VK_LCONTROL = 0xA2
VK_RCONTROL = 0xA3
VK_LMENU = 0xA4
VK_RMENU = 0xA5
VK_LWIN = 0x5B
VK_RWIN = 0x5C
VK_V = 0x56

INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
MAPVK_VK_TO_VSC = 0

ULONG_PTR = ctypes.c_uint64 if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_uint32


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [
        ("ki", KEYBDINPUT),
        ("mi", MOUSEINPUT),
        ("hi", HARDWAREINPUT),
    ]


class INPUT(ctypes.Structure):
    _fields_ = [
        ("type", wintypes.DWORD),
        ("union", _INPUT_UNION),
    ]


_MODIFIER_VKS = (
    VK_LCONTROL,
    VK_RCONTROL,
    VK_LSHIFT,
    VK_RSHIFT,
    VK_LMENU,
    VK_RMENU,
    VK_LWIN,
    VK_RWIN,
)

_restore_lock = threading.Lock()
_restore_generation = 0


def _is_vk_down(vk: int) -> bool:
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


def _make_key_input(vk: int, key_up: bool = False) -> INPUT:
    scan = user32.MapVirtualKeyW(vk, MAPVK_VK_TO_VSC)
    flags = KEYEVENTF_KEYUP if key_up else 0
    return INPUT(
        type=INPUT_KEYBOARD,
        union=_INPUT_UNION(
            ki=KEYBDINPUT(
                wVk=vk,
                wScan=scan,
                dwFlags=flags,
                time=0,
                dwExtraInfo=0,
            )
        ),
    )


def _send_inputs(items: list[INPUT]) -> None:
    arr = (INPUT * len(items))(*items)
    user32.SendInput(len(items), arr, ctypes.sizeof(INPUT))


def _release_held_modifiers(max_wait_sec: float = 0.25) -> None:
    """Wait briefly for user to finish lifting hotkey modifiers, then force-release any stuck ones."""
    deadline = time.perf_counter() + max_wait_sec
    while time.perf_counter() < deadline:
        if not any(_is_vk_down(vk) for vk in _MODIFIER_VKS):
            return
        time.sleep(0.015)

    ups = [_make_key_input(vk, key_up=True) for vk in _MODIFIER_VKS if _is_vk_down(vk)]
    if ups:
        _send_inputs(ups)
        time.sleep(0.02)


_SHELL_WINDOW_CLASSES = {
    "Shell_TrayWnd",
    "Shell_SecondaryTrayWnd",
    "NotifyIconOverflowWindow",
    "TopLevelWindowForOverflowXamlIsland",
    "#32768",
    "Progman",
    "WorkerW",
}


def get_window_class_name(hwnd: int) -> str:
    if not hwnd or not user32.IsWindow(hwnd):
        return ""
    try:
        buf = ctypes.create_unicode_buffer(256)
        length = user32.GetClassNameW(hwnd, buf, 256)
        return buf.value if length > 0 else ""
    except Exception:
        return ""


def get_window_process_name(hwnd: int) -> str:
    """Return executable basename (e.g. 'Telegram.exe', 'Code.exe') for a Win32 HWND."""
    if sys.platform != "win32" or not hwnd or not user32.IsWindow(hwnd):
        return ""
    try:
        kernel32 = ctypes.windll.kernel32
        pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        user32.GetWindowThreadProcessId.restype = wintypes.DWORD
        user32.GetWindowThreadProcessId(int(hwnd), ctypes.byref(pid))
        if not pid.value:
            return ""
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel32.OpenProcess.restype = wintypes.HANDLE
        hproc = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
        if not hproc:
            return ""
        try:
            buf = ctypes.create_unicode_buffer(512)
            size = wintypes.DWORD(len(buf))
            kernel32.QueryFullProcessImageNameW.argtypes = [
                wintypes.HANDLE,
                wintypes.DWORD,
                wintypes.LPWSTR,
                ctypes.POINTER(wintypes.DWORD),
            ]
            kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
            if kernel32.QueryFullProcessImageNameW(hproc, 0, buf, ctypes.byref(size)):
                return Path(buf.value).name
        finally:
            kernel32.CloseHandle(hproc)
    except Exception:
        pass
    return ""


def is_valid_target_hwnd(hwnd: int, own_hwnds: tuple[int, ...] = ()) -> bool:
    if not hwnd or hwnd in own_hwnds or not user32.IsWindow(hwnd):
        return False
    return get_window_class_name(hwnd) not in _SHELL_WINDOW_CLASSES


# Windows Primary Language ID (LANGID & 0x03FF) -> Whisper ISO-639-1 language code
_WIN32_PRIMARY_KL_TO_WHISPER = {
    0x01: "ar",  # Arabic
    0x02: "bg",  # Bulgarian
    0x03: "ca",  # Catalan
    0x04: "zh",  # Chinese
    0x05: "cs",  # Czech
    0x06: "da",  # Danish
    0x07: "de",  # German
    0x08: "el",  # Greek
    0x09: "en",  # English
    0x0A: "es",  # Spanish
    0x0B: "fi",  # Finnish
    0x0C: "fr",  # French
    0x0D: "he",  # Hebrew
    0x0E: "hu",  # Hungarian
    0x0F: "is",  # Icelandic
    0x10: "it",  # Italian
    0x11: "ja",  # Japanese
    0x12: "ko",  # Korean
    0x13: "nl",  # Dutch
    0x14: "no",  # Norwegian
    0x15: "pl",  # Polish
    0x16: "pt",  # Portuguese
    0x18: "ro",  # Romanian
    0x19: "ru",  # Russian
    0x1A: "hr",  # Croatian (Serbian/Bosnian disambiguated by full LANGID below)
    0x1B: "sk",  # Slovak
    0x1C: "sq",  # Albanian
    0x1D: "sv",  # Swedish
    0x1E: "th",  # Thai
    0x1F: "tr",  # Turkish
    0x20: "ur",  # Urdu
    0x21: "id",  # Indonesian
    0x22: "uk",  # Ukrainian
    0x23: "be",  # Belarusian
    0x24: "sl",  # Slovenian
    0x25: "et",  # Estonian
    0x26: "lv",  # Latvian
    0x27: "lt",  # Lithuanian
    0x29: "fa",  # Persian
    0x2A: "vi",  # Vietnamese
    0x2B: "hy",  # Armenian
    0x2C: "az",  # Azerbaijani
    0x37: "ka",  # Georgian
    0x39: "hi",  # Hindi
    0x3F: "kk",  # Kazakh
    0x43: "uz",  # Uzbek
}

_WIN32_EXACT_LANGID_OVERRIDES = {
    0x081A: "sr",  # Serbian (Latin)
    0x0C1A: "sr",  # Serbian (Cyrillic)
    0x181A: "sr",  # Serbian (Bosnia, Latin)
    0x1C1A: "sr",  # Serbian (Bosnia, Cyrillic)
    0x141A: "bs",  # Bosnian (Latin)
    0x201A: "bs",  # Bosnian (Cyrillic)
}


def hkl_to_whisper_lang(hkl: int) -> Optional[str]:
    """Convert a Win32 HKL handle / LANGID into a Whisper ISO-639-1 language code."""
    lang_id = int(hkl or 0) & 0xFFFF
    if not lang_id:
        return None
    if lang_id in _WIN32_EXACT_LANGID_OVERRIDES:
        return _WIN32_EXACT_LANGID_OVERRIDES[lang_id]
    return _WIN32_PRIMARY_KL_TO_WHISPER.get(lang_id & 0x03FF)


def get_keyboard_layout_language(hwnd: Optional[int] = None) -> Optional[str]:
    """Detect the active Windows keyboard layout language of `hwnd` (or foreground window)."""
    if sys.platform != "win32":
        return None
    try:
        user32.GetForegroundWindow.restype = wintypes.HWND
        user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        user32.GetWindowThreadProcessId.restype = wintypes.DWORD
        user32.GetKeyboardLayout.argtypes = [wintypes.DWORD]
        user32.GetKeyboardLayout.restype = wintypes.HKL
        user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
        user32.FindWindowExW.restype = wintypes.HWND

        target = int(hwnd) if hwnd else int(user32.GetForegroundWindow() or 0)
        if target and get_window_class_name(target) == "ApplicationFrameWindow":
            # UWP apps host input inside a child Windows.UI.Core.CoreWindow thread
            child = int(user32.FindWindowExW(target, 0, "Windows.UI.Core.CoreWindow", None) or 0)
            if child:
                target = child

        tid = int(user32.GetWindowThreadProcessId(target, None) or 0) if target else 0
        hkl = int(user32.GetKeyboardLayout(tid) or 0)
        if not hkl and tid != 0:
            hkl = int(user32.GetKeyboardLayout(0) or 0)
        return hkl_to_whisper_lang(hkl)
    except Exception:
        return None


def snapshot_clipboard() -> tuple[str, object]:
    """Capture clipboard contents (empty, text, or image DIB) before temporary paste."""
    for _ in range(8):
        try:
            win32clipboard.OpenClipboard()
            try:
                if win32clipboard.CountClipboardFormats() == 0:
                    return ("empty", None)
                if win32clipboard.IsClipboardFormatAvailable(win32con.CF_UNICODETEXT):
                    data = win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)
                    return ("text", str(data) if data is not None else "")
                if win32clipboard.IsClipboardFormatAvailable(win32con.CF_DIB):
                    raw = win32clipboard.GetClipboardData(win32con.CF_DIB)
                    if isinstance(raw, (bytes, bytearray)) and len(raw) <= 32 * 1024 * 1024:
                        return ("dib", bytes(raw))
                return ("other", None)
            finally:
                win32clipboard.CloseClipboard()
        except Exception:
            time.sleep(0.015)
    return ("other", None)


def restore_clipboard_snapshot(snap: tuple[str, object]) -> None:
    """Restore a previously captured clipboard snapshot."""
    kind, data = snap
    if kind == "empty":
        for _ in range(8):
            try:
                win32clipboard.OpenClipboard()
                try:
                    win32clipboard.EmptyClipboard()
                    return
                finally:
                    win32clipboard.CloseClipboard()
            except Exception:
                time.sleep(0.015)
    elif kind == "text":
        set_clipboard_text(str(data))
    elif kind == "dib" and isinstance(data, bytes):
        for _ in range(8):
            try:
                win32clipboard.OpenClipboard()
                try:
                    win32clipboard.EmptyClipboard()
                    win32clipboard.SetClipboardData(win32con.CF_DIB, data)
                    return
                finally:
                    win32clipboard.CloseClipboard()
            except Exception:
                time.sleep(0.015)


def get_clipboard_text() -> Optional[str]:
    """Read CF_UNICODETEXT from clipboard with short retries if temporarily busy."""
    for _ in range(8):
        try:
            win32clipboard.OpenClipboard()
            try:
                if win32clipboard.IsClipboardFormatAvailable(win32con.CF_UNICODETEXT):
                    data = win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)
                    return str(data) if data is not None else None
                return None
            finally:
                win32clipboard.CloseClipboard()
        except Exception:
            time.sleep(0.015)
    return None


def set_clipboard_text(text: str) -> bool:
    """Write Unicode text to Windows clipboard reliably."""
    for _ in range(10):
        try:
            win32clipboard.OpenClipboard()
            try:
                win32clipboard.EmptyClipboard()
                win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, text)
                return True
            finally:
                win32clipboard.CloseClipboard()
        except Exception:
            time.sleep(0.015)
    return False


def get_foreground_hwnd() -> int:
    return int(user32.GetForegroundWindow())


def restore_foreground_hwnd(hwnd: int) -> None:
    if hwnd and user32.IsWindow(hwnd):
        try:
            user32.SetForegroundWindow(hwnd)
        except Exception:
            pass


def inject_text(
    text: str,
    *,
    auto_enter: bool = False,
    trailing_space: bool = False,
    restore_clipboard: bool = True,
    paste_delay_ms: int = 80,
    target_hwnd: Optional[int] = None,
    own_hwnds: tuple[int, ...] = (),
    force_restore_target: bool = False,
) -> bool:
    """Insert arbitrary Unicode text into the active input field via clipboard + Ctrl+V.

    Works identically under Russian, English, or any other Windows keyboard layout.
    """
    global _restore_generation
    if not text:
        return False

    payload = text + (" " if trailing_space and not text.endswith(" ") else "")

    with _restore_lock:
        _restore_generation += 1
        my_gen = _restore_generation

    prev_snap = snapshot_clipboard() if restore_clipboard else ("other", None)

    if not set_clipboard_text(payload):
        return False

    # Restore target window if focus moved to our overlay, taskbar/tray, or force_restore_target is set
    current_fg = get_foreground_hwnd()
    if (
        target_hwnd
        and user32.IsWindow(target_hwnd)
        and current_fg != target_hwnd
        and (force_restore_target or not is_valid_target_hwnd(current_fg, own_hwnds))
    ):
        restore_foreground_hwnd(target_hwnd)
        time.sleep(0.06)

    _release_held_modifiers()

    if paste_delay_ms > 0:
        time.sleep(paste_delay_ms / 1000.0)

    # Send Ctrl+V using VK_CONTROL + VK_V (layout-independent on Windows)
    _send_inputs(
        [
            _make_key_input(VK_CONTROL, key_up=False),
            _make_key_input(VK_V, key_up=False),
            _make_key_input(VK_V, key_up=True),
            _make_key_input(VK_CONTROL, key_up=True),
        ]
    )

    if auto_enter:
        time.sleep(0.06)
        _send_inputs(
            [
                _make_key_input(VK_RETURN, key_up=False),
                _make_key_input(VK_RETURN, key_up=True),
            ]
        )

    if restore_clipboard and prev_snap[0] != "other":
        def _restore() -> None:
            time.sleep(0.32)
            with _restore_lock:
                if _restore_generation != my_gen:
                    return
            restore_clipboard_snapshot(prev_snap)

        threading.Thread(target=_restore, daemon=True).start()

    return True


# --- Windows Startup integration ---

def _startup_shortcut_path() -> Path:
    appdata = os.environ.get("APPDATA", "")
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "VoiceType.lnk"


def is_autostart_enabled() -> bool:
    return _startup_shortcut_path().exists()


def set_autostart(enabled: bool, project_dir: Path) -> bool:
    shortcut = _startup_shortcut_path()
    try:
        if not enabled:
            if shortcut.exists():
                shortcut.unlink()
            return True

        import win32com.client  # provided by pywin32

        shell = win32com.client.Dispatch("WScript.Shell")
        lnk = shell.CreateShortCut(str(shortcut))
        if getattr(sys, "frozen", False):
            lnk.Targetpath = str(Path(sys.executable))
            lnk.Arguments = ""
        else:
            pythonw = Path(sys.executable).with_name("pythonw.exe")
            target = str(pythonw if pythonw.exists() else Path(sys.executable))
            main_py = str(project_dir / "src" / "main.py")
            lnk.Targetpath = target
            lnk.Arguments = f'"{main_py}"'
        lnk.WorkingDirectory = str(project_dir)
        lnk.Description = "VoiceType — голосовой ввод текста"
        lnk.save()
        return True
    except Exception:
        return False
