"""Local GPU/CPU Whisper transcription engine with VRAM auto-unload & parallel wake."""

from __future__ import annotations

import gc
import logging
import os
import re
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

import numpy as np

from voicetype.config import IS_FROZEN, MODELS_DIR
from voicetype.core.cuda import (
    ensure_cuda_runtime_dlls,
    has_cuda_runtime_dlls,
    nvidia_gpu_present,
    register_cuda_dlls,
)
from voicetype.core.downloader import format_progress_detail
from voicetype.core.gpu import detect_gpus
from voicetype.core.onnx_asr_engine import (
    ONNX_ASR_MODELS,
    OnnxAsrEngine,
    delete_onnx_model,
    ensure_onnx_model_downloaded,
    get_onnx_model_disk_status,
    is_onnx_asr_model,
)
from voicetype.core.vulkan_whisper import VulkanWhisperServer
from voicetype.i18n import resolve_priority_language, t
from voicetype.system.uninstall import dir_size_bytes

# Register pip-installed CUDA / cuDNN DLLs BEFORE importing ctranslate2 / faster_whisper
register_cuda_dlls()

import ctranslate2  # noqa: E402
import huggingface_hub  # noqa: E402
from faster_whisper import WhisperModel  # noqa: E402
from faster_whisper.utils import _MODELS as _WHISPER_MODELS, download_model as _fw_download_model  # noqa: E402
from faster_whisper.vad import (  # noqa: E402
    VadOptions,
    collect_chunks,
    get_speech_timestamps,
)
from tqdm import tqdm as _BaseTqdm  # noqa: E402

log = logging.getLogger("voicetype.transcriber")

_VAD_OPTIONS = VadOptions(
    min_silence_duration_ms=450,
    speech_pad_ms=250,
    threshold=0.45,
)


def extract_speech_audio(audio: np.ndarray) -> np.ndarray:
    """Run Silero VAD once on CPU and return concatenated speech frames (or empty array)."""
    if audio.size < 3200:
        return np.zeros((0,), dtype=np.float32)
    wav = np.asarray(audio, dtype=np.float32)
    mean = float(np.mean(wav))
    if abs(mean) > 0.001:
        wav = wav - mean
    chunks = get_speech_timestamps(wav, vad_options=_VAD_OPTIONS)
    if not chunks:
        return np.zeros((0,), dtype=np.float32)
    audio_chunks, _ = collect_chunks(wav, chunks)
    if not audio_chunks:
        return np.zeros((0,), dtype=np.float32)
    merged = np.concatenate(audio_chunks, axis=0).astype(np.float32, copy=False)
    return merged if merged.shape[0] >= 1920 else np.zeros((0,), dtype=np.float32)

# Known Whisper silence/noise hallucinations (multilingual)
_HALLUCINATION_PATTERNS = [
    r"^субтитры\s+(сделал|создавал|подогнал|подготовил|выполнил).*$",
    r"^редактор\s+субтитров.*$",
    r"^корректор.*$",
    r"^продолжение\s+следует[.!?…\s]*$",
    r"^спасибо\s+за\s+просмотр[.!?…\s]*$",
    r"^подписывайтесь\s+на\s+канал[.!?…\s]*$",
    r"^дякую\s+за\s+перегляд[.!?…\s]*$",
    r"^thank\s+you\s+for\s+watching[.!?…\s]*$",
    r"^thanks\s+for\s+watching[.!?…\s]*$",
    r"^subtitles\s+by.*$",
    r"^gracias\s+por\s+ver[.!?…\s]*$",
    r"^vielen\s+dank\s+f[üu]rs\s+zuschauen[.!?…\s]*$",
    r"^merci\s+d['’]avoir\s+regard[ée][.!?…\s]*$",
    r"^obrigado\s+por\s+assistir[.!?…\s]*$",
    r"^izledi[ğg]iniz\s+i[çc]in\s+te[şs]ekk[üu]rler[.!?…\s]*$",
    r"^ご視聴ありがとうございました[。!！?？\s]*$",
    r"^感谢观看[。!！?？\s]*$",
    r"^[.…\s]+$",
]
_HALLUCINATION_REGEXES = [re.compile(p, re.IGNORECASE) for p in _HALLUCINATION_PATTERNS]


@dataclass
class TranscriptionResult:
    text: str
    language: str
    elapsed_sec: float
    audio_sec: float


def cuda_available() -> bool:
    try:
        return ctranslate2.get_cuda_device_count() > 0
    except Exception:
        return False


def _clean_text(text: str, audio_rms: float, *, vad_confirmed: bool = False) -> str:
    cleaned = " ".join(text.strip().split())
    if not cleaned:
        return ""
    for rx in _HALLUCINATION_REGEXES:
        if rx.match(cleaned):
            return ""
    if vad_confirmed:
        # Silero VAD already verified real speech; only block dead-mic digital zero artifacts
        if audio_rms < 0.0003 and len(cleaned) <= 12:
            return ""
    elif audio_rms < 0.004 and len(cleaned) <= 24:
        return ""
    return cleaned


def _normalize_quiet_speech(audio: np.ndarray) -> np.ndarray:
    """Gently boost low-gain / soft-spoken speech without being fooled by isolated keystroke spikes."""
    if audio.size == 0:
        return audio
    wav = np.asarray(audio, dtype=np.float32)
    mean = float(np.mean(wav))
    if abs(mean) > 0.001:
        wav = wav - mean
    rms = float(np.sqrt(np.mean(wav * wav)))
    peak = float(np.max(np.abs(wav)))
    if rms < 0.0003 and peak < 0.0008:
        return wav
    # Use 99th-percentile amplitude so brief mechanical key clicks don't prevent boosting quiet voice
    p99 = float(np.percentile(np.abs(wav), 99.0))
    ref_peak = p99 if p99 >= 0.0008 else peak
    if rms < 0.045 or ref_peak < 0.18:
        gain_rms = (0.06 / rms) if rms >= 0.0003 else 1.0
        gain_p99_min = (0.25 / ref_peak) if ref_peak >= 0.0008 else 1.0
        gain_p99_cap = (0.48 / ref_peak) if ref_peak >= 0.0008 else 12.0
        gain = min(12.0, gain_p99_cap, max(gain_rms, gain_p99_min))
        if gain > 1.15:
            return np.clip(wav * gain, -1.0, 1.0).astype(np.float32, copy=False)
    return wav


def choose_fallback_language(
    detected_lang: str,
    detected_prob: float,
    all_probs: Optional[list[tuple[str, float]]],
    mode: str,
    preferred_lang: str = "ru",
) -> Optional[str]:
    """Avoid low-confidence wrong language guesses by preferring the user's primary language."""
    if mode == "auto_all":
        return None

    probs = dict(all_probs or [])

    if mode == "ru_en":
        if detected_lang == "ru":
            return None
        ru_prob = probs.get("ru", 0.0)
        en_prob = probs.get("en", detected_prob if detected_lang == "en" else 0.0)
        if detected_lang == "en":
            return None if (detected_prob >= 0.72 and en_prob >= ru_prob * 1.5) else "ru"
        return "en" if (en_prob >= 0.72 and en_prob >= ru_prob * 1.5) else "ru"

    if mode in ("auto", ""):
        pref = (preferred_lang or "en").strip().lower()
        if detected_lang == pref:
            return None
        if pref == "ru":
            ru_prob = probs.get("ru", 0.0)
            en_prob = probs.get("en", detected_prob if detected_lang == "en" else 0.0)
            if detected_lang == "en":
                return None if (detected_prob >= 0.72 and en_prob >= ru_prob * 1.5) else "ru"
            if detected_prob >= 0.85:
                return None
            return "en" if (en_prob >= 0.72 and en_prob >= ru_prob * 1.5) else "ru"

        # Non-Russian UI languages (EN, ES, DE, FR, PT, UK, ZH, JA, TR, ...)
        if detected_prob >= 0.75:
            return None
        pref_prob = probs.get(pref, 0.0)
        if detected_prob < 0.55 or (pref_prob >= 0.15 and detected_prob < pref_prob * 2.0):
            return pref

    return None


_WHISPER_ALLOW_PATTERNS = [
    "config.json",
    "preprocessor_config.json",
    "model.bin",
    "tokenizer.json",
    "vocabulary.*",
]

# Extra curated CTranslate2 Whisper models: model_key -> (hf_repo_id, optional_subfolder)
CUSTOM_MODEL_REPOS: dict[str, tuple[str, Optional[str]]] = {
    "large-v3-turbo-int8": ("voxta/faster-whisper-large-v3-turbo-int8", None),
    "large-v3-turbo-ru": ("coriollon/whisper-large-v3-turbo-russian", "ct2_int8_float16"),
    "distil-large-v3.5": ("distil-whisper/distil-large-v3.5-ct2", None),
}

_INT8_PREFERRED_MODELS = {"large-v3-turbo-int8", "large-v3-turbo-ru"}

APPROX_MODEL_SIZE_MB: dict[str, int] = {
    "tinyasr-en-ru-uk": 46,
    "tinyasr-en-es-it-pt": 45,
    "tinyasr-fr-de": 45,
    "gigaam-v4-e2e-rnnt": 241,
    "gigaam-v3-e2e-rnnt": 216,
    "parakeet-tdt-0.6b-v3": 630,
    "large-v3-turbo-int8": 770,
    "large-v3-turbo-ru": 770,
    "large-v3-turbo": 1540,
    "large-v3": 2950,
    "distil-large-v3.5": 1430,
    "medium": 1450,
    "small": 465,
    "base": 140,
    "tiny": 72,
}


def get_model_approx_size_mb(model_size: str) -> int:
    key = (model_size or "").strip()
    if key in ONNX_ASR_MODELS:
        return ONNX_ASR_MODELS[key].approx_size_mb
    return APPROX_MODEL_SIZE_MB.get(key, 500)


def _hf_cache_roots(download_root: Optional[str] = None) -> list[Path]:
    """Return deduplicated local Hugging Face cache roots to inspect for Whisper models."""
    candidates: list[Path] = []
    if download_root is not None:
        base = Path(download_root)
        candidates.extend([base, base / "hub"])
    else:
        if IS_FROZEN:
            candidates.extend([MODELS_DIR, MODELS_DIR / "hub"])
        else:
            hf_hub_cache = os.environ.get("HF_HUB_CACHE")
            if hf_hub_cache:
                candidates.append(Path(hf_hub_cache))
            else:
                hf_home = Path(os.environ.get("HF_HOME") or (Path.home() / ".cache" / "huggingface"))
                candidates.append(hf_home / "hub")
            if MODELS_DIR.is_dir():
                candidates.extend([MODELS_DIR, MODELS_DIR / "hub"])

    seen: set[str] = set()
    unique: list[Path] = []
    for p in candidates:
        key = os.path.normcase(str(p))
        if key not in seen:
            seen.add(key)
            unique.append(p)
    return unique


def _has_valid_whisper_bin(directory: Path) -> bool:
    model_bin = directory / "model.bin"
    try:
        return model_bin.is_file() and model_bin.stat().st_size > 0
    except OSError:
        return False


def _find_cached_whisper_dir(model_size: str, download_root: Optional[str] = None) -> Optional[Path]:
    """Return local cached directory for a CTranslate2 Whisper model if already downloaded, else None.

    Uses direct filesystem lookup across HF Hub cache & local MODELS_DIR so checking all
    catalog models completes in <2 ms without triggering lazy HF Hub imports or network I/O.
    """
    repo_id, subfolder = _resolve_model_repo(model_size)
    if not repo_id:
        return None

    folder_name = "models--" + repo_id.replace("/", "--")
    for base in _hf_cache_roots(download_root):
        if not base.is_dir():
            continue

        # Direct unpacked model folder (e.g. MODELS_DIR / <model_size> / model.bin)
        direct_dir = base / model_size
        direct_cand = (direct_dir / subfolder) if subfolder else direct_dir
        if _has_valid_whisper_bin(direct_cand):
            return direct_cand

        repo_dir = base / folder_name
        snapshots_dir = repo_dir / "snapshots"
        if not snapshots_dir.is_dir():
            continue

        # Prefer the active main ref snapshot if present
        ref_main = repo_dir / "refs" / "main"
        if ref_main.is_file():
            try:
                rev = ref_main.read_text(encoding="utf-8").strip()
                if rev:
                    snap = snapshots_dir / rev
                    cand = (snap / subfolder) if subfolder else snap
                    if _has_valid_whisper_bin(cand):
                        return cand
            except OSError:
                pass

        # Fallback: inspect any cached snapshot directory (newest mtime first)
        try:
            snaps = [d for d in snapshots_dir.iterdir() if d.is_dir()]
            snaps.sort(key=lambda d: d.stat().st_mtime, reverse=True)
        except OSError:
            snaps = []
        for snap in snaps:
            cand = (snap / subfolder) if subfolder else snap
            if _has_valid_whisper_bin(cand):
                return cand
    return None


def get_model_download_status(model_size: str) -> tuple[bool, int]:
    """Return (is_downloaded, size_bytes_on_disk) for any supported ONNX or Whisper model."""
    key = (model_size or "").strip()
    if is_onnx_asr_model(key):
        return get_onnx_model_disk_status(key)
    cached_dir = _find_cached_whisper_dir(key)
    if cached_dir is None:
        return False, 0
    return True, dir_size_bytes(cached_dir)


def download_model_only(
    model_size: str,
    on_progress: Optional[Callable[[str, int, str], None]] = None,
) -> Path:
    """Download a model (ONNX or Whisper) into local storage with 0-100% progress reporting."""
    key = (model_size or "").strip()
    if is_onnx_asr_model(key):
        return ensure_onnx_model_downloaded(key, on_progress=on_progress)
    download_root = str(MODELS_DIR) if IS_FROZEN else None
    if download_root:
        MODELS_DIR.mkdir(parents=True, exist_ok=True)
    local_dir = _resolve_or_download_model(key, download_root, on_progress=on_progress)
    return Path(local_dir)


def delete_single_model(model_size: str) -> bool:
    """Delete local downloaded files for one specific model. Returns True if anything was removed."""
    import shutil

    key = (model_size or "").strip()
    if is_onnx_asr_model(key):
        return delete_onnx_model(key)

    repo_id, _sub = _resolve_model_repo(key)
    if not repo_id:
        return False
    folder_name = "models--" + repo_id.replace("/", "--")
    removed = False
    roots: list[Path] = []
    if MODELS_DIR.is_dir():
        roots.append(MODELS_DIR)
        roots.append(MODELS_DIR / "hub")
    hf_hub_cache = os.environ.get("HF_HUB_CACHE")
    if hf_hub_cache:
        roots.append(Path(hf_hub_cache))
    hf_home = Path(os.environ.get("HF_HOME") or (Path.home() / ".cache" / "huggingface"))
    roots.append(hf_home / "hub")

    for base in roots:
        cand = base / folder_name
        if cand.is_dir():
            shutil.rmtree(cand, ignore_errors=True)
            removed = True
    return removed


def _make_hf_progress_tqdm_class(
    stage_label: str,
    on_progress: Optional[Callable[[str, int, str], None]],
):
    """Build a silent tqdm subclass that forwards byte-accurate Hugging Face download progress + speed."""
    lock = threading.Lock()
    byte_bars: list = []
    t_start = time.monotonic()
    state = {"last_pct": -1, "last_emit": 0.0}

    def _emit_best(force: bool = False) -> None:
        if on_progress is None:
            return
        now = time.monotonic()
        with lock:
            # Prefer reconstruction/file bar if active, else highest-progress byte bar
            candidates = [b for b in byte_bars if getattr(b, "total", 0) and getattr(b, "total", 0) > 0]
            if not candidates:
                return
            reconstruct = [
                b for b in candidates
                if "reconstruct" in str(getattr(b, "desc", "") or "").lower() and getattr(b, "n", 0) > 0
            ]
            chosen = reconstruct[0] if reconstruct else max(candidates, key=lambda b: (getattr(b, "n", 0), getattr(b, "total", 0)))
            done = max(0, int(getattr(chosen, "n", 0) or 0))
            total = max(1, int(getattr(chosen, "total", 1) or 1))
            pct = min(99, max(0, int(done * 100 / total)))
            if not force and pct == state["last_pct"] and (now - state["last_emit"]) < 0.25:
                return
            state["last_pct"] = pct
            state["last_emit"] = now
            speed = done / max(0.1, now - t_start)
        on_progress(stage_label, pct, format_progress_detail(done, total, speed))

    class _SilentProgressTqdm(_BaseTqdm):
        def __init__(self, *args, **kwargs):
            kwargs.pop("name", None)
            unit = kwargs.get("unit", "it")
            desc = kwargs.get("desc", "") or ""
            total = kwargs.get("total", None)
            initial = kwargs.get("initial", 0) or 0
            unit_scale = kwargs.get("unit_scale", False)
            unit_divisor = kwargs.get("unit_divisor", 1000)
            bar_format = kwargs.get("bar_format", None)
            postfix = kwargs.get("postfix", None)
            ncols = kwargs.get("ncols", None)
            nrows = kwargs.get("nrows", None)
            ascii_val = kwargs.get("ascii", None)
            colour = kwargs.get("colour", None)
            kwargs["disable"] = True
            super().__init__(*args, **kwargs)
            # tqdm(disable=True) returns early before initializing display/rate attributes;
            # populate them explicitly so huggingface_hub Xet (`bar.format_dict`, `set_postfix_str`) never fails.
            self.unit = unit
            self.desc = desc
            if total is not None:
                self.total = total
            self.initial = initial
            self.n = initial
            self.unit_scale = unit_scale
            self.unit_divisor = unit_divisor
            self.bar_format = bar_format
            self.postfix = postfix
            self.ncols = ncols
            self.nrows = nrows
            self.dynamic_ncols = False
            self.ascii = ascii_val
            self.colour = colour
            self._time = time.monotonic
            self.start_t = self._time()
            if self.unit == "B":
                with lock:
                    byte_bars.append(self)

        @property
        def format_dict(self):
            elapsed = max(0.0, self._time() - self.start_t)
            done_delta = max(0, (self.n or 0) - (self.initial or 0))
            rate = (done_delta / elapsed) if elapsed > 0.0 and done_delta > 0 else None
            return {
                "n": self.n,
                "total": self.total,
                "elapsed": elapsed,
                "ncols": self.ncols,
                "nrows": self.nrows,
                "prefix": self.desc,
                "ascii": self.ascii,
                "unit": self.unit,
                "unit_scale": self.unit_scale,
                "rate": rate,
                "bar_format": self.bar_format,
                "postfix": self.postfix,
                "unit_divisor": self.unit_divisor,
                "initial": self.initial,
                "colour": self.colour,
            }

        def set_postfix_str(self, s="", refresh=True):
            self.postfix = str(s)
            if refresh and self.unit == "B":
                _emit_best()

        def set_description(self, desc=None, refresh=True):
            self.desc = (desc + ": ") if desc else ""
            if refresh and self.unit == "B":
                _emit_best()

        def update(self, n=1):
            if n:
                self.n = (self.n or 0) + n
            if self.unit == "B":
                _emit_best()
            return True

        def refresh(self, *args, **kwargs):
            if self.unit == "B":
                _emit_best()
            return True

        def close(self):
            if self.unit == "B":
                _emit_best(force=True)
            super().close()

    _SilentProgressTqdm.set_lock(threading.RLock())
    return _SilentProgressTqdm


def _resolve_model_repo(model_size: str) -> tuple[Optional[str], Optional[str]]:
    """Map a VoiceType model key to (hf_repo_id, optional_subfolder)."""
    if model_size in CUSTOM_MODEL_REPOS:
        return CUSTOM_MODEL_REPOS[model_size]
    if "/" in model_size:
        return model_size, None
    return _WHISPER_MODELS.get(model_size), None


def _resolve_or_download_model(
    model_size: str,
    download_root: Optional[str],
    on_progress: Optional[Callable[[str, int, str], None]] = None,
) -> str:
    """Return local cached model directory, downloading with real 0-100% progress and resilient fallbacks."""
    repo_id, subfolder = _resolve_model_repo(model_size)
    patterns = (
        [f"{subfolder}/{p}" for p in _WHISPER_ALLOW_PATTERNS]
        if subfolder
        else _WHISPER_ALLOW_PATTERNS
    )

    # 1. Instant local cache hit (zero network I/O)
    try:
        if subfolder is None and model_size not in CUSTOM_MODEL_REPOS:
            cached = _fw_download_model(
                model_size,
                local_files_only=True,
                cache_dir=download_root,
            )
            if cached:
                return cached
        elif repo_id:
            cache_kw: dict = {
                "allow_patterns": patterns,
                "local_files_only": True,
            }
            if download_root is not None:
                cache_kw["cache_dir"] = download_root
            cached = huggingface_hub.snapshot_download(repo_id, **cache_kw)
            if cached:
                cand = os.path.join(cached, subfolder) if subfolder else cached
                if os.path.isfile(os.path.join(cand, "model.bin")):
                    return cand
    except Exception:
        pass

    # 2. Download with byte-accurate progress reporting via huggingface_hub
    if not repo_id:
        return model_size

    stage = t("prog_downloading_model", model=model_size)
    if on_progress:
        on_progress(stage, 0, "")

    # Try 3 transport strategies so ISP/DPI/Xet issues don't stall first-time downloads:
    # (1) High-performance HF Xet/Hub, (2) Direct HTTPS without Xet, (3) Public HF mirror without Xet.
    strategies = [
        ("huggingface.co", False, None),
        ("huggingface.co (direct HTTPS)", True, None),
        ("hf-mirror.com", True, "https://hf-mirror.com"),
    ]
    last_exc: Optional[Exception] = None
    prev_xet_env = os.environ.get("HF_HUB_DISABLE_XET")
    prev_hp_env = os.environ.get("HF_XET_HIGH_PERFORMANCE")
    prev_xet_const = getattr(huggingface_hub.constants, "HF_HUB_DISABLE_XET", False)

    try:
        os.environ["HF_XET_HIGH_PERFORMANCE"] = "1"
        for label, disable_xet, endpoint in strategies:
            try:
                if disable_xet:
                    os.environ["HF_HUB_DISABLE_XET"] = "1"
                    huggingface_hub.constants.HF_HUB_DISABLE_XET = True
                else:
                    if prev_xet_env is None:
                        os.environ.pop("HF_HUB_DISABLE_XET", None)
                    else:
                        os.environ["HF_HUB_DISABLE_XET"] = prev_xet_env
                    huggingface_hub.constants.HF_HUB_DISABLE_XET = prev_xet_const

                tqdm_cls = _make_hf_progress_tqdm_class(stage, on_progress)
                kwargs: dict = {
                    "allow_patterns": patterns,
                    "tqdm_class": tqdm_cls,
                    "etag_timeout": 20,
                    "max_workers": 8,
                }
                if download_root is not None:
                    kwargs["cache_dir"] = download_root
                if endpoint is not None:
                    kwargs["endpoint"] = endpoint

                log.info("Downloading Whisper model '%s' via %s", repo_id, label)
                local_dir = huggingface_hub.snapshot_download(repo_id, **kwargs)
                if on_progress:
                    on_progress(stage, 100, "")
                return os.path.join(local_dir, subfolder) if subfolder else local_dir
            except Exception as exc:
                last_exc = exc
                log.warning("Download attempt via %s failed: %s", label, exc)
    finally:
        if prev_xet_env is None:
            os.environ.pop("HF_HUB_DISABLE_XET", None)
        else:
            os.environ["HF_HUB_DISABLE_XET"] = prev_xet_env
        if prev_hp_env is None:
            os.environ.pop("HF_XET_HIGH_PERFORMANCE", None)
        else:
            os.environ["HF_XET_HIGH_PERFORMANCE"] = prev_hp_env
        huggingface_hub.constants.HF_HUB_DISABLE_XET = prev_xet_const

    raise RuntimeError(f"Download failed for {model_size}: {last_exc}")


class WhisperTranscriber:
    """Thread-safe Whisper wrapper supporting NVIDIA CUDA, AMD/Intel Vulkan GPU, and CPU."""

    def __init__(self) -> None:
        self._model: Optional[WhisperModel] = None
        self._vulkan: Optional[VulkanWhisperServer] = None
        self._onnx: Optional[OnnxAsrEngine] = None
        self._lock = threading.Lock()
        self._load_event = threading.Event()
        self._load_event.set()
        self._last_load_error: Optional[str] = None

        self._model_size: str = ""
        self._active_device: str = ""
        self._active_compute: str = ""
        self._loading: bool = False
        self._active_transcriptions: int = 0
        self._has_loaded_once: bool = False

    @property
    def is_loaded(self) -> bool:
        return (
            self._model is not None
            or (self._vulkan is not None and self._vulkan.is_running)
            or (self._onnx is not None and self._onnx.is_loaded)
        )

    @property
    def is_loading(self) -> bool:
        return self._loading

    @property
    def has_loaded_once(self) -> bool:
        return self._has_loaded_once

    @property
    def is_sleeping(self) -> bool:
        return self._has_loaded_once and not self.is_loaded and not self._loading

    @property
    def backend_label(self) -> str:
        if self.is_sleeping:
            return t("backend_sleeping", model=self._model_size)
        if not self._active_device:
            return t("backend_not_loaded")
        if self._active_device == "vulkan":
            return f"{self._model_size} • Vulkan ({self._active_compute})"
        if self._active_device == "onnx":
            return f"{self._model_size} • ONNX ({self._active_compute})"
        dev = "GPU (CUDA)" if self._active_device == "cuda" else "CPU"
        return f"{self._model_size} • {dev} ({self._active_compute})"

    def unload(self) -> bool:
        """Release the ASR model from GPU VRAM / RAM (supports CUDA, Vulkan, ONNX, and CPU)."""
        with self._lock:
            if not self.is_loaded or self._loading or self._active_transcriptions > 0:
                return False
            self._model = None
            vk = self._vulkan
            self._vulkan = None
            ox = self._onnx
            self._onnx = None
        if vk is not None:
            vk.stop()
        if ox is not None:
            ox.unload()
        gc.collect()
        log.info("Speech model unloaded from VRAM/RAM")
        return True

    def wait_until_loaded(self, timeout: float = 120.0) -> None:
        """Block until an in-flight load finishes; raises RuntimeError if load failed."""
        self._load_event.wait(timeout=timeout)
        if not self.is_loaded:
            raise RuntimeError(self._last_load_error or t("err_model_not_loaded"))

    def _create_model(self, model_path_or_size: str, dev: str, ct: str, download_root: Optional[str]) -> WhisperModel:
        # Try cached/resolved local path first (instant offline load & faster wake-up!)
        try:
            return WhisperModel(
                model_path_or_size,
                device=dev,
                compute_type=ct,
                download_root=download_root,
                local_files_only=True,
            )
        except Exception:
            return WhisperModel(
                model_path_or_size,
                device=dev,
                compute_type=ct,
                download_root=download_root,
                local_files_only=False,
            )

    def load(
        self,
        model_size: str = "large-v3-turbo",
        device: str = "auto",
        compute_type: str = "auto",
        on_status: Optional[Callable[[str], None]] = None,
        on_progress: Optional[Callable[[str, int, str], None]] = None,
        skip_warmup: bool = False,
    ) -> str:
        """Load or reload the Whisper model. Returns active backend label."""
        waited_for_load = False
        while True:
            with self._lock:
                if (
                    self.is_loaded
                    and self._model_size == model_size
                    and (device == "auto" or device == self._active_device or is_onnx_asr_model(model_size))
                ):
                    return self.backend_label

                if self._loading:
                    wait_existing = True
                elif waited_for_load and not self.is_loaded and self._last_load_error:
                    raise RuntimeError(self._last_load_error)
                else:
                    wait_existing = False
                    self._loading = True
                    self._last_load_error = None
                    self._load_event.clear()
                    self._model = None
                    old_vk = self._vulkan
                    self._vulkan = None
                    old_ox = self._onnx
                    self._onnx = None

            if not wait_existing:
                if old_vk is not None:
                    old_vk.stop()
                if old_ox is not None:
                    old_ox.unload()
                break
            waited_for_load = True
            self._load_event.wait(timeout=120.0)

        try:
            t0 = time.perf_counter()

            # Fast ONNX ASR path (GigaAM v3 E2E RNN-T / NVIDIA Parakeet TDT v3 — works on any PC, zero CUDA!)
            if is_onnx_asr_model(model_size):
                try:
                    ox = OnnxAsrEngine()
                    ct_label = ox.load(model_size, on_progress=on_progress)
                    with self._lock:
                        self._onnx = ox
                        self._model_size = model_size
                        self._active_device = "onnx"
                        self._active_compute = ct_label
                        self._has_loaded_once = True
                    log.info("Loaded %s in %.2fs", self.backend_label, time.perf_counter() - t0)
                    return self.backend_label
                except Exception as ox_exc:
                    err_msg = t("err_model_load_failed", err=ox_exc)
                    self._last_load_error = err_msg
                    raise RuntimeError(err_msg) from ox_exc
            gpu_info = detect_gpus()
            has_nv = cuda_available() or nvidia_gpu_present()
            wants_vulkan = (device == "vulkan") or (
                device == "auto"
                and not has_nv
                and gpu_info.has_vulkan
                and gpu_info.has_non_nvidia_gpu
            )

            # Vulkan GPU path (AMD Radeon, Intel Arc / Iris, or user-selected Vulkan)
            if wants_vulkan:
                try:
                    vk = VulkanWhisperServer()
                    gpu_name = vk.start(model_size, on_progress=on_progress)
                    with self._lock:
                        self._vulkan = vk
                        self._model_size = model_size
                        self._active_device = "vulkan"
                        self._active_compute = gpu_name
                        self._has_loaded_once = True
                    log.info("Loaded %s in %.2fs", self.backend_label, time.perf_counter() - t0)
                    return self.backend_label
                except Exception as vk_exc:
                    log.warning("Vulkan GPU backend failed (%s); falling back to CPU", vk_exc)

            wants_cuda = (device == "cuda") or (device == "auto" and has_nv)
            if wants_cuda and IS_FROZEN and not has_cuda_runtime_dlls():
                ensure_cuda_runtime_dlls(on_status=on_status, on_progress=on_progress)

            cuda_ready = cuda_available() and (not IS_FROZEN or has_cuda_runtime_dlls())
            use_cuda = (device == "cuda" and cuda_ready) or (device == "auto" and cuda_ready)
            attempts = []
            if use_cuda:
                default_ct = "int8_float16" if model_size in _INT8_PREFERRED_MODELS else "float16"
                ct = compute_type if compute_type != "auto" else default_ct
                attempts.append(("cuda", ct))
                if ct != "int8_float16":
                    attempts.append(("cuda", "int8_float16"))
            cpu_ct = compute_type if (device == "cpu" and compute_type != "auto") else "int8"
            attempts.append(("cpu", cpu_ct))

            download_root = str(MODELS_DIR) if IS_FROZEN else None
            if download_root:
                MODELS_DIR.mkdir(parents=True, exist_ok=True)

            # Ensure model files exist locally (reports real 0-100% download progress when downloading)
            model_source = _resolve_or_download_model(
                model_size,
                download_root,
                on_progress=on_progress,
            )

            last_err: Optional[Exception] = None
            for dev, ct in attempts:
                label = "GPU" if dev == "cuda" else "CPU"
                load_msg = t("status_loading_model", model=model_size, device=label)
                if on_status:
                    on_status(load_msg)
                if on_progress:
                    on_progress(load_msg, 20, "")
                try:
                    model = self._create_model(model_source, dev, ct, download_root)
                    # Fast 1-token CUDA verification warmup (~0.1s instead of multi-second silence decode)
                    if dev == "cuda" and not skip_warmup:
                        if on_progress:
                            on_progress(t("prog_warming_up"), 80, "")
                        dummy = np.zeros((3200,), dtype=np.float32)
                        segs, _ = model.transcribe(
                            dummy,
                            language="en",
                            beam_size=1,
                            max_new_tokens=1,
                            without_timestamps=True,
                            vad_filter=False,
                            temperature=0.0,
                        )
                        list(segs)

                    with self._lock:
                        self._model = model
                        self._model_size = model_size
                        self._active_device = dev
                        self._active_compute = ct
                        self._has_loaded_once = True
                    if on_progress:
                        on_progress(t("prog_ready"), 100, "")
                    log.info("Loaded %s in %.2fs", self.backend_label, time.perf_counter() - t0)
                    return self.backend_label
                except Exception as exc:
                    last_err = exc
                    continue

            err_msg = t("err_model_load_failed", err=last_err)
            self._last_load_error = err_msg
            raise RuntimeError(err_msg)
        finally:
            with self._lock:
                self._loading = False
            self._load_event.set()

    def transcribe(
        self,
        audio: np.ndarray,
        language: str = "auto",
        initial_prompt: str = "",
        priority_language: str = "auto",
    ) -> TranscriptionResult:
        """Transcribe 16kHz mono float32 numpy array."""
        audio_sec = audio.shape[0] / 16000.0 if audio.size else 0.0
        if audio_sec < 0.2:
            return TranscriptionResult(text="", language="", elapsed_sec=0.0, audio_sec=audio_sec)

        rms = float(np.sqrt(np.mean(audio * audio)))
        if rms < 0.0002:
            log.info("Skipped dead-silence audio (audio=%.2fs, rms=%.5f)", audio_sec, rms)
            return TranscriptionResult(text="", language="", elapsed_sec=0.0, audio_sec=audio_sec)

        t0 = time.perf_counter()

        # Run Silero VAD once up-front on CPU (~12ms); skip GPU encoder completely on silence/noise
        speech_audio = extract_speech_audio(audio)
        if speech_audio.size == 0:
            log.info("VAD found no speech (audio=%.2fs, rms=%.5f)", audio_sec, rms)
            return TranscriptionResult(
                text="",
                language="",
                elapsed_sec=time.perf_counter() - t0,
                audio_sec=audio_sec,
            )

        speech_rms = float(np.sqrt(np.mean(speech_audio * speech_audio)))
        speech_for_model = _normalize_quiet_speech(speech_audio)

        # If a parallel wake-up reload is running, wait for it cleanly
        if self._loading:
            self.wait_until_loaded()

        with self._lock:
            model = self._model
            vulkan = self._vulkan
            onnx_eng = self._onnx
            if (
                model is None
                and (vulkan is None or not vulkan.is_running)
                and (onnx_eng is None or not onnx_eng.is_loaded)
            ):
                raise RuntimeError(t("err_model_not_loaded"))
            self._active_transcriptions += 1
            beam = 2 if self._active_device == "cpu" else 3

        try:
            lang_mode = language or "auto"
            lang_arg = None if lang_mode in ("auto", "ru_en", "auto_all") else lang_mode
            prompt_arg = initial_prompt.strip() or None

            # ONNX ASR path (Telegram TinyASR / GigaAM v4 & v3 / Parakeet TDT v3)
            if onnx_eng is not None and onnx_eng.is_loaded:
                raw_text, default_lang = onnx_eng.transcribe(
                    speech_for_model,
                    language=lang_mode,
                    priority_language=priority_language,
                )
                cleaned = _clean_text(raw_text, speech_rms, vad_confirmed=True)
                # Fallback: if VAD-trimmed audio yielded empty ONNX output, retry once on
                # normalized raw audio (preserves natural onset/tail silence & consonants).
                if not cleaned and audio.size > speech_audio.size and audio_sec <= 35.0:
                    raw_for_model = _normalize_quiet_speech(audio)
                    fb_text, fb_lang = onnx_eng.transcribe(
                        raw_for_model,
                        language=lang_mode,
                        priority_language=priority_language,
                    )
                    fb_cleaned = _clean_text(fb_text, max(speech_rms, rms), vad_confirmed=True)
                    if fb_cleaned:
                        raw_text = fb_text
                        cleaned = fb_cleaned
                        default_lang = fb_lang or default_lang
                elapsed = time.perf_counter() - t0
                if not cleaned:
                    log.info(
                        "ONNX transcription empty (audio=%.2fs, speech=%.2fs, sp_rms=%.5f, raw_chars=%d)",
                        audio_sec,
                        speech_audio.shape[0] / 16000.0,
                        speech_rms,
                        len(raw_text),
                    )
                return TranscriptionResult(
                    text=cleaned,
                    language=default_lang or (lang_mode if lang_arg is not None else ""),
                    elapsed_sec=elapsed,
                    audio_sec=audio_sec,
                )

            # Vulkan whisper.cpp GPU backend path
            if vulkan is not None and vulkan.is_running:
                data = vulkan.infer(
                    speech_for_model,
                    language=lang_arg,
                    initial_prompt=prompt_arg or "",
                )
                detected_name = str(data.get("detected_language") or data.get("language") or "").strip().lower()
                detected_prob = float(data.get("detected_language_probability") or 0.0)
                raw_probs = data.get("language_probabilities") or data.get("language_probs")
                all_probs = (
                    [(str(k), float(v)) for k, v in raw_probs.items()]
                    if isinstance(raw_probs, dict)
                    else None
                )
                if lang_arg is None and detected_name:
                    override = choose_fallback_language(
                        detected_name,
                        detected_prob if detected_prob > 0 else 0.5,
                        all_probs,
                        lang_mode,
                        preferred_lang=resolve_priority_language(priority_language),
                    )
                    if override and override != detected_name:
                        log.info(
                            "Vulkan overriding low-confidence language '%s' (%.2f) -> '%s'",
                            detected_name,
                            detected_prob,
                            override,
                        )
                        data = vulkan.infer(
                            speech_for_model,
                            language=override,
                            initial_prompt=prompt_arg or "",
                        )
                        detected_name = override

                elapsed = time.perf_counter() - t0
                raw_vk = str(data.get("text") or "")
                cleaned = _clean_text(raw_vk, speech_rms, vad_confirmed=True)
                if not cleaned:
                    log.info(
                        "Vulkan transcription empty (audio=%.2fs, speech=%.2fs, sp_rms=%.5f, raw_chars=%d)",
                        audio_sec,
                        speech_audio.shape[0] / 16000.0,
                        speech_rms,
                        len(raw_vk),
                    )
                return TranscriptionResult(
                    text=cleaned,
                    language=detected_name or (lang_mode if lang_arg is not None else ""),
                    elapsed_sec=elapsed,
                    audio_sec=audio_sec,
                )

            def _call(lang_code: Optional[str]):
                return model.transcribe(
                    speech_for_model,
                    language=lang_code,
                    beam_size=beam,
                    vad_filter=False,
                    without_timestamps=True,
                    condition_on_previous_text=False,
                    initial_prompt=prompt_arg,
                    temperature=0.0,
                )

            segments, info = _call(lang_arg)

            if getattr(info, "duration_after_vad", speech_audio.shape[0] / 16000.0) < 0.12:
                return TranscriptionResult(
                    text="",
                    language="",
                    elapsed_sec=time.perf_counter() - t0,
                    audio_sec=audio_sec,
                )

            if lang_arg is None:
                detected_name = getattr(info, "language", "") or ""
                detected_prob = float(getattr(info, "language_probability", 1.0))
                all_probs = getattr(info, "all_language_probs", None)
                override = choose_fallback_language(
                    detected_name,
                    detected_prob,
                    all_probs,
                    lang_mode,
                    preferred_lang=resolve_priority_language(priority_language),
                )
                if override and override != detected_name:
                    log.info(
                        "Overriding low-confidence language '%s' (%.2f) -> '%s'",
                        detected_name,
                        detected_prob,
                        override,
                    )
                    segments, info = _call(override)

            seg_list = list(segments)
            parts = []
            for seg in seg_list:
                if getattr(seg, "no_speech_prob", 0.0) > 0.85:
                    continue
                txt = seg.text.strip()
                if txt:
                    parts.append(txt)

            # Fallback: Silero VAD already confirmed speech; if Whisper over-flagged no_speech_prob on quiet audio
            if not parts and seg_list:
                for seg in seg_list:
                    if getattr(seg, "no_speech_prob", 0.0) <= 0.96 and getattr(seg, "avg_logprob", 0.0) > -1.0:
                        txt = seg.text.strip()
                        if txt:
                            parts.append(txt)

            elapsed = time.perf_counter() - t0
            raw_text = " ".join(parts)
            cleaned = _clean_text(raw_text, speech_rms, vad_confirmed=True)
            if not cleaned:
                log.info(
                    "Whisper transcription empty (audio=%.2fs, speech=%.2fs, rms=%.5f, sp_rms=%.5f, segs=%d, raw_chars=%d)",
                    audio_sec,
                    speech_audio.shape[0] / 16000.0,
                    rms,
                    speech_rms,
                    len(seg_list),
                    len(raw_text),
                )
            detected_lang = getattr(info, "language", "") or (
                lang_mode if lang_arg is not None else ""
            )
            return TranscriptionResult(
                text=cleaned,
                language=detected_lang,
                elapsed_sec=elapsed,
                audio_sec=audio_sec,
            )
        finally:
            with self._lock:
                self._active_transcriptions -= 1
