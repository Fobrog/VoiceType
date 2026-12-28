"""Entry point for VoiceType — local GPU voice typing for any Windows input field."""

from __future__ import annotations

import ctypes
import logging
from logging.handlers import RotatingFileHandler
import sys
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


def _acquire_single_instance_mutex():
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.CreateMutexW(None, False, MUTEX_NAME)
    if kernel32.GetLastError() == ERROR_ALREADY_EXISTS:
        if handle:
            kernel32.CloseHandle(handle)
        return None
    return handle


def main() -> int:
    _setup_logging()
    log = logging.getLogger("voicetype")

    mutex = _acquire_single_instance_mutex()
    if mutex is None:
        app = QApplication(sys.argv)
        QMessageBox.information(
            None,
            APP_NAME,
            f"{APP_NAME} уже запущен!\nПроверь значок микрофона в трее (возле часов) или плавающую кнопку на экране.",
        )
        return 0

    try:
        QApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
        )
    except Exception:
        pass

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)

    log.info("Starting %s from %s", APP_NAME, PROJECT_DIR)
    controller = VoiceController(app)  # noqa: F841

    rc = app.exec()
    ctypes.windll.kernel32.CloseHandle(mutex)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
