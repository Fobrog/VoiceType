"""Text post-processing: filler-word cleanup, word replacements, and per-app rules."""

from __future__ import annotations

import re
from typing import Iterable, Mapping, Optional

# Standalone vocal hesitation fillers (carefully bounded so real words are never damaged)
_FILLER_PATTERNS = [
    # Russian stretched vocal hesitations (e.g. "эээ", "ммм", "ааа", "гм", "ну ээ")
    re.compile(r"(?i)(?:^|(?<=[\s,.;:!?—–-]))(?:э{2,}|м{2,}|а{3,}|гм+|хм+)(?:(?=$|[\s,.;:!?—–-]))"),
    # English standalone hesitations ("uh", "uhh", "um", "umm", "erm", "hmm")
    re.compile(r"(?i)(?:^|(?<=[\s,.;:!?—–-]))(?:u+h+|u+m+|e+r+m+|h+m+)(?:(?=$|[\s,.;:!?—–-]))"),
]

_MULTI_SPACE_RE = re.compile(r"\s{2,}")
_SPACE_BEFORE_PUNCT_RE = re.compile(r"\s+([,.;:!?])")
_DUP_COMMA_RE = re.compile(r",\s*,+")
_LEADING_PUNCT_RE = re.compile(r"^[\s,;:\-—–]+")


def normalize_app_token(app_name: str) -> str:
    """Normalize an executable/app identifier for matching (e.g. 'Telegram.exe' -> 'telegram')."""
    s = (app_name or "").strip().lower()
    if s.endswith(".exe"):
        s = s[:-4]
    return s


def app_matches_rule(active_app: str, rule_app: str) -> bool:
    """Return True if rule_app is empty (global) or matches active_app."""
    raw = (rule_app or "").strip()
    if not raw:
        return True
    cur = normalize_app_token(active_app)
    if not cur:
        return False
    for part in raw.split(","):
        tok = normalize_app_token(part)
        if tok and (tok == cur or tok in cur):
            return True
    return False


def remove_filler_words(text: str) -> str:
    """Clean standalone hesitation fillers while preserving punctuation and capitalization."""
    if not text:
        return ""
    had_upper = any(ch.isalpha() and ch.isupper() for ch in text[:2])
    out = text
    for rx in _FILLER_PATTERNS:
        out = rx.sub(" ", out)
    out = _DUP_COMMA_RE.sub(",", out)
    out = _SPACE_BEFORE_PUNCT_RE.sub(r"\1", out)
    out = _MULTI_SPACE_RE.sub(" ", out)
    out = _LEADING_PUNCT_RE.sub("", out).strip()
    if out and had_upper and out[0].isalpha() and out[0].islower():
        out = out[0].upper() + out[1:]
    return out


def apply_word_replacements(
    text: str,
    replacements: Optional[Iterable[Mapping[str, str]]],
    active_app: str = "",
) -> str:
    """Apply user-defined global and app-specific find -> replace rules."""
    if not text or not replacements:
        return text

    out = text
    for rule in replacements:
        if not isinstance(rule, Mapping):
            continue
        find_s = str(rule.get("find") or "").strip()
        if not find_s:
            continue
        replace_s = str(rule.get("replace") or "")
        rule_app = str(rule.get("app") or "")
        if not app_matches_rule(active_app, rule_app):
            continue

        # Whole-word boundary when find starts/ends with alphanumeric characters
        escaped = re.escape(find_s)
        prefix = r"(?<!\w)" if find_s[0].isalnum() else ""
        suffix = r"(?!\w)" if find_s[-1].isalnum() else ""
        rx = re.compile(f"{prefix}{escaped}{suffix}", re.IGNORECASE)
        out = rx.sub(lambda _m, rep=replace_s: rep, out)

    out = _SPACE_BEFORE_PUNCT_RE.sub(r"\1", out)
    out = _MULTI_SPACE_RE.sub(" ", out).strip()
    return out


def process_dictated_text(
    text: str,
    *,
    active_app: str = "",
    clean_fillers: bool = False,
    replacements: Optional[Iterable[Mapping[str, str]]] = None,
) -> str:
    """Run the full post-processing pipeline on transcribed text."""
    out = (text or "").strip()
    if not out:
        return ""
    if clean_fillers:
        out = remove_filler_words(out)
    if replacements:
        out = apply_word_replacements(out, replacements, active_app=active_app)
    return out.strip()


def should_auto_enter(default_auto_enter: bool, active_app: str, auto_enter_apps: str) -> bool:
    """Decide whether to press Enter after pasting (global toggle OR matching app rule)."""
    if default_auto_enter:
        return True
    if not (auto_enter_apps or "").strip():
        return False
    return app_matches_rule(active_app, auto_enter_apps)
