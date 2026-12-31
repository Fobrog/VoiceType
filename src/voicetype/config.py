"""Configuration persistence for VoiceType."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional

IS_FROZEN = bool(getattr(sys, "frozen", False))
APP_DIR = Path(sys.executable).resolve().parent if IS_FROZEN else Path(__file__).resolve().parent.parent.parent
CONFIG_PATH = APP_DIR / "config.json"
HISTORY_PATH = APP_DIR / "history.json"
MODELS_DIR = APP_DIR / "models"
ONNX_MODELS_DIR = MODELS_DIR / "onnx"
CUDA_LIBS_DIR = APP_DIR / "cuda_libs"
VULKAN_DIR = APP_DIR / "vulkan_bin"


@dataclass
class AppConfig:
    # Hotkey & trigger settings
    hotkey: str = "ctrl_r"              # Default: Right Ctrl (works in RU & EN, no conflicts)
    trigger_mode: str = "hybrid"        # "hybrid" (hold + double-tap lock), "hold", or "toggle"
    paste_last_hotkey: str = "ctrl+alt+v"  # Re-paste most recent dictation globally
    show_floating_button: bool = True
    floating_mode: str = "always"       # "always", "recording" (auto-hide when idle), "hidden"
    hud_animation: str = "dot_scope"    # "dot_scope", "wave", "bars"
    hud_position: str = "bottom"        # "bottom", "top", "cursor", "custom"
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
        if self.word_replacements is None or not isinstance(self.word_replacements, list):
            self.word_replacements = []

    @classmethod
    def load(cls, path: Path = CONFIG_PATH) -> "AppConfig":
        if not path.exists():
            cfg = cls()
            cfg.save(path)
            return cfg
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            valid_fields = {f.name for f in cls.__dataclass_fields__.values()}
            filtered = {k: v for k, v in data.items() if k in valid_fields}
            return cls(**filtered)
        except Exception:
            return cls()

    def save(self, path: Path = CONFIG_PATH) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(asdict(self), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        os.replace(tmp, path)
