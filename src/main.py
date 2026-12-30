"""Entry point for VoiceType — local GPU voice typing for any Windows input field."""

from __future__ import annotations

import ctypes
import logging
from logging.handlers import RotatingFileHandler
import sys
import threading
import time
from pathlib import Path

# Ensure project root is on sys.path even when launched from elsewhere
IS_FROZEN = bool(getattr(sys, "frozen", False))
SRC_DIR = Path(__file__).resolve().parent
PROJECT_DIR = Path(sys.executable).resolve().parent if IS_FROZEN else SRC_DIR.parent
if not IS_FROZEN and str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

# Register CUDA/cuDNN DLLs BEFORE any native library loads
from voicetype.core.cuda import register_cuda_dlls  # noqa: E402

register_cuda_dlls()

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from voicetype import APP_NAME  # noqa: E402
from voicetype.app import VoiceController  # noqa: E402
from voicetype.config import AppConfig  # noqa: E402
from voicetype.i18n import set_language, t  # noqa: E402
from voicetype.ui.icons import make_app_icon  # noqa: E402
from voicetype.ui.theme import theme_from_config  # noqa: E402

LOG_PATH = PROJECT_DIR / "voicetype.log"
MUTEX_NAME = "Global\\VoiceTypeSingleInstanceMutex_v1"
ERROR_ALREADY_EXISTS = 183


def _setup_logging() -> None:
    handlers: list[logging.Handler] = [
        RotatingFileHandler(
            LOG_PATH,
            maxBytes=1_000_000,
            backupCount=1,
            encoding="utf-8",
        )
    ]
    if sys.stdout is not None:
        handlers.append(logging.StreamHandler(sys.stdout))
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=handlers,
    )
    err_log = logging.getLogger("voicetype.uncaught")

    def _sys_hook(exc_type, exc_value, exc_tb):
        err_log.error("Uncaught exception", exc_info=(exc_type, exc_value, exc_tb))

    def _thread_hook(args):
        err_log.error("Uncaught thread exception", exc_info=(args.exc_type, args.exc_value, args.exc_traceback))

    sys.excepthook = _sys_hook
    threading.excepthook = _thread_hook


def _acquire_single_instance_mutex(wait_seconds: float = 0.0):
    kernel32 = ctypes.windll.kernel32
    deadline = time.monotonic() + max(0.0, wait_seconds)
    while True:
        handle = kernel32.CreateMutexW(None, False, MUTEX_NAME)
        if kernel32.GetLastError() != ERROR_ALREADY_EXISTS:
            return handle
        if handle:
            kernel32.CloseHandle(handle)
        if time.monotonic() >= deadline:
            return None
        time.sleep(0.15)


def main() -> int:
    _setup_logging()
    log = logging.getLogger("voicetype")

    try:
        set_language(AppConfig.load().ui_language)
    except Exception:
        set_language("auto")

    is_restarting = "--restarting" in sys.argv[1:]
    mutex = _acquire_single_instance_mutex(wait_seconds=8.0 if is_restarting else 0.0)
    if mutex is None:
        app = QApplication(sys.argv)
        QMessageBox.information(
            None,
            APP_NAME,
            t("already_running", app=APP_NAME),
        )
        return 0

    # Tell Windows taskbar to display VoiceType's own icon instead of pythonw.exe's icon
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Fobrog.VoiceType.Desktop")
    except Exception:
        pass

    try:
        QApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
        )
    except Exception:
        pass

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)
    try:
        cfg_theme = theme_from_config(AppConfig.load())
        app.setWindowIcon(make_app_icon(cfg_theme.accent, cfg_theme.accent_fg))
    except Exception:
        app.setWindowIcon(make_app_icon())

    log.info("Starting %s from %s", APP_NAME, PROJECT_DIR)
    controller = VoiceController(app)  # noqa: F841

    rc = app.exec()
    ctypes.windll.kernel32.CloseHandle(mutex)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
