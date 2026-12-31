"""Customizable color themes and palette derivation for all VoiceType UI components."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

_HEX_RE = re.compile(r"^#?[0-9a-fA-F]{6}$")

# Built-in curated theme presets (order shown in Settings dropdown)
THEME_PRESET_ORDER: Tuple[str, ...] = (
    "midnight",
    "obsidian",
    "graphite",
    "emerald",
    "ocean",
    "crimson",
    "amber",
    "violet",
    "light",
)

THEME_PRESETS: Dict[str, Dict[str, str]] = {
    "midnight": {
        "accent": "#6366F1",
        "bg": "#111420",
        "text": "#F1F5F9",
        "recording": "#EF4444",
    },
    "obsidian": {
        "accent": "#E4E4E7",
        "bg": "#09090B",
        "text": "#F4F4F5",
        "recording": "#EF4444",
    },
    "graphite": {
        "accent": "#7C8594",
        "bg": "#24262B",
        "text": "#ECEEF2",
        "recording": "#EF4444",
    },
    "emerald": {
        "accent": "#10B981",
        "bg": "#0D1714",
        "text": "#ECFDF5",
        "recording": "#F43F5E",
    },
    "ocean": {
        "accent": "#0EA5E9",
        "bg": "#0C1524",
        "text": "#F0F9FF",
        "recording": "#FB7185",
    },
    "crimson": {
        "accent": "#F43F5E",
        "bg": "#1A1016",
        "text": "#FFF1F2",
        "recording": "#FB923C",
    },
    "amber": {
        "accent": "#F59E0B",
        "bg": "#19140E",
        "text": "#FFFBEB",
        "recording": "#EF4444",
    },
    "violet": {
        "accent": "#A855F7",
        "bg": "#161022",
        "text": "#FAF5FF",
        "recording": "#EC4899",
    },
    "light": {
        "accent": "#4F46E5",
        "bg": "#F1F5F9",
        "text": "#0F172A",
        "recording": "#DC2626",
    },
}

DEFAULT_THEME_PRESET = "midnight"

# Curated one-click recording indicator colors (key, hex, i18n label key)
RECORDING_COLOR_PRESETS: Tuple[Tuple[str, str, str], ...] = (
    ("red", "#EF4444", "rec_color_red"),
    ("black", "#111114", "rec_color_black"),
    ("white", "#FFFFFF", "rec_color_white"),
    ("emerald", "#10B981", "rec_color_emerald"),
    ("ocean", "#0EA5E9", "rec_color_ocean"),
    ("violet", "#A855F7", "rec_color_violet"),
    ("amber", "#F59E0B", "rec_color_amber"),
    ("pink", "#EC4899", "rec_color_pink"),
)


def normalize_hex(value: Optional[str], fallback: str) -> str:
    """Validate and normalize a 6-digit hex color to uppercase '#RRGGBB'."""
    s = (value or "").strip()
    if not _HEX_RE.match(s):
        return fallback.upper()
    if not s.startswith("#"):
        s = "#" + s
    return s.upper()


def hex_to_rgb(hex_color: str) -> Tuple[int, int, int]:
    clean = normalize_hex(hex_color, "#000000").lstrip("#")
    return int(clean[0:2], 16), int(clean[2:4], 16), int(clean[4:6], 16)


def rgb_to_hex(r: int, g: int, b: int) -> str:
    r = max(0, min(255, int(round(r))))
    g = max(0, min(255, int(round(g))))
    b = max(0, min(255, int(round(b))))
    return f"#{r:02X}{g:02X}{b:02X}"


def blend_hex(c1: str, c2: str, ratio: float) -> str:
    """Linearly interpolate between c1 (ratio=0) and c2 (ratio=1)."""
    t = max(0.0, min(1.0, float(ratio)))
    r1, g1, b1 = hex_to_rgb(c1)
    r2, g2, b2 = hex_to_rgb(c2)
    return rgb_to_hex(r1 + (r2 - r1) * t, g1 + (g2 - g1) * t, b1 + (b2 - b1) * t)


def relative_luminance(hex_color: str) -> float:
    r, g, b = hex_to_rgb(hex_color)
    return (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255.0


def is_light_color(hex_color: str) -> bool:
    return relative_luminance(hex_color) >= 0.56


def contrast_text(bg_hex: str) -> str:
    return "#0F172A" if relative_luminance(bg_hex) >= 0.62 else "#FFFFFF"


@dataclass(frozen=True)
class ThemePalette:
    preset: str
    is_light: bool
    bg: str
    sidebar_bg: str
    surface: str
    input_bg: str
    disabled_bg: str
    border: str
    border_strong: str
    divider: str
    btn_bg: str
    btn_hover: str
    btn_disabled_bg: str
    text: str
    text_muted: str
    text_subtle: str
    accent: str
    accent_hover: str
    accent_light: str
    accent_fg: str
    accent_sel_bg: str
    accent_sel_fg: str
    nav_active_bg: str
    nav_active_fg: str
    recording: str
    recording_light: str
    recording_bg_top: str
    recording_bg_bot: str
    pill_bg_top: str
    pill_bg_bot: str
    danger_bg: str
    danger_border: str
    danger_text: str
    danger_hover_bg: str
    scroll_handle: str


def resolve_theme(
    preset: Optional[str] = None,
    *,
    accent: Optional[str] = None,
    bg: Optional[str] = None,
    text: Optional[str] = None,
    recording: Optional[str] = None,
    recording_follow_theme: bool = False,
) -> ThemePalette:
    """Build a complete, high-contrast ThemePalette from a preset and/or custom hex colors."""
    preset_key = (preset or DEFAULT_THEME_PRESET).strip().lower()
    base = THEME_PRESETS.get(preset_key, THEME_PRESETS[DEFAULT_THEME_PRESET])

    eff_accent = normalize_hex(accent, base["accent"])
    eff_bg = normalize_hex(bg, base["bg"])
    eff_text = normalize_hex(text, base["text"])
    eff_rec = eff_accent if recording_follow_theme else normalize_hex(recording, base["recording"])

    light = is_light_color(eff_bg)
    acc_fg = contrast_text(eff_accent)

    if light:
        sidebar_bg = blend_hex(eff_bg, "#FFFFFF", 0.45)
        surface = "#FFFFFF" if eff_bg != "#FFFFFF" else "#F8FAFC"
        input_bg = blend_hex(eff_bg, "#FFFFFF", 0.72)
        disabled_bg = blend_hex(eff_bg, "#000000", 0.05)
        border = blend_hex(eff_bg, "#000000", 0.11)
        border_strong = blend_hex(eff_bg, "#000000", 0.20)
        divider = blend_hex(surface, "#000000", 0.075)
        btn_bg = blend_hex(eff_bg, "#000000", 0.055)
        btn_hover = blend_hex(eff_bg, "#000000", 0.105)
        btn_disabled_bg = blend_hex(eff_bg, "#000000", 0.035)
        text_muted = blend_hex(eff_text, eff_bg, 0.26)
        text_subtle = blend_hex(eff_text, eff_bg, 0.48)
        accent_hover = blend_hex(eff_accent, "#000000", 0.14)
        accent_light = eff_accent
        accent_sel_bg = blend_hex(surface, eff_accent, 0.16)
        accent_sel_fg = eff_text
        nav_active_bg = blend_hex(sidebar_bg, eff_accent, 0.14)
        nav_active_fg = eff_text
        pill_bg_top = "#FFFFFF"
        pill_bg_bot = blend_hex(eff_bg, "#FFFFFF", 0.35)
        rec_bg_top = blend_hex("#FFFFFF", eff_rec, 0.14)
        rec_bg_bot = blend_hex("#FFFFFF", eff_rec, 0.22)
        rec_light = blend_hex(eff_rec, "#000000", 0.18)
        danger_bg = "#FEE2E2"
        danger_border = "#FCA5A5"
        danger_text = "#B91C1C"
        danger_hover_bg = "#DC2626"
        scroll_handle = blend_hex(eff_bg, "#000000", 0.22)
    else:
        sidebar_bg = blend_hex(eff_bg, "#000000", 0.18)
        surface = blend_hex(eff_bg, "#FFFFFF", 0.048)
        input_bg = blend_hex(eff_bg, "#FFFFFF", 0.075)
        disabled_bg = blend_hex(eff_bg, "#000000", 0.26)
        border = blend_hex(eff_bg, "#FFFFFF", 0.095)
        border_strong = blend_hex(eff_bg, "#FFFFFF", 0.165)
        divider = blend_hex(surface, "#FFFFFF", 0.07)
        btn_bg = blend_hex(eff_bg, "#FFFFFF", 0.085)
        btn_hover = blend_hex(eff_bg, "#FFFFFF", 0.145)
        btn_disabled_bg = blend_hex(eff_bg, "#FFFFFF", 0.035)
        text_muted = blend_hex(eff_text, eff_bg, 0.22)
        text_subtle = blend_hex(eff_text, eff_bg, 0.48)
        accent_hover = blend_hex(eff_accent, "#000000", 0.16)
        accent_light = blend_hex(eff_accent, "#FFFFFF", 0.26)
        accent_sel_bg = blend_hex(eff_bg, eff_accent, 0.34)
        accent_sel_fg = "#FFFFFF"
        nav_active_bg = blend_hex(sidebar_bg, eff_accent, 0.20)
        nav_active_fg = eff_text
        pill_bg_top = blend_hex(eff_bg, "#FFFFFF", 0.10)
        pill_bg_bot = blend_hex(eff_bg, "#000000", 0.08)
        rec_bg_top = blend_hex(eff_bg, eff_rec, 0.22)
        rec_bg_bot = blend_hex(eff_bg, eff_rec, 0.12)
        rec_light = blend_hex(eff_rec, "#FFFFFF", 0.58)
        danger_bg = "#2A161A"
        danger_border = "#7F1D1D"
        danger_text = "#FCA5A5"
        danger_hover_bg = "#7F1D1D"
        scroll_handle = blend_hex(eff_bg, "#FFFFFF", 0.16)

    return ThemePalette(
        preset=preset_key if preset_key in THEME_PRESETS else "custom",
        is_light=light,
        bg=eff_bg,
        sidebar_bg=sidebar_bg,
        surface=surface,
        input_bg=input_bg,
        disabled_bg=disabled_bg,
        border=border,
        border_strong=border_strong,
        divider=divider,
        btn_bg=btn_bg,
        btn_hover=btn_hover,
        btn_disabled_bg=btn_disabled_bg,
        text=eff_text,
        text_muted=text_muted,
        text_subtle=text_subtle,
        accent=eff_accent,
        accent_hover=accent_hover,
        accent_light=accent_light,
        accent_fg=acc_fg,
        accent_sel_bg=accent_sel_bg,
        accent_sel_fg=accent_sel_fg,
        nav_active_bg=nav_active_bg,
        nav_active_fg=nav_active_fg,
        recording=eff_rec,
        recording_light=rec_light,
        recording_bg_top=rec_bg_top,
        recording_bg_bot=rec_bg_bot,
        pill_bg_top=pill_bg_top,
        pill_bg_bot=pill_bg_bot,
        danger_bg=danger_bg,
        danger_border=danger_border,
        danger_text=danger_text,
        danger_hover_bg=danger_hover_bg,
        scroll_handle=scroll_handle,
    )


def theme_from_config(config) -> ThemePalette:
    """Resolve a ThemePalette from an AppConfig instance (or None for defaults)."""
    if config is None:
        return resolve_theme(DEFAULT_THEME_PRESET)
    return resolve_theme(
        getattr(config, "theme_preset", DEFAULT_THEME_PRESET),
        accent=getattr(config, "theme_accent", None),
        bg=getattr(config, "theme_bg", None),
        text=getattr(config, "theme_text", None),
        recording=getattr(config, "theme_recording", None),
        recording_follow_theme=bool(getattr(config, "recording_follow_theme", False)),
    )


def detect_matching_preset(accent: str, bg: str, text: str, recording: str) -> str:
    """Return matching preset key if colors exactly match a built-in preset, else 'custom'."""
    a = normalize_hex(accent, "")
    b = normalize_hex(bg, "")
    tx = normalize_hex(text, "")
    r = normalize_hex(recording, "")
    for key in THEME_PRESET_ORDER:
        p = THEME_PRESETS[key]
        if (a, b, tx, r) == (p["accent"].upper(), p["bg"].upper(), p["text"].upper(), p["recording"].upper()):
            return key
    return "custom"


def theme_preset_choices(t_fn) -> List[Tuple[str, str]]:
    """Build localized (preset_key, label) choices for Settings."""
    mapping = [
        ("midnight", "theme_midnight"),
        ("obsidian", "theme_obsidian"),
        ("graphite", "theme_graphite"),
        ("emerald", "theme_emerald"),
        ("ocean", "theme_ocean"),
        ("crimson", "theme_crimson"),
        ("amber", "theme_amber"),
        ("violet", "theme_violet"),
        ("light", "theme_light"),
        ("custom", "theme_custom"),
    ]
    return [(k, t_fn(i18n_key)) for k, i18n_key in mapping]
