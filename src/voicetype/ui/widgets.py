"""Modern Hex-grade custom Qt widgets: ToggleSwitch, ChevronComboBox, SettingCard, ThemeSwatchCard."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from voicetype.ui.icons import make_line_pixmap
from voicetype.ui.theme import THEME_PRESETS, ThemePalette, blend_hex, contrast_text, resolve_theme


class ToggleSwitch(QAbstractButton):
    """Smooth modern pill toggle switch replacing legacy Qt checkboxes."""

    def __init__(self, text: str = "", parent=None, theme: Optional[ThemePalette] = None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setText(text)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._theme: ThemePalette = theme or resolve_theme()
        self._scale: float = 1.0
        self._pos: float = 0.0

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(130)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_anim_value)
        self.toggled.connect(self._animate_to_state)

    def _on_anim_value(self, val) -> None:
        self._pos = float(val)
        self.update()

    def _animate_to_state(self, checked: bool) -> None:
        target = 1.0 if checked else 0.0
        if not self.isVisible():
            self._anim.stop()
            self._pos = target
            self.update()
            return
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(target)
        self._anim.start()

    def setChecked(self, checked: bool) -> None:
        super().setChecked(checked)
        if not self.isVisible():
            self._pos = 1.0 if checked else 0.0
            self.update()

    def apply_theme(self, theme: ThemePalette, scale_pct: int = 100) -> None:
        self._theme = theme
        self._scale = max(0.8, min(1.5, scale_pct / 100.0))
        self.updateGeometry()
        self.update()

    def sizeHint(self) -> QSize:
        w = max(34, int(round(38 * self._scale)))
        h = max(19, int(round(21 * self._scale)))
        return QSize(w, h)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        th = self._theme
        w = float(self.width())
        h = float(self.height())
        r = h / 2.0

        off_bg = QColor(th.input_bg)
        on_bg = QColor(th.accent)
        t_val = max(0.0, min(1.0, self._pos))

        track_col = QColor(
            int(off_bg.red() + (on_bg.red() - off_bg.red()) * t_val),
            int(off_bg.green() + (on_bg.green() - off_bg.green()) * t_val),
            int(off_bg.blue() + (on_bg.blue() - off_bg.blue()) * t_val),
        )
        if not self.isEnabled():
            track_col.setAlpha(110)

        p.setBrush(track_col)
        border_col = QColor(th.accent if t_val > 0.5 else th.border_strong)
        if not self.isEnabled():
            border_col.setAlpha(90)
        p.setPen(QPen(border_col, 1.1))
        p.drawRoundedRect(QRectF(0.6, 0.6, w - 1.2, h - 1.2), r, r)

        # Circular thumb
        margin = max(2.5, h * 0.14)
        thumb_d = h - 2.0 * margin
        x_start = margin
        x_end = w - margin - thumb_d
        tx = x_start + (x_end - x_start) * t_val

        off_thumb = QColor(th.text_subtle if th.is_light else th.text_muted)
        on_thumb = QColor(th.accent_fg)
        thumb_col = QColor(
            int(off_thumb.red() + (on_thumb.red() - off_thumb.red()) * t_val),
            int(off_thumb.green() + (on_thumb.green() - off_thumb.green()) * t_val),
            int(off_thumb.blue() + (on_thumb.blue() - off_thumb.blue()) * t_val),
        )
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(thumb_col)
        p.drawEllipse(QRectF(tx, margin, thumb_d, thumb_d))
        p.end()


class ChevronComboBox(QComboBox):
    """Sleek QComboBox with zero width overflow and a crisp vector dropdown chevron."""

    def __init__(self, parent=None, theme: Optional[ThemePalette] = None) -> None:
        super().__init__(parent)
        self._theme: ThemePalette = theme or resolve_theme()
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.setMinimumContentsLength(10)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def apply_theme(self, theme: ThemePalette) -> None:
        self._theme = theme
        self.update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        col = QColor(self._theme.text_subtle if not self.isEnabled() else self._theme.text_muted)
        pen = QPen(col, 1.55, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        cx = self.width() - 14.0
        cy = self.height() / 2.0
        path = QPainterPath()
        path.moveTo(cx - 3.6, cy - 1.6)
        path.lineTo(cx, cy + 2.2)
        path.lineTo(cx + 3.6, cy - 1.6)
        p.drawPath(path)
        p.end()


class SettingRow(QWidget):
    """Clean Hex-style horizontal setting row: [Icon] Title + Subtitle   [Control]."""

    def __init__(
        self,
        title: str,
        control: QWidget,
        *,
        subtitle: str = "",
        icon_name: str = "",
        search_tags: str = "",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("SettingRow")
        self._icon_name = icon_name
        self._search_text = f"{title} {subtitle} {search_tags}".lower()

        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 9, 16, 9)
        lay.setSpacing(12)

        self._icon_lbl: Optional[QLabel] = None
        if icon_name:
            self._icon_lbl = QLabel()
            self._icon_lbl.setFixedSize(20, 20)
            self._icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lay.addWidget(self._icon_lbl, 0, Qt.AlignmentFlag.AlignVCenter)

        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(2)

        self._title_lbl = QLabel(title)
        self._title_lbl.setObjectName("RowTitle")
        self._title_lbl.setWordWrap(True)
        text_col.addWidget(self._title_lbl)

        self._sub_lbl: Optional[QLabel] = None
        if subtitle:
            self._sub_lbl = QLabel(subtitle)
            self._sub_lbl.setObjectName("RowSub")
            self._sub_lbl.setWordWrap(True)
            text_col.addWidget(self._sub_lbl)

        lay.addLayout(text_col, 1)
        lay.addWidget(control, 0, Qt.AlignmentFlag.AlignVCenter)

    def apply_theme(self, theme: ThemePalette) -> None:
        if self._icon_lbl is not None and self._icon_name:
            self._icon_lbl.setPixmap(make_line_pixmap(self._icon_name, theme.text_subtle, size=16))

    def matches_query(self, query: str) -> bool:
        q = (query or "").strip().lower()
        return (not q) or (q in self._search_text)


class SettingCard(QFrame):
    """Grouped rounded card containing SettingRow items separated by delicate 1px dividers."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self._v = QVBoxLayout(self)
        self._v.setContentsMargins(0, 2, 0, 2)
        self._v.setSpacing(0)
        self._rows: list[tuple[QWidget, Optional[QFrame]]] = []

    def add_row(self, row_widget: QWidget) -> QWidget:
        div: Optional[QFrame] = None
        if self._rows:
            div = QFrame()
            div.setObjectName("RowDivider")
            div.setFixedHeight(1)
            self._v.addWidget(div)
        self._v.addWidget(row_widget)
        self._rows.append((row_widget, div))
        return row_widget

    def sync_dividers(self) -> None:
        """Keep dividers neat even when conditional rows (e.g. Custom WAV) are hidden."""
        seen_visible = False
        for row_w, div in self._rows:
            vis = not row_w.isHidden()
            if div is not None:
                div.setVisible(vis and seen_visible)
            if vis:
                seen_visible = True

    def apply_theme(self, theme: ThemePalette) -> None:
        for row_w, _ in self._rows:
            if isinstance(row_w, SettingRow):
                row_w.apply_theme(theme)


class SliderValueControl(QWidget):
    """Modern sleek horizontal slider paired with a crisp value badge (replaces ugly QSpinBox)."""

    valueChanged = Signal(int)

    def __init__(
        self,
        minimum: int,
        maximum: int,
        value: int,
        *,
        step: int = 10,
        suffix: str = "",
        slider_width: int = 150,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._suffix = suffix
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(minimum, maximum)
        self.slider.setSingleStep(step)
        self.slider.setPageStep(step)
        self.slider.setValue(value)
        self.slider.setFixedWidth(slider_width)
        self.slider.setCursor(Qt.CursorShape.PointingHandCursor)

        self.value_lbl = QLabel(f"{value}{suffix}")
        self.value_lbl.setObjectName("ValueBadge")
        self.value_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.value_lbl.setMinimumWidth(56)

        self.slider.valueChanged.connect(self._on_changed)
        lay.addWidget(self.slider)
        lay.addWidget(self.value_lbl)

    def _on_changed(self, v: int) -> None:
        self.value_lbl.setText(f"{v}{self._suffix}")
        self.valueChanged.emit(v)

    def value(self) -> int:
        return int(self.slider.value())

    def setValue(self, v: int) -> None:
        self.slider.setValue(int(v))

    def setEnabled(self, enabled: bool) -> None:
        super().setEnabled(enabled)
        self.slider.setEnabled(enabled)


class ThemeSwatchCard(QPushButton):
    """Interactive visual theme tile showing a miniature preview of the theme palette."""

    def __init__(self, preset_key: str, label: str, parent=None) -> None:
        super().__init__(parent)
        self.preset_key = preset_key
        self._label = label
        self._selected = False
        self._outer_theme = resolve_theme()
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(56)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_selected(self, selected: bool, outer_theme: ThemePalette) -> None:
        self._selected = selected
        self._outer_theme = outer_theme
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        preset = THEME_PRESETS[self.preset_key]
        bg = QColor(preset["bg"])
        acc = QColor(preset["accent"])
        txt = QColor(preset["text"])
        rec = QColor(preset["recording"])
        surf = QColor(blend_hex(preset["bg"], "#FFFFFF", 0.08) if bg.lightness() < 140 else "#FFFFFF")

        rect = QRectF(1.5, 1.5, self.width() - 3.0, self.height() - 3.0)
        p.setBrush(bg)
        border_col = QColor(self._outer_theme.accent if self._selected else self._outer_theme.border_strong)
        p.setPen(QPen(border_col, 2.0 if self._selected else 1.0))
        p.drawRoundedRect(rect, 9.0, 9.0)

        # Miniature top accent bar + surface pill
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(surf)
        p.drawRoundedRect(QRectF(9, 9, self.width() - 18, 16), 4.0, 4.0)

        p.setBrush(acc)
        p.drawRoundedRect(QRectF(13, 13, 24, 8), 4.0, 4.0)

        p.setBrush(rec)
        p.drawEllipse(QPointF(self.width() - 17.0, 17.0), 3.5, 3.5)

        # Label at bottom
        f = self.font()
        f.setPointSizeF(8.1)
        f.setWeight(f.Weight.DemiBold if self._selected else f.Weight.Medium)
        p.setFont(f)
        p.setPen(txt)
        p.drawText(
            QRectF(9, 29, self.width() - 18, 20),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self._label,
        )
        p.end()


class ColorDotButton(QPushButton):
    """Tactile circular color swatch with crisp rim and contrast checkmark when selected."""

    def __init__(self, hex_color: str, tooltip: str = "", parent=None) -> None:
        super().__init__(parent)
        self.hex_color = hex_color.upper()
        self._selected = False
        self._outer_theme = resolve_theme()
        self.setToolTip(tooltip or self.hex_color)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(28, 28)

    def set_selected(self, selected: bool, outer_theme: ThemePalette) -> None:
        self._selected = bool(selected)
        self._outer_theme = outer_theme
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        cx = self.width() / 2.0
        cy = self.height() / 2.0

        # Active outer focus ring
        if self._selected:
            ring_col = QColor(self._outer_theme.accent)
            p.setPen(QPen(ring_col, 2.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(cx, cy), 12.2, 12.2)

        # Color fill circle with subtle contrast rim so pure black/white always stay crisp
        fill_col = QColor(self.hex_color)
        rim_col = QColor(255, 255, 255, 95) if fill_col.lightness() < 60 else QColor(15, 23, 42, 65)
        p.setBrush(fill_col)
        p.setPen(QPen(rim_col, 1.1))
        rad = 9.0 if self._selected else 9.8
        p.drawEllipse(QPointF(cx, cy), rad, rad)

        # Crisp contrast checkmark inside selected dot
        if self._selected:
            chk_col = QColor(contrast_text(self.hex_color))
            p.setPen(QPen(chk_col, 1.9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.setBrush(Qt.BrushStyle.NoBrush)
            path = QPainterPath()
            path.moveTo(cx - 3.6, cy + 0.2)
            path.lineTo(cx - 1.0, cy + 2.8)
            path.lineTo(cx + 3.8, cy - 2.6)
            p.drawPath(path)
        p.end()
