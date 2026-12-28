"""Audio recording, device listing, and soft UI sound cues."""

from __future__ import annotations

import io
import math
import struct
import threading
import wave
from dataclasses import dataclass
from typing import Callable, List, Optional

import numpy as np
import sounddevice as sd

try:
    import winsound
except ImportError:
    winsound = None  # type: ignore

TARGET_SAMPLE_RATE = 16000
_last_sound_buffer: Optional[bytes] = None


@dataclass
class AudioDeviceInfo:
    index: int
    name: str
    max_input_channels: int
    default_samplerate: float
    is_default: bool = False


def list_input_devices() -> List[AudioDeviceInfo]:
    """Return a clean deduplicated list of input microphones (default Windows host API)."""
    try:
        devices = sd.query_devices()
        hostapis = sd.query_hostapis()
    except Exception:
        return []

    try:
        default_in = int(sd.default.device[0])
    except Exception:
        default_in = int(sd.default.device) if isinstance(sd.default.device, int) else None
    default_hostapi = sd.default.hostapi
    if default_in is not None and 0 <= default_in < len(devices):
        default_hostapi = devices[default_in]["hostapi"]

    result: List[AudioDeviceInfo] = []
    seen_names: set[str] = set()

    for idx, dev in enumerate(devices):
        if dev["max_input_channels"] <= 0:
            continue
        if dev["hostapi"] != default_hostapi:
            continue
        name = str(dev["name"]).strip()
        if not name or name in seen_names:
            continue
        seen_names.add(name)
        result.append(
            AudioDeviceInfo(
                index=idx,
                name=name,
                max_input_channels=int(dev["max_input_channels"]),
                default_samplerate=float(dev["default_samplerate"]),
                is_default=(idx == default_in),
            )
        )

    # Fallback if default host API yielded nothing
    if not result:
        for idx, dev in enumerate(devices):
            if dev["max_input_channels"] <= 0:
                continue
            name = str(dev["name"]).strip()
            api_name = hostapis[dev["hostapi"]]["name"] if dev["hostapi"] < len(hostapis) else ""
            label = f"{name} ({api_name})" if api_name else name
            result.append(
                AudioDeviceInfo(
                    index=idx,
                    name=label,
                    max_input_channels=int(dev["max_input_channels"]),
                    default_samplerate=float(dev["default_samplerate"]),
                    is_default=(idx == default_in),
                )
            )

    return result


def resolve_device_index(saved_index: Optional[int], saved_name: str) -> Optional[int]:
    """Match saved microphone cleanly even if Windows re-indexed devices."""
    devices = list_input_devices()
    if saved_name:
        for dev in devices:
            if dev.name == saved_name:
                return dev.index
    if saved_index is not None:
        for dev in devices:
            if dev.index == saved_index:
                return dev.index
    return None  # System default


def _synthesize_tone_wav(notes: list[tuple[float, float]], volume: float = 0.22) -> bytes:
    """Create a gentle, click-free PCM WAV in memory."""
    sr = 22050
    samples: list[int] = []
    for freq, dur in notes:
        n = int(sr * dur)
        fade = max(1, int(sr * 0.012))
        for i in range(n):
            env = 1.0
            if i < fade:
                env = i / fade
            elif i > n - fade:
                env = (n - i) / fade
            val = math.sin(2.0 * math.pi * freq * (i / sr)) * volume * env
            samples.append(int(max(-1.0, min(1.0, val)) * 32767))

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(struct.pack(f"<{len(samples)}h", *samples))
    return buf.getvalue()


_SOUNDS = {
    "start": _synthesize_tone_wav([(520.0, 0.055), (740.0, 0.075)], volume=0.18),
    "stop": _synthesize_tone_wav([(660.0, 0.055), (480.0, 0.075)], volume=0.16),
    "done": _synthesize_tone_wav([(587.0, 0.045), (880.0, 0.065)], volume=0.14),
    "error": _synthesize_tone_wav([(320.0, 0.09), (240.0, 0.12)], volume=0.20),
}


def play_cue(kind: str, enabled: bool = True) -> None:
    """Play a soft non-blocking sound cue."""
    global _last_sound_buffer
    if not enabled or winsound is None:
        return
    data = _SOUNDS.get(kind)
    if not data:
        return
    try:
        _last_sound_buffer = data
        winsound.PlaySound(data, winsound.SND_MEMORY | winsound.SND_ASYNC)
    except Exception:
        pass


def _resample_to_16k(audio: np.ndarray, src_rate: int) -> np.ndarray:
    if src_rate == TARGET_SAMPLE_RATE or audio.size == 0:
        return audio.astype(np.float32, copy=False)
    duration = audio.shape[0] / float(src_rate)
    target_len = max(1, int(round(duration * TARGET_SAMPLE_RATE)))
    x_old = np.linspace(0.0, 1.0, num=audio.shape[0], endpoint=False)
    x_new = np.linspace(0.0, 1.0, num=target_len, endpoint=False)
    return np.interp(x_new, x_old, audio).astype(np.float32)


class AudioRecorder:
    """Records microphone audio to 16kHz mono float32 numpy array with live level callback."""

    def __init__(
        self,
        device: Optional[int] = None,
        on_level: Optional[Callable[[float], None]] = None,
    ) -> None:
        self._device = device
        self._on_level = on_level
        self._stream: Optional[sd.InputStream] = None
        self._chunks: List[np.ndarray] = []
        self._lock = threading.Lock()
        self._active_rate = TARGET_SAMPLE_RATE
        self._recording = False

    @property
    def is_recording(self) -> bool:
        return self._recording

    def set_device(self, device: Optional[int]) -> None:
        self._device = device

    def start(self) -> None:
        with self._lock:
            if self._recording:
                return
            self._chunks = []
            self._active_rate = TARGET_SAMPLE_RATE

            def callback(indata, frames, time_info, status):
                if not self._recording:
                    return
                mono = indata[:, 0].copy()
                self._chunks.append(mono)
                if self._on_level is not None:
                    rms = float(np.sqrt(np.mean(mono * mono))) if mono.size else 0.0
                    # Perceptual boost so normal speech fills 0.25..0.95 nicely
                    level = min(1.0, rms * 8.5)
                    try:
                        self._on_level(level)
                    except Exception:
                        pass

            self._recording = True
            try:
                self._stream = sd.InputStream(
                    device=self._device,
                    channels=1,
                    samplerate=TARGET_SAMPLE_RATE,
                    dtype="float32",
                    blocksize=512,
                    callback=callback,
                )
                self._stream.start()
            except Exception:
                # Close half-created stream before fallback
                if self._stream is not None:
                    try:
                        self._stream.close()
                    except Exception:
                        pass
                    self._stream = None
                # Fallback to device native sample rate and resample on stop
                try:
                    dev_info = sd.query_devices(self._device, "input")
                    native_rate = int(round(float(dev_info["default_samplerate"])))
                    self._active_rate = native_rate
                    self._stream = sd.InputStream(
                        device=self._device,
                        channels=1,
                        samplerate=native_rate,
                        dtype="float32",
                        blocksize=max(512, int(native_rate * 0.032)),
                        callback=callback,
                    )
                    self._stream.start()
                except Exception:
                    self._recording = False
                    if self._stream is not None:
                        try:
                            self._stream.close()
                        except Exception:
                            pass
                        self._stream = None
                    raise

    def stop(self) -> np.ndarray:
        with self._lock:
            if not self._recording:
                return np.zeros((0,), dtype=np.float32)
            self._recording = False
            stream = self._stream
            self._stream = None
            rate = self._active_rate

        if stream is not None:
            try:
                stream.stop()
            finally:
                stream.close()

        with self._lock:
            chunks = self._chunks
            self._chunks = []

        if self._on_level is not None:
            try:
                self._on_level(0.0)
            except Exception:
                pass

        if not chunks:
            return np.zeros((0,), dtype=np.float32)

        audio = np.concatenate(chunks, axis=0).astype(np.float32, copy=False)
        return _resample_to_16k(audio, rate)

    def cancel(self) -> None:
        self.stop()
