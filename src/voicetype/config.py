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
MODELS_DIR = APP_DIR / "models"
CUDA_LIBS_DIR = APP_DIR / "cuda_libs"
VULKAN_DIR = APP_DIR / "vulkan_bin"


@dataclass
class AppConfig:
    # Hotkey & trigger settings
    hotkey: str = "ctrl_r"              # Default: Right Ctrl (works in RU & EN, no conflicts)
    trigger_mode: str = "hold"          # "hold" (push-to-talk) or "toggle" (click start/stop)
    show_floating_button: bool = True
    floating_mode: str = "always"       # "always", "recording" (auto-hide when idle), "hidden"
    floating_x: Optional[int] = None
    floating_y: Optional[int] = None

    # Speech recognition settings
    model_size: str = "large-v3-turbo"  # large-v3-turbo-int8, large-v3-turbo-ru, large-v3-turbo, ...
    device: str = "auto"                # "auto", "cuda", "vulkan", "cpu"
    compute_type: str = "auto"          # "auto", "float16", "int8_float16", "int8"
    language: str = "keyboard"          # "keyboard" (match layout), "auto" (priority), "ru_en", "auto_all", or ISO code
    priority_language: str = "auto"     # Preferred fallback language in "auto" mode ("auto" = UI language, or ISO code)
    initial_prompt: str = ""            # Optional vocabulary hint (names, terms)
    idle_unload_minutes: int = 5        # Auto-unload from VRAM/RAM after N min idle (0 = never)

    # Audio settings
    input_device: Optional[int] = None  # None = system default microphone
    input_device_name: str = ""         # Saved name to re-match if device indices shift
    sound_effects: bool = True          # Subtle start/stop feedback tones

    # Text insertion settings
    auto_enter: bool = False            # Press Enter after inserting text
    trailing_space: bool = False        # Append a space after inserted text
    restore_clipboard: bool = True      # Restore previous clipboard text after paste
    paste_delay_ms: int = 80            # Small delay before Ctrl+V

    # Appearance / color theme settings
    theme_preset: str = "midnight"      # "midnight", "emerald", "ocean", "crimson", "amber", "violet", "light", "custom"
    theme_accent: str = "#6366F1"       # Accent color (buttons, hover borders, pill idle badge, tray icon)
    theme_bg: str = "#111420"           # Main background color (Settings, pill, progress card, tray menu)
    theme_text: str = "#F1F5F9"         # Primary text color
    theme_recording: str = "#EF4444"    # Active recording color (pill halo/waveform, tray icon)

    # System & updates settings
    ui_language: str = "auto"           # "auto" (Windows UI lang) or "en", "ru", "uk", "es", "de", "fr", "pt", "zh", "ja", "tr"
    ui_font_scale: int = 100            # Settings / UI scale percentage (80..150)
    settings_width: Optional[int] = None
    settings_height: Optional[int] = None
    autostart: bool = False             # Launch with Windows
    auto_check_updates: bool = True     # Check GitHub Releases on startup
    github_repo: str = ""               # Optional override ("owner/repo")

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
