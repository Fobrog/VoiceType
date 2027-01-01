"""Clean uninstall and Whisper model cache cleanup helpers for VoiceType."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import List, Tuple

from voicetype.config import APP_DIR, CUDA_LIBS_DIR, MODELS_DIR, VULKAN_DIR
from voicetype.i18n import get_language
from voicetype.system.text_input import set_autostart

# Patterns matching only faster-whisper model cache folders (never touches unrelated HF models)
_WHISPER_CACHE_GLOBS = (
    "models--*faster-whisper*",
    "models--Systran--faster-whisper*",
    "models--mobiuslabsgmbh--faster-whisper*",
    "models--dropbox-dash--faster-whisper*",
    "models--istupakov--*",
    "models--TelegramMessenger--TinyASR*",
)


def find_whisper_model_dirs() -> List[Path]:
    """Return all directories containing downloaded faster-whisper models."""
    found: List[Path] = []
    seen: set[str] = set()

    # 1. Local models folder inside app directory (if present)
    local_models = APP_DIR / "models"
    if local_models.is_dir():
        key = str(local_models.resolve()).lower()
        seen.add(key)
        found.append(local_models)

    # 2. Hugging Face cache folders belonging specifically to faster-whisper
    hf_home = Path(os.environ.get("HF_HOME") or (Path.home() / ".cache" / "huggingface"))
    hf_hub = hf_home / "hub"
    if hf_hub.is_dir():
        for pattern in _WHISPER_CACHE_GLOBS:
            for p in hf_hub.glob(pattern):
                if p.is_dir():
                    key = str(p.resolve()).lower()
                    if key not in seen:
                        seen.add(key)
                        found.append(p)

    return found


def dir_size_bytes(path: Path) -> int:
    total = 0
    if not path.exists():
        return 0
    for root, _dirs, files in os.walk(path):
        for fname in files:
            try:
                total += (Path(root) / fname).stat().st_size
            except OSError:
                pass
    return total


def format_size(num_bytes: int) -> str:
    mb = num_bytes / (1024 * 1024)
    gb_unit, mb_unit = ("ГБ", "МБ") if get_language() in ("ru", "uk") else ("GB", "MB")
    if mb >= 1024:
        return f"{mb / 1024:.2f} {gb_unit}"
    return f"{mb:.1f} {mb_unit}"


def get_cleanup_sizes() -> Tuple[int, int]:
    """Return (app_dir_bytes, models_bytes)."""
    model_dirs = find_whisper_model_dirs()
    models_bytes = sum(dir_size_bytes(d) for d in model_dirs)
    app_bytes = dir_size_bytes(APP_DIR)
    # Don't double-count local models folder if inside APP_DIR
    local_models = APP_DIR / "models"
    if local_models in model_dirs:
        app_bytes = max(0, app_bytes - dir_size_bytes(local_models))
    return app_bytes, models_bytes


def delete_whisper_models() -> int:
    """Delete only downloaded faster-whisper models. Returns number of removed dirs."""
    removed = 0
    for d in find_whisper_model_dirs():
        try:
            shutil.rmtree(d, ignore_errors=False)
            removed += 1
        except Exception:
            shutil.rmtree(d, ignore_errors=True)
    return removed


def remove_desktop_shortcuts() -> None:
    """Remove VoiceType shortcuts from Desktop and Start Menu if they exist."""
    candidates = [
        Path.home() / "Desktop" / "VoiceType.lnk",
        Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "VoiceType.lnk",
    ]
    for lnk in candidates:
        try:
            if lnk.exists():
                lnk.unlink()
        except OSError:
            pass


def official_uninstaller_path() -> Path | None:
    """Return path to Inno Setup unins000.exe if VoiceType was installed via Setup.exe."""
    cand = APP_DIR / "unins000.exe"
    return cand if cand.is_file() else None


def launch_official_uninstaller() -> bool:
    unins = official_uninstaller_path()
    if unins is None:
        return False
    creationflags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    subprocess.Popen([str(unins)], creationflags=creationflags, close_fds=True)
    return True


def schedule_self_uninstall(*, remove_models: bool = True, remove_app_dir: bool = True) -> None:
    """Remove autostart/shortcuts and spawn a detached cleanup script after app exits."""
    if remove_app_dir and official_uninstaller_path() is not None:
        if remove_models:
            delete_whisper_models()
        launch_official_uninstaller()
        return

    set_autostart(False, APP_DIR)
    remove_desktop_shortcuts()

    targets: List[Path] = []
    if remove_models:
        targets.extend(find_whisper_model_dirs())
    if remove_app_dir:
        targets.append(APP_DIR)

    if not targets:
        return

    # Write a small self-deleting batch script in %TEMP% that waits for this PID to exit
    pid = os.getpid()
    lines = [
        "@echo off",
        "chcp 65001 >nul",
        "timeout /t 2 /nobreak >nul",
        f"taskkill /PID {pid} /T /F >nul 2>&1",
        "timeout /t 1 /nobreak >nul",
    ]
    for t in targets:
        safe = str(t.resolve())
        # Safety guard: never allow deleting root or home directory
        if len(safe) < 8 or t.resolve() == Path.home().resolve():
            continue
        lines.append(
            f'for /L %%i in (1,1,5) do if exist "{safe}" (rmdir /s /q "{safe}" >nul 2>&1 & if exist "{safe}" timeout /t 1 /nobreak >nul)'
        )

    lines.append('del /f /q "%~f0" >nul 2>&1')

    tmp_bat = Path(tempfile.gettempdir()) / f"voicetype_uninstall_{pid}.bat"
    tmp_bat.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\r\n")

    creationflags = (
        subprocess.DETACHED_PROCESS
        | subprocess.CREATE_NEW_PROCESS_GROUP
        | subprocess.CREATE_NO_WINDOW
    )
    subprocess.Popen(
        ["cmd.exe", "/c", str(tmp_bat)],
        creationflags=creationflags,
        close_fds=True,
    )
