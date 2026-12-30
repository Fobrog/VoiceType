"""Configure and (for frozen builds) on-demand download NVIDIA CUDA / cuDNN DLLs."""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path
from typing import Callable, List, Optional, Tuple

from voicetype.config import CUDA_LIBS_DIR
from voicetype.i18n import t
from voicetype.system.uninstall import format_size

log = logging.getLogger("voicetype.cuda")

_REGISTERED_HANDLES: list = []
_REGISTERED_DIRS: List[str] = []

_REQUIRED_DLLS = ("cublas64_12.dll", "cublasLt64_12.dll", "cudnn_ops64_9.dll")
_CUDA_PYPI_PACKAGES = ("nvidia-cublas-cu12", "nvidia-cudnn-cu12")


def _add_dir(dll_dir: Path) -> bool:
    if not dll_dir.is_dir():
        return False
    dir_str = str(dll_dir.resolve())
    if dir_str in _REGISTERED_DIRS:
        return True
    try:
        handle = os.add_dll_directory(dir_str)
        _REGISTERED_HANDLES.append(handle)
    except OSError:
        pass
    path_parts = os.environ.get("PATH", "").split(os.pathsep)
    if dir_str.lower() not in {p.lower() for p in path_parts if p}:
        os.environ["PATH"] = dir_str + os.pathsep + os.environ.get("PATH", "")
    _REGISTERED_DIRS.append(dir_str)
    return True


def register_cuda_dlls() -> List[str]:
    """Register local cuda_libs and venv nvidia DLL dirs BEFORE importing ctranslate2."""
    if sys.platform != "win32":
        return []

    # 1. Local portable cuda_libs folder next to VoiceType.exe
    _add_dir(CUDA_LIBS_DIR)

    # 2. site-packages/nvidia/*/bin (development / venv runs)
    roots: List[Path] = []
    venv_sp = Path(sys.prefix) / "Lib" / "site-packages"
    if venv_sp.is_dir():
        roots.append(venv_sp)
    for entry in sys.path:
        if entry and "site-packages" in entry.lower():
            p = Path(entry)
            if p.is_dir() and p not in roots:
                roots.append(p)

    for root in roots:
        for parts in (
            ("nvidia", "cublas", "bin"),
            ("nvidia", "cudnn", "bin"),
            ("nvidia", "cuda_runtime", "bin"),
            ("nvidia", "cuda_nvrtc", "bin"),
        ):
            _add_dir(root.joinpath(*parts))

    return list(_REGISTERED_DIRS)


def nvidia_gpu_present() -> bool:
    """Fast check whether an NVIDIA GPU driver is installed on this Windows machine."""
    if sys.platform != "win32":
        return False
    try:
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        res = subprocess.run(
            ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
            capture_output=True,
            text=True,
            timeout=4,
            creationflags=creationflags,
        )
        return res.returncode == 0 and bool(res.stdout.strip())
    except Exception:
        return False


def has_cuda_runtime_dlls() -> bool:
    """Check if required cuBLAS + cuDNN DLLs are present in registered dirs or system PATH."""
    search_dirs = [Path(d) for d in _REGISTERED_DIRS]
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        if entry:
            p = Path(entry)
            if p.is_dir():
                search_dirs.append(p)

    for dll_name in _REQUIRED_DLLS:
        if not any((d / dll_name).is_file() for d in search_dirs):
            return False
    return True


def _ver_key(ver: str) -> Tuple[int, ...]:
    nums = re.findall(r"\d+", ver or "")
    return tuple(int(n) for n in nums) if nums else (0,)


def _resolve_pypi_wheel_url(pkg_name: str) -> str:
    """Resolve the newest Windows x64 wheel URL from PyPI (scanning older releases if latest is Linux-only)."""
    api_url = f"https://pypi.org/pypi/{pkg_name}/json"
    req = urllib.request.Request(api_url, headers={"User-Agent": "VoiceType/1.4"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    # 1. Check latest release first
    for item in data.get("urls") or []:
        fn = str(item.get("filename", "")).lower()
        if fn.endswith(".whl") and "win_amd64" in fn and not item.get("yanked"):
            return str(item["url"])

    # 2. Fallback: scan all releases newest -> oldest (handles Linux-only point releases like cublas 12.9.3.13)
    releases = data.get("releases") or {}
    for ver in sorted(releases.keys(), key=_ver_key, reverse=True):
        for item in releases.get(ver) or []:
            fn = str(item.get("filename", "")).lower()
            if fn.endswith(".whl") and "win_amd64" in fn and not item.get("yanked"):
                log.info("Using %s %s win_amd64 wheel (latest release has no Windows wheel)", pkg_name, ver)
                return str(item["url"])

    raise RuntimeError(f"Windows wheel not found for {pkg_name} on PyPI")


def _download_and_extract_dlls(
    url: str,
    dest_dir: Path,
    label: str,
    on_status: Optional[Callable[[str], None]] = None,
    on_progress: Optional[Callable[[str, int, str], None]] = None,
) -> None:
    tmp_dir = dest_dir / "_tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tmp_whl = tmp_dir / "pkg.whl"

    try:
        req = urllib.request.Request(url, headers={"User-Agent": "VoiceType/1.0"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            total = int(resp.headers.get("Content-Length") or 0)
            downloaded = 0
            last_pct = -1
            stage = t("prog_downloading_cuda", label=label)
            if on_progress:
                on_progress(stage, 0, f"0 / {format_size(total)}" if total > 0 else "")
            with open(tmp_whl, "wb") as out:
                while True:
                    chunk = resp.read(1024 * 512)
                    if not chunk:
                        break
                    out.write(chunk)
                    downloaded += len(chunk)
                    if total > 0:
                        pct = min(99, int(downloaded * 100 / total))
                        if pct != last_pct:
                            last_pct = pct
                            if on_status:
                                on_status(f"{label} {pct}%")
                            if on_progress:
                                on_progress(
                                    stage,
                                    pct,
                                    f"{format_size(downloaded)} / {format_size(total)}",
                                )

        extract_msg = t("status_extracting_cuda", label=label)
        if on_status:
            on_status(extract_msg)
        if on_progress:
            on_progress(extract_msg, 99, "")

        with zipfile.ZipFile(tmp_whl, "r") as zf:
            for member in zf.namelist():
                if member.lower().endswith(".dll"):
                    dll_name = Path(member).name
                    target = dest_dir / dll_name
                    with zf.open(member) as src, open(target, "wb") as dst:
                        shutil.copyfileobj(src, dst)
        if on_progress:
            on_progress(stage, 100, "")
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def ensure_cuda_runtime_dlls(
    on_status: Optional[Callable[[str], None]] = None,
    on_progress: Optional[Callable[[str, int, str], None]] = None,
) -> bool:
    """Ensure NVIDIA cuBLAS & cuDNN DLLs exist locally (downloads them once if missing)."""
    register_cuda_dlls()
    if has_cuda_runtime_dlls():
        return True
    if not nvidia_gpu_present():
        return False

    CUDA_LIBS_DIR.mkdir(parents=True, exist_ok=True)
    try:
        for idx, pkg in enumerate(_CUDA_PYPI_PACKAGES, start=1):
            label = f"CUDA {idx}/{len(_CUDA_PYPI_PACKAGES)}"
            prep = t("status_preparing_cuda", label=label)
            if on_status:
                on_status(prep)
            if on_progress:
                on_progress(prep, 0, "")
            url = _resolve_pypi_wheel_url(pkg)
            log.info("Downloading %s from %s", pkg, url)
            _download_and_extract_dlls(
                url,
                CUDA_LIBS_DIR,
                label,
                on_status=on_status,
                on_progress=on_progress,
            )

        register_cuda_dlls()
        return has_cuda_runtime_dlls()
    except Exception:
        log.exception("Failed to download CUDA runtime DLLs")
        return False
