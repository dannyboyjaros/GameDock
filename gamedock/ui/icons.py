"""Vector icons drawn with QPainter (no image assets, themeable)."""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

from .theme import COLORS


def _path_round_rect(x: float, y: float, w: float, h: float, r: float) -> QPainterPath:
    path = QPainterPath()
    path.addRoundedRect(QRectF(x, y, w, h), r, r)
    return path


def _draw(name: str, painter: QPainter) -> None:
    p = painter
    if name == "search":
        p.drawEllipse(QPointF(10.5, 10.5), 6.2, 6.2)
        p.drawLine(QPointF(15.2, 15.2), QPointF(20, 20))
    elif name == "settings":
        p.drawEllipse(QPointF(12, 12), 3.2, 3.2)
        for angle in range(0, 360, 45):
            import math
            rad = math.radians(angle)
            x1, y1 = 12 + 6.2 * math.cos(rad), 12 + 6.2 * math.sin(rad)
            x2, y2 = 12 + 9.0 * math.cos(rad), 12 + 9.0 * math.sin(rad)
            p.drawLine(QPointF(x1, y1), QPointF(x2, y2))
    elif name == "download":
        p.drawLine(QPointF(12, 3.5), QPointF(12, 15))
        p.drawPolyline([QPointF(7, 10), QPointF(12, 15), QPointF(17, 10)])
        p.drawLine(QPointF(5, 19.5), QPointF(19, 19.5))
    elif name == "copy":
        p.drawPath(_path_round_rect(9, 9, 11, 11, 2.4))
        path = QPainterPath()
        path.moveTo(15, 6.5)
        path.lineTo(15, 5.5)
        path.quadTo(15, 4, 13.5, 4)
        path.lineTo(5.5, 4)
        path.quadTo(4, 4, 4, 5.5)
        path.lineTo(4, 13.5)
        path.quadTo(4, 15, 5.5, 15)
        path.lineTo(6.5, 15)
        p.drawPath(path)
    elif name == "external":
        p.drawLine(QPointF(13, 4), QPointF(20, 4))
        p.drawLine(QPointF(20, 4), QPointF(20, 11))
        p.drawLine(QPointF(20, 4), QPointF(11, 13))
        path = QPainterPath()
        path.moveTo(16, 14)
        path.lineTo(16, 18.5)
        path.quadTo(16, 20, 14.5, 20)
        path.lineTo(5.5, 20)
        path.quadTo(4, 20, 4, 18.5)
        path.lineTo(4, 9.5)
        path.quadTo(4, 8, 5.5, 8)
        path.lineTo(10, 8)
        p.drawPath(path)
    elif name == "link":
        path1 = QPainterPath()
        path1.moveTo(9.5, 14.5)
        path1.lineTo(7, 17)
        path1.arcTo(QRectF(2.2, 12.2, 7.6, 7.6), 135, 180)
        path1.lineTo(9.5, 14.5)
        p.drawPath(path1)
        path2 = QPainterPath()
        path2.moveTo(14.5, 9.5)
        path2.lineTo(17, 7)
        path2.arcTo(QRectF(14.2, 2.2, 7.6, 7.6), 315, 180)
        path2.lineTo(14.5, 9.5)
        p.drawPath(path2)
        p.drawLine(QPointF(9, 15), QPointF(15, 9))
    elif name == "check":
        p.drawPolyline([QPointF(4.5, 12.5), QPointF(9.5, 17.5), QPointF(19.5, 6.5)])
    elif name == "close":
        p.drawLine(QPointF(6, 6), QPointF(18, 18))
        p.drawLine(QPointF(18, 6), QPointF(6, 18))
    elif name == "refresh":
        path = QPainterPath()
        path.arcMoveTo(QRectF(4, 4, 16, 16), 40)
        path.arcTo(QRectF(4, 4, 16, 16), 40, 280)
        p.drawPath(path)
        p.drawPolyline([QPointF(15.2, 3.2), QPointF(20.2, 4.2), QPointF(19.4, 9.2)])
    elif name == "folder":
        path = QPainterPath()
        path.moveTo(3.5, 7)
        path.lineTo(3.5, 6)
        path.quadTo(3.5, 4.5, 5, 4.5)
        path.lineTo(9, 4.5)
        path.lineTo(11, 7)
        path.lineTo(19, 7)
        path.quadTo(20.5, 7, 20.5, 8.5)
        path.lineTo(20.5, 18)
        path.quadTo(20.5, 19.5, 19, 19.5)
        path.lineTo(5, 19.5)
        path.quadTo(3.5, 19.5, 3.5, 18)
        path.closeSubpath()
        p.drawPath(path)
    elif name == "plug":
        p.drawLine(QPointF(9, 3.5), QPointF(9, 7))
        p.drawLine(QPointF(15, 3.5), QPointF(15, 7))
        path = QPainterPath()
        path.moveTo(6.5, 7)
        path.lineTo(17.5, 7)
        path.lineTo(17.5, 11)
        path.quadTo(17.5, 16, 12, 16)
        path.quadTo(6.5, 16, 6.5, 11)
        path.closeSubpath()
        p.drawPath(path)
        p.drawLine(QPointF(12, 16), QPointF(12, 20.5))
    elif name == "sparkles":
        for cx, cy, r in ((9, 8, 5.5), (17, 5, 3.0), (16.5, 15, 3.6)):
            path = QPainterPath()
            path.moveTo(cx, cy - r)
            path.quadTo(cx + r * 0.18, cy - r * 0.18, cx + r, cy)
            path.quadTo(cx + r * 0.18, cy + r * 0.18, cx, cy + r)
            path.quadTo(cx - r * 0.18, cy + r * 0.18, cx - r, cy)
            path.quadTo(cx - r * 0.18, cy - r * 0.18, cx, cy - r)
            p.drawPath(path)
    elif name == "browser":
        p.drawEllipse(QPointF(12, 12), 8.5, 8.5)
        p.drawLine(QPointF(3.5, 12), QPointF(20.5, 12))
        path = QPainterPath()
        path.moveTo(12, 3.5)
        path.quadTo(6.5, 8, 6.5, 12)
        path.quadTo(6.5, 16, 12, 20.5)
        path.quadTo(17.5, 16, 17.5, 12)
        path.quadTo(17.5, 8, 12, 3.5)
        p.drawPath(path)
    elif name == "chevron_right":
        p.drawPolyline([QPointF(9, 5), QPointF(16.5, 12), QPointF(9, 19)])
    elif name == "chevron_left":
        p.drawPolyline([QPointF(15, 5), QPointF(7.5, 12), QPointF(15, 19)])
    elif name == "chevron_down":
        p.drawPolyline([QPointF(5, 9), QPointF(12, 16.5), QPointF(19, 9)])
    elif name == "chevron_up":
        p.drawPolyline([QPointF(5, 15), QPointF(12, 7.5), QPointF(19, 15)])
    elif name == "trash":
        p.drawLine(QPointF(4, 6.5), QPointF(20, 6.5))
        p.drawLine(QPointF(9, 6.5), QPointF(9, 4.5))
        p.drawLine(QPointF(15, 6.5), QPointF(15, 4.5))
        path = QPainterPath()
        path.moveTo(6, 6.5)
        path.lineTo(7, 19.5)
        path.quadTo(7.1, 20.5, 8.1, 20.5)
        path.lineTo(15.9, 20.5)
        path.quadTo(16.9, 20.5, 17, 19.5)
        path.lineTo(18, 6.5)
        p.drawPath(path)
        p.drawLine(QPointF(10, 10), QPointF(10, 17))
        p.drawLine(QPointF(14, 10), QPointF(14, 17))
    elif name == "lock":
        p.drawPath(_path_round_rect(5.5, 10.5, 13, 9.5, 2.2))
        path = QPainterPath()
        path.moveTo(8.5, 10.5)
        path.lineTo(8.5, 8)
        path.quadTo(8.5, 4.5, 12, 4.5)
        path.quadTo(15.5, 4.5, 15.5, 8)
        path.lineTo(15.5, 10.5)
        p.drawPath(path)
        p.drawEllipse(QPointF(12, 15.2), 1.1, 1.1)
    elif name == "key":
        p.drawEllipse(QPointF(8.5, 9), 4.5, 4.5)
        p.drawLine(QPointF(11.8, 12.3), QPointF(19.5, 20))
        p.drawLine(QPointF(16.5, 17), QPointF(18.5, 15))
        p.drawLine(QPointF(18.5, 19), QPointF(20.5, 17))
    elif name == "alert":
        path = QPainterPath()
        path.moveTo(12, 3.5)
        path.lineTo(21, 19.5)
        path.lineTo(3, 19.5)
        path.closeSubpath()
        p.drawPath(path)
        p.drawLine(QPointF(12, 9.5), QPointF(12, 14))
        p.drawEllipse(QPointF(12, 16.8), 0.9, 0.9)
    elif name == "info":
        p.drawEllipse(QPointF(12, 12), 8.5, 8.5)
        p.drawLine(QPointF(12, 11), QPointF(12, 17))
        p.drawEllipse(QPointF(12, 7.6), 0.95, 0.95)
    elif name == "grid":
        p.drawPath(_path_round_rect(4, 4, 6.5, 6.5, 1.6))
        p.drawPath(_path_round_rect(13.5, 4, 6.5, 6.5, 1.6))
        p.drawPath(_path_round_rect(4, 13.5, 6.5, 6.5, 1.6))
        p.drawPath(_path_round_rect(13.5, 13.5, 6.5, 6.5, 1.6))
    elif name == "queue":
        p.drawPath(_path_round_rect(3.5, 4.5, 17, 15, 2.5))
        p.drawLine(QPointF(7, 9), QPointF(17, 9))
        p.drawLine(QPointF(7, 12.5), QPointF(17, 12.5))
        p.drawLine(QPointF(7, 16), QPointF(13, 16))
    elif name == "play":
        path = QPainterPath()
        path.moveTo(7, 4.5)
        path.lineTo(19, 12)
        path.lineTo(7, 19.5)
        path.closeSubpath()
        p.drawPath(path)
    elif name == "shield":
        path = QPainterPath()
        path.moveTo(12, 3)
        path.lineTo(20, 6)
        path.lineTo(20, 12)
        path.quadTo(20, 18, 12, 21)
        path.quadTo(4, 18, 4, 12)
        path.lineTo(4, 6)
        path.closeSubpath()
        p.drawPath(path)
    elif name == "gamepad":
        p.drawPath(_path_round_rect(3, 8, 18, 10, 4.5))
        p.drawLine(QPointF(8.5, 11), QPointF(8.5, 15))
        p.drawLine(QPointF(6.5, 13), QPointF(10.5, 13))
        p.drawEllipse(QPointF(15.5, 11.5), 0.9, 0.9)
        p.drawEllipse(QPointF(17.8, 14), 0.9, 0.9)
    elif name == "copy_link":
        p.drawEllipse(QPointF(8, 16), 3.6, 3.6)
        p.drawEllipse(QPointF(16, 8), 3.6, 3.6)
        p.drawLine(QPointF(10.5, 13.5), QPointF(13.5, 10.5))


@lru_cache(maxsize=256)
def _pixmap_cached(name: str, color: str, size: int) -> QPixmap:
    scale = 3
    pm = QPixmap(size * scale, size * scale)
    pm.setDevicePixelRatio(scale)
    pm.fill(Qt.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.scale(size / 24.0, size / 24.0)
    pen = QPen(QColor(color))
    pen.setWidthF(1.75)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.NoBrush)
    _draw(name, painter)
    painter.end()
    return pm


def pixmap(name: str, color: str | QColor = COLORS.muted, size: int = 18) -> QPixmap:
    """Render a themed vector icon (cached by glyph, colour and size)."""
    try:
        color_name = QColor(color).name(QColor.HexArgb)
    except Exception:
        color_name = str(color)
    return _pixmap_cached(name, color_name, int(size))


def icon(name: str, color: str | QColor = COLORS.muted, size: int = 18) -> QIcon:
    return QIcon(pixmap(name, color, size))


@lru_cache(maxsize=32)
def _app_pixmap(size: int) -> QPixmap:
    from PySide6.QtGui import QLinearGradient, QBrush

    scale = 2
    pm = QPixmap(size * scale, size * scale)
    pm.setDevicePixelRatio(scale)
    pm.fill(Qt.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.scale(size / 128.0, size / 128.0)

    # Rounded gradient tile.
    gradient = QLinearGradient(0, 4, 128, 124)
    gradient.setColorAt(0.0, QColor("#9A8BFF"))
    gradient.setColorAt(0.5, QColor("#6C5CE7"))
    gradient.setColorAt(1.0, QColor("#16B894"))
    tile = QPainterPath()
    tile.addRoundedRect(QRectF(5, 5, 118, 118), 30, 30)
    painter.fillPath(tile, QBrush(gradient))

    # Soft top highlight for depth.
    highlight = QLinearGradient(0, 5, 0, 64)
    highlight.setColorAt(0.0, QColor(255, 255, 255, 46))
    highlight.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.fillPath(tile, QBrush(highlight))

    # Bold download glyph.  Small sizes drop the tray so the mark stays crisp.
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(0, 0, 0, 45))
    _draw_glyph(painter, size, offset=QPointF(1.6, 1.6))
    painter.setBrush(QColor(255, 255, 255, 242))
    _draw_glyph(painter, size, offset=QPointF(0, 0))
    painter.end()
    return pm


def _draw_glyph(painter: QPainter, size: int, offset: QPointF) -> None:
    pen = QPen(painter.brush().color())
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    if size < 40:
        pen.setWidthF(13)
        painter.setPen(pen)
        painter.drawLine(QPointF(64, 28) + offset, QPointF(64, 78) + offset)
        painter.drawPolyline([
            QPointF(40, 52) + offset, QPointF(64, 80) + offset, QPointF(88, 52) + offset,
        ])
    else:
        pen.setWidthF(9.5)
        painter.setPen(pen)
        painter.drawLine(QPointF(64, 28) + offset, QPointF(64, 74) + offset)
        painter.drawPolyline([
            QPointF(42, 54) + offset, QPointF(64, 78) + offset, QPointF(86, 54) + offset,
        ])
        painter.drawLine(QPointF(41, 96) + offset, QPointF(87, 96) + offset)


@lru_cache(maxsize=4)
def app_icon() -> QIcon:
    icon_set = QIcon()
    for size in (16, 20, 24, 32, 40, 48, 64, 96, 128, 256):
        icon_set.addPixmap(_app_pixmap(size))
    return icon_set
