"""Fast local ONNX ASR engine (Telegram TinyASR, Sber GigaAM v4/v3, NVIDIA Parakeet TDT v3)."""

from __future__ import annotations

import logging
import os
import shutil
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, Optional, Tuple

import numpy as np

from voicetype.config import ONNX_MODELS_DIR
from voicetype.core.downloader import (
    _probe_http,
    download_file_parallel,
    format_progress_detail,
)
from voicetype.i18n import resolve_priority_language, t

log = logging.getLogger("voicetype.onnx_asr")

# Telegram TinyASR (Zipformer + TDT/RNN-T) emits tokens with ~0.6-0.85s lag after audio onset/offset.
# Padding chunks with clean leading/trailing silence gives short utterances the full emission runway.
_TINYASR_LEAD_PAD_SAMPLES = int(0.25 * 16000)   # 250 ms
_TINYASR_TRAIL_PAD_SAMPLES = int(0.80 * 16000)  # 800 ms
_TINYASR_FALLBACK_FIRST_BLANK_PENALTY = 2.0


@dataclass(frozen=True)
class OnnxAsrSpec:
    model_key: str
    onnx_asr_name: str
    hf_repo: str
    files: Tuple[str, ...]
    default_lang: str
    quantization: str = "int8"
    hf_subfolder: str = ""
    supported_languages: Tuple[str, ...] = ()
    requires_language: bool = False
    approx_size_mb: int = 200
    max_chunk_sec: int = 25


ONNX_ASR_MODELS: Dict[str, OnnxAsrSpec] = {
    "tinyasr-en-ru-uk": OnnxAsrSpec(
        model_key="tinyasr-en-ru-uk",
        onnx_asr_name="tinyasr",
        hf_repo="istupakov/tinyasr-onnx",
        hf_subfolder="en-ru-uk",
        files=(
            "config.json",
            "tokens.json",
            "encoder.int4.onnx",
            "decoder.int4.onnx",
            "joiner.int4.onnx",
        ),
        default_lang="ru",
        quantization="int4",
        supported_languages=("en", "ru", "uk"),
        requires_language=True,
        approx_size_mb=46,
        max_chunk_sec=35,
    ),
    "tinyasr-en-es-it-pt": OnnxAsrSpec(
        model_key="tinyasr-en-es-it-pt",
        onnx_asr_name="tinyasr",
        hf_repo="istupakov/tinyasr-onnx",
        hf_subfolder="en-es-it-pt",
        files=(
            "config.json",
            "tokens.json",
            "encoder.int4.onnx",
            "decoder.int4.onnx",
            "joiner.int4.onnx",
        ),
        default_lang="en",
        quantization="int4",
        supported_languages=("en", "es", "it", "pt"),
        requires_language=True,
        approx_size_mb=45,
        max_chunk_sec=35,
    ),
    "tinyasr-fr-de": OnnxAsrSpec(
        model_key="tinyasr-fr-de",
        onnx_asr_name="tinyasr",
        hf_repo="istupakov/tinyasr-onnx",
        hf_subfolder="fr-de",
        files=(
            "config.json",
            "tokens.json",
            "encoder.int4.onnx",
            "decoder.int4.onnx",
            "joiner.int4.onnx",
        ),
        default_lang="de",
        quantization="int4",
        supported_languages=("fr", "de"),
        requires_language=True,
        approx_size_mb=45,
        max_chunk_sec=35,
    ),
    "gigaam-v4-e2e-rnnt": OnnxAsrSpec(
        model_key="gigaam-v4-e2e-rnnt",
        onnx_asr_name="gigaam-v4-e2e-rnnt",
        hf_repo="istupakov/gigaam-v4-onnx",
        files=(
            "config.json",
            "v4_rnnt_encoder.int8.onnx",
            "v4_rnnt_e2e_decoder.int8.onnx",
            "v4_rnnt_e2e_joint.int8.onnx",
            "v4_rnnt_e2e_vocab.txt",
        ),
        default_lang="ru",
        quantization="int8",
        supported_languages=("ru", "en"),
        requires_language=False,
        approx_size_mb=241,
        max_chunk_sec=28,
    ),
    "gigaam-v3-e2e-rnnt": OnnxAsrSpec(
        model_key="gigaam-v3-e2e-rnnt",
        onnx_asr_name="gigaam-v3-e2e-rnnt",
        hf_repo="istupakov/gigaam-v3-onnx",
        files=(
            "config.json",
            "v3_e2e_rnnt_encoder.int8.onnx",
            "v3_e2e_rnnt_decoder.int8.onnx",
            "v3_e2e_rnnt_joint.int8.onnx",
            "v3_e2e_rnnt_vocab.txt",
        ),
        default_lang="ru",
        quantization="int8",
        supported_languages=("ru",),
        requires_language=False,
        approx_size_mb=216,
        max_chunk_sec=25,
    ),
    "parakeet-tdt-0.6b-v3": OnnxAsrSpec(
        model_key="parakeet-tdt-0.6b-v3",
        onnx_asr_name="nemo-parakeet-tdt-0.6b-v3",
        hf_repo="istupakov/parakeet-tdt-0.6b-v3-onnx",
        files=(
            "config.json",
            "encoder-model.int8.onnx",
            "decoder_joint-model.int8.onnx",
            "nemo128.onnx",
            "vocab.txt",
        ),
        default_lang="",
        quantization="int8",
        supported_languages=(),
        requires_language=False,
        approx_size_mb=630,
        max_chunk_sec=25,
    ),
}


def is_onnx_asr_model(model_size: str) -> bool:
    return (model_size or "").strip() in ONNX_ASR_MODELS


def get_onnx_model_dir(model_key: str, dest_root: Optional[Path] = None) -> Path:
    spec = ONNX_ASR_MODELS[model_key]
    return (dest_root or ONNX_MODELS_DIR) / spec.model_key


def is_onnx_model_downloaded(model_key: str, dest_root: Optional[Path] = None) -> bool:
    if model_key not in ONNX_ASR_MODELS:
        return False
    spec = ONNX_ASR_MODELS[model_key]
    target_dir = get_onnx_model_dir(model_key, dest_root=dest_root)
    if not target_dir.is_dir():
        return False
    return all((target_dir / fn).is_file() and (target_dir / fn).stat().st_size > 0 for fn in spec.files)


def get_onnx_model_disk_status(model_key: str, dest_root: Optional[Path] = None) -> Tuple[bool, int]:
    """Return (is_complete, total_bytes_on_disk) for an ONNX ASR model."""
    if model_key not in ONNX_ASR_MODELS:
        return False, 0
    spec = ONNX_ASR_MODELS[model_key]
    target_dir = get_onnx_model_dir(model_key, dest_root=dest_root)
    if not target_dir.is_dir():
        return False, 0
    total_bytes = 0
    complete = True
    for fn in spec.files:
        fp = target_dir / fn
        try:
            sz = fp.stat().st_size if fp.is_file() else 0
        except OSError:
            sz = 0
        if sz <= 0:
            complete = False
        total_bytes += sz
    return complete, total_bytes


def delete_onnx_model(model_key: str, dest_root: Optional[Path] = None) -> bool:
    """Remove downloaded ONNX files for a single model. Returns True if removed."""
    if model_key not in ONNX_ASR_MODELS:
        return False
    target_dir = get_onnx_model_dir(model_key, dest_root=dest_root)
    if not target_dir.exists():
        return False
    shutil.rmtree(target_dir, ignore_errors=True)
    return not target_dir.exists()


def resolve_onnx_language(
    spec: OnnxAsrSpec,
    language: str = "auto",
    priority_language: str = "auto",
) -> Optional[str]:
    """Resolve the best supported language code for models that require explicit language (e.g. TinyASR)."""
    if not spec.requires_language:
        return None
    supported = tuple(c.lower() for c in spec.supported_languages)
    if not supported:
        return spec.default_lang or None

    raw_lang = (language or "").strip().lower()
    if raw_lang in supported:
        return raw_lang

    prio = resolve_priority_language(priority_language).strip().lower()
    if raw_lang == "ru_en":
        if prio in ("ru", "en") and prio in supported:
            return prio
        for cand in ("ru", "en"):
            if cand in supported:
                return cand

    if prio in supported:
        return prio

    if spec.default_lang and spec.default_lang.lower() in supported:
        return spec.default_lang.lower()
    return supported[0]


def _download_via_hf_hub(
    spec: OnnxAsrSpec,
    filename: str,
    dest: Path,
    *,
    endpoint: Optional[str] = None,
) -> Path:
    """Fallback single-file download using huggingface_hub (handles Xet, proxies, and corporate TLS)."""
    import huggingface_hub

    tmp_path = dest.with_suffix(dest.suffix + ".hfpart")
    kwargs: dict = {
        "repo_id": spec.hf_repo,
        "filename": filename,
        "etag_timeout": 20,
    }
    if spec.hf_subfolder:
        kwargs["subfolder"] = spec.hf_subfolder
    if endpoint:
        kwargs["endpoint"] = endpoint

    cached = huggingface_hub.hf_hub_download(**kwargs)
    src = Path(cached)
    if not src.is_file() or src.stat().st_size == 0:
        raise RuntimeError(f"huggingface_hub returned empty file for {filename}")
    shutil.copyfile(src, tmp_path)
    os.replace(tmp_path, dest)
    return dest


def ensure_onnx_model_downloaded(
    model_key: str,
    on_progress: Optional[Callable[[str, int, str], None]] = None,
    dest_root: Optional[Path] = None,
    *,
    force_redownload: bool = False,
) -> Path:
    """Download required ONNX files into models/onnx/<model_key> with parallel HTTP + HF Hub + mirror fallbacks."""
    spec = ONNX_ASR_MODELS[model_key]
    target_dir = get_onnx_model_dir(model_key, dest_root=dest_root)
    if force_redownload and target_dir.exists():
        shutil.rmtree(target_dir, ignore_errors=True)
    target_dir.mkdir(parents=True, exist_ok=True)

    # Clean up any stale partial files from previously interrupted downloads
    for stale in target_dir.glob("*.part"):
        try:
            stale.unlink(missing_ok=True)
        except OSError:
            pass
    for stale in target_dir.glob("*.hfpart"):
        try:
            stale.unlink(missing_ok=True)
        except OSError:
            pass

    missing = [
        fn
        for fn in spec.files
        if not (target_dir / fn).is_file() or (target_dir / fn).stat().st_size == 0
    ]
    if not missing:
        return target_dir

    stage = t("prog_downloading_model", model=spec.model_key)
    if on_progress:
        on_progress(stage, 0, "")

    # Download small metadata files first, then large .onnx weights
    missing_sorted = sorted(missing, key=lambda fn: (fn.endswith(".onnx"), "encoder" in fn, fn))

    # Estimate total bytes across all missing files for smooth aggregate 0-99% progress
    file_sizes: dict[str, int] = {}
    for fn in missing_sorted:
        remote_path = f"{spec.hf_subfolder}/{fn}" if spec.hf_subfolder else fn
        if fn.endswith(".onnx"):
            try:
                sz, _ = _probe_http(f"https://huggingface.co/{spec.hf_repo}/resolve/main/{remote_path}", timeout=8)
                if sz > 0:
                    file_sizes[fn] = sz
            except Exception:
                pass
    probed_total = sum(file_sizes.values())
    approx_total = probed_total if probed_total > 0 else max(1, spec.approx_size_mb) * 1024 * 1024

    completed_bytes = 0
    t_all = time.monotonic()
    last_emit = {"pct": -1, "ts": 0.0}

    def _emit_aggregate(cur_file_done: int, cur_file_total: int, speed_bps: float, force: bool = False) -> None:
        if on_progress is None:
            return
        total_est = max(approx_total, completed_bytes + max(cur_file_done, cur_file_total))
        done_now = min(total_est, completed_bytes + cur_file_done)
        pct = min(99, max(0, int(done_now * 100 / max(1, total_est))))
        now = time.monotonic()
        if not force and pct == last_emit["pct"] and (now - last_emit["ts"]) < 0.18:
            return
        last_emit["pct"] = pct
        last_emit["ts"] = now
        eff_speed = speed_bps if speed_bps > 0 else (done_now / max(0.1, now - t_all))
        on_progress(stage, pct, format_progress_detail(done_now, total_est, eff_speed))

    for fn in missing_sorted:
        dest = target_dir / fn
        remote_path = f"{spec.hf_subfolder}/{fn}" if spec.hf_subfolder else fn
        last_exc: Optional[Exception] = None
        workers = 6 if fn.endswith(".onnx") else 1

        def _cb(done: int, total: int, speed: float) -> None:
            _emit_aggregate(done, total, speed)

        strategies: tuple[tuple[str, Callable[[], Path]], ...] = (
            (
                "huggingface.co (parallel HTTPS)",
                lambda rp=remote_path, d=dest, w=workers, cb=_cb: download_file_parallel(
                    f"https://huggingface.co/{spec.hf_repo}/resolve/main/{rp}",
                    d,
                    max_workers=w,
                    on_progress=cb,
                ),
            ),
            (
                "huggingface.co (HF Hub)",
                lambda f=fn, d=dest: _download_via_hf_hub(spec, f, d, endpoint=None),
            ),
            (
                "hf-mirror.com (parallel HTTPS)",
                lambda rp=remote_path, d=dest, w=workers, cb=_cb: download_file_parallel(
                    f"https://hf-mirror.com/{spec.hf_repo}/resolve/main/{rp}",
                    d,
                    max_workers=w,
                    on_progress=cb,
                ),
            ),
            (
                "hf-mirror.com (HF Hub)",
                lambda f=fn, d=dest: _download_via_hf_hub(spec, f, d, endpoint="https://hf-mirror.com"),
            ),
        )

        for label, runner in strategies:
            try:
                runner()
                if not dest.is_file() or dest.stat().st_size == 0:
                    raise RuntimeError(f"Downloaded file '{fn}' is empty")
                last_exc = None
                break
            except Exception as exc:
                last_exc = exc
                log.warning("ONNX model download %s/%s via %s failed: %s", spec.model_key, fn, label, exc)

        if last_exc is not None:
            raise RuntimeError(f"Failed to download {spec.model_key}/{fn}: {last_exc}")

        try:
            fsize = dest.stat().st_size
        except OSError:
            fsize = file_sizes.get(fn, 0)
        completed_bytes += fsize
        _emit_aggregate(0, 0, 0.0, force=True)

    if on_progress:
        on_progress(stage, 100, "")
    return target_dir


class OnnxAsrEngine:
    """Thread-safe wrapper around onnx-asr models (Telegram TinyASR, GigaAM v4/v3, Parakeet TDT v3)."""

    def __init__(self) -> None:
        self._adapter = None
        self._spec: Optional[OnnxAsrSpec] = None

    @property
    def is_loaded(self) -> bool:
        return self._adapter is not None

    @property
    def model_key(self) -> str:
        return self._spec.model_key if self._spec else ""

    @staticmethod
    def _create_adapter(spec: OnnxAsrSpec, local_dir: Path):
        import onnx_asr
        import onnxruntime as ort

        sess_opts = ort.SessionOptions()
        cpu_count = os.cpu_count() or 4
        sess_opts.intra_op_num_threads = max(2, min(8, cpu_count))
        sess_opts.inter_op_num_threads = 1
        sess_opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL

        return onnx_asr.load_model(
            spec.onnx_asr_name,
            path=local_dir,
            quantization=spec.quantization,
            sess_options=sess_opts,
            providers=["CPUExecutionProvider"],
        )

    def load(
        self,
        model_key: str,
        on_progress: Optional[Callable[[str, int, str], None]] = None,
    ) -> str:
        spec = ONNX_ASR_MODELS[model_key]
        was_cached = is_onnx_model_downloaded(model_key)
        local_dir = ensure_onnx_model_downloaded(model_key, on_progress=on_progress)

        load_msg = t("status_loading_model", model=spec.model_key, device="ONNX")
        if on_progress:
            on_progress(load_msg, 65, "")

        try:
            adapter = self._create_adapter(spec, local_dir)
        except Exception as exc:
            # Self-heal: if previously cached ONNX files are corrupted/incomplete, re-download once cleanly
            if was_cached:
                log.warning(
                    "Cached ONNX model '%s' failed to load (%s); wiping and re-downloading once",
                    model_key,
                    exc,
                )
                local_dir = ensure_onnx_model_downloaded(
                    model_key,
                    on_progress=on_progress,
                    force_redownload=True,
                )
                if on_progress:
                    on_progress(load_msg, 75, "")
                adapter = self._create_adapter(spec, local_dir)
            else:
                raise

        self._adapter = adapter
        self._spec = spec
        if on_progress:
            on_progress(t("prog_ready"), 100, "")
        return spec.quantization.upper()

    @staticmethod
    def _supports_tinyasr_direct_decode(adapter: object) -> bool:
        asr = getattr(adapter, "asr", None)
        return (
            asr is not None
            and hasattr(asr, "_preprocessor")
            and hasattr(asr, "_encode")
            and hasattr(asr, "_decode")
            and hasattr(asr, "_create_state")
            and hasattr(asr, "_blank_idx")
            and hasattr(asr, "_vocab")
            and hasattr(asr, "_max_tokens_per_step")
            and isinstance(getattr(asr, "config", None), dict)
            and isinstance(asr.config.get("language_slots"), dict)
        )

    @staticmethod
    def _prepare_tinyasr_waveform(chunk: np.ndarray) -> np.ndarray:
        """Remove DC bias and add leading/trailing zero silence runway for TinyASR."""
        w = np.asarray(chunk, dtype=np.float32)
        if w.size == 0:
            return w
        mean = float(np.mean(w))
        if abs(mean) > 0.001:
            w = w - mean
        return np.pad(
            w,
            (_TINYASR_LEAD_PAD_SAMPLES, _TINYASR_TRAIL_PAD_SAMPLES),
            mode="constant",
        ).astype(np.float32, copy=False)

    @staticmethod
    def _decode_tinyasr_encoder_out(
        asr,
        encoder_out: np.ndarray,
        length: int,
        language_id: int,
        *,
        first_blank_penalty: float = 0.0,
    ) -> str:
        """Decode TinyASR TDT/RNN-T frames without skipping across speech onset or emitting leading EOU."""
        if length <= 0:
            return ""
        blank_idx = int(asr._blank_idx)
        raw_eou = asr.config.get("eou_idx")
        eou_idx = int(raw_eou) if isinstance(raw_eou, int) and raw_eou >= 0 else -1
        limit = max(1, int(asr._max_tokens_per_step))

        state = asr._create_state(language_id=language_id)
        tokens: list[int] = []
        pos = 0
        emitted = 0

        while pos < length:
            frame = encoder_out[0, pos][None, :]
            logits, durations, next_states = asr._decode([tokens], [state], frame)
            lg = logits[0]
            raw_pred = int(lg.argmax())
            if not tokens and (eou_idx >= 0 or first_blank_penalty > 0.0):
                lg = lg.copy()
                if 0 <= eou_idx < lg.shape[0]:
                    # Never emit End-Of-Utterance before any real speech token (poisons LSTM state)
                    lg[eou_idx] = -np.inf
                if first_blank_penalty > 0.0:
                    lg[blank_idx] -= first_blank_penalty
                pred = int(lg.argmax())
            else:
                pred = raw_pred

            step = durations[0] if durations is not None else 0
            flipped = first_blank_penalty > 0.0 and raw_pred == blank_idx and pred != blank_idx
            if pred != blank_idx:
                state = next_states[0]
                tokens.append(pred)
                emitted += 1

            if flipped:
                # When blank penalty flipped the first emission from blank -> speech, advance by 1
                # instead of using the blank-masked TDT duration (which can jump 4 frames over token #2).
                pos += 1
                emitted = 0
            elif step or pred == blank_idx or emitted == limit:
                if pred == blank_idx and not tokens:
                    # Before the first token emits, step 1 frame at a time so TDT blank durations
                    # (often 4 frames = 160 ms) never leap clean over a narrow speech-onset window.
                    pos += 1
                else:
                    pos += step or 1
                emitted = 0

        pieces = [asr._vocab[i] for i in tokens if i != eou_idx]
        return "".join(pieces).strip()

    def _recognize_tinyasr_chunk(self, chunk: np.ndarray, lang_code: Optional[str]) -> str:
        asr = self._adapter.asr
        slots = asr.config.get("language_slots") or {}
        code = (lang_code or self._spec.default_lang or "").strip().lower()
        if code not in slots:
            padded = self._prepare_tinyasr_waveform(chunk)
            kw: dict = {"sample_rate": 16000}
            if lang_code:
                kw["language"] = lang_code
            return str(self._adapter.recognize(padded, **kw) or "").strip()

        language_id = int(slots[code])
        padded = self._prepare_tinyasr_waveform(chunk)
        wf = padded[None, :]
        wl = np.array([padded.shape[0]], dtype=np.int64)
        feats, flens = asr._preprocessor(wf, wl)
        enc, elens = asr._encode(feats, flens, language_id=language_id)
        length = min(int(elens[0]), int(enc.shape[1]))

        text = self._decode_tinyasr_encoder_out(asr, enc, length, language_id, first_blank_penalty=0.0)
        if not text:
            # Reuse already-computed encoder features (<5 ms) with a gentle first-token blank penalty
            # to unstick marginal short/quiet utterances while keeping silence/noise at zero hallucinations.
            text = self._decode_tinyasr_encoder_out(
                asr,
                enc,
                length,
                language_id,
                first_blank_penalty=_TINYASR_FALLBACK_FIRST_BLANK_PENALTY,
            )
        return text

    def transcribe(
        self,
        audio_16k: np.ndarray,
        *,
        language: str = "auto",
        priority_language: str = "auto",
    ) -> Tuple[str, str]:
        if self._adapter is None or self._spec is None:
            raise RuntimeError(t("err_model_not_loaded"))
        wav = np.asarray(audio_16k, dtype=np.float32)
        if wav.ndim > 1:
            wav = wav[:, 0]

        resolved_lang = resolve_onnx_language(
            self._spec,
            language=language,
            priority_language=priority_language,
        )
        if wav.size == 0:
            return "", (resolved_lang or self._spec.default_lang)

        use_tinyasr_direct = (
            self._spec.onnx_asr_name == "tinyasr"
            and self._supports_tinyasr_direct_decode(self._adapter)
        )
        recognize_kw: dict = {"sample_rate": 16000}
        if resolved_lang:
            recognize_kw["language"] = resolved_lang

        def _run_chunk(chunk: np.ndarray) -> str:
            if use_tinyasr_direct:
                return self._recognize_tinyasr_chunk(chunk, resolved_lang)
            return str(self._adapter.recognize(chunk, **recognize_kw) or "").strip()

        # Split long recordings cleanly into model-friendly chunks (respecting TinyASR pad budget)
        max_chunk = max(15, int(self._spec.max_chunk_sec)) * 16000
        if use_tinyasr_direct:
            max_samples = int(self._adapter.asr.config.get("max_audio_samples") or 640_000)
            pad_total = _TINYASR_LEAD_PAD_SAMPLES + _TINYASR_TRAIL_PAD_SAMPLES
            if max_samples > pad_total + 16000:
                max_chunk = min(max_chunk, max_samples - pad_total)

        if wav.shape[0] <= max_chunk:
            out = _run_chunk(wav)
        else:
            parts = []
            for start in range(0, wav.shape[0], max_chunk):
                chunk = wav[start : start + max_chunk]
                if chunk.shape[0] < 1600:
                    continue
                seg = _run_chunk(chunk)
                if seg:
                    parts.append(seg)
            out = " ".join(parts)
        return out, (resolved_lang or self._spec.default_lang)

    def unload(self) -> None:
        self._adapter = None
        self._spec = None
