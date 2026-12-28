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
from voicetype.core.speech import (  # noqa: E402
    WhisperTranscriber,
    _clean_text,
    choose_fallback_language,
    extract_speech_audio,
)
from voicetype.system.hotkeys import GlobalHotkeyManager, key_to_token  # noqa: E402
from voicetype.system.text_input import (  # noqa: E402
    is_valid_target_hwnd,
    restore_clipboard_snapshot,
    set_clipboard_text,
    snapshot_clipboard,
)
from voicetype.system.uninstall import find_whisper_model_dirs  # noqa: E402
from voicetype.system.updater import can_use_git_updater, is_newer_version  # noqa: E402
from voicetype.ui.floating_button import FloatingMicButton  # noqa: E402
from voicetype.ui.settings_dialog import SettingsDialog  # noqa: E402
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
            self.assertEqual(loaded.idle_unload_minutes, 10)
            self.assertTrue(loaded.auto_enter)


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
        self.assertEqual(_clean_text("Привет", 0.002), "")  # near-silence short phrase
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
        with patch("voicetype.core.speech.extract_speech_audio", return_value=fake_speech):
            res = transcriber.transcribe(fake_speech, language="auto")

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


class TestTextInput(unittest.TestCase):
    def test_is_valid_target_hwnd(self) -> None:
        self.assertFalse(is_valid_target_hwnd(0, ()))
        self.assertFalse(is_valid_target_hwnd(12345, (12345,)))
        with patch("voicetype.system.text_input.user32.IsWindow", return_value=1):
            with patch("voicetype.system.text_input.get_window_class_name", return_value="Shell_TrayWnd"):
                self.assertFalse(is_valid_target_hwnd(999, ()))
            with patch("voicetype.system.text_input.get_window_class_name", return_value="Chrome_WidgetWin_1"):
                self.assertTrue(is_valid_target_hwnd(999, ()))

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
        btn.close()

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


class TestUpdaterAndUninstall(unittest.TestCase):
    def test_is_newer_version_edge_cases(self) -> None:
        self.assertTrue(is_newer_version("1.10.0", "1.2.0"))
        self.assertFalse(is_newer_version("v1.1.0", "1.1.0"))
        self.assertTrue(is_newer_version("1.1.1", "1.1"))
        self.assertFalse(is_newer_version("1.0.9", "1.1.0"))

    def test_github_repo_configured_and_git_updater_detection(self) -> None:
        self.assertEqual(GITHUB_REPO, "Fobrog/VoiceType")
        self.assertRegex(APP_VERSION, r"^\d+\.\d+\.\d+$")
        # Frozen exe must never use git pull updater
        self.assertFalse(can_use_git_updater(APP_DIR, is_frozen=True))
        with tempfile.TemporaryDirectory() as td:
            self.assertFalse(can_use_git_updater(Path(td), is_frozen=False))

    def test_find_whisper_model_dirs(self) -> None:
        dirs = find_whisper_model_dirs()
        self.assertIsInstance(dirs, list)
        for d in dirs:
            self.assertTrue(d.is_dir())


if __name__ == "__main__":
    unittest.main()
