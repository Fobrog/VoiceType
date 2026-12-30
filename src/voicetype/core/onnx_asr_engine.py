"""Fast local ONNX ASR engine (GigaAM v3 E2E RNN-T & NVIDIA Parakeet TDT v3) with parallel download."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, Optional, Tuple

import numpy as np

from voicetype.config import ONNX_MODELS_DIR
from voicetype.core.downloader import download_file_parallel, format_progress_detail
from voicetype.i18n import t

log = logging.getLogger("voicetype.onnx_asr")


@dataclass(frozen=True)
class OnnxAsrSpec:
    model_key: str
    onnx_asr_name: str
    hf_repo: str
    files: Tuple[str, ...]
    default_lang: str
    quantization: str = "int8"


ONNX_ASR_MODELS: Dict[str, OnnxAsrSpec] = {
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
    ),
}


def is_onnx_asr_model(model_size: str) -> bool:
    return (model_size or "").strip() in ONNX_ASR_MODELS


def ensure_onnx_model_downloaded(
    model_key: str,
    on_progress: Optional[Callable[[str, int, str], None]] = None,
    dest_root: Optional[Path] = None,
) -> Path:
    """Download required INT8 ONNX files into models/onnx/<model_key> in parallel with mirror fallback."""
    spec = ONNX_ASR_MODELS[model_key]
    target_dir = (dest_root or ONNX_MODELS_DIR) / spec.model_key
    target_dir.mkdir(parents=True, exist_ok=True)

    missing = [fn for fn in spec.files if not (target_dir / fn).is_file() or (target_dir / fn).stat().st_size == 0]
    if not missing:
        return target_dir

    stage = t("prog_downloading_model", model=spec.model_key)
    if on_progress:
        on_progress(stage, 0, "")

    endpoints = ("https://huggingface.co", "https://hf-mirror.com")
    # Download small metadata files first, then large .onnx weights (showing live progress for encoder/large weights)
    missing_sorted = sorted(missing, key=lambda fn: (fn.endswith(".onnx"), "encoder" in fn, fn))

    for fn in missing_sorted:
        dest = target_dir / fn
        last_exc: Optional[Exception] = None
        last_pct = {"val": -1}

        def _cb(done: int, total: int, speed: float, fname: str = fn) -> None:
            if total < 5_000_000 or on_progress is None:
                return
            pct = min(99, max(0, int(done * 100 / total)))
            if pct != last_pct["val"]:
                last_pct["val"] = pct
                on_progress(stage, pct, format_progress_detail(done, total, speed))

        for host in endpoints:
            url = f"{host}/{spec.hf_repo}/resolve/main/{fn}"
            try:
                workers = 6 if fn.endswith(".onnx") else 1
                download_file_parallel(url, dest, max_workers=workers, on_progress=_cb)
                last_exc = None
                break
            except Exception as exc:
                last_exc = exc
                log.warning("ONNX model download %s via %s failed: %s", fn, host, exc)

        if last_exc is not None:
            raise RuntimeError(f"Failed to download {spec.model_key}/{fn}: {last_exc}")

    return target_dir


class OnnxAsrEngine:
    """Thread-safe wrapper around onnx-asr models (GigaAM v3 / Parakeet TDT v3)."""

    def __init__(self) -> None:
        self._adapter = None
        self._spec: Optional[OnnxAsrSpec] = None

    @property
    def is_loaded(self) -> bool:
        return self._adapter is not None

    @property
    def model_key(self) -> str:
        return self._spec.model_key if self._spec else ""

    def load(
        self,
        model_key: str,
        on_progress: Optional[Callable[[str, int, str], None]] = None,
    ) -> str:
        import onnx_asr
        import onnxruntime as ort

        spec = ONNX_ASR_MODELS[model_key]
        local_dir = ensure_onnx_model_downloaded(model_key, on_progress=on_progress)

        load_msg = t("status_loading_model", model=spec.model_key, device="ONNX")
        if on_progress:
            on_progress(load_msg, 65, "")

        sess_opts = ort.SessionOptions()
        cpu_count = os.cpu_count() or 4
        sess_opts.intra_op_num_threads = max(2, min(8, cpu_count))
        sess_opts.inter_op_num_threads = 1
        sess_opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL

        adapter = onnx_asr.load_model(
            spec.onnx_asr_name,
            path=local_dir,
            quantization=spec.quantization,
            sess_options=sess_opts,
            providers=["CPUExecutionProvider"],
        )

        self._adapter = adapter
        self._spec = spec
        if on_progress:
            on_progress(t("prog_ready"), 100, "")
        return "INT8"

    def transcribe(self, audio_16k: np.ndarray) -> Tuple[str, str]:
        if self._adapter is None or self._spec is None:
            raise RuntimeError(t("err_model_not_loaded"))
        wav = np.asarray(audio_16k, dtype=np.float32)
        if wav.ndim > 1:
            wav = wav[:, 0]
        # GigaAM/Parakeet handle segments up to ~25-30s best; split cleanly if longer
        max_chunk = 25 * 16000
        if wav.shape[0] <= max_chunk:
            out = str(self._adapter.recognize(wav, sample_rate=16000) or "").strip()
        else:
            parts = []
            for start in range(0, wav.shape[0], max_chunk):
                chunk = wav[start : start + max_chunk]
                if chunk.shape[0] < 1600:
                    continue
                seg = str(self._adapter.recognize(chunk, sample_rate=16000) or "").strip()
                if seg:
                    parts.append(seg)
            out = " ".join(parts)
        return out, self._spec.default_lang

    def unload(self) -> None:
        self._adapter = None
        self._spec = None
