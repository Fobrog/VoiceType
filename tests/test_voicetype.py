"""Automated unit and UI tests for VoiceType."""

from __future__ import annotations

import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from pynput import keyboard  # noqa: E402
from PySide6.QtCore import QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QMouseEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from voicetype import APP_VERSION, GITHUB_REPO  # noqa: E402
from voicetype.config import APP_DIR, AppConfig  # noqa: E402
from voicetype.core.audio import _resample_to_16k, _synthesize_tone_wav  # noqa: E402
from voicetype.core.cuda import _resolve_pypi_wheel_url  # noqa: E402
from voicetype.core.downloader import (  # noqa: E402
    download_file_parallel,
    extract_remote_zip_entries,
)
from voicetype.core.gpu import detect_gpus  # noqa: E402
from voicetype.core.speech import (  # noqa: E402
    WhisperTranscriber,
    _clean_text,
    _make_hf_progress_tqdm_class,
    _resolve_model_repo,
    _resolve_or_download_model,
    choose_fallback_language,
    extract_speech_audio,
)
from voicetype.core.vulkan_whisper import GGML_MODEL_MAP, _audio_to_wav_bytes  # noqa: E402
from voicetype.i18n import (  # noqa: E402
    EXPLICIT_SPEECH_LANGUAGES,
    SUPPORTED_UI_LANGS,
    TRANSLATIONS,
    get_language,
    priority_language_choices,
    resolve_priority_language,
    set_language,
    speech_language_choices,
    t,
)
from voicetype.system.hotkeys import GlobalHotkeyManager, format_hotkey, key_to_token  # noqa: E402
from voicetype.system.text_input import (  # noqa: E402
    get_keyboard_layout_language,
    hkl_to_whisper_lang,
    is_valid_target_hwnd,
    restore_clipboard_snapshot,
    set_clipboard_text,
    snapshot_clipboard,
)
from voicetype.system.uninstall import find_whisper_model_dirs  # noqa: E402
from voicetype.system.updater import (  # noqa: E402
    _check_release_via_redirect,
    can_use_git_updater,
    check_git_update,
    is_newer_version,
)
from voicetype.ui.floating_button import FloatingMicButton  # noqa: E402
from voicetype.ui.progress_window import ModelProgressWindow  # noqa: E402
from voicetype.ui.settings_dialog import (  # noqa: E402
    MAX_FONT_SCALE,
    MIN_FONT_SCALE,
    SettingsDialog,
    build_dark_style,
    clamp_font_scale,
)
from voicetype.ui.tray import VoiceTray  # noqa: E402

_QT_APP = QApplication.instance() or QApplication(sys.argv)


class TestConfig(unittest.TestCase):
    def test_app_dir_matches_project_root(self) -> None:
        expected_root = Path(__file__).resolve().parent.parent
        self.assertEqual(APP_DIR, expected_root)

    def test_roundtrip_and_unknown_keys(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg_path = Path(td) / "config.json"
            orig = AppConfig(
                hotkey="alt_r",
                trigger_mode="toggle",
                language="ru_en",
                priority_language="es",
                ui_font_scale=120,
                theme_preset="custom",
                theme_accent="#FF00AA",
                theme_bg="#101820",
                theme_text="#FAFAFA",
                theme_recording="#00E5FF",
                recording_follow_theme=True,
                settings_width=700,
                settings_height=820,
                idle_unload_minutes=10,
                auto_enter=True,
            )
            orig.save(cfg_path)
            raw = cfg_path.read_text(encoding="utf-8")
            # Inject an unknown future key to ensure forward-compatibility
            raw = raw[:-2] + ',\n  "unknown_future_option": 123\n}\n'
            cfg_path.write_text(raw, encoding="utf-8")

            loaded = AppConfig.load(cfg_path)
            self.assertEqual(loaded.hotkey, "alt_r")
            self.assertEqual(loaded.trigger_mode, "toggle")
            self.assertEqual(loaded.language, "ru_en")
            self.assertEqual(loaded.priority_language, "es")
            self.assertEqual(loaded.ui_font_scale, 120)
            self.assertEqual(loaded.theme_preset, "custom")
            self.assertEqual(loaded.theme_accent, "#FF00AA")
            self.assertEqual(loaded.theme_bg, "#101820")
            self.assertEqual(loaded.theme_text, "#FAFAFA")
            self.assertEqual(loaded.theme_recording, "#00E5FF")
            self.assertTrue(loaded.recording_follow_theme)
            self.assertEqual(loaded.settings_width, 700)
            self.assertEqual(loaded.settings_height, 820)
            self.assertEqual(loaded.idle_unload_minutes, 10)
            self.assertTrue(loaded.auto_enter)

    def test_hud_fields_roundtrip_and_corrupted_field_resilience(self) -> None:
        import json

        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            cfg_path = td_path / "config.json"
            bak_path = td_path / "config.json.bak"

            # 1. Full roundtrip of all 9 new HUD fields + hud_animation="none" + model_size + .bak creation
            orig = AppConfig(
                model_size="tinyasr-en-ru-uk",
                hud_show_mic=False,
                hud_show_text=False,
                hud_show_hotkey=False,
                hud_show_timer=True,
                hud_show_lang=True,
                hud_glow=False,
                hud_size="wide",
                hud_shape="rounded",
                hud_opacity=75,
                hud_animation="none",
                hud_position="top",
            )
            orig.save(cfg_path)
            self.assertTrue(cfg_path.exists())
            self.assertTrue(bak_path.exists())

            loaded = AppConfig.load(cfg_path)
            self.assertEqual(loaded.model_size, "tinyasr-en-ru-uk")
            self.assertFalse(loaded.hud_show_mic)
            self.assertFalse(loaded.hud_show_text)
            self.assertFalse(loaded.hud_show_hotkey)
            self.assertTrue(loaded.hud_show_timer)
            self.assertTrue(loaded.hud_show_lang)
            self.assertFalse(loaded.hud_glow)
            self.assertEqual(loaded.hud_size, "wide")
            self.assertEqual(loaded.hud_shape, "rounded")
            self.assertEqual(loaded.hud_opacity, 75)
            self.assertEqual(loaded.hud_animation, "none")
            self.assertEqual(loaded.hud_position, "top")
            opts = loaded.hud_options_dict()
            self.assertEqual(
                set(opts.keys()),
                {
                    "hud_show_mic",
                    "hud_show_text",
                    "hud_show_hotkey",
                    "hud_show_timer",
                    "hud_show_lang",
                    "hud_glow",
                    "hud_show_border",
                    "hud_size",
                    "hud_shape",
                    "hud_opacity",
                    "hud_animation",
                    "hud_position",
                },
            )
            self.assertEqual(opts["hud_opacity"], 75)
            self.assertEqual(opts["hud_shape"], "rounded")
            self.assertEqual(opts["hud_animation"], "none")

            # 2. UTF-8 BOM + corrupted unrelated fields MUST preserve model_size cleanly
            corrupted_payload = {
                "model_size": "gigaam-v4-e2e-rnnt",
                "hud_opacity": "not-a-number",
                "hud_show_mic": ["bad", "type"],
                "hud_show_timer": "true",
                "hud_show_lang": 1,
                "hud_size": "gigantic",
                "hud_shape": "triangle",
                "hud_animation": "laser_beam",
                "idle_unload_minutes": "oops",
                "floating_x": "NaN",
                "word_replacements": "not-a-list",
            }
            cfg_path.write_text(json.dumps(corrupted_payload), encoding="utf-8-sig")
            recovered = AppConfig.load(cfg_path)
            self.assertEqual(recovered.model_size, "gigaam-v4-e2e-rnnt")
            self.assertEqual(recovered.hud_opacity, 95)
            self.assertTrue(recovered.hud_show_mic)
            self.assertTrue(recovered.hud_show_timer)
            self.assertTrue(recovered.hud_show_lang)
            self.assertEqual(recovered.hud_size, "medium")
            self.assertEqual(recovered.hud_shape, "pill")
            self.assertEqual(recovered.hud_animation, "dot_scope")
            self.assertEqual(recovered.idle_unload_minutes, AppConfig().idle_unload_minutes)
            self.assertIsNone(recovered.floating_x)
            self.assertEqual(recovered.word_replacements, [])

            # Opacity clamping on out-of-range ints
            cfg_path.write_text(json.dumps({"model_size": "gigaam-v4-e2e-rnnt", "hud_opacity": 10}), encoding="utf-8")
            self.assertEqual(AppConfig.load(cfg_path).hud_opacity, 40)
            cfg_path.write_text(json.dumps({"model_size": "gigaam-v4-e2e-rnnt", "hud_opacity": 250}), encoding="utf-8")
            self.assertEqual(AppConfig.load(cfg_path).hud_opacity, 100)

            # 3. Truncated/broken primary config.json automatically recovers model_size from config.json.bak
            AppConfig(model_size="tinyasr-en-ru-uk", hud_shape="bar", hud_opacity=80).save(cfg_path)
            cfg_path.write_text("{truncated json...", encoding="utf-8")
            from_bak = AppConfig.load(cfg_path)
            self.assertEqual(from_bak.model_size, "tinyasr-en-ru-uk")
            self.assertEqual(from_bak.hud_shape, "bar")
            self.assertEqual(from_bak.hud_opacity, 80)

            # 4. Missing primary config.json recovers from config.json.bak and heals primary file
            cfg_path.unlink()
            healed = AppConfig.load(cfg_path)
            self.assertEqual(healed.model_size, "tinyasr-en-ru-uk")
            self.assertTrue(cfg_path.exists())

            # 5. Direct __post_init__ whitespace strip & empty-string fallback
            self.assertEqual(AppConfig(model_size="  gigaam-v4-e2e-rnnt  ").model_size, "gigaam-v4-e2e-rnnt")
            self.assertEqual(AppConfig(model_size="").model_size, "large-v3-turbo-int8")

        # 6. Installer setup.iss protects user config.json & config.json.bak across upgrades
        iss_text = (APP_DIR / "packaging" / "setup.iss").read_text(encoding="utf-8-sig")
        self.assertIn('Excludes: "config.json,config.json.bak', iss_text)
        self.assertIn("FileExists(CfgPath + '.bak')", iss_text)


class TestHotkeys(unittest.TestCase):
    def test_layout_independent_vk_mapping(self) -> None:
        ru_key = keyboard.KeyCode(char="м", vk=0x56)
        self.assertEqual(key_to_token(ru_key), "v")
        self.assertEqual(key_to_token(keyboard.Key.enter), "enter")
        self.assertEqual(key_to_token(keyboard.Key.backspace), "backspace")
        self.assertEqual(key_to_token(keyboard.Key.left), "left")
        self.assertEqual(key_to_token(keyboard.Key.right), "right")
        self.assertEqual(key_to_token(keyboard.Key.up), "up")
        self.assertEqual(key_to_token(keyboard.Key.down), "down")
        # Unknown VK still yields stable token for chord cancellation
        unknown_key = keyboard.KeyCode(vk=0xFF)
        self.assertEqual(key_to_token(unknown_key), "vk_255")

    def test_hold_single_key_start_and_stop(self) -> None:
        events: list[str] = []
        mgr = GlobalHotkeyManager(
            hotkey="ctrl_r",
            mode="hold",
            on_press_start=lambda: events.append("start"),
            on_release_stop=lambda: events.append("stop"),
            on_toggle=lambda: events.append("toggle"),
            on_cancel=lambda: events.append("cancel"),
            verify_win32_state=False,
        )
        mgr._handle_press(keyboard.Key.ctrl_r)
        mgr._handle_press(keyboard.Key.ctrl_r)  # key repeat ignored
        mgr._handle_release(keyboard.Key.ctrl_r)
        self.assertEqual(events, ["start", "stop"])

    def test_hold_single_key_chord_cancellation(self) -> None:
        for second_key in (keyboard.KeyCode(char="c", vk=0x43), keyboard.Key.left):
            events: list[str] = []
            mgr = GlobalHotkeyManager(
                hotkey="ctrl_r",
                mode="hold",
                on_press_start=lambda: events.append("start"),
                on_release_stop=lambda: events.append("stop"),
                on_toggle=lambda: events.append("toggle"),
                on_cancel=lambda: events.append("cancel"),
                verify_win32_state=False,
            )
            mgr._handle_press(keyboard.Key.ctrl_r)
            mgr._handle_press(second_key)
            mgr._handle_release(second_key)
            mgr._handle_release(keyboard.Key.ctrl_r)
            self.assertEqual(events, ["start", "cancel"], f"Failed for chord with {second_key}")

    def test_combo_matching_and_toggle_debounce(self) -> None:
        events: list[str] = []
        mgr = GlobalHotkeyManager(
            hotkey="ctrl+shift+space",
            mode="toggle",
            on_press_start=lambda: events.append("start"),
            on_release_stop=lambda: events.append("stop"),
            on_toggle=lambda: events.append("toggle"),
            verify_win32_state=False,
        )
        mgr._handle_press(keyboard.Key.ctrl_l)
        mgr._handle_press(keyboard.Key.shift_l)
        mgr._handle_press(keyboard.Key.space)
        mgr._handle_press(keyboard.Key.space)  # repeat must not double-toggle
        mgr._handle_release(keyboard.Key.space)
        mgr._handle_release(keyboard.Key.shift_l)
        mgr._handle_release(keyboard.Key.ctrl_l)
        self.assertEqual(events, ["toggle"])


class TestSpeech(unittest.TestCase):
    def test_clean_text_filters_hallucinations(self) -> None:
        self.assertEqual(_clean_text("Субтитры сделал DimaTorzok", 0.05), "")
        self.assertEqual(_clean_text("Продолжение следует...", 0.05), "")
        self.assertEqual(_clean_text("Thank you for watching!", 0.05), "")
        self.assertEqual(_clean_text("Gracias por ver.", 0.05), "")
        self.assertEqual(_clean_text("ご視聴ありがとうございました。", 0.05), "")
        self.assertEqual(_clean_text("感谢观看", 0.05), "")
        self.assertEqual(_clean_text("Привет", 0.002), "")  # near-silence short phrase (no VAD)
        # VAD-confirmed quiet speech must NEVER be dropped even when audio RMS is low (< 0.004)
        self.assertEqual(_clean_text("Привет", 0.002, vad_confirmed=True), "Привет")
        self.assertEqual(_clean_text("  Привет,   как дела?  ", 0.05), "Привет, как дела?")

    def test_choose_fallback_language(self) -> None:
        # From real voicetype.log misdetections:
        self.assertEqual(
            choose_fallback_language("pl", 0.12, [("pl", 0.12), ("ru", 0.11), ("en", 0.05)], "auto"),
            "ru",
        )
        self.assertEqual(
            choose_fallback_language("de", 0.18, [("de", 0.18), ("ru", 0.10), ("en", 0.08)], "auto"),
            "ru",
        )
        self.assertEqual(
            choose_fallback_language("en", 0.31, [("en", 0.31), ("ru", 0.20)], "auto"),
            "ru",
        )
        self.assertEqual(
            choose_fallback_language("en", 0.63, [("en", 0.63), ("ru", 0.05)], "auto"),
            "ru",
        )
        # Real high-confidence English kept as-is
        self.assertIsNone(
            choose_fallback_language("en", 0.90, [("en", 0.90), ("ru", 0.04)], "auto")
        )
        # High-confidence other language kept in "auto", falls back to "ru" in "ru_en"
        self.assertIsNone(
            choose_fallback_language("fr", 0.92, [("fr", 0.92), ("ru", 0.02), ("en", 0.03)], "auto")
        )
        self.assertEqual(
            choose_fallback_language("fr", 0.92, [("fr", 0.92), ("ru", 0.02), ("en", 0.03)], "ru_en"),
            "ru",
        )
        # auto_all never overrides
        self.assertIsNone(
            choose_fallback_language("pl", 0.12, [("pl", 0.12), ("ru", 0.11)], "auto_all")
        )
        # Non-Russian UI languages prefer their own language on low-confidence noise, not Russian
        self.assertEqual(
            choose_fallback_language("cy", 0.18, [("cy", 0.18), ("en", 0.15)], "auto", preferred_lang="en"),
            "en",
        )
        self.assertEqual(
            choose_fallback_language("pt", 0.30, [("pt", 0.30), ("es", 0.25)], "auto", preferred_lang="es"),
            "es",
        )
        self.assertIsNone(
            choose_fallback_language("de", 0.91, [("de", 0.91), ("en", 0.03)], "auto", preferred_lang="en")
        )

    def test_vad_empty_skips_segments_and_unload_guarded(self) -> None:
        transcriber = WhisperTranscriber()

        # 1. Pure constant DC / silence is rejected by CPU Silero VAD before touching GPU model
        dc_audio = np.full((16000,), 0.05, dtype=np.float32)
        self.assertEqual(extract_speech_audio(dc_audio).size, 0)

        consumed = {"called": False}
        calls: list[str | None] = []

        class FakeSegGen:
            def __iter__(self_inner):
                consumed["called"] = True
                return iter([types.SimpleNamespace(text="Привет мир", no_speech_prob=0.01)])

        class FakeModel:
            def transcribe(self_inner, audio, **kwargs):
                calls.append(kwargs.get("language"))
                if kwargs.get("language") is None:
                    # Simulate low-confidence English misdetection -> must re-call with 'ru' without consuming first gen
                    info = types.SimpleNamespace(
                        language="en",
                        language_probability=0.31,
                        duration_after_vad=1.0,
                        all_language_probs=[("en", 0.31), ("ru", 0.22)],
                    )
                    return FakeSegGen(), info
                info = types.SimpleNamespace(
                    language="ru",
                    language_probability=1.0,
                    duration_after_vad=1.0,
                    all_language_probs=None,
                )
                return iter([types.SimpleNamespace(text="Амиго привет", no_speech_prob=0.01)]), info

        transcriber._model = FakeModel()
        fake_speech = np.full((16000,), 0.08, dtype=np.float32)
        prev_lang = get_language()
        set_language("ru")
        try:
            with patch("voicetype.core.speech.extract_speech_audio", return_value=fake_speech):
                res = transcriber.transcribe(fake_speech, language="auto")
        finally:
            set_language(prev_lang)

        self.assertEqual(calls, [None, "ru"])
        self.assertFalse(consumed["called"])
        self.assertEqual(res.text, "Амиго привет")
        self.assertEqual(res.language, "ru")

        # unload() must return False while _active_transcriptions > 0
        transcriber._active_transcriptions = 1
        self.assertFalse(transcriber.unload())
        transcriber._active_transcriptions = 0
        self.assertTrue(transcriber.unload())
        self.assertIsNone(transcriber._model)

    def test_tinyasr_direct_decode_padding_onset_eou_penalty_and_raw_fallback(self) -> None:
        from voicetype.core.onnx_asr_engine import (
            ONNX_ASR_MODELS,
            OnnxAsrEngine,
            _TINYASR_LEAD_PAD_SAMPLES,
            _TINYASR_TRAIL_PAD_SAMPLES,
        )
        from voicetype.core.speech import _normalize_quiet_speech

        # 1. _prepare_tinyasr_waveform: strips DC bias and adds exact leading/trailing zero silence runway
        self.assertEqual(OnnxAsrEngine._prepare_tinyasr_waveform(np.zeros((0,), dtype=np.float32)).size, 0)
        dc_shifted = np.full((1600,), 0.05, dtype=np.float32) + np.sin(np.linspace(0, 10, 1600, dtype=np.float32)) * 0.02
        padded = OnnxAsrEngine._prepare_tinyasr_waveform(dc_shifted)
        self.assertEqual(padded.dtype, np.float32)
        self.assertEqual(padded.shape[0], 1600 + _TINYASR_LEAD_PAD_SAMPLES + _TINYASR_TRAIL_PAD_SAMPLES)
        self.assertTrue(np.all(padded[:_TINYASR_LEAD_PAD_SAMPLES] == 0.0))
        self.assertTrue(np.all(padded[-_TINYASR_TRAIL_PAD_SAMPLES:] == 0.0))
        core_slice = padded[_TINYASR_LEAD_PAD_SAMPLES : _TINYASR_LEAD_PAD_SAMPLES + 1600]
        self.assertLess(abs(float(np.mean(core_slice))), 1e-4)

        # 2. _normalize_quiet_speech: boosts quiet voice even with a sharp mechanical keystroke spike & DC offset
        rng = np.random.default_rng(7)
        t_axis = np.arange(32000, dtype=np.float32) / 16000.0
        quiet_voice = (0.0113 * np.sin(2.0 * np.pi * 220.0 * t_axis) + rng.normal(0.0, 0.002, 32000)).astype(np.float32)
        quiet_with_spike_dc = quiet_voice.copy() + 0.04
        quiet_with_spike_dc[120:145] = 0.35  # brief keystroke click (< 0.1% of samples)
        normed = _normalize_quiet_speech(quiet_with_spike_dc)
        self.assertLess(abs(float(np.mean(normed))), 0.005)
        self.assertGreater(float(np.sqrt(np.mean(normed * normed))), 0.045)
        self.assertLessEqual(float(np.max(np.abs(normed))), 1.0)
        # Pure silence & pure DC must remain unamplified near zero
        self.assertLess(float(np.max(np.abs(_normalize_quiet_speech(np.zeros((8000,), dtype=np.float32))))), 1e-6)
        self.assertLess(float(np.max(np.abs(_normalize_quiet_speech(np.full((8000,), 0.05, dtype=np.float32))))), 1e-5)

        # 3. _decode_tinyasr_encoder_out & _recognize_tinyasr_chunk:
        #    (a) blank dur=4 before first token must step pos += 1 (not leap over onset at pos=1)
        #    (b) leading <EOU> (eou_idx=12) on empty state must be masked, while trailing <EOU> is stripped
        #    (c) pass-2 first_blank_penalty=2.0 reuses cached encoder_out and advances pos += 1 on flip
        class FakeTinyAsr:
            def __init__(self, frame_table: dict[int, tuple[list[float], int]]):
                self._blank_idx = 0
                self._max_tokens_per_step = 4
                self._vocab = {0: "", 1: " Привет", 2: " мир", 12: "<eou>"}
                self.config = {
                    "eou_idx": 12,
                    "language_slots": {"ru": 0, "en": 1, "uk": 2},
                    "max_audio_samples": 640_000,
                }
                self._frame_table = frame_table
                self.encode_calls = 0

            def _preprocessor(self_inner, wf, wl):
                return wf, wl

            def _encode(self_inner, feats, flens, *, language_id):
                self_inner.encode_calls += 1
                n_frames = len(self_inner._frame_table)
                enc = np.arange(n_frames, dtype=np.float32).reshape(1, n_frames, 1)
                return enc, np.array([n_frames], dtype=np.int64)

            def _create_state(self_inner, *, language_id):
                return {"lang": language_id, "step": 0}

            def _decode(self_inner, token_batches, states, frame):
                pos = int(frame[0, 0])
                entry = self_inner._frame_table[pos]
                vec, dur = entry(token_batches[0]) if callable(entry) else entry
                logits = np.full((1, 13), -5.0, dtype=np.float32)
                for idx, val in vec:
                    logits[0, idx] = val
                next_state = {"lang": states[0]["lang"], "step": states[0]["step"] + 1}
                return logits, [dur], [next_state]

        # (a) Blank dur=4 at pos=0 must not jump over pos=1 speech onset
        asr_onset = FakeTinyAsr(
            {
                0: ([(0, 5.0), (1, -1.0)], 4),  # blank with dur=4
                1: ([(1, 4.0), (0, 0.5)], 1),   # onset token ' Привет'
                2: ([(2, 4.0), (0, 0.5)], 1),   # token ' мир'
                3: ([(0, 5.0)], 1),
            }
        )
        enc_a, lens_a = asr_onset._encode(None, None, language_id=0)
        self.assertEqual(OnnxAsrEngine._decode_tinyasr_encoder_out(asr_onset, enc_a, int(lens_a[0]), 0), "Привет мир")

        # (b) Premature <EOU> on empty state at pos=0 is masked; trailing <EOU> at pos=2 is stripped
        asr_eou = FakeTinyAsr(
            {
                0: ([(12, 8.0), (0, 2.0), (1, -1.0)], 1),  # premature EOU -> masked -> blank
                1: ([(1, 4.0), (0, 0.5)], 1),              # real speech token ' Привет'
                2: ([(12, 8.0), (0, 0.5)], 1),             # trailing EOU -> allowed & stripped
            }
        )
        enc_b, lens_b = asr_eou._encode(None, None, language_id=0)
        self.assertEqual(OnnxAsrEngine._decode_tinyasr_encoder_out(asr_eou, enc_b, int(lens_b[0]), 0), "Привет")

        # (c) Marginal onset (blank=1.0, token1=0.2) -> pass 1 empty (pos=2 stays blank while LSTM state is empty),
        #     pass 2 with first_blank_penalty=2.0 flips pos=1 from blank (dur=4!) to token1, advances pos += 1
        #     (catching token2 at pos=2 once LSTM has token1), and only runs encoder once.
        asr_pen = FakeTinyAsr(
            {
                0: ([(0, 6.0)], 4),
                1: ([(0, 1.0), (1, 0.2)], 4),  # flipped by penalty=2.0 -> blank becomes -1.0 < 0.2; must step +1, not +4!
                2: lambda toks: (([(2, 4.0), (0, 0.5)], 1) if toks else ([(0, 6.0)], 1)),
                3: ([(0, 6.0)], 1),
            }
        )
        eng = OnnxAsrEngine()
        eng._spec = ONNX_ASR_MODELS["tinyasr-en-ru-uk"]
        eng._adapter = types.SimpleNamespace(asr=asr_pen, recognize=lambda *a, **kw: "")
        self.assertTrue(OnnxAsrEngine._supports_tinyasr_direct_decode(eng._adapter))
        txt_pen, lang_pen = eng.transcribe(np.ones((8000,), dtype=np.float32) * 0.05, language="auto", priority_language="ru")
        self.assertEqual(txt_pen, "Привет мир")
        self.assertEqual(lang_pen, "ru")
        self.assertEqual(asr_pen.encode_calls, 1)

        # (d) Chunking respects TinyASR max_audio_samples minus padding budget
        asr_pen.config["max_audio_samples"] = _TINYASR_LEAD_PAD_SAMPLES + _TINYASR_TRAIL_PAD_SAMPLES + 32000
        asr_pen.encode_calls = 0
        long_txt, _ = eng.transcribe(np.ones((70000,), dtype=np.float32) * 0.05, language="ru")
        self.assertGreaterEqual(asr_pen.encode_calls, 2)
        self.assertIn("Привет мир", long_txt)

        # 4. WhisperTranscriber raw-audio fallback when VAD-trimmed audio yields empty ONNX output
        transcriber = WhisperTranscriber()
        seen_lengths: list[int] = []

        class FakeOnnx:
            is_loaded = True

            def transcribe(self_inner, audio_16k, **kw):
                seen_lengths.append(audio_16k.shape[0])
                if audio_16k.shape[0] <= 16000:
                    return "", "ru"
                return "Переделай название папок", "ru"

        transcriber._onnx = FakeOnnx()
        raw_wav = np.sin(np.linspace(0, 60, 40000, dtype=np.float32)) * 0.01
        trimmed_wav = raw_wav[:16000].copy()
        with patch("voicetype.core.speech.extract_speech_audio", return_value=trimmed_wav):
            res = transcriber.transcribe(raw_wav, language="auto", priority_language="ru")
        self.assertEqual(seen_lengths, [16000, 40000])
        self.assertEqual(res.text, "Переделай название папок")
        self.assertEqual(res.language, "ru")

    def test_hf_progress_tqdm_xet_format_dict_and_direct_disk_cache_lookup(self) -> None:
        import logging
        import time as _time
        from huggingface_hub.utils._xet_progress_reporting import (
            XET_BYTES_BAR_FORMAT,
            XET_TRANSFER_BAR_FORMAT,
            XetDownloadProgressReporter,
            _finish_transfer_bar,
            _set_aggregate_rate_postfix,
            _update_transfer_bar,
        )
        from huggingface_hub.utils.tqdm import _create_progress_bar
        from voicetype.core.speech import _find_cached_whisper_dir

        # 1. _SilentProgressTqdm exposes dynamic_ncols, ncols, format_dict, set_postfix_str & works with HF Xet
        events: list[tuple[str, int, str]] = []
        tqdm_cls = _make_hf_progress_tqdm_class(
            "Downloading turbo...",
            lambda stg, pct, det: events.append((stg, pct, det)),
        )
        transfer_bar = _create_progress_bar(
            cls=tqdm_cls,
            log_level=logging.INFO,
            name="huggingface_hub.snapshot_download.transfer",
            desc="Downloading bytes",
            total=0,
            initial=0,
            unit="B",
            unit_scale=True,
            bar_format=XET_TRANSFER_BAR_FORMAT,
        )
        reconstruct_bar = _create_progress_bar(
            cls=tqdm_cls,
            log_level=logging.INFO,
            name="huggingface_hub.snapshot_download",
            desc="Reconstructing (incomplete total...)",
            total=0,
            initial=0,
            unit="B",
            unit_scale=True,
            bar_format=XET_BYTES_BAR_FORMAT,
        )
        self.assertFalse(reconstruct_bar.dynamic_ncols)
        self.assertIn("rate", reconstruct_bar.format_dict)
        reconstruct_bar.total += 10_000_000
        transfer_bar.total += 10_000_000
        reconstruct_bar.refresh()
        _time.sleep(0.01)
        reconstruct_bar.update(3_000_000)
        _update_transfer_bar(transfer_bar, 3_000_000)
        _set_aggregate_rate_postfix(reconstruct_bar)
        _set_aggregate_rate_postfix(transfer_bar)
        self.assertIsNotNone(reconstruct_bar.format_dict["rate"])
        self.assertIn("B/s", str(reconstruct_bar.postfix))
        _finish_transfer_bar(transfer_bar)
        transfer_bar.set_description_str("Download complete")
        reconstruct_bar.set_description("Reconstruction complete")
        reconstruct_bar.close()
        transfer_bar.close()

        with XetDownloadProgressReporter(
            reconstruction_desc="Reconstructing",
            total=5_000_000,
            log_level=logging.INFO,
            name="test.xet",
            tqdm_class=tqdm_cls,
        ) as rep:
            rep.update_progress(
                types.SimpleNamespace(
                    total_bytes=5_000_000,
                    total_bytes_completed=2_500_000,
                    total_bytes_completion_rate=5_000_000.0,
                    total_transfer_bytes_completed=2_000_000,
                    total_transfer_bytes_completion_rate=4_000_000.0,
                )
            )
        self.assertTrue(any(e[1] == 30 for e in events))

        # 2. Fast direct-disk _find_cached_whisper_dir detects HF Hub snapshot without touching HF Hub API
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            repo_dir = td_path / "hub" / "models--Systran--faster-whisper-small"
            snap_dir = repo_dir / "snapshots" / "abc12345"
            snap_dir.mkdir(parents=True)
            (repo_dir / "refs").mkdir(parents=True)
            (repo_dir / "refs" / "main").write_text("abc12345\n", encoding="utf-8")
            # 0-byte placeholder must NOT count as downloaded
            (snap_dir / "model.bin").write_bytes(b"")
            with patch("voicetype.core.speech.huggingface_hub.snapshot_download", side_effect=AssertionError("must not call HF")):
                self.assertIsNone(_find_cached_whisper_dir("small", download_root=td))
                (snap_dir / "model.bin").write_bytes(b"CT2_MODEL_BYTES" * 16)
                found = _find_cached_whisper_dir("small", download_root=td)
            self.assertEqual(found, snap_dir)



class TestAudio(unittest.TestCase):
    def test_resample_to_16k(self) -> None:
        src_rate = 44100
        src = np.sin(np.linspace(0, 100, src_rate, dtype=np.float32))
        out = _resample_to_16k(src, src_rate)
        self.assertEqual(out.dtype, np.float32)
        self.assertEqual(len(out), 16000)

    def test_synthesize_tone_wav_header(self) -> None:
        wav_bytes = _synthesize_tone_wav([(440.0, 0.05)])
        self.assertTrue(wav_bytes.startswith(b"RIFF"))
        self.assertEqual(wav_bytes[8:12], b"WAVE")

    def test_play_cue_never_uses_unsupported_snd_memory_async_combo(self) -> None:
        from voicetype.core.audio import _play_wav_bytes_blocking, synthesize_cue_wav

        wav_bytes = synthesize_cue_wav("start", theme="thock", volume=75)
        self.assertIsNotNone(wav_bytes)
        assert wav_bytes is not None
        recorded_flags: list[int] = []

        class FakeWinsound:
            SND_MEMORY = 4
            SND_ASYNC = 1
            SND_NODEFAULT = 2

            @staticmethod
            def PlaySound(data, flags):
                recorded_flags.append(flags)
                if (flags & FakeWinsound.SND_MEMORY) and (flags & FakeWinsound.SND_ASYNC):
                    raise RuntimeError("Cannot play asynchronously from memory")

        with patch("voicetype.core.audio.winsound", FakeWinsound):
            _play_wav_bytes_blocking(wav_bytes)

        self.assertEqual(len(recorded_flags), 1)
        self.assertTrue(recorded_flags[0] & FakeWinsound.SND_MEMORY)
        self.assertFalse(recorded_flags[0] & FakeWinsound.SND_ASYNC)


class TestTextInput(unittest.TestCase):
    def test_is_valid_target_hwnd(self) -> None:
        self.assertFalse(is_valid_target_hwnd(0, ()))
        self.assertFalse(is_valid_target_hwnd(12345, (12345,)))
        with patch("voicetype.system.text_input.user32.IsWindow", return_value=1):
            with patch("voicetype.system.text_input.get_window_class_name", return_value="Shell_TrayWnd"):
                self.assertFalse(is_valid_target_hwnd(999, ()))
            with patch("voicetype.system.text_input.get_window_class_name", return_value="Chrome_WidgetWin_1"):
                self.assertTrue(is_valid_target_hwnd(999, ()))

    def test_keyboard_layout_hkl_mapping(self) -> None:
        self.assertEqual(hkl_to_whisper_lang(0x04090409), "en")
        self.assertEqual(hkl_to_whisper_lang(0x04190419), "ru")
        self.assertEqual(hkl_to_whisper_lang(0x04220422), "uk")
        self.assertEqual(hkl_to_whisper_lang(0x04070407), "de")
        self.assertEqual(hkl_to_whisper_lang(0x0C0A040A), "es")
        self.assertEqual(hkl_to_whisper_lang(0x040C040C), "fr")
        self.assertEqual(hkl_to_whisper_lang(0x08040804), "zh")
        self.assertEqual(hkl_to_whisper_lang(0x04110411), "ja")
        self.assertEqual(hkl_to_whisper_lang(0x041F041F), "tr")
        self.assertEqual(hkl_to_whisper_lang(0x0C1A0C1A), "sr")
        self.assertEqual(hkl_to_whisper_lang(0x041A041A), "hr")
        self.assertIsNone(hkl_to_whisper_lang(0))
        if sys.platform == "win32":
            cur = get_keyboard_layout_language()
            self.assertTrue(cur is None or isinstance(cur, str))

    def test_clipboard_snapshot_restore_roundtrip(self) -> None:
        marker = "VoiceType тест буфера 12345"
        original = snapshot_clipboard()
        if not set_clipboard_text(marker):
            self.skipTest("Interactive clipboard unavailable in headless session")
        try:
            snap = snapshot_clipboard()
            self.assertEqual(snap, ("text", marker))
            self.assertTrue(set_clipboard_text("temporary overwrite"))
            restore_clipboard_snapshot(snap)
            self.assertEqual(snapshot_clipboard(), ("text", marker))
        finally:
            if original[0] != "other":
                restore_clipboard_snapshot(original)


class TestUI(unittest.TestCase):
    @staticmethod
    def _mouse_event(etype, local_pos: QPointF, global_pos: QPointF, button=Qt.MouseButton.LeftButton):
        return QMouseEvent(etype, local_pos, local_pos, global_pos, button, button, Qt.KeyboardModifier.NoModifier)

    def test_floating_button_close_click_does_not_emit_clicked(self) -> None:
        btn = FloatingMicButton("Правый Ctrl")
        btn.set_state(FloatingMicButton.STATE_IDLE)
        btn._hovered = True

        clicked_count = 0
        hide_count = 0

        def on_click():
            nonlocal clicked_count
            clicked_count += 1

        def on_hide():
            nonlocal hide_count
            hide_count += 1

        btn.clicked.connect(on_click)
        btn.hide_requested.connect(on_hide)

        center = btn._close_button_rect().center()
        gpos = QPointF(btn.mapToGlobal(QPoint(int(center.x()), int(center.y()))))
        btn.mousePressEvent(self._mouse_event(QMouseEvent.Type.MouseButtonPress, center, gpos))
        btn.mouseReleaseEvent(self._mouse_event(QMouseEvent.Type.MouseButtonRelease, center, gpos))

        self.assertEqual(hide_count, 1)
        self.assertEqual(clicked_count, 0)
        btn.close()

    def test_floating_button_body_click_and_drag(self) -> None:
        btn = FloatingMicButton("Правый Ctrl")
        btn.set_state(FloatingMicButton.STATE_IDLE)
        btn.move(200, 200)

        clicked_count = 0
        hide_count = 0
        moved_events: list[tuple[int, int]] = []

        def inc_click():
            nonlocal clicked_count
            clicked_count += 1

        def inc_hide():
            nonlocal hide_count
            hide_count += 1

        btn.clicked.connect(inc_click)
        btn.hide_requested.connect(inc_hide)
        btn.position_changed.connect(lambda x, y: moved_events.append((x, y)))

        body_pt = QPointF(40.0, 26.0)
        g_start = QPointF(240.0, 226.0)
        btn.mousePressEvent(self._mouse_event(QMouseEvent.Type.MouseButtonPress, body_pt, g_start))
        btn.mouseReleaseEvent(self._mouse_event(QMouseEvent.Type.MouseButtonRelease, body_pt, g_start))
        self.assertEqual(clicked_count, 1)
        self.assertEqual(hide_count, 0)

        # Drag > 10px
        g_end = QPointF(260.0, 240.0)
        btn.mousePressEvent(self._mouse_event(QMouseEvent.Type.MouseButtonPress, body_pt, g_start))
        btn.mouseMoveEvent(self._mouse_event(QMouseEvent.Type.MouseMove, body_pt, g_end))
        btn.mouseReleaseEvent(self._mouse_event(QMouseEvent.Type.MouseButtonRelease, body_pt, g_end))
        self.assertEqual(clicked_count, 1)
        self.assertEqual(len(moved_events), 1)
        btn.close()

    def test_floating_button_anim_timer_stops_when_idle_or_hidden(self) -> None:
        btn = FloatingMicButton("Правый Ctrl")
        # Hidden initially -> timer must be inactive (0% idle CPU)
        self.assertFalse(btn._anim_timer.isActive())

        btn.set_state(FloatingMicButton.STATE_IDLE)
        btn.show()
        self.assertFalse(btn._anim_timer.isActive())

        btn.set_state(FloatingMicButton.STATE_RECORDING)
        self.assertTrue(btn._anim_timer.isActive())

        btn.hide()
        self.assertFalse(btn._anim_timer.isActive())
        # Off-screen button must snap back to visible monitor when popped up via show_without_focus
        btn.move(-99999, -99999)
        btn.show_without_focus()
        self.assertTrue(btn.isVisible())
        self.assertGreater(btn.pos().x(), -50000)
        btn.close()
        btn.deleteLater()
        _QT_APP.processEvents()

    def test_settings_dialog_and_tray_instantiate(self) -> None:
        dlg = SettingsDialog(AppConfig(), "large-v3-turbo • GPU")
        dlg.close()
        tray = VoiceTray(
            on_toggle_recording=lambda: None,
            on_open_settings=lambda: None,
            on_toggle_floating=lambda: None,
            on_set_floating_mode=lambda m: None,
            on_toggle_auto_enter=lambda: None,
            on_unload_vram=lambda: None,
            on_check_updates=lambda: None,
            on_replay_history=lambda t: None,
            on_quit=lambda: None,
        )
        tray.set_unload_enabled(False)
        tray.set_unload_enabled(True)
        tray.update_history(["Первая фраза", "Вторая фраза"])
        tray.apply_scale(120)
        dlg.deleteLater()
        tray.hide()
        tray.deleteLater()
        _QT_APP.processEvents()

    def test_settings_font_scaling_and_resize(self) -> None:
        self.assertEqual(clamp_font_scale(50), MIN_FONT_SCALE)
        self.assertEqual(clamp_font_scale(250), MAX_FONT_SCALE)
        self.assertIn("11.3pt", build_dark_style(120))

        dlg = SettingsDialog(AppConfig(ui_font_scale=100, settings_width=640, settings_height=700), "GPU")
        self.assertEqual(dlg._font_scale, 100)
        self.assertEqual(dlg._zoom_reset_btn.text(), "100%")

        dlg.change_font_scale(20)
        self.assertEqual(dlg._font_scale, 120)
        self.assertEqual(dlg._zoom_reset_btn.text(), "120%")

        dlg.set_font_scale(MAX_FONT_SCALE)
        self.assertFalse(dlg._zoom_in_btn.isEnabled())
        self.assertTrue(dlg._zoom_out_btn.isEnabled())

        dlg.set_font_scale(MIN_FONT_SCALE)
        self.assertFalse(dlg._zoom_out_btn.isEnabled())
        self.assertTrue(dlg._zoom_in_btn.isEnabled())

        dlg.close()
        dlg.deleteLater()
        _QT_APP.processEvents()

    def test_custom_color_themes_apply_across_all_ui_components(self) -> None:
        from voicetype.ui.theme import (
            THEME_PRESETS,
            contrast_text,
            detect_matching_preset,
            normalize_hex,
            resolve_theme,
        )

        self.assertEqual(normalize_hex("10b981", "#000000"), "#10B981")
        self.assertEqual(normalize_hex("not-a-color", "#123456"), "#123456")
        self.assertEqual(contrast_text("#FFFFFF"), "#0F172A")
        self.assertEqual(contrast_text("#111420"), "#FFFFFF")

        light_th = resolve_theme("light")
        self.assertTrue(light_th.is_light)
        self.assertEqual(light_th.bg, THEME_PRESETS["light"]["bg"])
        self.assertIn("#F1F5F9", build_dark_style(100, theme=light_th))

        obsidian_th = resolve_theme("obsidian")
        self.assertFalse(obsidian_th.is_light)
        self.assertEqual(obsidian_th.bg, "#09090B")
        graphite_th = resolve_theme("graphite")
        self.assertFalse(graphite_th.is_light)
        self.assertEqual(graphite_th.bg, "#24262B")

        previews: list = []
        dlg = SettingsDialog(AppConfig(), "GPU")
        dlg.theme_preview_changed.connect(previews.append)

        # Switching preset updates all 4 color swatches and emits live preview
        dlg.apply_theme_preset("emerald")
        self.assertEqual(dlg._theme_preset, "emerald")
        self.assertEqual(dlg._theme_colors["accent"], "#10B981")
        self.assertEqual(dlg._theme_combo.currentData(), "emerald")
        self.assertGreaterEqual(len(previews), 1)

        # Setting a custom color automatically switches preset selector to 'custom'
        dlg.set_custom_color("accent", "#ff55aa")
        self.assertEqual(dlg._theme_colors["accent"], "#FF55AA")
        self.assertEqual(dlg._theme_preset, "custom")
        self.assertEqual(dlg._theme_combo.currentData(), "custom")
        self.assertIn("#FF55AA", dlg.styleSheet())

        # Applying theme to FloatingMicButton, ModelProgressWindow, and VoiceTray works cleanly
        custom_th = previews[-1]
        self.assertEqual(detect_matching_preset(custom_th.accent, custom_th.bg, custom_th.text, custom_th.recording), "custom")

        pill = FloatingMicButton("Right Ctrl", theme=custom_th)
        pill.apply_theme(light_th)
        self.assertEqual(pill._theme.bg, light_th.bg)
        pill.close()
        pill.deleteLater()

        prog = ModelProgressWindow(scale_pct=100, theme=custom_th)
        prog.apply_theme(light_th)
        self.assertIn(light_th.surface, prog._card.styleSheet())
        prog.close()
        prog.deleteLater()

        tray = VoiceTray(
            on_toggle_recording=lambda: None,
            on_open_settings=lambda: None,
            on_toggle_floating=lambda: None,
            on_set_floating_mode=lambda m: None,
            on_toggle_auto_enter=lambda: None,
            on_unload_vram=lambda: None,
            on_check_updates=lambda: None,
            on_replay_history=lambda txt: None,
            on_quit=lambda: None,
            theme=custom_th,
        )
        tray.apply_theme(light_th)
        self.assertIn(light_th.surface, tray.context_menu().styleSheet())
        self.assertIn(light_th.accent, tray.context_menu().styleSheet())
        tray.hide()
        tray.deleteLater()

        # HistoryDialog also updates its theme live
        from voicetype.core.history import DictationHistoryStore
        from voicetype.ui.history_dialog import HistoryDialog
        with tempfile.TemporaryDirectory() as td_h:
            hstore = DictationHistoryStore(Path(td_h) / "h.json")
            hd = HistoryDialog(hstore, theme=custom_th)
            hd.apply_theme(light_th)
            self.assertIn(light_th.bg, hd.styleSheet())
            hd.close()
            hd.deleteLater()

        # Reset restores default midnight preset
        dlg._reset_theme_colors()
        self.assertEqual(dlg._theme_preset, "midnight")
        self.assertEqual(dlg._theme_colors["accent"], "#6366F1")

        # Dedicated Recording Color: Red / Black / White / custom / Match settings theme
        rec_previews: list = []
        dlg.recording_preview_changed.connect(rec_previews.append)

        # Follow settings theme mode automatically tracks the active theme's accent
        dlg.set_recording_follow_theme(True)
        self.assertTrue(dlg._recording_follow_theme)
        self.assertEqual(dlg._theme.recording, dlg._theme.accent)
        self.assertGreaterEqual(len(rec_previews), 1)
        dlg.apply_theme_preset("emerald")
        self.assertEqual(dlg._theme.recording, "#10B981")

        # Explicit Black & White recording colors turn off follow_theme and survive theme changes
        dlg.set_recording_color("#111114")
        self.assertFalse(dlg._recording_follow_theme)
        self.assertEqual(dlg._theme.recording, "#111114")
        dlg.apply_theme_preset("obsidian")
        self.assertEqual(dlg._theme.recording, "#111114")

        dlg.set_recording_color("#FFFFFF")
        self.assertEqual(dlg._theme.recording, "#FFFFFF")
        # Contrast-safe rendering for Black on Obsidian & White on Light + recording preview mode
        pill2 = FloatingMicButton("Right Ctrl", theme=resolve_theme("obsidian", recording="#111114"))
        pill2.set_recording_preview(True)
        pill2._tick_animation()
        self.assertFalse(pill2.grab().isNull())
        pill2.apply_theme(resolve_theme("light", recording="#FFFFFF"))
        self.assertFalse(pill2.grab().isNull())
        pill2.set_recording_preview(False)
        self.assertEqual(pill2._state, FloatingMicButton.STATE_IDLE)
        pill2.close()
        pill2.deleteLater()

        dlg.close()
        dlg.deleteLater()
        _QT_APP.processEvents()

    def test_model_progress_window_and_hf_tqdm_hook(self) -> None:
        events: list[tuple[str, int, str]] = []
        tqdm_cls = _make_hf_progress_tqdm_class(
            "Downloading small...",
            lambda stg, pct, det: events.append((stg, pct, det)),
        )
        # Ensure iterable usage (huggingface_hub thread_map) still works cleanly
        self.assertEqual(list(tqdm_cls([1, 2, 3], desc="Fetching 3 files")), [1, 2, 3])
        # Simulate huggingface_hub _AggregatedTqdm dynamic total=0 -> total+=size
        bar = tqdm_cls(total=0, initial=0, unit="B", desc="Reconstructing (incomplete total...)")
        bar.total += 100 * 1024 * 1024
        bar.refresh()
        bar.update(25 * 1024 * 1024)
        bar.update(50 * 1024 * 1024)
        bar.close()
        pcts = [e[1] for e in events]
        self.assertIn(25, pcts)
        self.assertIn(75, pcts)
        self.assertTrue(any("/" in e[2] for e in events))

        win = ModelProgressWindow(scale_pct=110)
        win.begin_load("Downloading small...", 0, "")
        win.update_progress("Downloading small...", 64, "320.0 MB / 500.0 MB")
        self.assertEqual(win._bar.value(), 64)
        self.assertEqual(win._pct_lbl.text(), "64%")
        self.assertEqual(win._detail_lbl.text(), "320.0 MB / 500.0 MB")
        retried = {"count": 0}
        win.retry_requested.connect(lambda: retried.__setitem__("count", retried["count"] + 1))
        win.show_error("Network timeout")
        self.assertFalse(win._retry_btn.isHidden())
        win._retry_btn.click()
        self.assertEqual(retried["count"], 1)
        win.begin_load("Downloading small...", 0, "")
        self.assertTrue(win._retry_btn.isHidden())
        win.finish_and_close(delay_ms=100)
        self.assertEqual(win._bar.value(), 100)
        win.hide_immediately()
        win.close()
        win.deleteLater()

        btn = FloatingMicButton("Right Ctrl")
        btn.set_state(FloatingMicButton.STATE_LOADING, "Loading 64%")
        btn.set_load_progress(64, "Downloading 64%")
        self.assertEqual(btn._load_progress, 64)
        btn.set_state(FloatingMicButton.STATE_IDLE)
        self.assertIsNone(btn._load_progress)
        btn.close()
        btn.deleteLater()
        _QT_APP.processEvents()

    def test_settings_model_combo_downloaded_badges_and_live_refresh(self) -> None:
        from PySide6.QtCore import QRect
        from PySide6.QtGui import QPainter, QPixmap
        from PySide6.QtWidgets import QMessageBox, QStyleOptionViewItem
        from voicetype.ui.icons import make_line_icon
        from voicetype.ui.settings_dialog import (
            _MODEL_ROLE_DL_PCT,
            _MODEL_ROLE_DOWNLOADED,
            _MODEL_ROLE_DOWNLOADING,
        )

        self.assertFalse(make_line_icon("check_circle", "#34D399", 16).isNull())

        disk_state: dict[str, tuple[bool, int]] = {
            "tinyasr-en-ru-uk": (True, 48_339_353),
            "large-v3-turbo-int8": (True, 807_000_000),
        }

        def fake_status(model_key: str) -> tuple[bool, int]:
            return disk_state.get(model_key, (False, 0))

        def fake_delete(model_key: str) -> bool:
            disk_state.pop(model_key, None)
            return True

        prev_lang = get_language()
        set_language("ru")
        try:
            with patch("voicetype.ui.settings_dialog.get_model_download_status", side_effect=fake_status):
                with patch("voicetype.ui.settings_dialog.delete_single_model", side_effect=fake_delete):
                    dlg = SettingsDialog(
                        AppConfig(ui_language="ru", model_size="tinyasr-en-ru-uk"),
                        "tinyasr-en-ru-uk • ONNX (INT4)",
                    )
                    total = dlg._model_combo.count()
                    self.assertGreaterEqual(total, 10)
                    self.assertEqual(
                        dlg._model_row._sub_lbl.text(),
                        t("model_downloaded_summary", n=2, total=total),
                    )

                    # Every item has an icon, accurate downloaded role, tooltip, and [tag] only when downloaded
                    dl_tag = f"[{t('model_tag_downloaded')}]"
                    for i in range(total):
                        key = dlg._model_combo.itemData(i)
                        self.assertTrue(bool(key))
                        self.assertFalse(dlg._model_combo.itemIcon(i).isNull())
                        self.assertTrue(bool(dlg._model_combo.itemData(i, Qt.ItemDataRole.ToolTipRole)))
                        is_dl = key in disk_state
                        self.assertEqual(bool(dlg._model_combo.itemData(i, _MODEL_ROLE_DOWNLOADED)), is_dl)
                        if is_dl:
                            self.assertIn(dl_tag, dlg._model_combo.itemText(i))
                        else:
                            self.assertNotIn(dl_tag, dlg._model_combo.itemText(i))

                    # Selected downloaded model shows green ✓ pill; not-downloaded model shows ↓ pill + Download btn
                    self.assertIn("✓", dlg._model_status_lbl.text())
                    self.assertFalse(dlg._model_del_btn.isHidden())
                    self.assertTrue(dlg._model_dl_btn.isHidden())

                    dlg._select_combo_data(dlg._model_combo, "parakeet-tdt-0.6b-v3")
                    self.assertIn("↓", dlg._model_status_lbl.text())
                    self.assertFalse(dlg._model_dl_btn.isHidden())
                    self.assertTrue(dlg._model_del_btn.isHidden())

                    # Delegate renders both downloaded and not-downloaded items cleanly without errors
                    pix = QPixmap(700, 40)
                    painter = QPainter(pix)
                    try:
                        for row_idx in (0, dlg._find_model_combo_index("parakeet-tdt-0.6b-v3")):
                            opt = QStyleOptionViewItem()
                            opt.rect = QRect(0, 0, 676, 33)
                            opt.font = dlg._model_combo.font()
                            dlg._model_combo.itemDelegate().paint(
                                painter, opt, dlg._model_combo.model().index(row_idx, 0)
                            )
                    finally:
                        painter.end()

                    # Live download progress + switching away/back + theme switch mid-download + indeterminate (-1)
                    p_idx = dlg._find_model_combo_index("parakeet-tdt-0.6b-v3")
                    dlg._downloading_model = "parakeet-tdt-0.6b-v3"
                    dlg._on_model_dl_progress("parakeet-tdt-0.6b-v3", "dl", 42, "100 MB / 240 MB")
                    self.assertTrue(bool(dlg._model_combo.itemData(p_idx, _MODEL_ROLE_DOWNLOADING)))
                    self.assertEqual(dlg._model_combo.itemData(p_idx, _MODEL_ROLE_DL_PCT), 42)
                    self.assertIn("42%", dlg._model_status_lbl.text())

                    # Switch to downloaded model -> Parakeet keeps updating in background in combo item
                    dlg._select_combo_data(dlg._model_combo, "tinyasr-en-ru-uk")
                    self.assertIn("✓", dlg._model_status_lbl.text())
                    dlg._on_model_dl_progress("parakeet-tdt-0.6b-v3", "dl", 65, "156 MB / 240 MB")
                    self.assertEqual(dlg._model_combo.itemData(p_idx, _MODEL_ROLE_DL_PCT), 65)

                    # Switch BACK to Parakeet -> restores downloading text/CSS/bar (NOT stale TinyASR ✓ pill!)
                    dlg._select_combo_data(dlg._model_combo, "parakeet-tdt-0.6b-v3")
                    self.assertIn("65%", dlg._model_status_lbl.text())
                    self.assertIn("156 MB / 240 MB", dlg._model_status_lbl.text())
                    self.assertNotIn("✓", dlg._model_status_lbl.text())
                    self.assertEqual(dlg._model_dl_bar.value(), 65)

                    # Theme change mid-download updates accent color on status label
                    dlg.apply_theme_preset("emerald")
                    self.assertIn("#10B981", dlg._model_status_lbl.styleSheet())

                    # Indeterminate (-1) progress survives switching away and back
                    dlg._on_model_dl_progress("parakeet-tdt-0.6b-v3", "dl", -1, "")
                    dlg._select_combo_data(dlg._model_combo, "tinyasr-en-ru-uk")
                    dlg._select_combo_data(dlg._model_combo, "parakeet-tdt-0.6b-v3")
                    self.assertEqual(dlg._model_dl_bar.minimum(), 0)
                    self.assertEqual(dlg._model_dl_bar.maximum(), 0)

                    # Download completion updates combo item, summary count (2 -> 3), and status pill immediately
                    disk_state["parakeet-tdt-0.6b-v3"] = (True, 660_000_000)
                    dlg._on_model_dl_done("parakeet-tdt-0.6b-v3")
                    self.assertTrue(bool(dlg._model_combo.itemData(p_idx, _MODEL_ROLE_DOWNLOADED)))
                    self.assertFalse(bool(dlg._model_combo.itemData(p_idx, _MODEL_ROLE_DOWNLOADING)))
                    self.assertIn(dl_tag, dlg._model_combo.itemText(p_idx))
                    self.assertEqual(
                        dlg._model_row._sub_lbl.text(),
                        t("model_downloaded_summary", n=3, total=total),
                    )
                    self.assertIn("✓", dlg._model_status_lbl.text())

                    # Deleting a downloaded model immediately clears badge, decrements summary (3 -> 2), shows Download btn
                    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
                        dlg._on_delete_model_clicked()
                    self.assertFalse(bool(dlg._model_combo.itemData(p_idx, _MODEL_ROLE_DOWNLOADED)))
                    self.assertNotIn(dl_tag, dlg._model_combo.itemText(p_idx))
                    self.assertEqual(
                        dlg._model_row._sub_lbl.text(),
                        t("model_downloaded_summary", n=2, total=total),
                    )
                    self.assertFalse(dlg._model_dl_btn.isHidden())

                    # Error state clears downloading flag & surfaces error text
                    dlg._downloading_model = "parakeet-tdt-0.6b-v3"
                    dlg._on_model_dl_error("parakeet-tdt-0.6b-v3", "Simulated TLS error")
                    self.assertIsNone(dlg._downloading_model)
                    self.assertIn("Simulated TLS error", dlg._model_status_lbl.text())

                    # High font scale (140%) keeps delegate sizeHint width aligned with popup minimumWidth
                    dlg.set_font_scale(140)
                    sh = dlg._model_combo.itemDelegate().sizeHint(
                        QStyleOptionViewItem(), dlg._model_combo.model().index(0, 0)
                    )
                    self.assertEqual(sh.width(), dlg._model_combo.view().minimumWidth())

                    # Switching theme to light & UI language to English refreshes combo cleanly
                    dlg.apply_theme_preset("light")
                    dlg._select_combo_data(dlg._ui_lang_combo, "en")
                    en_total = dlg._model_combo.count()
                    self.assertEqual(
                        dlg._model_row._sub_lbl.text(),
                        t("model_downloaded_summary", n=1, total=en_total),
                    )

                    dlg.close()
                    dlg.deleteLater()
                    _QT_APP.processEvents()
        finally:
            set_language(prev_lang)

    def test_floating_button_hud_customization_sizing_and_rendering(self) -> None:
        from voicetype.ui.floating_button import HUD_ANIMATIONS, HUD_SHAPES, HUD_SIZES
        from voicetype.ui.theme import resolve_theme

        self.assertIn("none", HUD_ANIMATIONS)
        self.assertEqual(HUD_SIZES, ("compact", "medium", "wide"))
        self.assertEqual(HUD_SHAPES, ("pill", "rounded", "bar"))

        prev_lang = get_language()
        set_language("ru")
        try:
            btn = FloatingMicButton("Правый Ctrl", theme=resolve_theme("midnight"))
            std_w, std_h = btn.width(), btn.height()
            self.assertEqual((std_w, std_h), (214, 54))

            # No Mic reclaims left badge space cleanly
            btn.apply_hud_options({"hud_show_mic": False})
            self.assertLess(btn.width(), std_w)

            # Wave-Only Compact shrinks tightly (~128x38)
            btn.apply_hud_options(
                {
                    "hud_show_mic": False,
                    "hud_show_text": False,
                    "hud_show_hotkey": False,
                    "hud_size": "compact",
                    "hud_shape": "pill",
                    "hud_animation": "wave",
                }
            )
            self.assertLessEqual(btn.width(), 140)
            self.assertLessEqual(btn.height(), 42)
            cr = btn._close_button_rect()
            self.assertGreaterEqual(cr.left(), 0.0)
            self.assertLessEqual(cr.right(), float(btn.width()))

            # Minimal dot (no mic, no text, anim="none") stays ultra-compact & centers close rect on hover
            btn.apply_hud_options({"hud_animation": "none"})
            self.assertLess(btn.width(), 80)
            cr_min = btn._close_button_rect()
            self.assertGreaterEqual(cr_min.left(), 0.0)
            self.assertLessEqual(cr_min.right(), float(btn.width()))
            self.assertAlmostEqual(cr_min.center().x(), btn.width() / 2.0, delta=1.0)

            # anim="none" + text expands width to fit localized recording status cleanly alongside pulse dot
            btn.apply_hud_options({"hud_show_mic": True, "hud_show_text": True, "hud_show_timer": True, "hud_size": "medium", "hud_animation": "none"})
            self.assertGreaterEqual(btn.width(), 240)

            # Size progression: compact < medium < wide
            widths = []
            for sz in ("compact", "medium", "wide"):
                btn.apply_hud_options(
                    {
                        "hud_show_mic": True,
                        "hud_show_text": True,
                        "hud_show_hotkey": True,
                        "hud_show_timer": False,
                        "hud_show_lang": False,
                        "hud_size": sz,
                        "hud_shape": "pill",
                        "hud_animation": "dot_scope",
                    }
                )
                widths.append(btn.width())
            self.assertLess(widths[0], widths[1])
            self.assertLess(widths[1], widths[2])

            # Timer & language badge expand width cleanly; active language normalization works
            base_w = btn.width()
            btn.set_active_language("ru")
            self.assertEqual(btn._display_lang_code(), "RU")
            btn.set_active_language("ru_en")
            self.assertEqual(btn._display_lang_code(), "RU/EN")
            btn.set_active_language("auto_all")
            self.assertEqual(btn._display_lang_code(), "AUTO")
            btn.set_active_language("en")
            self.assertEqual(btn._display_lang_code(), "EN")

            btn.apply_hud_options({"hud_show_timer": True, "hud_show_lang": True, "hud_shape": "rounded"})
            self.assertGreater(btn.width(), base_w)

            # Thin edge bar shape stays ultra-slim across all 3 sizes and keeps close rect strictly inside inner bar
            for sz in ("compact", "medium", "wide"):
                btn.apply_hud_options({"hud_shape": "bar", "hud_size": sz})
                self.assertLessEqual(btn.height(), 20)
                self.assertGreaterEqual(btn.width(), 130)
                cr_bar = btn._close_button_rect()
                self.assertGreaterEqual(cr_bar.top(), 2.0)
                self.assertLessEqual(cr_bar.bottom(), float(btn.height()) - 2.0)

            # Opacity clamping & spring appear_t multiplication
            btn.apply_hud_options({"hud_shape": "pill", "hud_opacity": 15})
            self.assertEqual(btn._hud_opacity, 40)
            btn.apply_hud_options({"hud_opacity": 250})
            self.assertEqual(btn._hud_opacity, 100)
            btn.apply_hud_options({"hud_opacity": 60})
            self.assertEqual(btn._hud_opacity, 60)
            btn._appear_t = 0.5
            self.assertAlmostEqual(btn._effective_opacity(), 0.30, places=3)
            btn._appear_t = 1.0
            self.assertAlmostEqual(btn._effective_opacity(), 0.60, places=3)

            # Render sweep across presets, animations, glow=False, hotkey=False, states & Dark/Light/Stealth themes
            themes = [
                resolve_theme("midnight"),
                resolve_theme("light"),
                resolve_theme("obsidian", recording="#111114"),
                resolve_theme("light", recording="#FFFFFF"),
            ]
            combos = [
                {"hud_show_mic": True, "hud_show_text": True, "hud_show_hotkey": False, "hud_glow": False, "hud_shape": "pill", "hud_size": "medium", "hud_animation": "dot_scope", "hud_show_timer": False, "hud_show_lang": False},
                {"hud_show_mic": False, "hud_show_text": True, "hud_show_hotkey": True, "hud_glow": True, "hud_shape": "pill", "hud_size": "medium", "hud_animation": "wave", "hud_show_timer": False, "hud_show_lang": False},
                {"hud_show_mic": False, "hud_show_text": False, "hud_show_hotkey": False, "hud_glow": True, "hud_shape": "pill", "hud_size": "compact", "hud_animation": "wave", "hud_show_timer": False, "hud_show_lang": False},
                {"hud_show_mic": False, "hud_show_text": False, "hud_show_hotkey": False, "hud_glow": False, "hud_shape": "bar", "hud_size": "wide", "hud_animation": "bars", "hud_show_timer": False, "hud_show_lang": False},
                {"hud_show_mic": True, "hud_show_text": True, "hud_show_hotkey": True, "hud_glow": True, "hud_shape": "rounded", "hud_size": "wide", "hud_animation": "none", "hud_show_timer": True, "hud_show_lang": True},
            ]
            for th in themes:
                btn.apply_theme(th)
                for opts in combos:
                    btn.apply_hud_options(opts)
                    for st in (
                        FloatingMicButton.STATE_IDLE,
                        FloatingMicButton.STATE_RECORDING,
                        FloatingMicButton.STATE_TRANSCRIBING,
                        FloatingMicButton.STATE_LOADING,
                        FloatingMicButton.STATE_DONE,
                        FloatingMicButton.STATE_ERROR,
                    ):
                        if st == FloatingMicButton.STATE_RECORDING:
                            btn.set_recording_preview(True)
                            btn._tick_animation()
                        else:
                            btn.set_recording_preview(False)
                            btn.set_state(st)
                        btn._hovered = (st == FloatingMicButton.STATE_IDLE)
                        pix = btn.grab()
                        self.assertFalse(pix.isNull())
                        dpr = max(1.0, float(pix.devicePixelRatio()))
                        self.assertAlmostEqual(pix.width() / dpr, float(btn.width()), delta=1.5)
                        self.assertAlmostEqual(pix.height() / dpr, float(btn.height()), delta=1.5)

            btn.close()
            btn.deleteLater()
            _QT_APP.processEvents()
        finally:
            set_language(prev_lang)

    def test_settings_dialog_hud_controls_presets_live_preview_and_save(self) -> None:
        from voicetype.ui.settings_dialog import HUD_PRESETS, HUD_PRESET_ORDER

        expected_hud_keys = {
            "hud_show_mic",
            "hud_show_text",
            "hud_show_hotkey",
            "hud_show_timer",
            "hud_show_lang",
            "hud_glow",
            "hud_show_border",
            "hud_size",
            "hud_shape",
            "hud_opacity",
            "hud_animation",
            "hud_position",
        }
        prev_lang = get_language()
        set_language("en")
        try:
            with tempfile.TemporaryDirectory() as td:
                cfg_path = Path(td) / "config.json"
                dlg = SettingsDialog(AppConfig(ui_language="en", model_size="parakeet-tdt-0.6b-v3"), "GPU")
                emitted: list[dict] = []
                dlg.hud_preview_changed.connect(emitted.append)
                self.assertEqual(len(emitted), 0)

                # All 5 quick presets emit hud_preview_changed ONCE with all 12 keys & sync checked chip
                for pkey in HUD_PRESET_ORDER:
                    before = len(emitted)
                    dlg._hud_preset_btns[pkey].click()
                    self.assertEqual(len(emitted), before + 1)
                    payload = emitted[-1]
                    self.assertEqual(set(payload.keys()), expected_hud_keys)
                    for k, expected_v in HUD_PRESETS[pkey].items():
                        self.assertEqual(payload[k], expected_v, f"Preset {pkey} mismatch for {k}")
                    for k_btn, chip in dlg._hud_preset_btns.items():
                        self.assertEqual(chip.isChecked(), k_btn == pkey)

                # Clicking an already-active preset chip keeps it checked (never unchecks to blank)
                dlg._hud_preset_btns["pro_hud"].click()
                self.assertTrue(dlg._hud_preset_btns["pro_hud"].isChecked())

                # Reset to Standard first so EVERY one of the 11 individual HUD controls changes state
                dlg.apply_hud_preset("standard")
                before = len(emitted)
                dlg._hud_show_mic_cb.setChecked(False)
                dlg._hud_show_text_cb.setChecked(False)
                dlg._hud_show_hotkey_cb.setChecked(False)
                dlg._hud_show_timer_cb.setChecked(True)
                dlg._hud_show_lang_cb.setChecked(True)
                dlg._hud_glow_cb.setChecked(False)
                dlg._select_combo_data(dlg._hud_size_combo, "compact")
                dlg._select_combo_data(dlg._hud_shape_combo, "rounded")
                dlg._select_combo_data(dlg._hud_anim_combo, "none")
                dlg._select_combo_data(dlg._hud_pos_combo, "top")
                dlg._hud_opacity_ctrl.setValue(65)
                self.assertEqual(len(emitted) - before, 11)
                self.assertFalse(any(chip.isChecked() for chip in dlg._hud_preset_btns.values()))

                # Search finds HUD preset strip and individual HUD toggles
                dlg._search_edit.setText("pro hud")
                self.assertEqual(dlg._nav.currentRow(), 1)
                self.assertFalse(dlg._hud_presets_wrap.isHidden())
                dlg._search_edit.setText("opacity")
                self.assertEqual(dlg._nav.currentRow(), 1)
                dlg._search_edit.clear()

                # Saving persists all 9 HUD fields + animation/position + model_size, and reopen restores them
                saved_cfgs: list[AppConfig] = []
                dlg.config_saved.connect(saved_cfgs.append)
                dlg._on_save()
                self.assertEqual(len(saved_cfgs), 1)
                scfg = saved_cfgs[0]
                self.assertEqual(scfg.model_size, "parakeet-tdt-0.6b-v3")
                self.assertFalse(scfg.hud_show_mic)
                self.assertFalse(scfg.hud_show_text)
                self.assertFalse(scfg.hud_show_hotkey)
                self.assertTrue(scfg.hud_show_timer)
                self.assertTrue(scfg.hud_show_lang)
                self.assertFalse(scfg.hud_glow)
                self.assertEqual(scfg.hud_size, "compact")
                self.assertEqual(scfg.hud_shape, "rounded")
                self.assertEqual(scfg.hud_opacity, 65)
                self.assertEqual(scfg.hud_animation, "none")
                self.assertEqual(scfg.hud_position, "top")

                scfg.save(cfg_path)
                reloaded = AppConfig.load(cfg_path)
                dlg2 = SettingsDialog(reloaded, "GPU")
                self.assertEqual(dlg2.current_hud_options(), reloaded.hud_options_dict())
                self.assertEqual(dlg2._model_combo.currentData(), "parakeet-tdt-0.6b-v3")

                dlg.close()
                dlg.deleteLater()
                dlg2.close()
                dlg2.deleteLater()
                _QT_APP.processEvents()
        finally:
            set_language(prev_lang)

    def test_last_model_persistence_across_settings_and_voice_controller_startup(self) -> None:
        from PySide6.QtCore import QTimer
        from voicetype.app import VoiceController

        prev_lang = get_language()
        prev_sheet = _QT_APP.styleSheet()
        try:
            with tempfile.TemporaryDirectory() as td:
                td_path = Path(td)
                cfg_path = td_path / "config.json"
                hist_path = td_path / "history.json"

                # 1. SettingsDialog preserves language-specific & custom models under ui_language="auto"
                #    and across speech/priority language switches, downloads, and empty-combo edge cases
                for sys_lang in ("ru", "en"):
                    with patch("voicetype.i18n.detect_system_language", return_value=sys_lang):
                        set_language("auto")
                        dlg = SettingsDialog(
                            AppConfig(
                                ui_language="auto",
                                language="keyboard",
                                priority_language="ru",
                                model_size="tinyasr-en-ru-uk",
                            ),
                            "tinyasr-en-ru-uk • ONNX",
                        )
                        self.assertEqual(dlg._model_combo.currentData(), "tinyasr-en-ru-uk")
                        # Switching speech language or priority language must NOT reset selected model
                        dlg._select_combo_data(dlg._lang_combo, "auto")
                        self.assertEqual(dlg._model_combo.currentData(), "tinyasr-en-ru-uk")
                        dlg._select_combo_data(dlg._prio_lang_combo, "de")
                        self.assertEqual(dlg._model_combo.currentData(), "tinyasr-en-ru-uk")
                        dlg._select_combo_data(dlg._lang_combo, "en")
                        self.assertEqual(dlg._model_combo.currentData(), "tinyasr-en-ru-uk")

                        # Empty-combo guard: _on_save() must never write None or "" to model_size
                        dlg._model_combo.clear()
                        saved: list[AppConfig] = []
                        dlg.config_saved.connect(saved.append)
                        dlg._on_save()
                        self.assertEqual(saved[-1].model_size, "tinyasr-en-ru-uk")
                        dlg.close()
                        dlg.deleteLater()

                # Custom/non-catalog model_size survives open -> save -> reopen
                set_language("en")
                custom_dlg = SettingsDialog(AppConfig(ui_language="en", model_size="my-custom-ct2-model"), "GPU")
                self.assertEqual(custom_dlg._model_combo.currentData(), "my-custom-ct2-model")
                saved_custom: list[AppConfig] = []
                custom_dlg.config_saved.connect(saved_custom.append)
                custom_dlg._on_save()
                self.assertEqual(saved_custom[-1].model_size, "my-custom-ct2-model")
                custom_dlg.close()
                custom_dlg.deleteLater()

                # Download completion followed by Save persists newly selected downloaded model
                set_language("ru")
                with patch("voicetype.ui.settings_dialog.get_model_download_status", return_value=(True, 240_000_000)):
                    dl_dlg = SettingsDialog(AppConfig(ui_language="ru", model_size="tinyasr-en-ru-uk"), "ONNX")
                    dl_dlg._select_combo_data(dl_dlg._model_combo, "gigaam-v4-e2e-rnnt")
                    dl_dlg._downloading_model = "gigaam-v4-e2e-rnnt"
                    dl_dlg._on_model_dl_done("gigaam-v4-e2e-rnnt")
                    saved_dl: list[AppConfig] = []
                    dl_dlg.config_saved.connect(saved_dl.append)
                    dl_dlg._on_save()
                    self.assertEqual(saved_dl[-1].model_size, "gigaam-v4-e2e-rnnt")
                    dl_dlg.close()
                    dl_dlg.deleteLater()

                # 2. VoiceController startup loads last chosen model & HUD options from config.json,
                #    handles live HUD preview + Cancel revert, guards empty model, and saves new model atomically
                initial_cfg = AppConfig(
                    model_size="tinyasr-en-ru-uk",
                    ui_language="ru",
                    floating_mode="hidden",
                    hud_shape="rounded",
                    hud_size="wide",
                    hud_show_timer=True,
                    hud_show_lang=True,
                    hud_opacity=80,
                )
                initial_cfg.save(cfg_path)

                orig_load = AppConfig.load.__func__
                orig_save = AppConfig.save
                load_calls: list[str] = []

                def fake_load_async(ctrl_self, **_kw):
                    load_calls.append(ctrl_self._config.model_size)

                ctrl = None
                try:
                    with (
                        patch.object(AppConfig, "load", classmethod(lambda cls, path=cfg_path: orig_load(cls, path))),
                        patch.object(AppConfig, "save", lambda self_cfg, path=cfg_path: orig_save(self_cfg, path)),
                        patch("voicetype.app.CONFIG_PATH", cfg_path),
                        patch("voicetype.app.HISTORY_PATH", hist_path),
                        patch("voicetype.app.AudioRecorder.warm_up", return_value=None),
                        patch("voicetype.app.GlobalHotkeyManager.start", return_value=None),
                        patch("voicetype.app.VoiceTray.show", return_value=None),
                        patch("voicetype.app.set_autostart", return_value=None),
                        patch.object(QTimer, "singleShot", staticmethod(lambda *_a, **_kw: None)),
                        patch.object(VoiceController, "_load_model_async", fake_load_async),
                    ):
                        ctrl = VoiceController(_QT_APP)
                        ctrl._state = "idle"

                        # Startup restored saved model_size and all HUD options into FloatingMicButton
                        self.assertEqual(ctrl._config.model_size, "tinyasr-en-ru-uk")
                        self.assertEqual(load_calls, ["tinyasr-en-ru-uk"])
                        self.assertEqual(ctrl._floating._hud_shape, "rounded")
                        self.assertEqual(ctrl._floating._hud_size, "wide")
                        self.assertTrue(ctrl._floating._hud_show_timer)
                        self.assertTrue(ctrl._floating._hud_show_lang)
                        self.assertEqual(ctrl._floating._hud_opacity, 80)

                        # Live HUD preview updates FloatingMicButton temporarily; Cancel reverts cleanly
                        ctrl._on_hud_preview_changed(
                            {
                                "hud_shape": "bar",
                                "hud_size": "compact",
                                "hud_opacity": 55,
                                "hud_show_mic": False,
                                "hud_show_text": False,
                                "hud_show_hotkey": False,
                                "hud_show_timer": False,
                                "hud_show_lang": False,
                                "hud_glow": False,
                                "hud_animation": "wave",
                                "hud_position": "top",
                            }
                        )
                        self.assertEqual(ctrl._floating._hud_shape, "bar")
                        self.assertEqual(ctrl._floating._hud_opacity, 55)
                        self.assertTrue(ctrl._floating._recording_preview_active)

                        ctrl._on_settings_closed()
                        self.assertEqual(ctrl._floating._hud_shape, "rounded")
                        self.assertEqual(ctrl._floating._hud_opacity, 80)
                        self.assertFalse(ctrl._floating._recording_preview_active)

                        # Empty model_size guard in _apply_new_config cannot overwrite saved model
                        bad_cfg = AppConfig(model_size="tinyasr-en-ru-uk")
                        bad_cfg.model_size = ""
                        ctrl._apply_new_config(bad_cfg)
                        self.assertEqual(ctrl._config.model_size, "tinyasr-en-ru-uk")

                        # Saving a new model persists immediately so next startup selects it
                        next_cfg = AppConfig(
                            model_size="gigaam-v4-e2e-rnnt",
                            ui_language="ru",
                            floating_mode="hidden",
                            hud_shape="bar",
                            hud_opacity=70,
                        )
                        ctrl._apply_new_config(next_cfg)
                        self.assertEqual(ctrl._config.model_size, "gigaam-v4-e2e-rnnt")
                        self.assertEqual(load_calls[-1], "gigaam-v4-e2e-rnnt")

                        # Simulated app restart: fresh AppConfig.load() gets last chosen model & HUD settings
                        restarted = orig_load(AppConfig, cfg_path)
                        self.assertEqual(restarted.model_size, "gigaam-v4-e2e-rnnt")
                        self.assertEqual(restarted.hud_shape, "bar")
                        self.assertEqual(restarted.hud_opacity, 70)
                finally:
                    if ctrl is not None:
                        ctrl._fg_timer.stop()
                        ctrl._idle_timer.stop()
                        ctrl._preview_pill_timer.stop()
                        ctrl._hotkeys.stop()
                        ctrl._recorder.close()
                        ctrl._progress_win.close()
                        ctrl._progress_win.deleteLater()
                        ctrl._tray.hide()
                        ctrl._tray.deleteLater()
                        ctrl._floating.close()
                        ctrl._floating.deleteLater()
                    _QT_APP.processEvents()
        finally:
            _QT_APP.setStyleSheet(prev_sheet)
            set_language(prev_lang)



class TestUpdaterAndUninstall(unittest.TestCase):
    def test_is_newer_version_edge_cases(self) -> None:
        self.assertTrue(is_newer_version("1.10.0", "1.2.0"))
        self.assertFalse(is_newer_version("v1.1.0", "1.1.0"))
        self.assertTrue(is_newer_version("1.1.1", "1.1"))
        self.assertFalse(is_newer_version("1.0.9", "1.1.0"))
        self.assertTrue(is_newer_version("2.1.0-fixed", "2.1.0"))
        self.assertFalse(is_newer_version("2.1.0-fixed", "2.1.0-fixed"))
        self.assertTrue(is_newer_version("2.1.1", "2.1.0-fixed"))
        self.assertTrue(is_newer_version("2.1.0", "2.1.0-rc1"))

    def test_github_repo_configured_and_git_updater_detection(self) -> None:
        self.assertEqual(GITHUB_REPO, "Fobrog/VoiceType")
        self.assertRegex(APP_VERSION, r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z._-]+)?$")
        # Frozen exe must never use git pull updater
        self.assertFalse(can_use_git_updater(APP_DIR, is_frozen=True))
        with tempfile.TemporaryDirectory() as td:
            self.assertFalse(can_use_git_updater(Path(td), is_frozen=False))

    def test_version_synced_between_init_and_setup_iss(self) -> None:
        import re

        iss_path = APP_DIR / "packaging" / "setup.iss"
        raw = iss_path.read_bytes()
        # setup.iss must keep UTF-8 BOM + CRLF for Inno Setup Cyrillic strings
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
        self.assertIn(b"\r\n", raw)
        m = re.search(r'#define MyAppVersion "([^"]+)"', raw.decode("utf-8-sig"))
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1), APP_VERSION)

    def test_bump_version_script_updates_both_files_with_bom_and_crlf(self) -> None:
        import importlib.util

        script_path = APP_DIR / "scripts" / "bump_version.py"
        spec = importlib.util.spec_from_file_location("bump_version", script_path)
        mod = importlib.util.module_from_spec(spec)
        assert spec and spec.loader
        spec.loader.exec_module(mod)

        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            p_init = td_path / "__init__.py"
            p_iss = td_path / "setup.iss"
            p_init.write_text('APP_NAME = "VoiceType"\nAPP_VERSION = "1.2.0"\n', encoding="utf-8")
            p_iss.write_text(
                '#define MyAppVersion "1.2.0"\n#define MyAppNumericVersion "1.2.0.0"\n[Setup]\n',
                encoding="utf-8-sig",
                newline="\r\n",
            )

            mod.bump_files("2.1.0-fixed", p_init, p_iss)

            self.assertIn('APP_VERSION = "2.1.0-fixed"', p_init.read_text(encoding="utf-8"))
            raw_iss = p_iss.read_bytes()
            self.assertTrue(raw_iss.startswith(b"\xef\xbb\xbf"))
            self.assertIn(b'#define MyAppVersion "2.1.0-fixed"\r\n', raw_iss)
            self.assertIn(b'#define MyAppNumericVersion "2.1.0.0"\r\n', raw_iss)

    def test_check_git_update_detects_disk_restart_when_repo_already_synced(self) -> None:
        import subprocess

        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            init_file = td_path / "src" / "voicetype" / "__init__.py"
            init_file.parent.mkdir(parents=True)
            init_file.write_text('APP_VERSION = "1.2.2"\n', encoding="utf-8")

            def fake_run_git(_dir, args, timeout=15):
                if args[0] == "fetch":
                    return subprocess.CompletedProcess(args, 0, "", "")
                if args[0] == "rev-list":
                    return subprocess.CompletedProcess(args, 0, "0\n", "")
                return subprocess.CompletedProcess(args, 1, "", "")

            with patch("voicetype.system.updater._run_git", side_effect=fake_run_git):
                info = check_git_update(td_path, "Fobrog/VoiceType", "1.2.0")
                self.assertIsNotNone(info)
                assert info is not None
                self.assertEqual(info.kind, "restart")
                self.assertEqual(info.version, "1.2.2")

                # When running version already matches disk version -> None
                self.assertIsNone(check_git_update(td_path, "Fobrog/VoiceType", "1.2.2"))

    def test_check_release_via_redirect_parses_tag_and_head_size(self) -> None:
        class FakeResp:
            def __init__(self, url: str, headers: dict[str, str]):
                self._url = url
                self.headers = headers

            def geturl(self) -> str:
                return self._url

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def fake_urlopen(req, timeout=10):
            if req.get_method() == "HEAD":
                return FakeResp(req.full_url, {"Content-Length": "94500000"})
            return FakeResp("https://github.com/Fobrog/VoiceType/releases/tag/v1.2.2", {})

        with patch("voicetype.system.updater.urllib.request.urlopen", side_effect=fake_urlopen):
            info = _check_release_via_redirect("Fobrog/VoiceType", "1.2.1")
            self.assertIsNotNone(info)
            assert info is not None
            self.assertEqual(info.kind, "release")
            self.assertEqual(info.version, "1.2.2")
            self.assertEqual(info.size_bytes, 94500000)
            self.assertTrue(info.download_url.endswith("/v1.2.2/VoiceType_Setup.exe"))

    def test_find_whisper_model_dirs(self) -> None:
        dirs = find_whisper_model_dirs()
        self.assertIsInstance(dirs, list)
        for d in dirs:
            self.assertTrue(d.is_dir())

    def test_cuda_pypi_resolver_falls_back_when_latest_is_linux_only(self) -> None:
        import json

        fake_payload = {
            "urls": [
                {"filename": "nvidia_cublas_cu12-12.9.3.13-py3-none-manylinux_2_27_x86_64.whl", "url": "https://x/linux.whl"},
            ],
            "releases": {
                "12.9.1.4": [
                    {"filename": "nvidia_cublas_cu12-12.9.1.4-py3-none-win_amd64.whl", "url": "https://x/old_win.whl"},
                ],
                "12.9.2.10": [
                    {"filename": "nvidia_cublas_cu12-12.9.2.10-py3-none-win_amd64.whl", "url": "https://x/new_win.whl"},
                ],
                "12.9.3.13": [
                    {"filename": "nvidia_cublas_cu12-12.9.3.13-py3-none-manylinux_2_27_x86_64.whl", "url": "https://x/linux.whl"},
                ],
            },
        }

        class FakeResp:
            def read(self):
                return json.dumps(fake_payload).encode("utf-8")

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        with patch("voicetype.core.cuda.urllib.request.urlopen", return_value=FakeResp()):
            url = _resolve_pypi_wheel_url("nvidia-cublas-cu12")
        self.assertEqual(url, "https://x/new_win.whl")

    def test_whisper_download_falls_back_to_direct_https_and_mirror(self) -> None:
        attempts: list[tuple[str | None, str | None]] = []

        def fake_snapshot(repo_id, **kwargs):
            attempts.append((kwargs.get("endpoint"), os.environ.get("HF_HUB_DISABLE_XET")))
            if len(attempts) < 3:
                raise ConnectionError("simulated ISP failure")
            return r"C:\fake\model_dir"

        with patch("voicetype.core.speech._fw_download_model", side_effect=FileNotFoundError("not cached")):
            with patch("voicetype.core.speech.huggingface_hub.snapshot_download", side_effect=fake_snapshot):
                path = _resolve_or_download_model("small", None)
        self.assertEqual(path, r"C:\fake\model_dir")
        self.assertEqual(
            attempts,
            [
                (None, None),
                (None, "1"),
                ("https://hf-mirror.com", "1"),
            ],
        )

    def test_remote_zip_range_extractor_and_parallel_downloader(self) -> None:
        import io
        import zipfile

        # Build a real in-memory ZIP with 1 large unneeded file + 2 wanted DLLs
        buf = io.BytesIO()
        want_a = b"FAKE_CUDNN_OPS_DATA_" * 4096
        want_b = b"FAKE_CUDNN_CNN_DATA_" * 1024
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("nvidia/cudnn/bin/huge_unneeded.dll", b"\x00" * 500_000)
            zf.writestr("nvidia/cudnn/bin/cudnn_ops64_9.dll", want_a)
            zf.writestr("nvidia/cudnn/bin/cudnn_cnn64_9.dll", want_b, compress_type=zipfile.ZIP_STORED)
        zip_bytes = buf.getvalue()

        class FakeRangeResp:
            def __init__(self, data: bytes, total: int):
                self._bio = io.BytesIO(data)
                self.headers = {"Content-Length": str(total), "Accept-Ranges": "bytes"}

            def read(self, n: int = -1) -> bytes:
                return self._bio.read(n)

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def fake_urlopen(req, timeout=15):
            if req.get_method() == "HEAD":
                return FakeRangeResp(b"", len(zip_bytes))
            rng = req.headers.get("Range") or req.headers.get("range")
            if rng and rng.startswith("bytes="):
                s_str, e_str = rng[6:].split("-")
                s, e = int(s_str), int(e_str)
                slice_data = zip_bytes[s : e + 1]
                return FakeRangeResp(slice_data, len(slice_data))
            return FakeRangeResp(zip_bytes, len(zip_bytes))

        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            with patch("voicetype.core.downloader.urllib.request.urlopen", side_effect=fake_urlopen):
                out_files = extract_remote_zip_entries(
                    "https://example.test/cudnn.whl",
                    ("cudnn_ops64_9.dll", "cudnn_cnn64_9.dll"),
                    td_path,
                    max_workers=3,
                )
                self.assertEqual({p.name for p in out_files}, {"cudnn_ops64_9.dll", "cudnn_cnn64_9.dll"})
                self.assertEqual((td_path / "cudnn_ops64_9.dll").read_bytes(), want_a)
                self.assertEqual((td_path / "cudnn_cnn64_9.dll").read_bytes(), want_b)
                self.assertFalse((td_path / "huge_unneeded.dll").exists())

                # Also verify download_file_parallel
                dl_dest = td_path / "full.zip"
                download_file_parallel("https://example.test/cudnn.whl", dl_dest, max_workers=3)
                self.assertEqual(dl_dest.read_bytes(), zip_bytes)

    def test_all_catalog_models_have_ct2_and_vulkan_mappings_and_gpu_detects(self) -> None:
        from voicetype.core.onnx_asr_engine import ONNX_ASR_MODELS, is_onnx_asr_model
        from voicetype.ui.settings_dialog import _models_list

        gpu = detect_gpus()
        self.assertIn(gpu.recommended_device, ("cuda", "vulkan", "cpu"))
        models = _models_list(include_all=True)
        self.assertGreaterEqual(len(models), 15)
        for key, _label in models:
            if is_onnx_asr_model(key):
                self.assertIn(key, ONNX_ASR_MODELS)
            else:
                repo, _sub = _resolve_model_repo(key)
                self.assertIsNotNone(repo, f"Missing CTranslate2 repo mapping for '{key}'")
                self.assertIn(key, GGML_MODEL_MAP, f"Missing Vulkan GGML mapping for '{key}'")
        wav = _audio_to_wav_bytes(np.zeros((1600,), dtype=np.float32))
        self.assertTrue(wav.startswith(b"RIFF"))

    def test_onnx_tinyasr_and_gigaam_v4_download_language_and_self_heal(self) -> None:
        from voicetype.core.onnx_asr_engine import (
            ONNX_ASR_MODELS,
            OnnxAsrEngine,
            delete_onnx_model,
            ensure_onnx_model_downloaded,
            get_onnx_model_disk_status,
            is_onnx_model_downloaded,
            resolve_onnx_language,
        )

        # 1. All required Telegram TinyASR & GigaAM v4/v3 specs present
        for key in (
            "tinyasr-en-ru-uk",
            "tinyasr-en-es-it-pt",
            "tinyasr-fr-de",
            "gigaam-v4-e2e-rnnt",
            "gigaam-v3-e2e-rnnt",
            "parakeet-tdt-0.6b-v3",
        ):
            self.assertIn(key, ONNX_ASR_MODELS)

        # 2. Language resolution for Telegram TinyASR (requires explicit language code)
        tiny_ru = ONNX_ASR_MODELS["tinyasr-en-ru-uk"]
        self.assertEqual(resolve_onnx_language(tiny_ru, language="ru"), "ru")
        self.assertEqual(resolve_onnx_language(tiny_ru, language="en"), "en")
        self.assertEqual(resolve_onnx_language(tiny_ru, language="uk"), "uk")
        self.assertEqual(resolve_onnx_language(tiny_ru, language="auto", priority_language="en"), "en")
        self.assertEqual(resolve_onnx_language(tiny_ru, language="auto", priority_language="de"), "ru")
        self.assertEqual(resolve_onnx_language(tiny_ru, language="ru_en", priority_language="en"), "en")
        self.assertIsNone(resolve_onnx_language(ONNX_ASR_MODELS["gigaam-v4-e2e-rnnt"], language="ru"))

        # 3. Resilient multi-tier fallback (parallel HTTPS fails -> HF Hub fallback succeeds) + disk status & delete
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            progress_events: list[tuple[str, int, str]] = []
            hf_calls: list[tuple[str, str | None]] = []

            def fake_hf_dl(spec, fn, dest, *, endpoint=None):
                hf_calls.append((fn, endpoint))
                dest.write_bytes(b"ONNX_TEST_PAYLOAD_" * 64)
                return dest

            with patch("voicetype.core.onnx_asr_engine._probe_http", side_effect=OSError("no net")):
                with patch("voicetype.core.onnx_asr_engine.download_file_parallel", side_effect=ConnectionError("blocked")):
                    with patch("voicetype.core.onnx_asr_engine._download_via_hf_hub", side_effect=fake_hf_dl):
                        out_dir = ensure_onnx_model_downloaded(
                            "tinyasr-en-ru-uk",
                            on_progress=lambda s, p, d: progress_events.append((s, p, d)),
                            dest_root=td_path,
                        )
            self.assertEqual(out_dir, td_path / "tinyasr-en-ru-uk")
            self.assertEqual(len(hf_calls), len(tiny_ru.files))
            self.assertTrue(is_onnx_model_downloaded("tinyasr-en-ru-uk", dest_root=td_path))
            ok, nbytes = get_onnx_model_disk_status("tinyasr-en-ru-uk", dest_root=td_path)
            self.assertTrue(ok)
            self.assertGreater(nbytes, 0)
            self.assertEqual(progress_events[-1][1], 100)

            # 4. Self-healing reload on corrupted cached model + TinyASR language forwarding in transcribe()
            load_attempts: list[bool] = []
            rec_calls: list[dict] = []

            class FakeAdapter:
                def recognize(self_inner, wav, **kw):
                    rec_calls.append(kw)
                    return "Привет из Telegram!"

            def fake_create_adapter(spec, local_dir):
                load_attempts.append(True)
                if len(load_attempts) == 1:
                    raise RuntimeError("corrupted protobuf")
                return FakeAdapter()

            eng = OnnxAsrEngine()
            with patch("voicetype.core.onnx_asr_engine.ONNX_MODELS_DIR", td_path):
                with patch("voicetype.core.onnx_asr_engine._probe_http", side_effect=OSError("no net")):
                    with patch("voicetype.core.onnx_asr_engine.download_file_parallel", side_effect=ConnectionError("blocked")):
                        with patch("voicetype.core.onnx_asr_engine._download_via_hf_hub", side_effect=fake_hf_dl):
                            with patch.object(OnnxAsrEngine, "_create_adapter", side_effect=fake_create_adapter):
                                quant = eng.load("tinyasr-en-ru-uk")
            self.assertEqual(quant, "INT4")
            self.assertEqual(len(load_attempts), 2)

            txt, lang = eng.transcribe(np.zeros((16000,), dtype=np.float32), language="ru")
            self.assertEqual(txt, "Привет из Telegram!")
            self.assertEqual(lang, "ru")
            self.assertEqual(rec_calls[-1].get("language"), "ru")

            self.assertTrue(delete_onnx_model("tinyasr-en-ru-uk", dest_root=td_path))
            self.assertFalse(is_onnx_model_downloaded("tinyasr-en-ru-uk", dest_root=td_path))

    def test_parallel_downloader_falls_back_when_server_ignores_range(self) -> None:
        import io

        payload = b"ABCD1234" * (600 * 1024)  # ~4.8 MB (> 4 MB parallel threshold)

        class FakeResp:
            def __init__(self, data: bytes, status: int, total: int):
                self._bio = io.BytesIO(data)
                self.status = status
                self.headers = {"Content-Length": str(total), "Accept-Ranges": "bytes"}

            def geturl(self) -> str:
                return "https://cdn.example.test/model.onnx"

            def read(self, n: int = -1) -> bytes:
                return self._bio.read(n)

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def fake_urlopen(req, timeout=15):
            if req.get_method() == "HEAD":
                return FakeResp(b"", 200, len(payload))
            # Always return 200 OK even when Range header is sent (misbehaving mirror/proxy)
            return FakeResp(payload, 200, len(payload))

        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / "model.onnx"
            with patch("voicetype.core.downloader.urllib.request.urlopen", side_effect=fake_urlopen):
                download_file_parallel("https://example.test/model.onnx", dest, max_workers=4)
            self.assertEqual(dest.read_bytes(), payload)

    def test_v2_sounds_preroll_hybrid_hotkey_text_rules_history_and_hud(self) -> None:
        import time as _time
        from voicetype.core.audio import SOUND_THEMES, AudioRecorder, synthesize_cue_wav
        from voicetype.core.history import DictationHistoryStore
        from voicetype.core.text_processing import process_dictated_text, should_auto_enter
        from voicetype.ui.history_dialog import HistoryDialog

        # 1. All 8 built-in sound packs + custom WAV + volume=0 mute
        for theme_name in SOUND_THEMES:
            if theme_name == "custom":
                continue
            wav_start = synthesize_cue_wav("start", theme=theme_name, volume=70)
            wav_stop = synthesize_cue_wav("stop", theme=theme_name, volume=70)
            self.assertIsNotNone(wav_start)
            self.assertIsNotNone(wav_stop)
            assert wav_start is not None and wav_stop is not None
            self.assertTrue(wav_start.startswith(b"RIFF"), f"Bad WAV for {theme_name}")
            self.assertTrue(wav_stop.startswith(b"RIFF"))
        self.assertIsNone(synthesize_cue_wav("start", theme="thock", volume=0))

        with tempfile.TemporaryDirectory() as td:
            custom_wav = Path(td) / "my_click.wav"
            custom_wav.write_bytes(synthesize_cue_wav("start", theme="click", volume=80) or b"")
            scaled = synthesize_cue_wav("start", theme="custom", volume=50, custom_start=str(custom_wav))
            self.assertIsNotNone(scaled)
            assert scaled is not None
            self.assertTrue(scaled.startswith(b"RIFF"))

            # 2. Pre-roll ring buffer preserves samples captured before start()
            rec = AudioRecorder(keep_mic_warm=True, preroll_ms=450, tail_ms=0)
            rec._active_rate = 16000
            pre_chunk = np.full((1600, 1), 0.25, dtype=np.float32)
            rec._callback(pre_chunk, 1600, None, None)
            self.assertEqual(rec._ring_samples, 1600)
            with patch.object(rec, "_open_stream_locked", return_value=None):
                rec.start()
            live_chunk = np.full((1600, 1), 0.5, dtype=np.float32)
            rec._callback(live_chunk, 1600, None, None)
            captured = rec.stop(capture_tail=False)
            self.assertEqual(captured.shape[0], 3200)
            self.assertAlmostEqual(float(captured[0]), 0.25, places=3)
            self.assertAlmostEqual(float(captured[-1]), 0.5, places=3)

            # 3. Hybrid hotkey: double-tap locks hands-free, next tap stops, Esc cancels, Ctrl+Alt+V pastes last
            evts: list[str] = []
            locks: list[bool] = []
            mgr = GlobalHotkeyManager(
                hotkey="ctrl_r",
                mode="hybrid",
                on_press_start=lambda: evts.append("start"),
                on_release_stop=lambda: evts.append("stop"),
                on_toggle=lambda: evts.append("toggle"),
                on_cancel=lambda: evts.append("cancel"),
                on_lock_changed=lambda lk: locks.append(lk),
                paste_last_hotkey="ctrl+alt+v",
                on_paste_last=lambda: evts.append("paste_last"),
                verify_win32_state=False,
            )
            # Tap 1 (brief) + Tap 2 -> Lock!
            mgr._handle_press(keyboard.Key.ctrl_r)
            mgr._handle_release(keyboard.Key.ctrl_r)
            mgr._handle_press(keyboard.Key.ctrl_r)
            mgr._handle_release(keyboard.Key.ctrl_r)
            self.assertTrue(mgr.is_locked)
            self.assertEqual(locks, [True])
            # Single press while locked -> unlock & stop!
            mgr._handle_press(keyboard.Key.ctrl_r)
            mgr._handle_release(keyboard.Key.ctrl_r)
            self.assertFalse(mgr.is_locked)
            self.assertEqual(evts, ["start", "stop"])
            self.assertEqual(locks, [True, False])
            # Esc cancels active recording
            mgr._handle_press(keyboard.Key.ctrl_r)
            mgr._handle_press(keyboard.Key.esc)
            mgr._handle_release(keyboard.Key.esc)
            mgr._handle_release(keyboard.Key.ctrl_r)
            self.assertEqual(evts, ["start", "stop", "start", "cancel"])
            # Ctrl+Alt+V triggers paste_last
            mgr._handle_press(keyboard.Key.ctrl_l)
            mgr._handle_press(keyboard.Key.alt_l)
            mgr._handle_press(keyboard.KeyCode(char="v", vk=0x56))
            mgr._handle_release(keyboard.KeyCode(char="v", vk=0x56))
            mgr._handle_release(keyboard.Key.alt_l)
            mgr._handle_release(keyboard.Key.ctrl_l)
            self.assertEqual(evts[-1], "paste_last")

            # 4. Text post-processing: fillers, global + per-app replacements, per-app Auto-Enter
            rules = [
                {"find": "вайс тайп", "replace": "VoiceType", "app": ""},
                {"find": "отправь", "replace": "Send", "app": "Code.exe"},
            ]
            processed_tg = process_dictated_text(
                "Эээ, привет вайс тайп, ммм отправь сообщение",
                active_app="Telegram.exe",
                clean_fillers=True,
                replacements=rules,
            )
            self.assertEqual(processed_tg, "Привет VoiceType, отправь сообщение")
            processed_code = process_dictated_text(
                "uh отправь вайс тайп",
                active_app="Code.exe",
                clean_fillers=True,
                replacements=rules,
            )
            self.assertEqual(processed_code, "Send VoiceType")
            self.assertTrue(should_auto_enter(False, "Telegram.exe", "Telegram, Discord"))
            self.assertFalse(should_auto_enter(False, "Code.exe", "Telegram, Discord"))

            # 5. Persistent 7-day history + searchable HistoryDialog
            hpath = Path(td) / "history.json"
            store = DictationHistoryStore(hpath, retention_days=7)
            e1 = store.add("Привет из Телеграма", language="ru", app_name="Telegram.exe")
            e2 = store.add("Hello from VS Code", language="en", app_name="Code.exe")
            self.assertIsNotNone(e1)
            self.assertIsNotNone(e2)
            self.assertEqual(len(store.search("телеграм")), 1)
            self.assertEqual(len(store.search("Code.exe")), 1)
            # Old entry pruned automatically
            store._entries[-1].timestamp = _time.time() - (10 * 86400)
            self.assertEqual(len(store.entries()), 1)

            hdlg = HistoryDialog(store, scale_pct=100)
            hdlg._search_edit.setText("VS Code")
            self.assertEqual(hdlg._list.count(), 1)
            hdlg.close()
            hdlg.deleteLater()

        # 6. Animated HUD styles + position modes + sidebar SettingsDialog pages
        hud = FloatingMicButton("Right Ctrl", animation_style="dot_scope", position_mode="top")
        hud.set_state(FloatingMicButton.STATE_RECORDING)
        hud.set_locked(True)
        for style in ("dot_scope", "wave", "bars"):
            hud.set_animation_style(style)
            hud.set_audio_level(0.6)
            hud._tick_animation()
        for pos in ("top", "bottom", "cursor", "custom"):
            hud.set_position_mode(pos)
        hud.close()
        hud.deleteLater()

        sdlg = SettingsDialog(AppConfig(ui_language="ru"), "gigaam-v3-e2e-rnnt • ONNX", history_count=2)
        self.assertEqual(sdlg._pages.count(), 6)
        self.assertEqual(sdlg._nav.count(), 6)
        self.assertFalse(sdlg.isModal())  # Must stay non-modal so user can dictate while Settings is open!
        self.assertTrue(bool(sdlg.windowFlags() & Qt.WindowType.FramelessWindowHint))
        cap_events: list[bool] = []
        sdlg.hotkey_capture_changed.connect(cap_events.append)
        sdlg._capturing_target = "main"
        sdlg._stop_hotkey_capture()
        self.assertEqual(cap_events, [False])
        # Search filters settings and switches to matching tab cleanly
        sdlg._search_edit.setText("thock")
        self.assertEqual(sdlg._nav.currentRow(), 2)
        sdlg._search_edit.clear()
        # Vector app icon & line icons render cleanly
        from voicetype.ui.icons import make_app_icon, make_line_icon
        self.assertFalse(make_app_icon().isNull())
        self.assertFalse(make_line_icon("sliders", "#FFFFFF").isNull())
        # GigaAM v4/v3 & Telegram TinyASR (RU+EN+UK) appear for Russian UI; English UI gets TinyASR (EN+ES+IT+PT)
        combo_vals = lambda cb: [cb.itemData(i) for i in range(cb.count())]
        self.assertIn("tinyasr-en-ru-uk", combo_vals(sdlg._model_combo))
        self.assertIn("gigaam-v4-e2e-rnnt", combo_vals(sdlg._model_combo))
        self.assertIn("gigaam-v3-e2e-rnnt", combo_vals(sdlg._model_combo))
        self.assertNotIn("tinyasr-en-es-it-pt", combo_vals(sdlg._model_combo))

        # Inline model download status & progress controls exist and update cleanly
        self.assertTrue(bool(sdlg._model_status_lbl.text()))
        sdlg._downloading_model = "tinyasr-en-ru-uk"
        sdlg._select_combo_data(sdlg._model_combo, "tinyasr-en-ru-uk")
        sdlg._on_model_dl_progress("tinyasr-en-ru-uk", "Downloading...", 55, "25.0 MB / 46.0 MB")
        self.assertEqual(sdlg._model_dl_bar.value(), 55)
        self.assertIn("55%", sdlg._model_status_lbl.text())
        sdlg._on_model_dl_done("tinyasr-en-ru-uk")
        self.assertIsNone(sdlg._downloading_model)

        sdlg._select_combo_data(sdlg._ui_lang_combo, "en")
        self.assertNotIn("gigaam-v3-e2e-rnnt", combo_vals(sdlg._model_combo))
        self.assertNotIn("gigaam-v4-e2e-rnnt", combo_vals(sdlg._model_combo))
        self.assertIn("tinyasr-en-es-it-pt", combo_vals(sdlg._model_combo))
        self.assertIn("parakeet-tdt-0.6b-v3", combo_vals(sdlg._model_combo))
        sdlg.close()
        sdlg.deleteLater()
        _QT_APP.processEvents()

    def test_hud_preview_stage_and_segmented_constructor_sync(self) -> None:
        prev_lang = get_language()
        set_language("ru")
        try:
            dlg = SettingsDialog(
                AppConfig(ui_language="ru", hud_shape="pill", hud_size="medium", hud_opacity=95),
                "tinyasr-en-ru-uk • ONNX",
            )
            stage = dlg._hud_preview_stage
            pill = stage.preview_pill
            self.assertTrue(pill._embedded)
            self.assertEqual(stage.preview_state, "recording")

            # Live preview state switcher cycles all 4 states cleanly and renders without errors
            for st_key, expected_state in (
                ("idle", FloatingMicButton.STATE_IDLE),
                ("recording", FloatingMicButton.STATE_RECORDING),
                ("transcribing", FloatingMicButton.STATE_TRANSCRIBING),
                ("done", FloatingMicButton.STATE_DONE),
            ):
                stage.set_preview_state(st_key)
                self.assertEqual(stage.preview_state, st_key)
                self.assertEqual(pill._state, expected_state)
                self.assertFalse(stage.grab().isNull())

            # Clicking segmented constructor buttons updates combos, preview pill, and emits hud_preview_changed
            emitted: list[dict] = []
            dlg.hud_preview_changed.connect(emitted.append)

            dlg._hud_seg_btns["hud_shape"]["bar"].click()
            self.assertEqual(dlg._hud_shape_combo.currentData(), "bar")
            self.assertEqual(pill._hud_shape, "bar")
            self.assertEqual(pill.height(), 16)
            self.assertIn("16 px", stage._meta_lbl.text())

            dlg.apply_hud_preset("thin_bar")
            self.assertEqual(pill._hud_shape, "bar")
            self.assertEqual(pill._hud_size, "compact")
            self.assertEqual(pill.height(), 14)
            self.assertIn("14 px", stage._meta_lbl.text())

            dlg._hud_seg_btns["hud_size"]["wide"].click()
            self.assertEqual(dlg._hud_size_combo.currentData(), "wide")
            self.assertEqual(pill._hud_size, "wide")

            dlg._hud_seg_btns["hud_animation"]["bars"].click()
            self.assertEqual(dlg._hud_anim_combo.currentData(), "bars")
            self.assertEqual(pill._anim_style, "bars")
            self.assertGreaterEqual(len(emitted), 3)

            # Applying a HUD preset syncs segmented buttons + preview pill + live meta readout
            dlg.apply_hud_preset("wave_only")
            self.assertTrue(dlg._hud_seg_btns["hud_size"]["compact"].isChecked())
            self.assertTrue(dlg._hud_seg_btns["hud_shape"]["pill"].isChecked())
            self.assertFalse(pill._hud_show_mic)
            self.assertFalse(pill._hud_show_text)
            self.assertEqual(pill.width(), 128)
            self.assertEqual(pill.height(), 38)

            # Switching theme updates the preview stage & embedded pill (light + dark)
            dlg.apply_theme_preset("light")
            self.assertTrue(stage._theme.is_light)
            self.assertTrue(pill._theme.is_light)
            self.assertFalse(stage.grab().isNull())

            # Search jumps to Appearance tab for visibility/position/shape keywords
            dlg._nav.setCurrentRow(0)
            dlg._search_edit.setText("position")
            self.assertEqual(dlg._nav.currentRow(), 1)
            self.assertFalse(stage.isHidden())
            dlg._search_edit.clear()

            dlg.close()
            dlg.deleteLater()
            _QT_APP.processEvents()
        finally:
            set_language(prev_lang)

    def test_pyinstaller_spec_bundles_metadata_and_self_test_passes(self) -> None:
        proj_root = Path(__file__).resolve().parent.parent
        spec_text = (proj_root / "packaging" / "pyinstaller.spec").read_text(encoding="utf-8")
        self.assertIn("copy_metadata", spec_text)
        for dist_name in ("onnx-asr", "onnxruntime", "faster-whisper", "huggingface_hub", "tqdm", "httpx2", "httpcore2"):
            self.assertIn(f'"{dist_name}"', spec_text)

        import main as entry_main

        with tempfile.TemporaryDirectory() as tmp:
            rep = Path(tmp) / "selftest.txt"
            rc = entry_main.run_self_test(str(rep))
            self.assertEqual(rc, 0)
            body = rep.read_text(encoding="utf-8")
            self.assertIn("SELF_TEST_OK", body)
            self.assertIn("onnx_asr_preprocessors=OK", body)

    def test_hud_border_toggle_and_thin_bar_distinct_animations(self) -> None:
        # 1. Config persistence for hud_show_border
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "config.json"
            cfg = AppConfig(hud_show_border=False, hud_glow=False, hud_shape="bar", hud_animation="bars")
            cfg.save(cfg_path)
            loaded = AppConfig.load(cfg_path)
            self.assertFalse(loaded.hud_show_border)
            self.assertFalse(loaded.hud_options_dict()["hud_show_border"])
            self.assertEqual(loaded.hud_shape, "bar")
            self.assertEqual(loaded.hud_animation, "bars")

        # 2. Rendered pixels differ when border is toggled OFF vs ON (pill & bar)
        for shape in ("pill", "bar"):
            btn = FloatingMicButton(
                "Right Ctrl",
                hud_options={
                    "hud_shape": shape,
                    "hud_size": "medium",
                    "hud_glow": False,
                    "hud_show_border": True,
                    "hud_animation": "wave",
                },
                embedded=True,
            )
            btn.set_recording_preview(True)
            btn._phase = 1.8
            btn._smooth_level = 0.65
            img_on = btn.grab().toImage().convertToFormat(btn.grab().toImage().Format.Format_ARGB32)
            raw_on = bytes(img_on.constBits())

            btn.apply_hud_options({"hud_show_border": False})
            img_off = btn.grab().toImage().convertToFormat(img_on.format())
            raw_off = bytes(img_off.constBits())
            self.assertNotEqual(raw_on, raw_off, f"hud_show_border toggle had no visual effect on shape={shape}")
            btn.close()
            btn.deleteLater()

        # 3. All 4 animation styles render visibly distinct pixels on thin bar (hud_shape='bar')
        bar_renders: dict[str, bytes] = {}
        bar = FloatingMicButton(
            "Right Ctrl",
            hud_options={"hud_shape": "bar", "hud_size": "medium", "hud_glow": True, "hud_show_border": True},
            embedded=True,
        )
        bar.set_recording_preview(True)
        bar._phase = 2.1
        bar._smooth_level = 0.72
        bar._energy_history = [0.68] * len(bar._energy_history)
        for anim in ("dot_scope", "wave", "bars", "none"):
            bar.apply_hud_options({"hud_animation": anim})
            img = bar.grab().toImage()
            img = img.convertToFormat(img.Format.Format_ARGB32)
            bar_renders[anim] = bytes(img.constBits())
        bar.close()
        bar.deleteLater()

        styles = list(bar_renders.keys())
        for i in range(len(styles)):
            for j in range(i + 1, len(styles)):
                self.assertNotEqual(
                    bar_renders[styles[i]],
                    bar_renders[styles[j]],
                    f"Thin bar animations '{styles[i]}' and '{styles[j]}' rendered identically!",
                )

        # 4. SettingsDialog exposes border toggle, emits live preview, and persists on save
        prev_lang = get_language()
        set_language("ru")
        try:
            dlg = SettingsDialog(AppConfig(ui_language="ru", hud_show_border=True), "tinyasr-en-ru-uk • ONNX")
            self.assertTrue(dlg._hud_show_border_cb.isChecked())
            emitted: list[dict] = []
            dlg.hud_preview_changed.connect(emitted.append)
            dlg._hud_show_border_cb.setChecked(False)
            self.assertFalse(dlg.current_hud_options()["hud_show_border"])
            self.assertFalse(dlg._hud_preview_stage.preview_pill._hud_show_border)
            self.assertTrue(any(e.get("hud_show_border") is False for e in emitted))

            saved: list[AppConfig] = []
            dlg.config_saved.connect(saved.append)
            dlg._on_save()
            self.assertEqual(len(saved), 1)
            self.assertFalse(saved[0].hud_show_border)
            dlg.close()
            dlg.deleteLater()
            _QT_APP.processEvents()
        finally:
            set_language(prev_lang)

    def test_recording_only_hud_never_flashes_purple_idle_pill_while_hiding(self) -> None:
        from voicetype.app import VoiceController

        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "config.json"
            AppConfig(floating_mode="recording", hud_shape="pill", auto_check_updates=False).save(cfg_path)
            with (
                patch("voicetype.app.CONFIG_PATH", cfg_path),
                patch("voicetype.app.AppConfig.load", return_value=AppConfig.load(cfg_path)),
                patch("voicetype.app.GlobalHotkeyManager") as mock_hk,
                patch("voicetype.app.VoiceController._load_model_async"),
            ):
                mock_hk.return_value = types.SimpleNamespace(
                    start=lambda: None,
                    stop=lambda: None,
                    clear_lock=lambda: None,
                    set_paused=lambda _p: None,
                    update=lambda **_kw: None,
                )
                ctrl = VoiceController(_QT_APP)
                try:
                    fl = ctrl._floating

                    # Case 1: Recording (fully revealed) -> idle fades out AS recording, NOT purple IDLE
                    ctrl._set_ui_state("recording")
                    fl._appear_t = 1.0
                    self.assertTrue(fl.isVisible())
                    self.assertEqual(fl._state, FloatingMicButton.STATE_RECORDING)
                    ctrl._set_ui_state("idle")
                    self.assertTrue(fl._hiding_anim)
                    self.assertEqual(fl._state, FloatingMicButton.STATE_RECORDING)
                    self.assertTrue(fl._pending_idle_on_hide)

                    # Mid-fade frame STILL renders RECORDING (never purple IDLE)
                    fl._tick_animation()
                    self.assertEqual(fl._state, FloatingMicButton.STATE_RECORDING)

                    # Drive fade-out animation to completion -> hides and silently resets to IDLE while invisible
                    for _ in range(40):
                        if not fl.isVisible():
                            break
                        fl._tick_animation()
                    _QT_APP.processEvents()
                    self.assertFalse(fl.isVisible())
                    self.assertEqual(fl._state, FloatingMicButton.STATE_IDLE)
                    self.assertFalse(fl._pending_idle_on_hide)

                    # Case 1b: Instant press-and-release before reveal tick (_appear_t == 0.0) still hides cleanly
                    ctrl._set_ui_state("recording")
                    self.assertAlmostEqual(fl._appear_t, 0.0)
                    ctrl._set_ui_state("idle")
                    fl._tick_animation()
                    _QT_APP.processEvents()
                    self.assertFalse(fl.isVisible())
                    self.assertEqual(fl._state, FloatingMicButton.STATE_IDLE)

                    # Case 2: Done flash ends -> fades out AS green DONE, NOT purple IDLE
                    ctrl._set_ui_state("done", "Готово!", flash_ms=1000)
                    fl._appear_t = 1.0
                    self.assertTrue(fl.isVisible())
                    self.assertEqual(fl._state, FloatingMicButton.STATE_DONE)
                    fl._end_flash()
                    self.assertTrue(fl._hiding_anim)
                    self.assertEqual(fl._state, FloatingMicButton.STATE_DONE)
                    self.assertTrue(fl._pending_idle_on_hide)
                    for _ in range(40):
                        if not fl.isVisible():
                            break
                        fl._tick_animation()
                    _QT_APP.processEvents()
                    self.assertFalse(fl.isVisible())
                    self.assertEqual(fl._state, FloatingMicButton.STATE_IDLE)

                    # Case 3: Settings recording preview timeout fades out AS red recording, NOT purple IDLE
                    ctrl._on_hud_preview_changed(ctrl._config.hud_options_dict())
                    self.assertTrue(fl.isVisible())
                    self.assertEqual(fl._state, FloatingMicButton.STATE_RECORDING)
                    ctrl._preview_pill_timer.stop()
                    ctrl._end_pill_preview()
                    self.assertTrue(fl._hiding_anim)
                    self.assertEqual(fl._state, FloatingMicButton.STATE_RECORDING)
                    for _ in range(40):
                        if not fl.isVisible():
                            break
                        fl._tick_animation()
                    _QT_APP.processEvents()
                    self.assertFalse(fl.isVisible())
                    self.assertEqual(fl._state, FloatingMicButton.STATE_IDLE)

                    # Case 4: Standalone FloatingMicButton._end_flash() still resets to IDLE when not hiding
                    standalone = FloatingMicButton("Right Ctrl")
                    standalone.set_state(FloatingMicButton.STATE_DONE, "Done")
                    standalone.show()
                    standalone._end_flash()
                    self.assertEqual(standalone._state, FloatingMicButton.STATE_IDLE)
                    standalone.close()
                    standalone.deleteLater()
                finally:
                    ctrl._idle_timer.stop()
                    ctrl._fg_timer.stop()
                    ctrl._preview_pill_timer.stop()
                    ctrl._tray.hide()
                    ctrl._floating.close()
                    ctrl._progress_win.close()
                    _QT_APP.processEvents()

    def test_models_and_speech_presets_filtered_by_ui_language(self) -> None:
        from voicetype.ui.settings_dialog import _models_list

        ru_keys = [k for k, _ in _models_list(ui_lang="ru", speech_lang="keyboard")]
        en_keys = [k for k, _ in _models_list(ui_lang="en", speech_lang="keyboard")]
        de_keys = [k for k, _ in _models_list(ui_lang="de", speech_lang="keyboard")]

        # Russian UI sees Russian fine-tune, hides English-only distil
        self.assertIn("large-v3-turbo-ru", ru_keys)
        self.assertNotIn("distil-large-v3.5", ru_keys)

        # English UI sees English distil, hides Russian-only fine-tune
        self.assertNotIn("large-v3-turbo-ru", en_keys)
        self.assertIn("distil-large-v3.5", en_keys)

        # German UI sees only universal multilingual models
        self.assertNotIn("large-v3-turbo-ru", de_keys)
        self.assertNotIn("distil-large-v3.5", de_keys)
        self.assertIn("large-v3-turbo-int8", de_keys)

        # Explicit speech language unlocks that language's specialized model
        en_ui_ru_speech = [k for k, _ in _models_list(ui_lang="en", speech_lang="ru")]
        self.assertIn("large-v3-turbo-ru", en_ui_ru_speech)
        self.assertIn("distil-large-v3.5", en_ui_ru_speech)

        # RU+EN speech preset only shown for Russian/Ukrainian UI (unless already selected)
        self.assertIn("ru_en", [c for c, _ in speech_language_choices(ui_lang="ru")])
        self.assertNotIn("ru_en", [c for c, _ in speech_language_choices(ui_lang="en")])
        self.assertIn("ru_en", [c for c, _ in speech_language_choices(ui_lang="en", include_code="ru_en")])

        # Live switching UI language inside SettingsDialog dynamically updates model & speech combos
        dlg = SettingsDialog(AppConfig(ui_language="en", model_size="large-v3-turbo-int8", language="keyboard"), "GPU")
        combo_keys = lambda cb: [cb.itemData(i) for i in range(cb.count())]
        self.assertNotIn("large-v3-turbo-ru", combo_keys(dlg._model_combo))
        self.assertIn("distil-large-v3.5", combo_keys(dlg._model_combo))
        self.assertNotIn("ru_en", combo_keys(dlg._lang_combo))

        dlg._select_combo_data(dlg._ui_lang_combo, "ru")
        self.assertIn("large-v3-turbo-ru", combo_keys(dlg._model_combo))
        self.assertNotIn("distil-large-v3.5", combo_keys(dlg._model_combo))
        self.assertIn("ru_en", combo_keys(dlg._lang_combo))

        # Selecting Russian model then switching UI back to English cleanly falls back to universal model
        dlg._select_combo_data(dlg._model_combo, "large-v3-turbo-ru")
        self.assertEqual(dlg._model_combo.currentData(), "large-v3-turbo-ru")
        dlg._select_combo_data(dlg._ui_lang_combo, "en")
        self.assertNotIn("large-v3-turbo-ru", combo_keys(dlg._model_combo))
        self.assertEqual(dlg._model_combo.currentData(), "large-v3-turbo-int8")

        # Switching explicit speech language to Russian unlocks large-v3-turbo-ru even in English UI
        dlg._select_combo_data(dlg._lang_combo, "ru")
        self.assertIn("large-v3-turbo-ru", combo_keys(dlg._model_combo))

        dlg.close()
        dlg.deleteLater()
        _QT_APP.processEvents()


class TestI18n(unittest.TestCase):
    def test_all_ui_translations_complete_and_placeholders_match(self) -> None:
        import re

        en_table = TRANSLATIONS["en"]
        en_keys = set(en_table.keys())
        self.assertEqual(set(TRANSLATIONS.keys()), SUPPORTED_UI_LANGS)
        self.assertGreaterEqual(len(SUPPORTED_UI_LANGS), 10)

        ph_re = re.compile(r"\{([a-zA-Z0-9_]+)\}")
        for lang, table in TRANSLATIONS.items():
            self.assertEqual(set(table.keys()), en_keys, f"Key mismatch in language '{lang}'")
            for k, en_val in en_table.items():
                val = table[k]
                self.assertTrue(val.strip(), f"Empty value for '{k}' in '{lang}'")
                self.assertEqual(
                    set(ph_re.findall(val)),
                    set(ph_re.findall(en_val)),
                    f"Placeholder mismatch for '{k}' in '{lang}'",
                )

    def test_speech_languages_and_live_ui_retranslation(self) -> None:
        codes = [code for code, _ in EXPLICIT_SPEECH_LANGUAGES]
        for expected in ("en", "ru", "es", "zh", "de", "fr", "pt", "uk", "it", "pl", "tr", "ja", "ko", "ar", "hi"):
            self.assertIn(expected, codes)
        self.assertGreaterEqual(len(speech_language_choices()), 23)

        prev = get_language()
        try:
            tray = VoiceTray(
                on_toggle_recording=lambda: None,
                on_open_settings=lambda: None,
                on_toggle_floating=lambda: None,
                on_set_floating_mode=lambda m: None,
                on_toggle_auto_enter=lambda: None,
                on_unload_vram=lambda: None,
                on_check_updates=lambda: None,
                on_replay_history=lambda txt: None,
                on_quit=lambda: None,
            )
            for lang in ("en", "ru", "es", "de", "zh", "ja", "tr"):
                set_language(lang)
                tray.retranslate_ui()
                self.assertTrue(format_hotkey("ctrl_r"))
                dlg = SettingsDialog(AppConfig(ui_language=lang, priority_language="de"), "large-v3-turbo • GPU")
                self.assertIn(t("settings_title", app="VoiceType"), dlg.windowTitle())
                # Default speech language is 'keyboard' -> priority selector disabled until user switches to 'auto'
                self.assertEqual(dlg._lang_combo.currentData(), "keyboard")
                self.assertFalse(dlg._prio_lang_combo.isEnabled())
                dlg._select_combo_data(dlg._lang_combo, "auto")
                self.assertTrue(dlg._prio_lang_combo.isEnabled())
                self.assertEqual(dlg._prio_lang_combo.currentData(), "de")
                dlg._select_combo_data(dlg._lang_combo, "en")
                self.assertFalse(dlg._prio_lang_combo.isEnabled())
                dlg.close()
                dlg.deleteLater()
            tray.hide()
            tray.deleteLater()
            _QT_APP.processEvents()
        finally:
            set_language(prev)

    def test_explicit_priority_language_overrides_ui_language(self) -> None:
        self.assertGreaterEqual(len(priority_language_choices()), 21)
        prev = get_language()
        try:
            set_language("en")
            self.assertEqual(resolve_priority_language("auto"), "en")
            self.assertEqual(resolve_priority_language("ru"), "ru")
            self.assertEqual(resolve_priority_language("es"), "es")

            # Verify WhisperTranscriber honors explicit priority_language='ru' even when UI is English
            transcriber = WhisperTranscriber()
            calls: list[str | None] = []

            class FakeModel:
                def transcribe(self_inner, audio, **kwargs):
                    calls.append(kwargs.get("language"))
                    if kwargs.get("language") is None:
                        info = types.SimpleNamespace(
                            language="en",
                            language_probability=0.35,
                            duration_after_vad=1.0,
                            all_language_probs=[("en", 0.35), ("ru", 0.28)],
                        )
                        return iter([]), info
                    info = types.SimpleNamespace(
                        language="ru",
                        language_probability=1.0,
                        duration_after_vad=1.0,
                        all_language_probs=None,
                    )
                    return iter([types.SimpleNamespace(text="Привет", no_speech_prob=0.01)]), info

            transcriber._model = FakeModel()
            fake_speech = np.full((16000,), 0.08, dtype=np.float32)
            with patch("voicetype.core.speech.extract_speech_audio", return_value=fake_speech):
                res = transcriber.transcribe(fake_speech, language="auto", priority_language="ru")
            self.assertEqual(calls, [None, "ru"])
            self.assertEqual(res.text, "Привет")
            self.assertEqual(res.language, "ru")
        finally:
            set_language(prev)


if __name__ == "__main__":
    unittest.main()
