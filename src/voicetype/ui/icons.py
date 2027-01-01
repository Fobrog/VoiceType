"""Crisp vector app icon and minimalist Lucide-style monochrome UI icons (zero external assets)."""

from __future__ import annotations

import math
from typing import Optional

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QIcon,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)

from voicetype.ui.theme import blend_hex, contrast_text

_APP_ICON_SIZES = (16, 20, 24, 32, 48, 64, 128, 256)


def paint_app_icon(
    painter: QPainter,
    size: float,
    *,
    accent_hex: str = "#5B5FF6",
    bg_top_hex: Optional[str] = None,
    bg_bot_hex: Optional[str] = None,
    fg_hex: Optional[str] = None,
) -> None:
    """Paint the sleek VoiceType squircle app mark into [0..size, 0..size]."""
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

    pad = size * 0.055
    rect = QRectF(pad, pad, size - 2.0 * pad, size - 2.0 * pad)
    radius = rect.width() * 0.27

    top_col = QColor(bg_top_hex or blend_hex(accent_hex, "#FFFFFF", 0.14))
    bot_col = QColor(bg_bot_hex or blend_hex(accent_hex, "#090B1A", 0.34))
    fg_col = QColor(fg_hex or contrast_text(accent_hex))

    # Rounded squircle body with soft studio gradient
    body = QPainterPath()
    body.addRoundedRect(rect, radius, radius)
    grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
    grad.setColorAt(0.0, top_col)
    grad.setColorAt(1.0, bot_col)
    painter.fillPath(body, grad)

    # Subtle top-edge inner glass rim (gives crisp depth on both dark and light taskbars)
    rim_pen = QPen(QColor(255, 255, 255, 58), max(0.8, size * 0.022))
    painter.setPen(rim_pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    rim_inset = max(0.6, size * 0.015)
    painter.drawRoundedRect(
        rect.adjusted(rim_inset, rim_inset, -rim_inset, -rim_inset),
        max(1.0, radius - rim_inset),
        max(1.0, radius - rim_inset),
    )

    # Minimalist studio microphone centered with generous breathing room
    cx = size * 0.50
    cap_w = size * 0.19
    cap_h = size * 0.315
    cap_top = size * 0.215

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(fg_col)
    painter.drawRoundedRect(
        QRectF(cx - cap_w / 2.0, cap_top, cap_w, cap_h),
        cap_w / 2.0,
        cap_w / 2.0,
    )

    stroke = max(1.3, size * 0.058)
    pen = QPen(fg_col, stroke, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    arc_w = size * 0.37
    arc_h = size * 0.32
    arc_top = size * 0.30
    painter.drawArc(QRectF(cx - arc_w / 2.0, arc_top, arc_w, arc_h), 180 * 16, 180 * 16)

    stem_top = arc_top + arc_h
    stem_bot = size * 0.76
    painter.drawLine(QPointF(cx, stem_top), QPointF(cx, stem_bot))
    base_half = size * 0.105
    painter.drawLine(QPointF(cx - base_half, stem_bot), QPointF(cx + base_half, stem_bot))

    painter.restore()


def render_app_image(size: int, *, accent_hex: str = "#5B5FF6", fg_hex: Optional[str] = None) -> QImage:
    """Render the VoiceType app icon to an ARGB32 QImage at exact pixel dimensions."""
    img = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    paint_app_icon(p, float(size), accent_hex=accent_hex, fg_hex=fg_hex)
    p.end()
    return img


def make_app_pixmap(
    logical_size: int = 24,
    *,
    accent_hex: str = "#5B5FF6",
    fg_hex: Optional[str] = None,
    dpr: float = 2.0,
) -> QPixmap:
    """Render a crisp HiDPI QPixmap of the VoiceType squircle logo."""
    px = max(16, int(round(logical_size * dpr)))
    pix = QPixmap.fromImage(render_app_image(px, accent_hex=accent_hex, fg_hex=fg_hex))
    pix.setDevicePixelRatio(dpr)
    return pix


def make_app_icon(accent_hex: str = "#5B5FF6", fg_hex: Optional[str] = None) -> QIcon:
    """Build a multi-resolution QIcon for Windows taskbar, dialogs, and system tray."""
    icon = QIcon()
    for sz in _APP_ICON_SIZES:
        icon.addPixmap(QPixmap.fromImage(render_app_image(sz, accent_hex=accent_hex, fg_hex=fg_hex)))
    return icon


def make_line_pixmap(name: str, color_hex: str, size: int = 16, dpr: float = 2.0) -> QPixmap:
    """Render a clean 24x24-viewbox Lucide-style monochrome vector line icon."""
    px = max(12, int(round(size * dpr)))
    img = QImage(px, px, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)

    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    scale = px / 24.0
    p.scale(scale, scale)

    col = QColor(color_hex)
    pen = QPen(col, 1.85, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    if name == "sliders":
        p.drawLine(QPointF(4, 6), QPointF(20, 6))
        p.drawLine(QPointF(4, 12), QPointF(20, 12))
        p.drawLine(QPointF(4, 18), QPointF(20, 18))
        p.setBrush(col)
        p.drawEllipse(QPointF(9, 6), 2.1, 2.1)
        p.drawEllipse(QPointF(16, 12), 2.1, 2.1)
        p.drawEllipse(QPointF(11, 18), 2.1, 2.1)
    elif name == "palette":
        p.drawEllipse(QRectF(3.5, 3.5, 17, 17))
        p.setBrush(col)
        p.setPen(Qt.PenStyle.NoPen)
        for x, y in ((9, 9.2), (14.8, 9.2), (8.6, 14.5), (15.4, 14.2)):
            p.drawEllipse(QPointF(x, y), 1.5, 1.5)
    elif name == "volume":
        path = QPainterPath()
        path.moveTo(4, 9.5)
        path.lineTo(8, 9.5)
        path.lineTo(13, 5.5)
        path.lineTo(13, 18.5)
        path.lineTo(8, 14.5)
        path.lineTo(4, 14.5)
        path.closeSubpath()
        p.drawPath(path)
        p.drawArc(QRectF(12.5, 8.2, 5.2, 7.6), -55 * 16, 110 * 16)
        p.drawArc(QRectF(14.0, 5.5, 7.2, 13.0), -55 * 16, 110 * 16)
    elif name == "text":
        p.drawLine(QPointF(5, 6), QPointF(19, 6))
        p.drawLine(QPointF(12, 6), QPointF(12, 19))
        p.drawLine(QPointF(9, 19), QPointF(15, 19))
    elif name == "history":
        p.drawArc(QRectF(4.2, 4.2, 15.6, 15.6), -40 * 16, 290 * 16)
        p.drawLine(QPointF(4.2, 8.5), QPointF(4.2, 4.5))
        p.drawLine(QPointF(4.2, 8.5), QPointF(8.2, 8.5))
        p.drawLine(QPointF(12, 8.2), QPointF(12, 12.2))
        p.drawLine(QPointF(12, 12.2), QPointF(15.2, 14.0))
    elif name == "cpu":
        p.drawRoundedRect(QRectF(6.5, 6.5, 11, 11), 2.2, 2.2)
        p.drawRoundedRect(QRectF(9.5, 9.5, 5, 5), 1.0, 1.0)
        for pos in (9.5, 14.5):
            p.drawLine(QPointF(pos, 3.5), QPointF(pos, 6.2))
            p.drawLine(QPointF(pos, 17.8), QPointF(pos, 20.5))
            p.drawLine(QPointF(3.5, pos), QPointF(6.2, pos))
            p.drawLine(QPointF(17.8, pos), QPointF(20.5, pos))
    elif name == "keyboard":
        p.drawRoundedRect(QRectF(2.8, 6.0, 18.4, 12.0), 2.5, 2.5)
        for x in (6.5, 10.0, 13.5, 17.0):
            p.drawPoint(QPointF(x, 10.0))
        p.drawLine(QPointF(7.5, 14.2), QPointF(16.5, 14.2))
    elif name == "mode":
        p.drawRoundedRect(QRectF(3.0, 7.2, 18.0, 9.6), 4.8, 4.8)
        p.setBrush(col)
        p.drawEllipse(QPointF(16.0, 12.0), 2.6, 2.6)
    elif name == "globe":
        p.drawEllipse(QRectF(3.5, 3.5, 17, 17))
        p.drawEllipse(QRectF(8.2, 3.5, 7.6, 17))
        p.drawLine(QPointF(4.0, 12.0), QPointF(20.0, 12.0))
    elif name == "sparkles":
        path = QPainterPath()
        path.moveTo(12, 3.5)
        path.quadTo(12.5, 11.5, 20.5, 12)
        path.quadTo(12.5, 12.5, 12, 20.5)
        path.quadTo(11.5, 12.5, 3.5, 12)
        path.quadTo(11.5, 11.5, 12, 3.5)
        p.drawPath(path)
    elif name == "mic":
        p.drawRoundedRect(QRectF(9.0, 3.8, 6.0, 9.6), 3.0, 3.0)
        p.drawArc(QRectF(6.2, 7.5, 11.6, 9.5), 180 * 16, 180 * 16)
        p.drawLine(QPointF(12.0, 17.0), QPointF(12.0, 20.2))
        p.drawLine(QPointF(8.8, 20.2), QPointF(15.2, 20.2))
    elif name == "wave":
        heights = (4.0, 9.0, 13.5, 7.5, 11.0, 5.0)
        for i, h in enumerate(heights):
            x = 4.5 + i * 3.0
            p.drawLine(QPointF(x, 12.0 - h / 2.0), QPointF(x, 12.0 + h / 2.0))
    elif name == "monitor":
        p.drawRoundedRect(QRectF(3.2, 4.5, 17.6, 11.6), 2.2, 2.2)
        p.drawLine(QPointF(12.0, 16.1), QPointF(12.0, 19.5))
        p.drawLine(QPointF(8.0, 19.5), QPointF(16.0, 19.5))
    elif name == "search":
        p.drawEllipse(QRectF(4.2, 4.2, 12.2, 12.2))
        p.drawLine(QPointF(14.8, 14.8), QPointF(19.8, 19.8))
    elif name == "refresh":
        p.drawArc(QRectF(4.5, 4.5, 15, 15), 35 * 16, 290 * 16)
        p.drawLine(QPointF(19.2, 5.2), QPointF(19.2, 9.4))
        p.drawLine(QPointF(15.0, 9.4), QPointF(19.2, 9.4))
    elif name == "play":
        path = QPainterPath()
        path.moveTo(7.5, 5.5)
        path.lineTo(18.5, 12.0)
        path.lineTo(7.5, 18.5)
        path.closeSubpath()
        p.setBrush(col)
        p.drawPath(path)
    elif name == "close":
        p.drawLine(QPointF(6.5, 6.5), QPointF(17.5, 17.5))
        p.drawLine(QPointF(17.5, 6.5), QPointF(6.5, 17.5))
    elif name == "minimize":
        p.drawLine(QPointF(6.0, 12.0), QPointF(18.0, 12.0))
    elif name == "chevron_down":
        path = QPainterPath()
        path.moveTo(6.5, 9.5)
        path.lineTo(12.0, 15.0)
        path.lineTo(17.5, 9.5)
        p.drawPath(path)
    elif name == "trash":
        p.drawLine(QPointF(4.5, 7.0), QPointF(19.5, 7.0))
        p.drawLine(QPointF(9.5, 4.5), QPointF(14.5, 4.5))
        p.drawRoundedRect(QRectF(6.5, 7.0, 11.0, 12.5), 1.6, 1.6)
        p.drawLine(QPointF(10.0, 10.5), QPointF(10.0, 16.0))
        p.drawLine(QPointF(14.0, 10.5), QPointF(14.0, 16.0))
    elif name == "clipboard":
        p.drawRoundedRect(QRectF(5.5, 5.2, 13.0, 15.0), 2.0, 2.0)
        p.drawRoundedRect(QRectF(8.8, 3.4, 6.4, 3.2), 1.2, 1.2)
    elif name == "enter":
        path = QPainterPath()
        path.moveTo(18.5, 6.5)
        path.lineTo(18.5, 13.5)
        path.lineTo(6.0, 13.5)
        p.drawPath(path)
        p.drawLine(QPointF(9.5, 10.0), QPointF(6.0, 13.5))
        p.drawLine(QPointF(9.5, 17.0), QPointF(6.0, 13.5))
    elif name == "check":
        path = QPainterPath()
        path.moveTo(5.0, 12.5)
        path.lineTo(10.0, 17.5)
        path.lineTo(19.0, 7.0)
        p.drawPath(path)
    elif name == "check_circle":
        fill = QColor(col)
        fill.setAlpha(42)
        p.setBrush(fill)
        p.setPen(QPen(col, 1.75, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawEllipse(QRectF(3.2, 3.2, 17.6, 17.6))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(col, 2.15, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        path = QPainterPath()
        path.moveTo(7.8, 12.3)
        path.lineTo(10.8, 15.3)
        path.lineTo(16.5, 9.0)
        p.drawPath(path)
    elif name == "download":
        p.drawLine(QPointF(12.0, 4.5), QPointF(12.0, 15.0))
        path = QPainterPath()
        path.moveTo(7.5, 10.8)
        path.lineTo(12.0, 15.3)
        path.lineTo(16.5, 10.8)
        p.drawPath(path)
        p.drawLine(QPointF(5.0, 19.2), QPointF(19.0, 19.2))
    elif name == "update":
        p.drawArc(QRectF(4.5, 4.5, 15, 15), 25 * 16, 145 * 16)
        p.drawArc(QRectF(4.5, 4.5, 15, 15), 205 * 16, 145 * 16)
        p.drawLine(QPointF(18.5, 6.0), QPointF(18.5, 10.0))
        p.drawLine(QPointF(14.5, 10.0), QPointF(18.5, 10.0))
        p.drawLine(QPointF(5.5, 18.0), QPointF(5.5, 14.0))
        p.drawLine(QPointF(5.5, 14.0), QPointF(9.5, 14.0))
    elif name == "clock":
        p.drawEllipse(QRectF(3.6, 3.6, 16.8, 16.8))
        p.drawLine(QPointF(12.0, 7.6), QPointF(12.0, 12.2))
        p.drawLine(QPointF(12.0, 12.2), QPointF(15.4, 14.2))
    elif name == "shapes":
        p.drawRoundedRect(QRectF(3.2, 7.0, 17.6, 10.0), 5.0, 5.0)
        p.setBrush(col)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QPointF(8.2, 12.0), 1.8, 1.8)
    elif name == "resize":
        p.drawLine(QPointF(4.5, 12.0), QPointF(19.5, 12.0))
        p.drawLine(QPointF(7.8, 8.6), QPointF(4.5, 12.0))
        p.drawLine(QPointF(7.8, 15.4), QPointF(4.5, 12.0))
        p.drawLine(QPointF(16.2, 8.6), QPointF(19.5, 12.0))
        p.drawLine(QPointF(16.2, 15.4), QPointF(19.5, 12.0))
    elif name == "opacity":
        p.drawEllipse(QRectF(4.0, 4.0, 16.0, 16.0))
        p.setBrush(col)
        p.setPen(Qt.PenStyle.NoPen)
        half = QPainterPath()
        half.moveTo(12.0, 4.0)
        half.arcTo(QRectF(4.0, 4.0, 16.0, 16.0), 90, -180)
        half.closeSubpath()
        p.drawPath(half)
    else:
        # Subtle dot fallback
        p.setBrush(col)
        p.drawEllipse(QPointF(12.0, 12.0), 3.0, 3.0)

    p.end()
    pix = QPixmap.fromImage(img)
    pix.setDevicePixelRatio(dpr)
    return pix


def make_line_icon(name: str, color_hex: str, size: int = 16) -> QIcon:
    return QIcon(make_line_pixmap(name, color_hex, size=size))
