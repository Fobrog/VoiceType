"""Vulkan GPU Whisper backend (whisper.cpp) supporting AMD Radeon, Intel Arc/Iris, and NVIDIA GPUs."""

from __future__ import annotations

import atexit
import io
import json
import logging
from pathlib import Path
import re
import socket
import subprocess
import threading
import time
from typing import Callable, Optional, Tuple
import urllib.request
import uuid
import wave
import zipfile

import numpy as np

from voicetype.config import MODELS_DIR, VULKAN_DIR
from voicetype.core.downloader import download_file_parallel, format_progress_detail
from voicetype.i18n import t

log = logging.getLogger("voicetype.vulkan")

VULKAN_ZIP_URL = (
    "https://github.com/jerryshell/whisper.cpp-windows-vulkan-bin/"
    "releases/download/v1.0.0/whisper.cpp-windows-vulkan.zip"
)
_REQUIRED_BINARIES = (
    "whisper-server.exe",
    "whisper.dll",
    "ggml.dll",
    "ggml-base.dll",
    "ggml-cpu.dll",
    "ggml-vulkan.dll",
)

# Quantized GGML models on ggerganov/whisper.cpp (3x smaller & faster to download!)
GGML_MODEL_MAP: dict[str, Tuple[str, str]] = {
    "tiny": ("ggerganov/whisper.cpp", "ggml-tiny-q5_1.bin"),
    "base": ("ggerganov/whisper.cpp", "ggml-base-q5_1.bin"),
    "small": ("ggerganov/whisper.cpp", "ggml-small-q5_1.bin"),
    "medium": ("ggerganov/whisper.cpp", "ggml-medium-q5_0.bin"),
    "large-v3-turbo-int8": ("ggerganov/whisper.cpp", "ggml-large-v3-turbo-q5_0.bin"),
    "large-v3-turbo-ru": ("ggerganov/whisper.cpp", "ggml-large-v3-turbo-q5_0.bin"),
    "large-v3-turbo": ("ggerganov/whisper.cpp", "ggml-large-v3-turbo-q5_0.bin"),
    "distil-large-v3.5": ("ggerganov/whisper.cpp", "ggml-large-v3-turbo-q5_0.bin"),
    "large-v3": ("ggerganov/whisper.cpp", "ggml-large-v3-q5_0.bin"),
}


def has_vulkan_runtime() -> bool:
    return all((VULKAN_DIR / name).is_file() for name in _REQUIRED_BINARIES)


def ensure_vulkan_runtime(
    on_progress: Optional[Callable[[str, int, str], None]] = None,
) -> Path:
    """Download the compact (~17.5 MB) whisper.cpp Vulkan runtime once if not present."""
    if has_vulkan_runtime():
        return VULKAN_DIR / "whisper-server.exe"

    VULKAN_DIR.mkdir(parents=True, exist_ok=True)
    tmp_zip = VULKAN_DIR / "_vulkan_runtime.zip"
    stage = t("prog_downloading_vulkan")
    last_pct = {"val": -1}

    def _cb(done: int, total: int, speed: float) -> None:
        if total <= 0 or not on_progress:
            return
        pct = min(99, max(0, int(done * 100 / total)))
        if pct != last_pct["val"]:
            last_pct["val"] = pct
            on_progress(stage, pct, format_progress_detail(done, total, speed))

    try:
        if on_progress:
            on_progress(stage, 0, "")
        download_file_parallel(VULKAN_ZIP_URL, tmp_zip, max_workers=6, on_progress=_cb)
        wanted = {n.lower() for n in _REQUIRED_BINARIES}
        with zipfile.ZipFile(tmp_zip, "r") as zf:
            for member in zf.namelist():
                bn = Path(member).name
                if bn.lower() in wanted:
                    target = VULKAN_DIR / bn
                    with zf.open(member) as src, open(target, "wb") as dst:
                        dst.write(src.read())
        if on_progress:
            on_progress(stage, 100, "")
    finally:
        try:
            tmp_zip.unlink(missing_ok=True)
        except OSError:
            pass

    if not has_vulkan_runtime():
        raise RuntimeError("Vulkan runtime archive was incomplete")
    return VULKAN_DIR / "whisper-server.exe"


def resolve_or_download_ggml_model(
    model_size: str,
    on_progress: Optional[Callable[[str, int, str], None]] = None,
) -> Path:
    """Return local GGML model path, downloading via 6-thread HTTP Range (with hf-mirror fallback)."""
    repo_id, filename = GGML_MODEL_MAP.get(model_size, GGML_MODEL_MAP["large-v3-turbo-int8"])
    ggml_dir = MODELS_DIR / "ggml"
    ggml_dir.mkdir(parents=True, exist_ok=True)
    target = ggml_dir / filename
    if target.is_file() and target.stat().st_size > 1_000_000:
        return target

    stage = t("prog_downloading_model", model=f"{model_size} (Vulkan)")
    last_pct = {"val": -1}

    def _cb(done: int, total: int, speed: float) -> None:
        if total <= 0 or not on_progress:
            return
        pct = min(99, max(0, int(done * 100 / total)))
        if pct != last_pct["val"]:
            last_pct["val"] = pct
            on_progress(stage, pct, format_progress_detail(done, total, speed))

    urls = [
        f"https://huggingface.co/{repo_id}/resolve/main/{filename}",
        f"https://hf-mirror.com/{repo_id}/resolve/main/{filename}",
    ]
    last_err: Optional[Exception] = None
    for url in urls:
        try:
            if on_progress:
                on_progress(stage, 0, "")
            log.info("Downloading GGML model %s from %s", filename, url)
            download_file_parallel(url, target, max_workers=6, on_progress=_cb)
            if on_progress:
                on_progress(stage, 100, "")
            return target
        except Exception as exc:
            last_err = exc
            log.warning("GGML download failed from %s: %s", url, exc)

    raise RuntimeError(f"Failed to download GGML model {filename}: {last_err}")


def _pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _audio_to_wav_bytes(audio: np.ndarray, sample_rate: int = 16000) -> bytes:
    clipped = np.clip(audio, -1.0, 1.0)
    pcm16 = (clipped * 32767.0).astype("<i2")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm16.tobytes())
    return buf.getvalue()


def _encode_multipart(fields: dict[str, str], filename: str, file_bytes: bytes) -> Tuple[bytes, str]:
    boundary = f"----VoiceTypeBoundary{uuid.uuid4().hex}"
    parts: list[bytes] = []
    for k, v in fields.items():
        parts.append(
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{k}"\r\n\r\n'
            f"{v}\r\n".encode("utf-8")
        )
    parts.append(
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        f"Content-Type: audio/wav\r\n\r\n".encode("utf-8")
    )
    parts.append(file_bytes)
    parts.append(f"\r\n--{boundary}--\r\n".encode("utf-8"))
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


class VulkanWhisperServer:
    """Manages a persistent local whisper-server.exe process accelerated by Vulkan GPU."""

    def __init__(self) -> None:
        self._proc: Optional[subprocess.Popen] = None
        self._port: int = 0
        self._model_size: str = ""
        self._gpu_name: str = "Vulkan GPU"
        self._stderr_lines: list[str] = []
        self._lock = threading.Lock()
        atexit.register(self.stop)

    @property
    def is_running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    @property
    def gpu_name(self) -> str:
        return self._gpu_name

    def start(
        self,
        model_size: str,
        on_progress: Optional[Callable[[str, int, str], None]] = None,
    ) -> str:
        self.stop()
        server_exe = ensure_vulkan_runtime(on_progress=on_progress)
        model_path = resolve_or_download_ggml_model(model_size, on_progress=on_progress)

        load_msg = t("status_loading_model", model=model_size, device="Vulkan GPU")
        if on_progress:
            on_progress(load_msg, 25, "")

        port = _pick_free_port()
        cmd = [
            str(server_exe),
            "--host", "127.0.0.1",
            "--port", str(port),
            "--model", str(model_path),
            "--no-timestamps",
            "--flash-attn",
            "--language", "auto",
            "--threads", str(min(6, max(2, (socket.gethostname() and 4)))),
        ]
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        proc = subprocess.Popen(
            cmd,
            cwd=str(VULKAN_DIR),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=creationflags,
        )
        self._proc = proc
        self._port = port
        self._model_size = model_size
        self._gpu_name = "Vulkan GPU"
        self._stderr_lines = []

        def _drain_stderr() -> None:
            assert proc.stderr is not None
            for line in proc.stderr:
                s = line.strip()
                if not s:
                    continue
                self._stderr_lines.append(s)
                if len(self._stderr_lines) > 80:
                    self._stderr_lines.pop(0)
                m = re.search(r"ggml_vulkan:\s*0\s*=\s*([^|]+)", s)
                if m:
                    self._gpu_name = m.group(1).strip()

        threading.Thread(target=_drain_stderr, daemon=True).start()

        # Wait until whisper-server accepts TCP connections on localhost
        deadline = time.monotonic() + 45.0
        ready = False
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                tail = " | ".join(self._stderr_lines[-5:])
                self.stop()
                raise RuntimeError(f"whisper-server exited with code {proc.returncode}: {tail}")
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.35):
                    ready = True
                    break
            except OSError:
                time.sleep(0.15)

        if not ready:
            tail = " | ".join(self._stderr_lines[-5:])
            self.stop()
            raise RuntimeError(f"whisper-server did not start in time: {tail}")

        if on_progress:
            on_progress(t("prog_ready"), 100, "")
        log.info("Vulkan whisper-server ready on 127.0.0.1:%d (%s)", port, self._gpu_name)
        return self._gpu_name

    def infer(
        self,
        audio: np.ndarray,
        *,
        language: Optional[str] = None,
        initial_prompt: str = "",
    ) -> dict:
        if not self.is_running:
            raise RuntimeError(t("err_model_not_loaded"))
        wav_bytes = _audio_to_wav_bytes(audio, 16000)
        fields = {
            "response_format": "verbose_json",
            "temperature": "0.0",
            "language": language or "auto",
        }
        if initial_prompt.strip():
            fields["prompt"] = initial_prompt.strip()
        body, content_type = _encode_multipart(fields, "speech.wav", wav_bytes)
        req = urllib.request.Request(
            f"http://127.0.0.1:{self._port}/inference",
            data=body,
            headers={"Content-Type": content_type},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8", errors="replace"))

    def stop(self) -> None:
        with self._lock:
            proc = self._proc
            self._proc = None
            self._port = 0
        if proc is not None:
            try:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=3.0)
                    except subprocess.TimeoutExpired:
                        proc.kill()
            except Exception:
                pass
