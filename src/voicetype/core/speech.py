"""Local GPU/CPU Whisper transcription engine with VRAM auto-unload & parallel wake."""

from __future__ import annotations

import gc
import logging
import re
import threading
import time
from dataclasses import dataclass
from typing import Callable, Optional

import numpy as np

from voicetype.config import IS_FROZEN, MODELS_DIR
from voicetype.core.cuda import (
    ensure_cuda_runtime_dlls,
    has_cuda_runtime_dlls,
    nvidia_gpu_present,
    register_cuda_dlls,
)
from voicetype.i18n import resolve_priority_language, t

# Register pip-installed CUDA / cuDNN DLLs BEFORE importing ctranslate2 / faster_whisper
register_cuda_dlls()

import ctranslate2  # noqa: E402
from faster_whisper import WhisperModel  # noqa: E402
from faster_whisper.vad import (  # noqa: E402
    VadOptions,
    collect_chunks,
    get_speech_timestamps,
)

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
    chunks = get_speech_timestamps(audio, vad_options=_VAD_OPTIONS)
    if not chunks:
        return np.zeros((0,), dtype=np.float32)
    audio_chunks, _ = collect_chunks(audio, chunks)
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


def _clean_text(text: str, audio_rms: float) -> str:
    cleaned = " ".join(text.strip().split())
    if not cleaned:
        return ""
    for rx in _HALLUCINATION_REGEXES:
        if rx.match(cleaned):
            return ""
    if audio_rms < 0.004 and len(cleaned) <= 24:
        return ""
    return cleaned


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


class WhisperTranscriber:
    """Thread-safe faster-whisper wrapper with automatic GPU->CPU fallback and VRAM unload."""

    def __init__(self) -> None:
        self._model: Optional[WhisperModel] = None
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
        return self._model is not None

    @property
    def is_loading(self) -> bool:
        return self._loading

    @property
    def has_loaded_once(self) -> bool:
        return self._has_loaded_once

    @property
    def is_sleeping(self) -> bool:
        return self._has_loaded_once and self._model is None and not self._loading

    @property
    def backend_label(self) -> str:
        if self.is_sleeping:
            return t("backend_sleeping", model=self._model_size)
        if not self._active_device:
            return t("backend_not_loaded")
        dev = "GPU (CUDA)" if self._active_device == "cuda" else "CPU"
        return f"{self._model_size} • {dev} ({self._active_compute})"

    def unload(self) -> bool:
        """Release the Whisper model from GPU VRAM / RAM."""
        with self._lock:
            if self._model is None or self._loading or self._active_transcriptions > 0:
                return False
            self._model = None
        gc.collect()
        log.info("Whisper model unloaded from VRAM/RAM")
        return True

    def wait_until_loaded(self, timeout: float = 120.0) -> None:
        """Block until an in-flight load finishes; raises RuntimeError if load failed."""
        self._load_event.wait(timeout=timeout)
        if self._model is None:
            raise RuntimeError(self._last_load_error or t("err_model_not_loaded"))

    def _create_model(self, model_size: str, dev: str, ct: str, download_root: Optional[str]) -> WhisperModel:
        # Try cached local files first (instant offline load & faster wake-up!)
        try:
            return WhisperModel(
                model_size,
                device=dev,
                compute_type=ct,
                download_root=download_root,
                local_files_only=True,
            )
        except Exception:
            return WhisperModel(
                model_size,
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
        skip_warmup: bool = False,
    ) -> str:
        """Load or reload the Whisper model. Returns active backend label."""
        waited_for_load = False
        while True:
            with self._lock:
                if (
                    self._model is not None
                    and self._model_size == model_size
                    and (device == "auto" or device == self._active_device)
                ):
                    return self.backend_label

                if self._loading:
                    wait_existing = True
                elif waited_for_load and self._model is None and self._last_load_error:
                    raise RuntimeError(self._last_load_error)
                else:
                    wait_existing = False
                    self._loading = True
                    self._last_load_error = None
                    self._load_event.clear()
                    self._model = None

            if not wait_existing:
                break
            waited_for_load = True
            self._load_event.wait(timeout=120.0)

        try:
            t0 = time.perf_counter()
            wants_cuda = (device == "cuda") or (device == "auto" and (cuda_available() or nvidia_gpu_present()))
            if wants_cuda and IS_FROZEN and not has_cuda_runtime_dlls():
                ensure_cuda_runtime_dlls(on_status=on_status)

            use_cuda = (device == "cuda") or (device == "auto" and cuda_available())
            attempts = []
            if use_cuda:
                ct = compute_type if compute_type != "auto" else "float16"
                attempts.append(("cuda", ct))
                if ct != "int8_float16":
                    attempts.append(("cuda", "int8_float16"))
            cpu_ct = compute_type if (device == "cpu" and compute_type != "auto") else "int8"
            attempts.append(("cpu", cpu_ct))

            download_root = str(MODELS_DIR) if IS_FROZEN else None
            if download_root:
                MODELS_DIR.mkdir(parents=True, exist_ok=True)

            last_err: Optional[Exception] = None
            for dev, ct in attempts:
                if on_status:
                    label = "GPU" if dev == "cuda" else "CPU"
                    on_status(t("status_loading_model", model=model_size, device=label))
                try:
                    model = self._create_model(model_size, dev, ct, download_root)
                    # Fast 1-token CUDA verification warmup (~0.1s instead of multi-second silence decode)
                    if dev == "cuda" and not skip_warmup:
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
        if rms < 0.0015:
            return TranscriptionResult(text="", language="", elapsed_sec=0.0, audio_sec=audio_sec)

        t0 = time.perf_counter()

        # Run Silero VAD once up-front on CPU (~12ms); skip GPU encoder completely on silence/noise
        speech_audio = extract_speech_audio(audio)
        if speech_audio.size == 0:
            return TranscriptionResult(
                text="",
                language="",
                elapsed_sec=time.perf_counter() - t0,
                audio_sec=audio_sec,
            )

        # If a parallel wake-up reload is running, wait for it cleanly
        if self._loading:
            self.wait_until_loaded()

        with self._lock:
            model = self._model
            if model is None:
                raise RuntimeError(t("err_model_not_loaded"))
            self._active_transcriptions += 1
            beam = 2 if self._active_device == "cpu" else 3

        try:
            lang_mode = language or "auto"
            lang_arg = None if lang_mode in ("auto", "ru_en", "auto_all") else lang_mode
            prompt_arg = initial_prompt.strip() or None

            def _call(lang_code: Optional[str]):
                return model.transcribe(
                    speech_audio,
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

            parts = []
            for seg in segments:
                if getattr(seg, "no_speech_prob", 0.0) > 0.85:
                    continue
                txt = seg.text.strip()
                if txt:
                    parts.append(txt)

            elapsed = time.perf_counter() - t0
            raw_text = " ".join(parts)
            cleaned = _clean_text(raw_text, rms)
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
