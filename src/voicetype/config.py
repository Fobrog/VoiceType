"""Configuration persistence for VoiceType."""

from __future__ import annotations

import json
import logging
import os
import sys
import threading
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Optional

log = logging.getLogger("voicetype.config")

IS_FROZEN = bool(getattr(sys, "frozen", False))
APP_DIR = Path(sys.executable).resolve().parent if IS_FROZEN else Path(__file__).resolve().parent.parent.parent
CONFIG_PATH = APP_DIR / "config.json"
HISTORY_PATH = APP_DIR / "history.json"
MODELS_DIR = APP_DIR / "models"
ONNX_MODELS_DIR = MODELS_DIR / "onnx"
CUDA_LIBS_DIR = APP_DIR / "cuda_libs"
VULKAN_DIR = APP_DIR / "vulkan_bin"

_CONFIG_IO_LOCK = threading.Lock()

_VALID_TRIGGER_MODES = ("hybrid", "hold", "toggle")
_VALID_FLOATING_MODES = ("always", "recording", "hidden")
_VALID_HUD_ANIMATIONS = ("dot_scope", "wave", "bars", "none")
_VALID_HUD_POSITIONS = ("bottom", "top", "cursor", "custom")
_VALID_HUD_SIZES = ("compact", "medium", "wide")
_VALID_HUD_SHAPES = ("pill", "rounded", "bar")
_VALID_DEVICES = ("auto", "cuda", "vulkan", "cpu")

_INT_BOUNDS: dict[str, tuple[Optional[int], Optional[int]]] = {
    "hud_opacity": (40, 100),
    "idle_unload_minutes": (0, None),
    "audio_preroll_ms": (0, 5000),
    "audio_tail_ms": (0, 5000),
    "sound_volume": (0, 100),
    "paste_delay_ms": (0, 2000),
    "history_retention_days": (-1, 3650),
    "ui_font_scale": (80, 150),
}

_ALLOWED_ENUMS: dict[str, tuple[str, ...]] = {
    "trigger_mode": _VALID_TRIGGER_MODES,
    "floating_mode": _VALID_FLOATING_MODES,
    "hud_animation": _VALID_HUD_ANIMATIONS,
    "hud_position": _VALID_HUD_POSITIONS,
    "hud_size": _VALID_HUD_SIZES,
    "hud_shape": _VALID_HUD_SHAPES,
    "device": _VALID_DEVICES,
}

_NON_EMPTY_STR_FIELDS = {
    "hotkey",
    "model_size",
    "device",
    "compute_type",
    "language",
    "priority_language",
    "sound_theme",
    "theme_preset",
    "theme_accent",
    "theme_bg",
    "theme_text",
    "theme_recording",
    "ui_language",
}

_OPT_INT_FIELDS = {
    "floating_x",
    "floating_y",
    "input_device",
    "settings_width",
    "settings_height",
}


def _coerce_bool(value: Any, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, int) and value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        low = value.strip().lower()
        if low in ("true", "1", "yes", "on"):
            return True
        if low in ("false", "0", "no", "off"):
            return False
    return default


def _coerce_int(
    value: Any,
    default: int,
    *,
    min_val: Optional[int] = None,
    max_val: Optional[int] = None,
) -> int:
    if isinstance(value, bool) or value is None:
        return default
    try:
        num = int(value)
    except (TypeError, ValueError):
        return default
    if min_val is not None:
        num = max(min_val, num)
    if max_val is not None:
        num = min(max_val, num)
    return num


def _coerce_opt_int(value: Any, default: Optional[int]) -> Optional[int]:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _coerce_str(
    value: Any,
    default: str,
    *,
    non_empty: bool = False,
    allowed: Optional[tuple[str, ...]] = None,
) -> str:
    if not isinstance(value, str):
        return default
    cleaned = value.strip() if (non_empty or allowed is not None) else value
    if non_empty and not cleaned:
        return default
    if allowed is not None and cleaned not in allowed:
        return default
    return cleaned


def _coerce_replacements(value: Any) -> list[dict[str, str]]:
    if not isinstance(value, list):
        return []
    cleaned: list[dict[str, str]] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        find_val = item.get("find")
        if not isinstance(find_val, str) or not find_val.strip():
            continue
        repl_val = item.get("replace", "")
        app_val = item.get("app", "")
        cleaned.append(
            {
                "find": find_val.strip(),
                "replace": repl_val if isinstance(repl_val, str) else str(repl_val or ""),
                "app": app_val.strip() if isinstance(app_val, str) else str(app_val or "").strip(),
            }
        )
    return cleaned


def _backup_path_for(path: Path) -> Path:
    return path.with_name(f"{path.name}.bak")


@dataclass
class AppConfig:
    # Hotkey & trigger settings
    hotkey: str = "ctrl_r"              # Default: Right Ctrl (works in RU & EN, no conflicts)
    trigger_mode: str = "hybrid"        # "hybrid" (hold + double-tap lock), "hold", or "toggle"
    paste_last_hotkey: str = "ctrl+alt+v"  # Re-paste most recent dictation globally
    show_floating_button: bool = True
    floating_mode: str = "always"       # "always", "recording" (auto-hide when idle), "hidden"
    hud_animation: str = "dot_scope"    # "dot_scope", "wave", "bars", "none"
    hud_position: str = "bottom"        # "bottom", "top", "cursor", "custom"
    hud_show_mic: bool = True           # Show left circular microphone/status badge
    hud_show_text: bool = True          # Show idle title & active status text
    hud_show_hotkey: bool = True        # Show secondary hotkey hint in idle state
    hud_show_timer: bool = False        # Show tabular M:SS elapsed timer during recording
    hud_show_lang: bool = False         # Show compact language badge (RU, EN, UK, ...)
    hud_glow: bool = True               # Show outer ambient halo glow around HUD
    hud_show_border: bool = True        # Show colored outline stroke around bottom HUD
    hud_size: str = "medium"            # "compact", "medium", "wide"
    hud_shape: str = "pill"             # "pill", "rounded", "bar"
    hud_opacity: int = 95               # 40..100
    floating_x: Optional[int] = None
    floating_y: Optional[int] = None

    # Speech recognition settings
    model_size: str = "large-v3-turbo-int8"  # gigaam-v3-e2e-rnnt, parakeet-tdt-0.6b-v3, large-v3-turbo-int8, ...
    device: str = "auto"                # "auto", "cuda", "vulkan", "cpu"
    compute_type: str = "auto"          # "auto", "float16", "int8_float16", "int8"
    language: str = "keyboard"          # "keyboard" (match layout), "auto" (priority), "ru_en", "auto_all", or ISO code
    priority_language: str = "auto"     # Preferred fallback language in "auto" mode ("auto" = UI language, or ISO code)
    initial_prompt: str = ""            # Optional vocabulary hint (names, terms)
    idle_unload_minutes: int = 5        # Auto-unload from VRAM/RAM after N min idle (0 = never)

    # Audio & sound cues settings
    input_device: Optional[int] = None  # None = system default microphone
    input_device_name: str = ""         # Saved name to re-match if device indices shift
    keep_mic_warm: bool = True          # Keep lightweight ring buffer open for instant pre-roll capture
    audio_preroll_ms: int = 450         # Capture N ms BEFORE hotkey press so first syllable is never clipped
    audio_tail_ms: int = 200            # Capture N ms AFTER hotkey release so last syllable is never clipped
    sound_effects: bool = True          # Play start/stop/done feedback cues
    sound_theme: str = "thock"          # "soft", "click", "thock", "wood", "chime", "analog", "classic", "pop", "custom"
    sound_volume: int = 65              # 0..100%
    custom_start_sound: str = ""        # Optional path to custom .wav for recording start
    custom_stop_sound: str = ""         # Optional path to custom .wav for recording stop

    # Text insertion & post-processing settings
    auto_enter: bool = False            # Press Enter after inserting text
    auto_enter_apps: str = ""           # Optional comma-separated app names (e.g. "Telegram, Discord") for per-app Enter
    trailing_space: bool = False        # Append a space after inserted text
    restore_clipboard: bool = True      # Restore previous clipboard text after paste
    paste_delay_ms: int = 80            # Small delay before Ctrl+V
    clean_filler_words: bool = False    # Remove standalone filler words ("эээ", "ммм", "uh", "um")
    word_replacements: list = None      # List of {"find": str, "replace": str, "app": str} rules

    # History settings
    history_retention_days: int = 7     # 0=off, 1, 7, 30, -1=forever

    # Appearance / color theme settings
    theme_preset: str = "midnight"      # "midnight", "obsidian", "graphite", "emerald", "ocean", "crimson", "amber", "violet", "light", "custom"
    theme_accent: str = "#6366F1"       # Accent color (buttons, hover borders, pill idle badge, tray icon)
    theme_bg: str = "#111420"           # Main background color (Settings, pill, progress card, tray menu)
    theme_text: str = "#F1F5F9"         # Primary text color
    theme_recording: str = "#EF4444"    # Active recording color (pill halo/waveform, tray icon)
    recording_follow_theme: bool = False  # If True, recording color automatically matches theme_accent

    # System & updates settings
    ui_language: str = "auto"           # "auto" (Windows UI lang) or "en", "ru", "uk", "es", "de", "fr", "pt", "zh", "ja", "tr"
    ui_font_scale: int = 100            # Settings / UI scale percentage (80..150)
    settings_width: Optional[int] = None
    settings_height: Optional[int] = None
    autostart: bool = False             # Launch with Windows
    auto_check_updates: bool = True     # Check GitHub Releases on startup
    github_repo: str = ""               # Optional override ("owner/repo")

    def __post_init__(self) -> None:
        self.word_replacements = _coerce_replacements(self.word_replacements)
        self.model_size = _coerce_str(self.model_size, "large-v3-turbo-int8", non_empty=True)
        self.device = _coerce_str(self.device, "auto", allowed=_VALID_DEVICES)
        self.trigger_mode = _coerce_str(self.trigger_mode, "hybrid", allowed=_VALID_TRIGGER_MODES)
        self.floating_mode = _coerce_str(self.floating_mode, "always", allowed=_VALID_FLOATING_MODES)
        self.hud_animation = _coerce_str(self.hud_animation, "dot_scope", allowed=_VALID_HUD_ANIMATIONS)
        self.hud_position = _coerce_str(self.hud_position, "bottom", allowed=_VALID_HUD_POSITIONS)
        self.hud_size = _coerce_str(self.hud_size, "medium", allowed=_VALID_HUD_SIZES)
        self.hud_shape = _coerce_str(self.hud_shape, "pill", allowed=_VALID_HUD_SHAPES)
        self.hud_opacity = _coerce_int(self.hud_opacity, 95, min_val=40, max_val=100)
        self.hud_show_mic = _coerce_bool(self.hud_show_mic, True)
        self.hud_show_text = _coerce_bool(self.hud_show_text, True)
        self.hud_show_hotkey = _coerce_bool(self.hud_show_hotkey, True)
        self.hud_show_timer = _coerce_bool(self.hud_show_timer, False)
        self.hud_show_lang = _coerce_bool(self.hud_show_lang, False)
        self.hud_glow = _coerce_bool(self.hud_glow, True)
        self.hud_show_border = _coerce_bool(self.hud_show_border, True)

    def hud_options_dict(self) -> dict[str, Any]:
        """Return all 12 HUD customization options as a dict matching FloatingMicButton / SettingsDialog."""
        return {
            "hud_show_mic": bool(self.hud_show_mic),
            "hud_show_text": bool(self.hud_show_text),
            "hud_show_hotkey": bool(self.hud_show_hotkey),
            "hud_show_timer": bool(self.hud_show_timer),
            "hud_show_lang": bool(self.hud_show_lang),
            "hud_glow": bool(self.hud_glow),
            "hud_show_border": bool(self.hud_show_border),
            "hud_size": self.hud_size,
            "hud_shape": self.hud_shape,
            "hud_opacity": int(self.hud_opacity),
            "hud_animation": self.hud_animation,
            "hud_position": self.hud_position,
        }

    @classmethod
    def _from_dict(cls, data: dict[str, Any]) -> "AppConfig":
        """Build AppConfig with per-field validation/coercion so one bad key never wipes model_size."""
        defaults = cls()
        coerced: dict[str, Any] = {}
        for field_name in cls.__dataclass_fields__:
            if field_name not in data:
                continue
            raw_val = data[field_name]
            default_val = getattr(defaults, field_name)
            if field_name == "word_replacements":
                coerced[field_name] = _coerce_replacements(raw_val)
            elif field_name in _OPT_INT_FIELDS:
                coerced[field_name] = _coerce_opt_int(raw_val, default_val)
            elif isinstance(default_val, bool):
                coerced[field_name] = _coerce_bool(raw_val, default_val)
            elif isinstance(default_val, int):
                lo, hi = _INT_BOUNDS.get(field_name, (None, None))
                coerced[field_name] = _coerce_int(raw_val, default_val, min_val=lo, max_val=hi)
            elif isinstance(default_val, str):
                coerced[field_name] = _coerce_str(
                    raw_val,
                    default_val,
                    non_empty=(field_name in _NON_EMPTY_STR_FIELDS),
                    allowed=_ALLOWED_ENUMS.get(field_name),
                )
            else:
                coerced[field_name] = raw_val
        return cls(**coerced)

    @classmethod
    def _read_json_dict(cls, path: Path) -> dict[str, Any]:
        # utf-8-sig transparently strips UTF-8 BOM if written by external Windows tools
        raw = path.read_text(encoding="utf-8-sig")
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError(f"Expected JSON object in {path}, got {type(data).__name__}")
        return data

    @classmethod
    def load(cls, path: Path = CONFIG_PATH) -> "AppConfig":
        bak_path = _backup_path_for(path)
        if not path.exists():
            if bak_path.exists():
                try:
                    bak_data = cls._read_json_dict(bak_path)
                    cfg = cls._from_dict(bak_data)
                    log.warning(
                        "Primary config %s missing; recovered model '%s' from backup %s",
                        path,
                        cfg.model_size,
                        bak_path,
                    )
                    try:
                        cfg.save(path)
                    except OSError:
                        pass
                    return cfg
                except Exception as bak_exc:
                    log.warning("Failed to recover backup config %s: %s", bak_path, bak_exc)
            cfg = cls()
            cfg.save(path)
            return cfg

        try:
            data = cls._read_json_dict(path)
            return cls._from_dict(data)
        except Exception as exc:
            log.warning("Failed to read %s (%s); attempting backup recovery", path, exc)
            if bak_path.exists():
                try:
                    bak_data = cls._read_json_dict(bak_path)
                    cfg = cls._from_dict(bak_data)
                    log.warning(
                        "Recovered config from %s (model_size='%s')",
                        bak_path,
                        cfg.model_size,
                    )
                    return cfg
                except Exception as bak_exc:
                    log.warning("Backup config %s is also unreadable: %s", bak_path, bak_exc)
            return cls()

    @staticmethod
    def _atomic_write_text(dest: Path, text: str) -> None:
        tmp = dest.with_name(f".{dest.name}.{os.getpid()}.{threading.get_ident()}.tmp")
        try:
            with open(tmp, "w", encoding="utf-8") as fh:
                fh.write(text)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, dest)
        finally:
            if tmp.exists():
                try:
                    tmp.unlink()
                except OSError:
                    pass

    def save(self, path: Path = CONFIG_PATH) -> None:
        payload = json.dumps(asdict(self), ensure_ascii=False, indent=2)
        bak_path = _backup_path_for(path)
        with _CONFIG_IO_LOCK:
            path.parent.mkdir(parents=True, exist_ok=True)
            self._atomic_write_text(path, payload)
            try:
                self._atomic_write_text(bak_path, payload)
            except OSError as exc:
                log.debug("Could not write backup config %s: %s", bak_path, exc)
