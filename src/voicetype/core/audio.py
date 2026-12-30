"""Audio recording with pre-roll ring buffer, tail capture, and customizable pleasant sound cues."""

from __future__ import annotations

import collections
import io
import math
import queue
import struct
import threading
import time
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Deque, Dict, List, Optional, Tuple

import numpy as np
import sounddevice as sd

try:
    import winsound
except ImportError:
    winsound = None  # type: ignore

TARGET_SAMPLE_RATE = 16000
_SOUND_SR = 24000
_sound_queue: "queue.Queue[Optional[bytes]]" = queue.Queue(maxsize=4)
_sound_worker_started = False
_sound_worker_lock = threading.Lock()

SOUND_THEMES: Tuple[str, ...] = (
    "thock",
    "soft",
    "click",
    "wood",
    "chime",
    "analog",
    "pop",
    "classic",
    "custom",
)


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
    return None


# --- Studio-quality procedural sound synthesizer ---


def _pcm_to_wav(samples: np.ndarray, sr: int = _SOUND_SR) -> bytes:
    clipped = np.clip(samples, -1.0, 1.0)
    int16_arr = (clipped * 32767.0).astype("<i2")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(int16_arr.tobytes())
    return buf.getvalue()


def _synthesize_tone_wav(notes: list[tuple[float, float]], volume: float = 0.22) -> bytes:
    """Create a gentle, click-free PCM WAV in memory (legacy helper kept for compatibility)."""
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


def _exp_note(
    f_start: float,
    f_end: float,
    dur: float,
    *,
    decay: float = 18.0,
    attack: float = 0.004,
    harmonics: Tuple[Tuple[float, float], ...] = ((1.0, 1.0),),
    noise_amt: float = 0.0,
    seed: int = 42,
) -> np.ndarray:
    n = max(1, int(_SOUND_SR * dur))
    t = np.linspace(0.0, dur, n, endpoint=False, dtype=np.float64)
    # Smooth exponential pitch glide
    freqs = f_start * ((f_end / max(1.0, f_start)) ** (t / max(1e-6, dur)))
    phase = 2.0 * np.pi * np.cumsum(freqs) / _SOUND_SR
    sig = np.zeros(n, dtype=np.float64)
    for mult, amp in harmonics:
        sig += amp * np.sin(phase * mult)
    if noise_amt > 0.0:
        rng = np.random.default_rng(seed)
        raw_n = rng.standard_normal(n)
        # Simple 5-tap lowpass so tactile click feels warm, never harsh static
        kernel = np.array([0.1, 0.2, 0.4, 0.2, 0.1])
        filt_n = np.convolve(raw_n, kernel, mode="same")
        sig += filt_n * noise_amt * np.exp(-t * max(decay * 2.5, 90.0))
    att_n = max(1, int(_SOUND_SR * attack))
    env = np.exp(-t * decay)
    env[:att_n] *= np.linspace(0.0, 1.0, att_n)
    # Tiny tail fade-out for zero DC click
    tail_n = min(n, max(1, int(_SOUND_SR * 0.005)))
    env[-tail_n:] *= np.linspace(1.0, 0.0, tail_n)
    out = sig * env
    peak = float(np.max(np.abs(out))) if out.size else 1.0
    if peak > 1e-6:
        out = out / peak
    return out


def _concat_with_gap(parts: List[np.ndarray], gap_sec: float = 0.014) -> np.ndarray:
    gap = np.zeros(max(1, int(_SOUND_SR * gap_sec)), dtype=np.float64)
    seq: List[np.ndarray] = []
    for idx, p in enumerate(parts):
        if idx > 0 and gap_sec > 0:
            seq.append(gap)
        seq.append(p)
    return np.concatenate(seq) if seq else np.zeros(1, dtype=np.float64)


def _build_cue_waveform(theme: str, kind: str) -> np.ndarray:
    """Synthesize a crisp, pleasant unit-amplitude waveform for (theme, kind)."""
    th = (theme or "thock").strip().lower()
    if kind == "error":
        return _concat_with_gap(
            [
                _exp_note(330.0, 290.0, 0.085, decay=18.0, harmonics=((1.0, 1.0), (2.0, 0.2))),
                _exp_note(250.0, 210.0, 0.115, decay=16.0, harmonics=((1.0, 1.0), (2.0, 0.2))),
            ],
            gap_sec=0.018,
        )
    if kind == "done":
        if th in ("click", "thock", "wood"):
            return _exp_note(880.0, 960.0, 0.055, decay=36.0, harmonics=((1.0, 1.0), (2.0, 0.22)))
        return _concat_with_gap(
            [
                _exp_note(659.0, 659.0, 0.045, decay=28.0, harmonics=((1.0, 1.0), (2.0, 0.25))),
                _exp_note(988.0, 988.0, 0.085, decay=22.0, harmonics=((1.0, 1.0), (2.0, 0.22))),
            ],
            gap_sec=0.010,
        )

    is_start = kind == "start"

    if th == "thock":
        # Deep, cushioned mechanical keyboard key thock (rich mid-low body audible on all speakers)
        if is_start:
            return _exp_note(
                320.0, 145.0, 0.072, decay=42.0, attack=0.0018,
                harmonics=((1.0, 1.0), (2.1, 0.55), (3.6, 0.25)), noise_amt=0.42, seed=11,
            )
        return _exp_note(
            245.0, 118.0, 0.064, decay=48.0, attack=0.002,
            harmonics=((1.0, 1.0), (2.0, 0.42), (3.2, 0.16)), noise_amt=0.28, seed=19,
        )

    if th == "click":
        # Crisp tactile micro-click
        if is_start:
            return _exp_note(
                1420.0, 660.0, 0.038, decay=88.0, attack=0.001,
                harmonics=((1.0, 1.0), (1.9, 0.42)), noise_amt=0.35, seed=7,
            )
        return _exp_note(
            1040.0, 480.0, 0.034, decay=95.0, attack=0.001,
            harmonics=((1.0, 1.0), (1.8, 0.30)), noise_amt=0.25, seed=13,
        )

    if th == "wood":
        # Warm marimba / woodblock knock
        if is_start:
            return _concat_with_gap(
                [
                    _exp_note(490.0, 460.0, 0.052, decay=42.0, attack=0.002, harmonics=((1.0, 1.0), (2.76, 0.32))),
                    _exp_note(735.0, 710.0, 0.068, decay=36.0, attack=0.002, harmonics=((1.0, 1.0), (2.76, 0.28))),
                ],
                gap_sec=0.008,
            )
        return _exp_note(540.0, 470.0, 0.065, decay=40.0, attack=0.002, harmonics=((1.0, 1.0), (2.76, 0.28)))

    if th == "chime":
        # Airy glass/bell harmonic chime
        if is_start:
            return _concat_with_gap(
                [
                    _exp_note(880.0, 880.0, 0.075, decay=20.0, harmonics=((1.0, 1.0), (2.0, 0.35), (3.0, 0.14))),
                    _exp_note(1318.5, 1318.5, 0.125, decay=16.0, harmonics=((1.0, 1.0), (2.0, 0.30), (3.0, 0.10))),
                ],
                gap_sec=0.006,
            )
        return _concat_with_gap(
            [
                _exp_note(1174.7, 1174.7, 0.065, decay=22.0, harmonics=((1.0, 1.0), (2.0, 0.28))),
                _exp_note(880.0, 880.0, 0.115, decay=18.0, harmonics=((1.0, 1.0), (2.0, 0.22))),
            ],
            gap_sec=0.006,
        )

    if th == "analog":
        # Warm lo-fi synth pluck
        if is_start:
            a = _exp_note(440.0, 444.0, 0.10, decay=20.0, harmonics=((1.0, 1.0), (2.0, 0.35), (3.0, 0.15)))
            b = _exp_note(659.25, 663.0, 0.10, decay=20.0, harmonics=((1.0, 0.8), (2.0, 0.25)))
            return (a + b) * 0.55
        a = _exp_note(523.25, 518.0, 0.095, decay=22.0, harmonics=((1.0, 1.0), (2.0, 0.30)))
        b = _exp_note(392.0, 388.0, 0.095, decay=22.0, harmonics=((1.0, 0.85), (2.0, 0.22)))
        return (a + b) * 0.55

    if th == "pop":
        # Playful gentle bubble pop
        if is_start:
            return _exp_note(310.0, 760.0, 0.058, decay=38.0, attack=0.003, harmonics=((1.0, 1.0), (2.0, 0.15)))
        return _exp_note(620.0, 270.0, 0.058, decay=42.0, attack=0.003, harmonics=((1.0, 1.0), (2.0, 0.12)))

    if th == "classic":
        # Clean studio dual-tone
        if is_start:
            return _concat_with_gap(
                [
                    _exp_note(520.0, 520.0, 0.055, decay=14.0),
                    _exp_note(740.0, 740.0, 0.075, decay=14.0),
                ],
                gap_sec=0.005,
            )
        return _concat_with_gap(
            [
                _exp_note(660.0, 660.0, 0.055, decay=15.0),
                _exp_note(480.0, 480.0, 0.075, decay=15.0),
            ],
            gap_sec=0.005,
        )

    # Default "soft": warm rounded droplet
    if is_start:
        return _exp_note(420.0, 590.0, 0.075, decay=26.0, attack=0.006, harmonics=((1.0, 1.0), (2.0, 0.18)))
    return _exp_note(520.0, 360.0, 0.075, decay=28.0, attack=0.006, harmonics=((1.0, 1.0), (2.0, 0.14)))


_WAVE_CACHE: Dict[Tuple[str, str], np.ndarray] = {}


def _load_custom_wav_scaled(path_str: str, gain: float) -> Optional[bytes]:
    """Read a user-selected PCM .wav file and scale its volume cleanly in memory."""
    p = Path(path_str)
    if not path_str or not p.is_file():
        return None
    try:
        with wave.open(str(p), "rb") as wf:
            n_ch = wf.getnchannels()
            sw = wf.getsampwidth()
            sr = wf.getframerate()
            raw = wf.readframes(wf.getnframes())
        if sw == 2:
            arr = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
        elif sw == 1:
            arr = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
        else:
            return p.read_bytes()
        scaled = np.clip(arr * gain, -1.0, 1.0)
        out_i16 = (scaled * 32767.0).astype("<i2")
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(n_ch)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(out_i16.tobytes())
        return buf.getvalue()
    except Exception:
        return None


def synthesize_cue_wav(
    kind: str,
    *,
    theme: str = "thock",
    volume: int = 65,
    custom_start: str = "",
    custom_stop: str = "",
) -> Optional[bytes]:
    """Build volume-scaled WAV bytes for the requested cue and sound theme."""
    vol = max(0, min(100, int(volume)))
    if vol <= 0:
        return None
    # Perceptual volume curve (clearly audible at 65%, crisp & punchy at 100% without harsh clipping)
    gain = ((vol / 100.0) ** 1.22) * 0.85

    th = (theme or "thock").strip().lower()
    if th == "custom":
        custom_path = custom_start if kind == "start" else (custom_stop if kind == "stop" else "")
        if custom_path:
            custom_bytes = _load_custom_wav_scaled(custom_path, gain=(vol / 100.0) ** 1.20)
            if custom_bytes:
                return custom_bytes
        th = "soft"  # clean fallback if custom path is empty/missing

    cache_key = (th, kind)
    base_wave = _WAVE_CACHE.get(cache_key)
    if base_wave is None:
        base_wave = _build_cue_waveform(th, kind)
        _WAVE_CACHE[cache_key] = base_wave
    return _pcm_to_wav(base_wave * gain)


_preview_gen = 0
_preview_lock = threading.Lock()


def _play_wav_bytes_blocking(data: bytes) -> None:
    """Play PCM WAV bytes synchronously on Windows without hitting winsound's SND_MEMORY|SND_ASYNC bug."""
    if winsound is not None:
        try:
            winsound.PlaySound(data, winsound.SND_MEMORY | winsound.SND_NODEFAULT)
            return
        except Exception:
            pass
    # Fallback via PortAudio if winsound is unavailable
    try:
        with wave.open(io.BytesIO(data), "rb") as wf:
            n_ch = wf.getnchannels()
            sw = wf.getsampwidth()
            sr = wf.getframerate()
            raw = wf.readframes(wf.getnframes())
        if sw == 2:
            arr = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
            if n_ch > 1:
                arr = arr.reshape(-1, n_ch)
            sd.play(arr, samplerate=sr, blocking=True)
    except Exception:
        pass


def _sound_worker_loop() -> None:
    while True:
        data = _sound_queue.get()
        if data is None:
            continue
        _play_wav_bytes_blocking(data)


def _ensure_sound_worker() -> None:
    global _sound_worker_started
    if _sound_worker_started:
        return
    with _sound_worker_lock:
        if _sound_worker_started:
            return
        t_worker = threading.Thread(target=_sound_worker_loop, name="VoiceTypeSoundCue", daemon=True)
        t_worker.start()
        _sound_worker_started = True


def play_cue(
    kind: str,
    enabled: bool = True,
    *,
    theme: str = "thock",
    volume: int = 65,
    custom_start: str = "",
    custom_stop: str = "",
) -> None:
    """Play a pleasant non-blocking sound cue at the configured theme & volume."""
    if not enabled or int(volume) <= 0:
        return
    data = synthesize_cue_wav(
        kind,
        theme=theme,
        volume=volume,
        custom_start=custom_start,
        custom_stop=custom_stop,
    )
    if not data:
        return
    _ensure_sound_worker()
    try:
        _sound_queue.put_nowait(data)
    except queue.Full:
        try:
            _sound_queue.get_nowait()
        except queue.Empty:
            pass
        try:
            _sound_queue.put_nowait(data)
        except queue.Full:
            pass


def preview_sound_theme(
    theme: str,
    volume: int = 65,
    *,
    custom_start: str = "",
    custom_stop: str = "",
) -> None:
    """Audition a sound pack (start cue followed briefly by stop cue) in a daemon thread."""
    global _preview_gen
    if int(volume) <= 0:
        return
    vol = max(1, min(100, int(volume)))
    with _preview_lock:
        _preview_gen += 1
        my_gen = _preview_gen

    def _run() -> None:
        play_cue("start", True, theme=theme, volume=vol, custom_start=custom_start, custom_stop=custom_stop)
        time.sleep(0.24)
        with _preview_lock:
            if _preview_gen != my_gen:
                return
        play_cue("stop", True, theme=theme, volume=vol, custom_start=custom_start, custom_stop=custom_stop)

    threading.Thread(target=_run, daemon=True).start()


def _resample_to_16k(audio: np.ndarray, src_rate: int) -> np.ndarray:
    if src_rate == TARGET_SAMPLE_RATE or audio.size == 0:
        return audio.astype(np.float32, copy=False)
    duration = audio.shape[0] / float(src_rate)
    target_len = max(1, int(round(duration * TARGET_SAMPLE_RATE)))
    x_old = np.linspace(0.0, 1.0, num=audio.shape[0], endpoint=False)
    x_new = np.linspace(0.0, 1.0, num=target_len, endpoint=False)
    return np.interp(x_new, x_old, audio).astype(np.float32)


class AudioRecorder:
    """Records 16kHz mono float32 audio with optional pre-roll ring buffer and release tail."""

    def __init__(
        self,
        device: Optional[int] = None,
        on_level: Optional[Callable[[float], None]] = None,
        *,
        keep_mic_warm: bool = False,
        preroll_ms: int = 450,
        tail_ms: int = 200,
    ) -> None:
        self._device = device
        self._on_level = on_level
        self._keep_mic_warm = bool(keep_mic_warm)
        self._preroll_ms = max(0, min(1000, int(preroll_ms)))
        self._tail_ms = max(0, min(500, int(tail_ms)))

        self._stream: Optional[sd.InputStream] = None
        self._chunks: List[np.ndarray] = []
        self._ring: Deque[np.ndarray] = collections.deque()
        self._ring_samples: int = 0
        self._lock = threading.Lock()
        self._active_rate = TARGET_SAMPLE_RATE
        self._recording = False

    @property
    def is_recording(self) -> bool:
        return self._recording

    def configure(
        self,
        *,
        device: Optional[int] = None,
        keep_mic_warm: Optional[bool] = None,
        preroll_ms: Optional[int] = None,
        tail_ms: Optional[int] = None,
        update_device: bool = False,
    ) -> None:
        device_changed = False
        with self._lock:
            if update_device and device != self._device:
                self._device = device
                device_changed = True
            if keep_mic_warm is not None:
                self._keep_mic_warm = bool(keep_mic_warm)
            if preroll_ms is not None:
                self._preroll_ms = max(0, min(1000, int(preroll_ms)))
            if tail_ms is not None:
                self._tail_ms = max(0, min(500, int(tail_ms)))
            want_warm = self._keep_mic_warm and self._preroll_ms > 0

        if device_changed or not want_warm:
            if not self._recording:
                self._close_stream()
        if want_warm and not self._recording:
            self.warm_up()

    def set_device(self, device: Optional[int]) -> None:
        self.configure(device=device, update_device=True)

    def _callback(self, indata, frames, time_info, status) -> None:
        mono = indata[:, 0].copy()
        emit_level = False
        with self._lock:
            if self._recording:
                self._chunks.append(mono)
                emit_level = True
            elif self._keep_mic_warm and self._preroll_ms > 0:
                max_samples = int(self._active_rate * (self._preroll_ms / 1000.0))
                self._ring.append(mono)
                self._ring_samples += mono.shape[0]
                while self._ring and self._ring_samples - self._ring[0].shape[0] >= max_samples:
                    dropped = self._ring.popleft()
                    self._ring_samples -= dropped.shape[0]

        if emit_level and self._on_level is not None:
            rms = float(np.sqrt(np.mean(mono * mono))) if mono.size else 0.0
            level = min(1.0, rms * 8.5)
            try:
                self._on_level(level)
            except Exception:
                pass

    def _open_stream_locked(self) -> None:
        if self._stream is not None:
            return
        self._active_rate = TARGET_SAMPLE_RATE
        try:
            self._stream = sd.InputStream(
                device=self._device,
                channels=1,
                samplerate=TARGET_SAMPLE_RATE,
                dtype="float32",
                blocksize=512,
                callback=self._callback,
            )
            self._stream.start()
        except Exception:
            if self._stream is not None:
                try:
                    self._stream.close()
                except Exception:
                    pass
                self._stream = None
            dev_info = sd.query_devices(self._device, "input")
            native_rate = int(round(float(dev_info["default_samplerate"])))
            self._active_rate = native_rate
            self._stream = sd.InputStream(
                device=self._device,
                channels=1,
                samplerate=native_rate,
                dtype="float32",
                blocksize=max(512, int(native_rate * 0.032)),
                callback=self._callback,
            )
            self._stream.start()

    def _close_stream(self) -> None:
        with self._lock:
            stream = self._stream
            self._stream = None
            self._ring.clear()
            self._ring_samples = 0
        if stream is not None:
            try:
                stream.stop()
            except Exception:
                pass
            try:
                stream.close()
            except Exception:
                pass

    def warm_up(self) -> bool:
        """Open the lightweight pre-roll ring-buffer stream in background (best-effort)."""
        with self._lock:
            if not (self._keep_mic_warm and self._preroll_ms > 0):
                return False
            if self._stream is not None:
                return True
            try:
                self._open_stream_locked()
                return True
            except Exception:
                return False

    def start(self) -> None:
        with self._lock:
            if self._recording:
                return
            # Prepend pre-roll ring buffer so the first syllable is never clipped!
            if self._preroll_ms > 0 and self._ring:
                self._chunks = list(self._ring)
                self._ring.clear()
                self._ring_samples = 0
            else:
                self._chunks = []

            self._recording = True
            try:
                self._open_stream_locked()
            except Exception:
                self._recording = False
                self._chunks = []
                raise

    def stop(self, *, capture_tail: bool = True) -> np.ndarray:
        with self._lock:
            if not self._recording:
                return np.zeros((0,), dtype=np.float32)
            tail = self._tail_ms if capture_tail else 0

        # Capture brief release tail so the last syllable isn't cut off on key-up
        if tail > 0:
            time.sleep(tail / 1000.0)

        with self._lock:
            if not self._recording:
                return np.zeros((0,), dtype=np.float32)
            self._recording = False
            chunks = self._chunks
            self._chunks = []
            rate = self._active_rate
            keep_open = self._keep_mic_warm and self._preroll_ms > 0
            stream_to_close = None if keep_open else self._stream
            if not keep_open:
                self._stream = None
                self._ring.clear()
                self._ring_samples = 0

        if stream_to_close is not None:
            try:
                stream_to_close.stop()
            finally:
                stream_to_close.close()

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
        self.stop(capture_tail=False)

    def close(self) -> None:
        self.cancel()
        self._close_stream()
