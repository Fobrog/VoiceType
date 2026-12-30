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
from voicetype.core.downloader import (
    download_file_parallel,
    extract_remote_zip_entries,
    format_progress_detail,
)
from voicetype.i18n import t

log = logging.getLogger("voicetype.cuda")

_REGISTERED_HANDLES: list = []
_REGISTERED_DIRS: List[str] = []

_REQUIRED_DLLS = ("cublas64_12.dll", "cublasLt64_12.dll", "cudnn_ops64_9.dll", "cudnn_cnn64_9.dll")
# Only the exact DLLs needed by faster-whisper / CTranslate2 (skips ~600 MB of unused cuDNN precompiled engines!)
_CUDA_WHEEL_TARGETS = (
    ("nvidia-cublas-cu12", ("cublas64_12.dll", "cublasLt64_12.dll")),
    ("nvidia-cudnn-cu12", ("cudnn64_9.dll", "cudnn_ops64_9.dll", "cudnn_cnn64_9.dll")),
)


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
    wanted_dlls: Tuple[str, ...],
    on_status: Optional[Callable[[str], None]] = None,
    on_progress: Optional[Callable[[str, int, str], None]] = None,
) -> None:
    stage = t("prog_downloading_cuda", label=label)
    last_pct = {"val": -1}

    def _cb(done: int, total: int, speed: float) -> None:
        if total <= 0:
            return
        pct = min(99, max(0, int(done * 100 / total)))
        if pct != last_pct["val"]:
            last_pct["val"] = pct
            if on_status:
                on_status(f"{label} {pct}%")
            if on_progress:
                on_progress(stage, pct, format_progress_detail(done, total, speed))

    # Fast path: stream ONLY required DLL entries over parallel HTTP Range requests (saves ~600 MB on cuDNN!)
    try:
        if on_progress:
            on_progress(stage, 0, "")
        extract_remote_zip_entries(
            url,
            wanted_dlls,
            dest_dir,
            max_workers=6,
            on_progress=_cb,
        )
        if on_progress:
            on_progress(stage, 100, "")
        return
    except Exception as exc:
        log.warning("Selective Range extraction for %s failed (%s); falling back to parallel wheel download", label, exc)

    # Fallback: parallel full wheel download + selective extract
    tmp_dir = dest_dir / "_tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tmp_whl = tmp_dir / "pkg.whl"
    wanted_low = {w.lower() for w in wanted_dlls}
    try:
        download_file_parallel(url, tmp_whl, max_workers=6, on_progress=_cb)
        extract_msg = t("status_extracting_cuda", label=label)
        if on_status:
            on_status(extract_msg)
        if on_progress:
            on_progress(extract_msg, 99, "")

        with zipfile.ZipFile(tmp_whl, "r") as zf:
            for member in zf.namelist():
                dll_name = Path(member).name
                if dll_name.lower() in wanted_low:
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
    """Ensure NVIDIA cuBLAS & cuDNN DLLs exist locally (downloads only needed DLLs in parallel)."""
    register_cuda_dlls()
    if has_cuda_runtime_dlls():
        return True
    if not nvidia_gpu_present():
        return False

    CUDA_LIBS_DIR.mkdir(parents=True, exist_ok=True)
    try:
        total_pkgs = len(_CUDA_WHEEL_TARGETS)
        for idx, (pkg, wanted_dlls) in enumerate(_CUDA_WHEEL_TARGETS, start=1):
            if all((CUDA_LIBS_DIR / d).is_file() for d in wanted_dlls):
                continue
            label = f"CUDA {idx}/{total_pkgs}"
            prep = t("status_preparing_cuda", label=label)
            if on_status:
                on_status(prep)
            if on_progress:
                on_progress(prep, 0, "")
            url = _resolve_pypi_wheel_url(pkg)
            log.info("Downloading %s (%s) from %s", pkg, ", ".join(wanted_dlls), url)
            _download_and_extract_dlls(
                url,
                CUDA_LIBS_DIR,
                label,
                wanted_dlls,
                on_status=on_status,
                on_progress=on_progress,
            )

        register_cuda_dlls()
        return has_cuda_runtime_dlls()
    except Exception:
        log.exception("Failed to download CUDA runtime DLLs")
        return False
