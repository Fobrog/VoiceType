"""Main application controller coordinating hotkeys, audio, Whisper, VRAM auto-unload, updates, UI, and injection."""

from __future__ import annotations

import logging
import threading
import time
from typing import List, Optional

from PySide6.QtCore import QObject, QPoint, QTimer, Signal
from PySide6.QtWidgets import QApplication, QMessageBox, QProgressDialog

from voicetype import APP_NAME, APP_VERSION, GITHUB_REPO
from voicetype.core.audio import AudioRecorder, play_cue, resolve_device_index
from voicetype.core.history import DictationHistoryStore
from voicetype.core.text_processing import process_dictated_text, should_auto_enter
from voicetype.config import APP_DIR, CONFIG_PATH, HISTORY_PATH, IS_FROZEN, AppConfig
from voicetype.i18n import resolve_priority_language, set_language, t
from voicetype.system.hotkeys import GlobalHotkeyManager, format_hotkey
from voicetype.system.text_input import (
    get_foreground_hwnd,
    get_keyboard_layout_language,
    get_window_process_name,
    inject_text,
    is_valid_target_hwnd,
    set_autostart,
)
from voicetype.core.speech import WhisperTranscriber
from voicetype.ui.floating_button import FloatingMicButton
from voicetype.ui.history_dialog import HistoryDialog
from voicetype.ui.icons import make_app_icon
from voicetype.ui.progress_window import ModelProgressWindow
from voicetype.ui.settings_dialog import SettingsDialog
from voicetype.ui.theme import ThemePalette, theme_from_config
from voicetype.ui.tray import VoiceTray
from voicetype.system.uninstall import delete_whisper_models, format_size, schedule_self_uninstall
from voicetype.system.updater import UpdateInfo, check_for_update, download_and_launch_installer

log = logging.getLogger("voicetype")


class VoiceController(QObject):
    """Thread-safe Qt controller wiring all VoiceType subsystems together."""

    # Cross-thread signals (from pynput / audio / worker threads into Qt main thread)
    _sig_start_recording = Signal()
    _sig_stop_recording = Signal()
    _sig_cancel_recording = Signal()
    _sig_toggle_recording = Signal()
    _sig_lock_changed = Signal(bool)
    _sig_paste_last = Signal()
    _sig_audio_level = Signal(float)
    _sig_model_status = Signal(str)
    _sig_model_progress = Signal(str, int, str)  # (stage, percent, detail)
    _sig_model_ready = Signal(str, bool)  # (backend_label, show_toast)
    _sig_model_error = Signal(str)
    _sig_transcription_status = Signal(str)
    _sig_transcription_done = Signal(str, float, str)
    _sig_transcription_error = Signal(str)
    _sig_update_found = Signal(object, bool)       # (UpdateInfo | None, manual)
    _sig_update_error = Signal(str, bool)          # (err, manual)
    _sig_update_progress = Signal(int)
    _sig_update_launched = Signal()

    def __init__(self, app: QApplication) -> None:
        super().__init__()
        self._app = app
        self._config = AppConfig.load()
        log.info(
            "Loading saved model '%s' (device=%s) from %s",
            self._config.model_size,
            self._config.device,
            CONFIG_PATH,
        )
        set_language(self._config.ui_language)
        self._history_store = DictationHistoryStore(
            HISTORY_PATH,
            retention_days=getattr(self._config, "history_retention_days", 7),
        )
        self._last_phrase: str = (self._history_store.recent_texts(1) or [""])[0]
        self._state: str = "loading"
        self._target_hwnd: Optional[int] = None
        self._recording_layout_lang: Optional[str] = None
        self._recording_app_name: str = ""
        self._settings_dialog: Optional[SettingsDialog] = None
        self._history_dialog: Optional[HistoryDialog] = None
        self._update_progress_dlg: Optional[QProgressDialog] = None
        self._transcribing: bool = False
        self._recording_started_at: float = 0.0
        self._last_activity: float = time.monotonic()

        # Core components
        device_idx = resolve_device_index(self._config.input_device, self._config.input_device_name)
        self._recorder = AudioRecorder(
            device=device_idx,
            on_level=lambda lvl: self._sig_audio_level.emit(lvl),
            keep_mic_warm=bool(getattr(self._config, "keep_mic_warm", True)),
            preroll_ms=int(getattr(self._config, "audio_preroll_ms", 450)),
            tail_ms=int(getattr(self._config, "audio_tail_ms", 200)),
        )
        self._recorder.warm_up()
        self._transcriber = WhisperTranscriber()

        # UI: Floating button + System tray (styled with saved color theme & HUD customization)
        initial_theme = theme_from_config(self._config)
        self._floating = FloatingMicButton(
            hotkey_label=format_hotkey(self._config.hotkey),
            theme=initial_theme,
            animation_style=getattr(self._config, "hud_animation", "dot_scope"),
            position_mode=getattr(self._config, "hud_position", "bottom"),
            hud_options=self._config.hud_options_dict(),
        )
        self._floating.set_active_language(self._resolve_hud_language())
        self._floating.restore_position(self._config.floating_x, self._config.floating_y)
        self._floating.clicked.connect(self._on_floating_clicked)
        self._floating.hide_requested.connect(self._on_floating_hide_clicked)
        self._floating.flash_finished.connect(self._on_flash_finished)
        self._floating.right_clicked.connect(self._on_floating_right_click)
        self._floating.position_changed.connect(self._on_floating_moved)

        self._tray = VoiceTray(
            on_toggle_recording=self.toggle_recording,
            on_open_settings=self.open_settings,
            on_toggle_floating=self.toggle_floating_visibility,
            on_set_floating_mode=self.set_floating_mode,
            on_toggle_auto_enter=self.toggle_auto_enter,
            on_unload_vram=lambda: self.unload_model_now(auto=False),
            on_check_updates=lambda: self.check_updates_async(manual=True),
            on_replay_history=self._replay_history_item,
            on_open_history=self.open_history,
            on_paste_last=self.paste_last_dictation,
            on_quit=self.shutdown,
            theme=initial_theme,
            parent=self,
        )
        self._tray.set_paste_last_label(format_hotkey(getattr(self._config, "paste_last_hotkey", "ctrl+alt+v")))
        self._tray.update_history(self._history_store.recent_texts(12))
        self._tray.apply_scale(self._config.ui_font_scale)
        self._tray.show()
        self._progress_win = ModelProgressWindow(
            scale_pct=self._config.ui_font_scale,
            theme=initial_theme,
        )
        self._progress_win.retry_requested.connect(
            lambda: self._load_model_async(show_toast=True, skip_warmup=False)
        )
        self._sync_floating_visibility()

        # Wire cross-thread signals
        self._sig_start_recording.connect(self.start_recording)
        self._sig_stop_recording.connect(self.stop_recording_and_transcribe)
        self._sig_cancel_recording.connect(self.cancel_recording)
        self._sig_toggle_recording.connect(self.toggle_recording)
        self._sig_lock_changed.connect(self._floating.set_locked)
        self._sig_paste_last.connect(self.paste_last_dictation)
        self._sig_audio_level.connect(self._floating.set_audio_level)
        self._sig_model_status.connect(self._on_model_status)
        self._sig_model_progress.connect(self._on_model_progress)
        self._sig_model_ready.connect(self._on_model_ready)
        self._sig_model_error.connect(self._on_model_error)
        self._sig_transcription_status.connect(self._on_transcription_status)
        self._sig_transcription_done.connect(self._on_transcription_done)
        self._sig_transcription_error.connect(self._on_transcription_error)
        self._sig_update_found.connect(self._on_update_check_result)
        self._sig_update_error.connect(self._on_update_check_error)
        self._sig_update_progress.connect(self._on_update_download_progress)
        self._sig_update_launched.connect(self._on_update_installer_launched)

        # Global hotkey manager (hybrid / hold / toggle + Esc cancel + Paste-Last)
        self._hotkeys = GlobalHotkeyManager(
            hotkey=self._config.hotkey,
            mode=self._config.trigger_mode,
            on_press_start=lambda: self._sig_start_recording.emit(),
            on_release_stop=lambda: self._sig_stop_recording.emit(),
            on_toggle=lambda: self._sig_toggle_recording.emit(),
            on_cancel=lambda: self._sig_cancel_recording.emit(),
            on_lock_changed=lambda locked: self._sig_lock_changed.emit(locked),
            paste_last_hotkey=getattr(self._config, "paste_last_hotkey", "ctrl+alt+v"),
            on_paste_last=lambda: self._sig_paste_last.emit(),
            is_recording_cb=lambda: self._recorder.is_recording,
        )
        self._hotkeys.start()

        # Track last external active window ONLY after history has items (zero idle polling on boot)
        self._fg_timer = QTimer(self)
        self._fg_timer.setInterval(1500)
        self._fg_timer.timeout.connect(self._track_external_foreground)

        # Idle VRAM auto-unload watchdog (checks every 15s while model is loaded or recording)
        self._idle_timer = QTimer(self)
        self._idle_timer.setInterval(15_000)
        self._idle_timer.timeout.connect(self._check_idle_unload)
        self._idle_timer.start()

        # Temporary bottom-pill preview timer when switching themes / recording colors in Settings
        self._preview_pill_timer = QTimer(self)
        self._preview_pill_timer.setSingleShot(True)
        self._preview_pill_timer.timeout.connect(self._end_pill_preview)

        # Ensure standard Qt alert/progress dialogs also follow the saved theme
        self._apply_app_popup_style(initial_theme)

        # Begin loading Whisper model asynchronously
        self._load_model_async(show_toast=True, skip_warmup=False)

        # Background GitHub update check (after 8 seconds)
        if self._config.auto_check_updates and self._effective_github_repo():
            QTimer.singleShot(8_000, lambda: self.check_updates_async(manual=False))

    def _effective_github_repo(self) -> str:
        return (self._config.github_repo or GITHUB_REPO or "").strip()

    def _play_cue(self, kind: str) -> None:
        cfg = self._config
        play_cue(
            kind,
            cfg.sound_effects,
            theme=getattr(cfg, "sound_theme", "thock"),
            volume=getattr(cfg, "sound_volume", 65),
            custom_start=getattr(cfg, "custom_start_sound", ""),
            custom_stop=getattr(cfg, "custom_stop_sound", ""),
        )

    def _own_hwnds(self) -> tuple[int, ...]:
        # Only non-input floating overlays are excluded so user can dictate into Settings/History fields too
        hwnds = [int(self._floating.winId())]
        if self._progress_win is not None:
            try:
                hwnds.append(int(self._progress_win.winId()))
            except Exception:
                pass
        return tuple(hwnds)

    def _effective_floating_mode(self) -> str:
        if self._config.floating_mode in ("always", "recording", "hidden"):
            return self._config.floating_mode
        return "always" if self._config.show_floating_button else "hidden"

    def _resolve_hud_language(self, layout_lang: Optional[str] = None) -> str:
        lang = (getattr(self._config, "language", "keyboard") or "keyboard").strip().lower()
        prio = getattr(self._config, "priority_language", "auto") or "auto"
        if lang == "keyboard":
            detected = layout_lang or get_keyboard_layout_language(self._target_hwnd)
            return detected or resolve_priority_language(prio)
        if lang == "auto":
            return resolve_priority_language(prio)
        if lang == "ru_en":
            return layout_lang or "ru_en"
        if lang == "auto_all":
            return layout_lang or "auto_all"
        return lang

    def _sync_floating_visibility(self) -> None:
        mode = self._effective_floating_mode()
        preview_active = hasattr(self, "_preview_pill_timer") and self._preview_pill_timer.isActive()
        if mode == "always":
            should_show = True
        elif mode == "recording":
            should_show = self._state != "idle" or preview_active
        else:
            should_show = preview_active and bool(getattr(self._floating, "_recording_preview_active", False))

        if should_show:
            if not self._floating.isVisible() or self._state in ("recording", "transcribing", "done", "error"):
                self._floating.show_without_focus()
        else:
            if self._floating.isVisible():
                if mode == "recording":
                    if not self._floating._hiding_anim:
                        self._floating.hide_animated(reset_to_idle=(self._state == "idle"))
                else:
                    self._floating.hide()

        self._tray.sync_checks(mode, should_show, self._config.auto_enter)
        self._tray.set_unload_enabled(self._transcriber.is_loaded)

    def _set_ui_state(self, state: str, short_msg: str = "", flash_ms: int = 0) -> None:
        self._state = state
        mode = self._effective_floating_mode()
        preview_active = hasattr(self, "_preview_pill_timer") and self._preview_pill_timer.isActive()
        defer_idle_until_hidden = (
            state == "idle"
            and mode != "always"
            and not preview_active
            and self._floating.isVisible()
        )
        if defer_idle_until_hidden:
            if mode == "recording":
                self._floating.hide_animated(reset_to_idle=True)
            else:
                self._floating.hide()
                self._floating.set_state("idle", short_msg, flash_ms=0)
        else:
            self._floating.set_state(state, short_msg, flash_ms=flash_ms)
            if state == "idle":
                self._floating.set_active_language(self._resolve_hud_language(self._recording_layout_lang))
        self._sync_floating_visibility()

        hk = format_hotkey(self._config.hotkey)
        if self._config.trigger_mode == "hybrid":
            mode_short = t("mode_short_hybrid")
        elif self._config.trigger_mode == "hold":
            mode_short = t("mode_short_hold")
        else:
            mode_short = t("mode_short_toggle")
        backend = self._transcriber.backend_label

        if state == "loading":
            status_line = short_msg or t("tray_loading_status")
            tooltip = f"{APP_NAME} — {status_line}"
        elif state == "recording":
            status_line = t("status_recording")
            tooltip = t("tooltip_recording", app=APP_NAME, hk=hk)
        elif state == "transcribing":
            status_line = short_msg or t("status_transcribing")
            tooltip = f"{APP_NAME} — {status_line}"
        elif state == "error":
            status_line = t("status_error", msg=short_msg)
            tooltip = f"{APP_NAME} — {status_line}"
        else:
            status_line = t("status_ready", backend=backend)
            tooltip = t("tooltip_ready", app=APP_NAME, hk=hk, mode=mode_short, backend=backend)

        self._tray.set_state(state, tooltip, status_line)

    # --- Model loading & VRAM auto-unload ---

    def _load_model_async(self, *, show_toast: bool = False, skip_warmup: bool = False, silent_ui: bool = False) -> None:
        if not silent_ui:
            self._set_ui_state("loading", t("float_loading_ai"))
            self._floating.set_load_progress(0, t("float_loading_pct", pct=0))
            self._progress_win.begin_load(t("float_loading_ai"), 0, "")

        model_size = self._config.model_size
        device = self._config.device
        compute_type = self._config.compute_type

        def worker() -> None:
            try:
                backend = self._transcriber.load(
                    model_size=model_size,
                    device=device,
                    compute_type=compute_type,
                    on_status=(None if silent_ui else (lambda s: self._sig_model_status.emit(s))),
                    on_progress=(
                        None
                        if silent_ui
                        else (lambda stg, pct, det: self._sig_model_progress.emit(stg, pct, det))
                    ),
                    skip_warmup=skip_warmup,
                )
                self._sig_model_ready.emit(backend, show_toast)
            except Exception as exc:
                log.exception("Failed to load Whisper model")
                self._sig_model_error.emit(str(exc))

        threading.Thread(target=worker, daemon=True).start()

    def _on_model_status(self, msg: str) -> None:
        if self._recorder.is_recording or self._transcribing:
            return
        if "CUDA" in msg:
            short = msg
        elif self._config.model_size in msg:
            short = t("float_loading_ai")
        else:
            short = msg
        self._set_ui_state("loading", short)

    def _on_model_progress(self, stage: str, percent: int, detail: str) -> None:
        self._progress_win.update_progress(stage, percent, detail)
        if self._recorder.is_recording or self._transcribing:
            return
        if percent >= 0:
            if "CUDA" in stage:
                pill_text = f"CUDA {percent}%"
            elif detail:
                pill_text = t("float_downloading", pct=percent)
            else:
                pill_text = t("float_loading_pct", pct=percent)
            status_line = f"{stage} ({percent}%)"
        else:
            pill_text = stage
            status_line = stage
        self._state = "loading"
        self._floating.set_state("loading", pill_text)
        self._floating.set_load_progress(percent, pill_text)
        self._sync_floating_visibility()
        self._tray.set_state("loading", f"{APP_NAME} — {status_line}", status_line)

    def _on_model_ready(self, backend: str, show_toast: bool) -> None:
        log.info("Whisper ready: %s", backend)
        self._last_activity = time.monotonic()
        if not CONFIG_PATH.exists():
            try:
                self._config.save()
            except OSError:
                log.warning("Failed to persist config.json on model ready", exc_info=True)
        self._progress_win.finish_and_close(delay_ms=750)
        if not self._idle_timer.isActive():
            self._idle_timer.start()
        if not self._recorder.is_recording and not self._transcribing:
            self._set_ui_state("idle")
        else:
            self._tray.set_unload_enabled(True)

        if show_toast:
            hk = format_hotkey(self._config.hotkey)
            mode_hint = t("mode_hint_hold") if self._config.trigger_mode in ("hold", "hybrid") else t("mode_hint_toggle")
            self._tray.showMessage(
                t("toast_ready_title", app=APP_NAME),
                t("toast_ready_body", mode_hint=mode_hint, hk=hk, backend=backend),
                self._tray.icon(),
                3500,
            )

    def _on_model_error(self, err: str) -> None:
        self._progress_win.show_error(err)
        self._set_ui_state("error", t("float_model_error"), flash_ms=4000)
        self._tray.showMessage(
            t("toast_model_err_title", app=APP_NAME),
            err[:220],
            self._tray.MessageIcon.Warning,
            5000,
        )

    def _track_external_foreground(self) -> None:
        fg = get_foreground_hwnd()
        if is_valid_target_hwnd(fg, self._own_hwnds()):
            self._target_hwnd = fg

    def _check_idle_unload(self) -> None:
        if self._recorder.is_recording and (time.monotonic() - self._recording_started_at) > 300.0:
            self.stop_recording_and_transcribe()
            return
        mins = int(self._config.idle_unload_minutes or 0)
        if mins <= 0:
            return
        if self._recorder.is_recording or self._transcribing or not self._transcriber.is_loaded:
            return
        idle_sec = time.monotonic() - self._last_activity
        if idle_sec >= mins * 60:
            self.unload_model_now(auto=True)

    def unload_model_now(self, *, auto: bool = False) -> None:
        if self._recorder.is_recording or self._transcribing:
            return
        if self._transcriber.unload():
            self._idle_timer.stop()
            self._set_ui_state("idle")
            if not auto:
                self._tray.showMessage(
                    t("toast_vram_freed_title", app=APP_NAME),
                    t("toast_vram_freed_body"),
                    self._tray.icon(),
                    3000,
                )

    # --- Recording & Transcription lifecycle ---

    def start_recording(self) -> None:
        if self._recorder.is_recording or self._transcribing:
            return
        if self._preview_pill_timer.isActive():
            self._preview_pill_timer.stop()
            self._floating.set_recording_preview(False)

        # Allow instant recording even if model was auto-unloaded (parallel wake-up!)
        if not self._transcriber.is_loaded:
            if not self._transcriber.has_loaded_once:
                if not self._transcriber.is_loading:
                    # Previous initial load failed -> retry cleanly instead of hanging forever!
                    self._load_model_async(show_toast=True, skip_warmup=False)
                else:
                    # Still downloading/loading -> show live progress window so user sees exact %
                    self._progress_win.reveal()
                return
            # Start reloading model in background WHILE the user speaks!
            if not self._transcriber.is_loading:
                self._load_model_async(show_toast=False, skip_warmup=True, silent_ui=True)

        # Remember currently focused external window, process name & keyboard layout before starting
        self._track_external_foreground()
        self._recording_app_name = get_window_process_name(self._target_hwnd or 0)
        if self._config.language == "keyboard":
            self._recording_layout_lang = get_keyboard_layout_language(self._target_hwnd)
        else:
            self._recording_layout_lang = None
        self._floating.set_active_language(self._resolve_hud_language(self._recording_layout_lang))

        try:
            self._recorder.start()
        except Exception as exc:
            log.exception("Mic start failed")
            self._play_cue("error")
            self._set_ui_state("error", t("float_no_mic"), flash_ms=2500)
            self._tray.showMessage(
                t("toast_mic_err_title", app=APP_NAME),
                t("toast_mic_err_body", err=exc),
                self._tray.MessageIcon.Warning,
                4000,
            )
            return

        now = time.monotonic()
        self._recording_started_at = now
        self._last_activity = now
        if not self._idle_timer.isActive():
            self._idle_timer.start()
        self._play_cue("start")
        self._set_ui_state("recording")

    def cancel_recording(self) -> None:
        self._hotkeys.clear_lock()
        if not self._recorder.is_recording:
            return
        self._recorder.cancel()
        self._set_ui_state("idle")

    def stop_recording_and_transcribe(self) -> None:
        self._hotkeys.clear_lock()
        if not self._recorder.is_recording:
            return

        audio = self._recorder.stop(capture_tail=True)
        self._play_cue("stop")

        if audio.size < 3200:  # < 0.2 sec
            self._set_ui_state("idle")
            return

        self._transcribing = True
        self._last_activity = time.monotonic()
        initial_msg = t("float_waking") if not self._transcriber.is_loaded else t("float_transcribing")
        self._set_ui_state("transcribing", initial_msg)

        lang = self._config.language
        prio_lang = self._config.priority_language
        if lang == "keyboard":
            detected_kl = (
                self._recording_layout_lang
                or get_keyboard_layout_language(self._target_hwnd)
            )
            if detected_kl:
                lang = detected_kl
            else:
                lang = resolve_priority_language(prio_lang)
        prompt = self._config.initial_prompt

        def worker() -> None:
            try:
                if not self._transcriber.is_loaded:
                    if not self._transcriber.is_loading:
                        self._transcriber.load(
                            model_size=self._config.model_size,
                            device=self._config.device,
                            compute_type=self._config.compute_type,
                            skip_warmup=True,
                        )
                    else:
                        self._transcriber.wait_until_loaded()
                    self._sig_transcription_status.emit(t("float_transcribing"))

                res = self._transcriber.transcribe(
                    audio,
                    language=lang,
                    initial_prompt=prompt,
                    priority_language=prio_lang,
                )
                self._sig_transcription_done.emit(res.text, res.elapsed_sec, res.language)
            except Exception as exc:
                log.exception("Transcription error")
                self._sig_transcription_error.emit(str(exc))

        threading.Thread(target=worker, daemon=True).start()

    def _on_transcription_status(self, msg: str) -> None:
        if self._transcribing:
            self._set_ui_state("transcribing", msg)

    def toggle_recording(self) -> None:
        if self._recorder.is_recording:
            self.stop_recording_and_transcribe()
        else:
            self.start_recording()

    def _on_floating_clicked(self) -> None:
        self.toggle_recording()

    def _on_floating_right_click(self, global_pos: QPoint) -> None:
        self._track_external_foreground()
        self._tray.context_menu().popup(global_pos)

    def _on_floating_moved(self, x: int, y: int) -> None:
        self._config.floating_x = x
        self._config.floating_y = y
        self._config.hud_position = "custom"
        self._config.save()

    def _on_transcription_done(self, text: str, elapsed: float, lang: str) -> None:
        self._transcribing = False
        self._last_activity = time.monotonic()
        if not text:
            self._set_ui_state("idle")
            return

        cfg = self._config
        app_name = self._recording_app_name or get_window_process_name(self._target_hwnd or 0)
        final_text = process_dictated_text(
            text,
            active_app=app_name,
            clean_fillers=bool(getattr(cfg, "clean_filler_words", False)),
            replacements=getattr(cfg, "word_replacements", None),
        )
        if not final_text:
            self._set_ui_state("idle")
            return

        log.info("Transcribed in %.2fs (lang=%s, chars=%d)", elapsed, lang or "auto", len(final_text))
        self._add_history(final_text, language=lang, app_name=app_name)

        target = self._target_hwnd
        own = self._own_hwnds()
        use_enter = should_auto_enter(
            cfg.auto_enter,
            app_name,
            getattr(cfg, "auto_enter_apps", ""),
        )

        def do_paste() -> None:
            ok = inject_text(
                final_text,
                auto_enter=use_enter,
                trailing_space=cfg.trailing_space,
                restore_clipboard=cfg.restore_clipboard,
                paste_delay_ms=cfg.paste_delay_ms,
                target_hwnd=target,
                own_hwnds=own,
            )
            if not ok:
                log.warning("inject_text returned False (clipboard busy or empty)")

        threading.Thread(target=do_paste, daemon=True).start()
        self._play_cue("done")
        self._set_ui_state("done", t("float_done"), flash_ms=1300)

    def _on_transcription_error(self, err: str) -> None:
        self._transcribing = False
        self._play_cue("error")
        self._set_ui_state("error", t("float_ai_error"), flash_ms=2600)
        self._tray.showMessage(
            t("toast_transcribe_err_title", app=APP_NAME),
            err[:220],
            self._tray.MessageIcon.Warning,
            4000,
        )

    def _add_history(self, text: str, *, language: str = "", app_name: str = "") -> None:
        self._last_phrase = text
        self._history_store.add(text, language=language, app_name=app_name)
        self._tray.update_history(self._history_store.recent_texts(12))
        if self._history_dialog is not None and self._history_dialog.isVisible():
            self._history_dialog.refresh()
        if self._settings_dialog is not None and self._settings_dialog.isVisible():
            self._settings_dialog._refresh_embedded_history()
        if not self._fg_timer.isActive():
            self._fg_timer.start()

    def paste_last_dictation(self) -> None:
        """Re-paste the most recent dictation into the active window (global Ctrl+Alt+V)."""
        phrase = self._last_phrase or (self._history_store.recent_texts(1) or [""])[0]
        if not phrase:
            return
        self._track_external_foreground()
        self._replay_history_item(phrase)

    def open_history(self) -> None:
        if self._history_dialog is not None and self._history_dialog.isVisible():
            self._history_dialog.refresh()
            self._history_dialog.raise_()
            self._history_dialog.activateWindow()
            return
        self._track_external_foreground()
        dlg = HistoryDialog(
            self._history_store,
            scale_pct=self._config.ui_font_scale,
            theme=theme_from_config(self._config),
            on_changed=lambda: self._tray.update_history(self._history_store.recent_texts(12)),
        )
        self._history_dialog = dlg
        dlg.paste_requested.connect(self._replay_history_item)
        dlg.finished.connect(lambda: setattr(self, "_history_dialog", None))
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    def _replay_history_item(self, text: str) -> None:
        cfg = self._config
        target = self._target_hwnd
        own = self._own_hwnds()
        threading.Thread(
            target=lambda: inject_text(
                text,
                auto_enter=cfg.auto_enter,
                trailing_space=cfg.trailing_space,
                restore_clipboard=cfg.restore_clipboard,
                paste_delay_ms=120,
                target_hwnd=target,
                own_hwnds=own,
                force_restore_target=True,
            ),
            daemon=True,
        ).start()
        self._set_ui_state("done", t("float_done"), flash_ms=1100)

    # --- Floating visibility & quick toggles ---

    def _on_flash_finished(self) -> None:
        if self._state in ("done", "error"):
            self._set_ui_state("idle")

    def _on_floating_hide_clicked(self) -> None:
        self.set_floating_mode("hidden", notify=True)

    def set_floating_mode(self, mode: str, notify: bool = False) -> None:
        self._config.floating_mode = mode
        self._config.show_floating_button = mode != "hidden"
        self._config.save()
        self._sync_floating_visibility()
        if notify and mode == "hidden":
            hk = format_hotkey(self._config.hotkey)
            self._tray.showMessage(
                t("toast_hidden_title", app=APP_NAME),
                t("toast_hidden_body", hk=hk),
                self._tray.icon(),
                3000,
            )

    def toggle_floating_visibility(self) -> None:
        if self._floating.isVisible() and self._effective_floating_mode() == "always":
            self.set_floating_mode("hidden")
        elif self._effective_floating_mode() == "hidden":
            self.set_floating_mode("always")
        elif self._floating.isVisible():
            self.set_floating_mode("hidden")
        else:
            self.set_floating_mode("always")

    def toggle_auto_enter(self) -> None:
        self._config.auto_enter = not self._config.auto_enter
        self._config.save()
        self._sync_floating_visibility()

    # --- GitHub Auto-Updater ---

    def check_updates_async(self, *, manual: bool = False) -> None:
        repo = self._effective_github_repo()
        if not repo:
            if manual:
                QMessageBox.information(
                    self._settings_dialog,
                    t("upd_title", app=APP_NAME),
                    t("upd_not_configured", ver=APP_VERSION),
                )
            return

        def worker() -> None:
            try:
                info = check_for_update(
                    repo,
                    APP_VERSION,
                    project_dir=APP_DIR,
                    is_frozen=IS_FROZEN,
                )
                self._sig_update_found.emit(info, manual)
            except Exception as exc:
                log.warning("Update check failed: %s", exc)
                self._sig_update_error.emit(str(exc), manual)

        threading.Thread(target=worker, daemon=True).start()

    def _on_update_check_result(self, info: Optional[UpdateInfo], manual: bool) -> None:
        if info is None:
            if manual:
                QMessageBox.information(
                    self._settings_dialog,
                    t("upd_title", app=APP_NAME),
                    t("upd_latest", ver=APP_VERSION),
                )
            return

        size_str = f" ({format_size(info.size_bytes)})" if info.size_bytes else ""
        notes_preview = t("upd_whats_new", notes=info.notes[:400]) if info.notes else ""
        if info.kind == "restart":
            prompt = t("upd_prompt_restart", app=APP_NAME, new_ver=info.version, cur_ver=APP_VERSION)
        elif info.kind == "git":
            prompt = t("upd_prompt_git", new_ver=info.version, cur_ver=APP_VERSION, notes=notes_preview)
        else:
            prompt = t(
                "upd_prompt_release",
                new_ver=info.version,
                cur_ver=APP_VERSION,
                size=size_str,
                notes=notes_preview,
            )

        ans = QMessageBox.question(
            self._settings_dialog,
            t("upd_avail_title", app=APP_NAME),
            prompt,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if ans == QMessageBox.StandardButton.Yes:
            self._start_update_download(info)

    def _on_update_check_error(self, err: str, manual: bool) -> None:
        if self._update_progress_dlg is not None:
            self._update_progress_dlg.close()
            self._update_progress_dlg = None
        if manual:
            QMessageBox.warning(
                self._settings_dialog,
                t("upd_err_title", app=APP_NAME),
                t("upd_err_body", err=err),
            )

    def _start_update_download(self, info: UpdateInfo) -> None:
        if info.kind == "restart":
            label = t("upd_prog_restart", app=APP_NAME, ver=info.version)
        elif info.kind == "git":
            label = t("upd_prog_git", app=APP_NAME, ver=info.version)
        else:
            label = t("upd_prog_download", app=APP_NAME, ver=info.version)
        dlg = QProgressDialog(label, None, 0, 100, self._settings_dialog)
        dlg.setWindowTitle(t("upd_prog_title", app=APP_NAME))
        dlg.setMinimumDuration(0)
        dlg.setValue(0)
        dlg.show()
        self._update_progress_dlg = dlg

        def worker() -> None:
            try:
                download_and_launch_installer(
                    info,
                    on_progress=lambda pct: self._sig_update_progress.emit(pct),
                    project_dir=APP_DIR,
                )
                self._sig_update_launched.emit()
            except Exception as exc:
                log.exception("Update download failed")
                self._sig_update_error.emit(str(exc), True)

        threading.Thread(target=worker, daemon=True).start()

    def _on_update_download_progress(self, pct: int) -> None:
        if self._update_progress_dlg is not None:
            self._update_progress_dlg.setValue(pct)

    def _on_update_installer_launched(self) -> None:
        if self._update_progress_dlg is not None:
            self._update_progress_dlg.close()
            self._update_progress_dlg = None
        self.shutdown()

    # --- Settings & Uninstall ---

    def _apply_app_popup_style(self, theme: ThemePalette) -> None:
        """Theme standard Qt popups (QMessageBox / QProgressDialog) without affecting custom frameless widgets."""
        self._app.setStyleSheet(
            f"""
            QMessageBox, QProgressDialog {{
                background-color: {theme.bg};
                color: {theme.text};
                font-family: 'Segoe UI';
            }}
            QMessageBox QLabel, QProgressDialog QLabel {{
                color: {theme.text};
            }}
            QMessageBox QPushButton, QProgressDialog QPushButton {{
                background-color: {theme.btn_bg};
                color: {theme.text};
                border: 1px solid {theme.border_strong};
                border-radius: 7px;
                padding: 5px 14px;
                min-width: 72px;
                font-weight: 600;
            }}
            QMessageBox QPushButton:hover, QProgressDialog QPushButton:hover {{
                background-color: {theme.accent};
                color: {theme.accent_fg};
                border-color: {theme.accent};
            }}
            """
        )

    def _end_pill_preview(self) -> None:
        mode = self._effective_floating_mode()
        if self._floating._recording_preview_active and not self._recorder.is_recording and not self._transcribing:
            if mode == "recording" and self._state == "idle" and self._floating.isVisible():
                self._floating.hide_animated(reset_to_idle=True)
                self._sync_floating_visibility()
                return
            if mode == "hidden" and self._state == "idle":
                self._floating.hide()
            self._floating.set_recording_preview(False)
        self._sync_floating_visibility()

    def _apply_theme_to_ui(
        self,
        theme: ThemePalette,
        *,
        preview_pill: bool = False,
        preview_recording: bool = False,
    ) -> None:
        self._app.setWindowIcon(make_app_icon(theme.accent, theme.accent_fg))
        self._apply_app_popup_style(theme)
        self._floating.apply_theme(theme)
        self._floating.repaint()
        self._tray.apply_theme(theme)
        self._progress_win.apply_theme(theme)
        if self._history_dialog is not None:
            self._history_dialog.apply_theme(theme)
        if preview_recording and not self._recorder.is_recording and not self._transcribing and self._state == "idle":
            if self._effective_floating_mode() != "hidden":
                self._floating.set_recording_preview(True)
                self._preview_pill_timer.start(3500)
                self._floating.show_without_focus()
        elif preview_pill and self._state == "idle" and self._effective_floating_mode() != "hidden":
            if self._floating._recording_preview_active:
                self._floating.set_recording_preview(False)
            if self._effective_floating_mode() == "recording":
                self._preview_pill_timer.start(3500)
            self._floating.show_without_focus()

    def _on_hud_preview_changed(self, opts: dict) -> None:
        if not isinstance(opts, dict):
            return
        self._floating.apply_hud_options(opts)
        self._floating.set_active_language(self._resolve_hud_language())
        if not self._recorder.is_recording and not self._transcribing and self._state == "idle":
            self._floating.set_recording_preview(True)
            self._preview_pill_timer.start(3500)
            self._floating.show_without_focus()
            self._floating.repaint()

    def open_settings(self) -> None:
        if self._settings_dialog is not None and self._settings_dialog.isVisible():
            self._settings_dialog.raise_()
            self._settings_dialog.activateWindow()
            return

        dlg = SettingsDialog(
            self._config,
            self._transcriber.backend_label,
            history_count=len(self._history_store.entries()),
            history_store=self._history_store,
        )
        self._settings_dialog = dlg
        dlg.config_saved.connect(self._apply_new_config)
        dlg.theme_preview_changed.connect(lambda th: self._apply_theme_to_ui(th, preview_pill=True))
        dlg.recording_preview_changed.connect(
            lambda th: self._apply_theme_to_ui(th, preview_recording=True)
        )
        if hasattr(dlg, "hud_preview_changed"):
            dlg.hud_preview_changed.connect(self._on_hud_preview_changed)
        dlg.hotkey_capture_changed.connect(self._hotkeys.set_paused)
        dlg.uninstall_requested.connect(self._handle_uninstall_request)
        dlg.check_updates_requested.connect(lambda: self.check_updates_async(manual=True))
        dlg.open_history_requested.connect(self.open_history)
        dlg.paste_history_requested.connect(self._replay_history_item)
        dlg.history_changed.connect(lambda: self._tray.update_history(self._history_store.recent_texts(12)))
        dlg.finished.connect(self._on_settings_closed)
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    def _on_settings_closed(self) -> None:
        self._settings_dialog = None
        self._hotkeys.set_paused(False)
        self._preview_pill_timer.stop()
        mode = self._effective_floating_mode()
        if mode != "always" and self._state == "idle" and self._floating.isVisible():
            self._floating.hide()
        if self._floating._recording_preview_active and not self._recorder.is_recording:
            self._floating.set_recording_preview(False)
        # Ensure live theme & HUD previews revert cleanly if user clicked Cancel
        self._apply_theme_to_ui(theme_from_config(self._config), preview_pill=False)
        self._floating.apply_hud_options(self._config.hud_options_dict())
        self._floating.restore_position(self._config.floating_x, self._config.floating_y)
        self._floating.set_active_language(self._resolve_hud_language())
        self._sync_floating_visibility()

    def _apply_new_config(self, new_cfg: AppConfig) -> None:
        old_model = self._config.model_size
        old_device = self._config.device

        # Guard against empty/None model_size or device ever overwriting the user's saved selection
        if not isinstance(new_cfg.model_size, str) or not new_cfg.model_size.strip():
            new_cfg.model_size = old_model or AppConfig().model_size
        else:
            new_cfg.model_size = new_cfg.model_size.strip()
        if not isinstance(new_cfg.device, str) or not new_cfg.device.strip():
            new_cfg.device = old_device or "auto"

        new_cfg.floating_x = self._config.floating_x
        new_cfg.floating_y = self._config.floating_y
        self._config = new_cfg
        self._config.save()
        if new_cfg.model_size != old_model or new_cfg.device != old_device:
            log.info(
                "Saved model '%s' (device=%s, previous='%s') to %s",
                self._config.model_size,
                self._config.device,
                old_model,
                CONFIG_PATH,
            )

        set_language(new_cfg.ui_language)
        self._history_store.set_retention_days(getattr(new_cfg, "history_retention_days", 7))
        self._tray.update_history(self._history_store.recent_texts(12))
        self._tray.set_paste_last_label(format_hotkey(getattr(new_cfg, "paste_last_hotkey", "")))
        self._apply_theme_to_ui(theme_from_config(new_cfg))
        self._tray.retranslate_ui()
        self._tray.apply_scale(new_cfg.ui_font_scale)
        self._progress_win.retranslate_ui()
        self._progress_win.apply_scale(new_cfg.ui_font_scale)
        self._hotkeys.update(
            new_cfg.hotkey,
            new_cfg.trigger_mode,
            paste_last_hotkey=getattr(new_cfg, "paste_last_hotkey", ""),
        )
        self._floating.set_hotkey_label(format_hotkey(new_cfg.hotkey))
        self._floating.apply_hud_options(new_cfg.hud_options_dict())
        self._floating.set_position_mode(
            getattr(new_cfg, "hud_position", "bottom"),
            new_cfg.floating_x,
            new_cfg.floating_y,
        )
        self._floating.set_active_language(self._resolve_hud_language())
        self._floating.update()
        self._sync_floating_visibility()

        dev_idx = resolve_device_index(new_cfg.input_device, new_cfg.input_device_name)
        self._recorder.configure(
            device=dev_idx,
            update_device=True,
            keep_mic_warm=bool(getattr(new_cfg, "keep_mic_warm", True)),
            preroll_ms=int(getattr(new_cfg, "audio_preroll_ms", 450)),
            tail_ms=int(getattr(new_cfg, "audio_tail_ms", 200)),
        )
        set_autostart(new_cfg.autostart, APP_DIR)

        loaded_model = getattr(self._transcriber, "_model_size", "")
        if (
            new_cfg.model_size != old_model
            or new_cfg.device != old_device
            or (self._transcriber.is_loaded and loaded_model and loaded_model != new_cfg.model_size)
            or (
                not self._transcriber.is_loaded
                and not self._transcriber.is_sleeping
                and not self._transcriber.is_loading
            )
        ):
            self._load_model_async(show_toast=False, skip_warmup=False)
        elif not self._transcriber.is_loading and not self._recorder.is_recording and not self._transcribing:
            self._set_ui_state("idle")

    def _handle_uninstall_request(self, remove_models: bool, remove_app_dir: bool) -> None:
        if remove_app_dir:
            schedule_self_uninstall(remove_models=remove_models, remove_app_dir=True)
            self.shutdown()
        elif remove_models:
            delete_whisper_models()
            self._tray.showMessage(
                t("toast_models_deleted_title", app=APP_NAME),
                t("toast_models_deleted_body"),
                self._tray.icon(),
                3500,
            )

    def shutdown(self) -> None:
        self._fg_timer.stop()
        self._idle_timer.stop()
        self._hotkeys.stop()
        self._recorder.close()
        self._transcriber.unload()
        if self._history_dialog is not None:
            self._history_dialog.close()
        self._progress_win.close()
        self._tray.hide()
        self._floating.close()
        self._app.quit()
