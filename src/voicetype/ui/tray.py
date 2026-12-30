"""System tray icon and context menu for VoiceType."""

from __future__ import annotations

from typing import Callable, List, Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QColor, QIcon, QPalette
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from voicetype import APP_NAME
from voicetype.i18n import t
from voicetype.ui.icons import make_app_icon
from voicetype.ui.theme import ThemePalette, blend_hex, contrast_text, resolve_theme
from voicetype.ui.window_chrome import apply_windows_chrome


def make_tray_icon(color_hex: str, fg_hex: Optional[str] = None) -> QIcon:
    """Render a crisp multi-resolution squircle microphone icon in the requested state color."""
    return make_app_icon(color_hex, fg_hex or contrast_text(color_hex))


class VoiceTray(QSystemTrayIcon):
    """System tray icon with dynamic state color, quick actions, and dictation history."""

    STATE_COLORS = {
        "idle": "#6366F1",
        "loading": "#F59E0B",
        "recording": "#EF4444",
        "transcribing": "#A855F7",
        "done": "#10B981",
        "error": "#F97316",
    }

    def __init__(
        self,
        *,
        on_toggle_recording: Callable[[], None],
        on_open_settings: Callable[[], None],
        on_toggle_floating: Callable[[], None],
        on_set_floating_mode: Callable[[str], None],
        on_toggle_auto_enter: Callable[[], None],
        on_unload_vram: Callable[[], None],
        on_check_updates: Callable[[], None],
        on_replay_history: Callable[[str], None],
        on_open_history: Optional[Callable[[], None]] = None,
        on_paste_last: Optional[Callable[[], None]] = None,
        on_quit: Callable[[], None] = lambda: None,
        theme: Optional[ThemePalette] = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._on_toggle_recording = on_toggle_recording
        self._on_open_settings = on_open_settings
        self._on_toggle_floating = on_toggle_floating
        self._on_set_floating_mode = on_set_floating_mode
        self._on_toggle_auto_enter = on_toggle_auto_enter
        self._on_unload_vram = on_unload_vram
        self._on_check_updates = on_check_updates
        self._on_replay_history = on_replay_history
        self._on_open_history = on_open_history
        self._on_paste_last = on_paste_last
        self._on_quit = on_quit
        self._paste_last_hk_label: str = "Ctrl+Alt+V"

        self._theme: ThemePalette = theme or resolve_theme()
        self._icons = self._build_state_icons(self._theme)
        self._last_state: str = "loading"
        self._last_is_visible: bool = True
        self._last_unload_enabled: bool = False
        self._last_history: List[str] = []

        self.setIcon(self._icons["loading"])
        self.setToolTip(t("tray_loading_tooltip", app=APP_NAME))

        self._menu = QMenu()
        self._menu_scale: int = 100
        self._menu.aboutToShow.connect(lambda: apply_windows_chrome(self._menu, self._theme))

        self._status_action = QAction(t("tray_loading_status"), self._menu)
        self._status_action.setEnabled(False)
        self._menu.addAction(self._status_action)
        self._menu.addSeparator()

        self._rec_action = QAction(t("tray_start_rec"), self._menu)
        self._rec_action.triggered.connect(self._on_toggle_recording)
        self._menu.addAction(self._rec_action)

        self._floating_action = QAction(t("tray_hide_float"), self._menu)
        self._floating_action.triggered.connect(self._on_toggle_floating)
        self._menu.addAction(self._floating_action)

        self._vis_menu = QMenu(t("tray_vis_menu"), self._menu)
        self._vis_menu.aboutToShow.connect(lambda: apply_windows_chrome(self._vis_menu, self._theme))
        self._vis_actions: dict[str, QAction] = {}
        for mode_key, i18n_key in [
            ("always", "tray_vis_always"),
            ("recording", "tray_vis_recording"),
            ("hidden", "tray_vis_hidden"),
        ]:
            act = QAction(t(i18n_key), self._vis_menu)
            act.setCheckable(True)
            act.triggered.connect(lambda checked=False, m=mode_key: self._on_set_floating_mode(m))
            self._vis_menu.addAction(act)
            self._vis_actions[mode_key] = act
        self._menu.addMenu(self._vis_menu)

        self._auto_enter_action = QAction(t("tray_auto_enter"), self._menu)
        self._auto_enter_action.setCheckable(True)
        self._auto_enter_action.setChecked(False)
        self._auto_enter_action.triggered.connect(self._on_toggle_auto_enter)
        self._menu.addAction(self._auto_enter_action)

        self._history_menu = QMenu(t("tray_history_menu"), self._menu)
        self._history_menu.aboutToShow.connect(lambda: apply_windows_chrome(self._history_menu, self._theme))
        self._menu.addMenu(self._history_menu)
        self.update_history([])

        self._apply_menu_style(100)

        self._paste_last_action = QAction(t("tray_paste_last", hk=self._paste_last_hk_label), self._menu)
        if self._on_paste_last is not None:
            self._paste_last_action.triggered.connect(self._on_paste_last)
        else:
            self._paste_last_action.setVisible(False)
        self._menu.addAction(self._paste_last_action)

        self._open_history_action = QAction(t("tray_open_history"), self._menu)
        if self._on_open_history is not None:
            self._open_history_action.triggered.connect(self._on_open_history)
        else:
            self._open_history_action.setVisible(False)
        self._menu.addAction(self._open_history_action)

        self._menu.addSeparator()

        self._unload_action = QAction(t("tray_unload_vram"), self._menu)
        self._unload_action.triggered.connect(self._on_unload_vram)
        self._menu.addAction(self._unload_action)

        self._update_action = QAction(t("tray_check_updates"), self._menu)
        self._update_action.triggered.connect(self._on_check_updates)
        self._menu.addAction(self._update_action)

        self._settings_action = QAction(t("tray_settings"), self._menu)
        self._settings_action.triggered.connect(self._on_open_settings)
        self._menu.addAction(self._settings_action)

        self._quit_action = QAction(t("tray_quit"), self._menu)
        self._quit_action.triggered.connect(self._on_quit)
        self._menu.addAction(self._quit_action)

        self.setContextMenu(self._menu)
        self.activated.connect(self._on_activated)

    def _build_state_icons(self, theme: ThemePalette) -> dict[str, QIcon]:
        colors = dict(self.STATE_COLORS)
        colors["idle"] = theme.accent
        colors["recording"] = theme.recording
        colors["transcribing"] = (
            blend_hex(theme.accent, "#000000", 0.14)
            if theme.is_light
            else blend_hex(theme.accent, "#FFFFFF", 0.20)
        )
        return {k: make_tray_icon(v) for k, v in colors.items()}

    def _build_menu_css(self, scale_pct: int) -> str:
        th = self._theme
        s = max(80, min(150, int(scale_pct or 100))) / 100.0
        pt = round(9.2 * s, 1)
        pad_v = max(6, int(round(7 * s)))
        pad_h = max(14, int(round(18 * s)))
        # Subtle theme-tinted menu surface so every color preset is unmistakable on right-click
        menu_bg = th.surface if th.is_light else blend_hex(th.surface, th.accent, 0.04)
        return f"""
            QMenu {{
                background-color: {menu_bg};
                color: {th.text};
                border: 1px solid {th.border_strong};
                padding: 6px;
                font-family: 'Segoe UI';
                font-size: {pt}pt;
            }}
            QMenu::item {{
                background-color: transparent;
                color: {th.text};
                padding: {pad_v}px {pad_h}px {pad_v}px {max(24, int(round(28 * s)))}px;
                margin: 1px 0px;
                border-radius: 6px;
            }}
            QMenu::item:selected {{
                background-color: {th.accent};
                color: {th.accent_fg};
            }}
            QMenu::item:disabled {{
                color: {th.text_subtle};
                background-color: transparent;
            }}
            QMenu::indicator {{
                width: 9px;
                height: 9px;
                margin-left: 9px;
                border-radius: 5px;
                border: 1px solid {th.border_strong};
                background-color: transparent;
            }}
            QMenu::indicator:checked {{
                background-color: {th.accent};
                border-color: {th.accent};
            }}
            QMenu::indicator:selected:checked {{
                background-color: {th.accent_fg};
                border-color: {th.accent_fg};
            }}
            QMenu::separator {{
                height: 1px;
                background: {th.divider};
                margin: 5px 8px;
            }}
        """

    def apply_theme(self, theme: ThemePalette) -> None:
        self._theme = theme
        self._icons = self._build_state_icons(theme)
        self.setIcon(self._icons.get(self._last_state, self._icons["idle"]))
        self._apply_menu_style(self._menu_scale)

    def _apply_menu_style(self, scale_pct: int) -> None:
        self._menu_scale = max(80, min(150, int(scale_pct or 100)))
        css = self._build_menu_css(self._menu_scale)
        th = self._theme
        pal = QPalette()
        pal.setColor(QPalette.ColorRole.Window, QColor(th.surface))
        pal.setColor(QPalette.ColorRole.WindowText, QColor(th.text))
        pal.setColor(QPalette.ColorRole.Highlight, QColor(th.accent))
        pal.setColor(QPalette.ColorRole.HighlightedText, QColor(th.accent_fg))
        for m in (self._menu, getattr(self, "_vis_menu", None), getattr(self, "_history_menu", None)):
            if m is None:
                continue
            m.setPalette(pal)
            m.setStyleSheet(css)
            st = m.style()
            if st is not None:
                st.unpolish(m)
                st.polish(m)
            apply_windows_chrome(m, th)
            m.update()

    def apply_scale(self, scale_pct: int) -> None:
        self._apply_menu_style(scale_pct)

    def retranslate_ui(self) -> None:
        """Refresh all tray menu labels immediately after a UI language change."""
        self._rec_action.setText(
            t("tray_stop_rec") if self._last_state == "recording" else t("tray_start_rec")
        )
        self._floating_action.setText(
            t("tray_hide_float") if self._last_is_visible else t("tray_show_float")
        )
        self._vis_menu.setTitle(t("tray_vis_menu"))
        self._vis_actions["always"].setText(t("tray_vis_always"))
        self._vis_actions["recording"].setText(t("tray_vis_recording"))
        self._vis_actions["hidden"].setText(t("tray_vis_hidden"))
        self._auto_enter_action.setText(t("tray_auto_enter"))
        self._history_menu.setTitle(t("tray_history_menu"))
        self._paste_last_action.setText(t("tray_paste_last", hk=self._paste_last_hk_label))
        self._open_history_action.setText(t("tray_open_history"))
        self.update_history(self._last_history)
        self.set_unload_enabled(self._last_unload_enabled)
        self._update_action.setText(t("tray_check_updates"))
        self._settings_action.setText(t("tray_settings"))
        self._quit_action.setText(t("tray_quit"))

    def context_menu(self) -> QMenu:
        return self._menu

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self._on_toggle_floating()
        elif reason == QSystemTrayIcon.ActivationReason.MiddleClick:
            self._on_open_settings()

    def set_paste_last_label(self, hk_label: str) -> None:
        self._paste_last_hk_label = hk_label or ""
        if self._paste_last_hk_label and self._on_paste_last is not None:
            self._paste_last_action.setText(t("tray_paste_last", hk=self._paste_last_hk_label))
            self._paste_last_action.setVisible(True)
        else:
            self._paste_last_action.setVisible(False)

    def set_state(self, state: str, tooltip: str, status_line: str) -> None:
        self._last_state = state
        self.setIcon(self._icons.get(state, self._icons["idle"]))
        self.setToolTip(tooltip)
        self._status_action.setText(status_line)
        self._rec_action.setText(t("tray_stop_rec") if state == "recording" else t("tray_start_rec"))

    def set_unload_enabled(self, enabled: bool) -> None:
        self._last_unload_enabled = enabled
        self._unload_action.setEnabled(enabled)
        self._unload_action.setText(
            t("tray_unload_vram") if enabled else t("tray_vram_free")
        )

    def sync_checks(self, floating_mode: str, is_visible: bool, auto_enter: bool) -> None:
        self._last_is_visible = is_visible
        self._floating_action.setText(
            t("tray_hide_float") if is_visible else t("tray_show_float")
        )
        for key, act in self._vis_actions.items():
            act.setChecked(key == floating_mode)
        self._auto_enter_action.setChecked(auto_enter)

    def update_history(self, items: List[str]) -> None:
        self._last_history = list(items)
        self._history_menu.clear()
        if not items:
            empty = QAction(t("tray_history_empty"), self._history_menu)
            empty.setEnabled(False)
            self._history_menu.addAction(empty)
            return
        for text in items[:10]:
            preview = text if len(text) <= 52 else text[:49] + "..."
            act = QAction(preview, self._history_menu)
            act.triggered.connect(lambda checked=False, t_item=text: self._on_replay_history(t_item))
            self._history_menu.addAction(act)
