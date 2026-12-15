"""Reusable widgets for the GameDock UI."""

from __future__ import annotations

import hashlib
from functools import lru_cache

from PySide6.QtCore import (
    QEasingCurve,
    QPoint,
    QPointF,
    QPropertyAnimation,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..models import SearchResult
from .icons import icon, pixmap
from .theme import COLORS, accent_colors


# --------------------------------------------------------------------- layout
class FlowLayout(QLayout):
    """A wrapping layout (Qt's classic FlowLayout)."""

    def __init__(self, parent=None, margin: int = 0, h_spacing: int = 16, v_spacing: int = 16) -> None:
        super().__init__(parent)
        self._items = []
        self._h = h_spacing
        self._v = v_spacing
        self._hints: dict[object, QSize] = {}
        self._fixed_sizes: dict[object, QSize] = {}
        self.setContentsMargins(margin, margin, margin, margin)

    def addItem(self, item) -> None:  # noqa: N802
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index):  # noqa: N802
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index):  # noqa: N802
        if 0 <= index < len(self._items):
            item = self._items.pop(index)
            self._hints.pop(id(item), None)
            widget = item.widget() if item is not None else None
            if widget is not None:
                self._fixed_sizes.pop(widget, None)
            return item
        return None

    def invalidate(self) -> None:  # noqa: N802
        self._hints.clear()
        super().invalidate()

    def expandingDirections(self):  # noqa: N802
        return Qt.Orientations(Qt.Orientation(0))

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return self._do_layout(QRect(0, 0, width, 0), test_only=True)

    def setGeometry(self, rect: QRect) -> None:  # noqa: N802
        super().setGeometry(rect)
        self._do_layout(rect, test_only=False)

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.minimumSize()

    def _item_hint(self, item) -> QSize:
        widget = item.widget()
        if widget is not None:
            fixed = self._fixed_sizes.get(widget)
            if fixed is not None:
                return fixed
            if widget.width() > 0 and widget.height() > 0 and widget.minimumSize() == widget.maximumSize():
                fixed = widget.size()
                self._fixed_sizes[widget] = fixed
                return fixed
        hint = self._hints.get(id(item))
        if hint is None:
            hint = item.sizeHint()
            self._hints[id(item)] = hint
        return hint

    def minimumSize(self) -> QSize:  # noqa: N802
        size = QSize()
        for item in self._items:
            size = size.expandedTo(self._item_hint(item))
        margins = self.contentsMargins()
        size += QSize(margins.left() + margins.right(), margins.top() + margins.bottom())
        return size

    def _do_layout(self, rect: QRect, test_only: bool) -> int:
        margins = self.contentsMargins()
        effective = rect.adjusted(margins.left(), margins.top(), -margins.right(), -margins.bottom())
        x, y = effective.x(), effective.y()
        line_height = 0
        for item in self._items:
            widget = item.widget()
            if widget is not None and widget.isHidden():
                continue
            hint = self._item_hint(item)
            next_x = x + hint.width() + self._h
            if next_x - self._h > effective.right() + 1 and line_height > 0:
                x = effective.x()
                y = y + line_height + self._v
                next_x = x + hint.width() + self._h
                line_height = 0
            if not test_only:
                target = QRect(QPoint(x, y), hint)
                if widget is None or widget.geometry() != target:
                    item.setGeometry(target)
            x = next_x
            line_height = max(line_height, hint.height())
        return y + line_height - rect.y() + margins.bottom()


class CardGrid(QWidget):
    """Lightweight wrapping grid for the fixed-size game cards.

    A QLayout-based flow grid re-measures and repositions every item whenever
    one card is added or shown, which becomes quadratic over a large batch.
    This widget keeps the card list itself and only moves the cards that
    actually need it, so adding a result is O(1) and filtering is one pass.
    """

    def __init__(self, spacing: int = 16, cell_width: int = 202,
                 cell_height: int = 332, parent=None) -> None:
        super().__init__(parent)
        self._cards: list[QWidget] = []
        self._spacing = spacing
        self._cell_w = cell_width
        self._cell_h = cell_height
        self._cols = 1
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setFixedHeight(0)

    # ------------------------------------------------------------ Qt hooks
    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self.relayout()

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(self.width() or 800, self.height())

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return QSize(0, self.height())

    # ------------------------------------------------------------- public
    def cards(self) -> list[QWidget]:
        return list(self._cards)

    def count(self) -> int:
        return len(self._cards)

    def _columns(self) -> int:
        width = self.width()
        if width <= 0:
            return 1
        return max(1, (width + self._spacing) // (self._cell_w + self._spacing))

    def _position_for(self, visible_index: int, cols: int) -> tuple[int, int]:
        row, col = divmod(visible_index, cols)
        return (
            col * (self._cell_w + self._spacing),
            row * (self._cell_h + self._spacing),
        )

    def _visible_count(self) -> int:
        return sum(1 for card in self._cards if not card.isHidden())

    def _apply_height(self, visible_count: int) -> None:
        cols = max(1, self._cols)
        rows = (visible_count + cols - 1) // cols if visible_count else 0
        height = rows * self._cell_h + max(0, rows - 1) * self._spacing
        if self.height() != height:
            self.setFixedHeight(height)

    def add_card(self, card: QWidget) -> None:
        self._cards.append(card)
        card.setParent(self)
        if card.width() <= 0 or card.height() <= 0:
            card.resize(self._cell_w, self._cell_h)
        self._cols = self._columns()
        visible_before = self._visible_count() - (0 if card.isHidden() else 1)
        x, y = self._position_for(visible_before, self._cols)
        if card.geometry() != QRect(x, y, card.width(), card.height()):
            card.setGeometry(x, y, card.width(), card.height())
        card.show()
        self._apply_height(visible_before + 1)

    def remove_card(self, card: QWidget) -> None:
        try:
            self._cards.remove(card)
        except ValueError:
            pass
        self.relayout()

    def set_cards(self, cards: list[QWidget]) -> None:
        self._cards = list(cards)
        self.relayout()

    def clear(self) -> None:
        self._cards.clear()
        self._apply_height(0)

    def relayout(self) -> None:
        self._cols = self._columns()
        visible_index = 0
        for card in self._cards:
            if card.isHidden():
                continue
            x, y = self._position_for(visible_index, self._cols)
            width = card.width() or self._cell_w
            height = card.height() or self._cell_h
            if card.geometry() != QRect(x, y, width, height):
                card.setGeometry(x, y, width, height)
            visible_index += 1
        self._apply_height(visible_index)


class FlowWidget(QWidget):
    """A widget whose height follows its FlowLayout (needed inside scroll areas)."""

    def __init__(self, layout: FlowLayout, parent=None) -> None:
        super().__init__(parent)
        self.setLayout(layout)
        policy = QSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        layout = self.layout()
        return layout.heightForWidth(width) if layout else 0

    def sizeHint(self) -> QSize:  # noqa: N802
        layout = self.layout()
        if layout and self.width() > 0:
            return QSize(self.width(), layout.heightForWidth(self.width()))
        return super().sizeHint()


# ---------------------------------------------------------------------- cover
@lru_cache(maxsize=48)
def _placeholder_background(hue_one: int, width: int, height: int, dpr_key: int) -> QPixmap:
    """Shared gradient backdrop for generated covers (cached per hue/size)."""
    dpr = max(1, dpr_key) / 100.0
    pixmap = QPixmap(max(1, int(width * dpr)), max(1, int(height * dpr)))
    pixmap.setDevicePixelRatio(dpr)
    pixmap.fill(Qt.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.Antialiasing, True)
    rect = QRectF(0, 0, width, height)
    hue_two = (hue_one + 55) % 360
    gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
    gradient.setColorAt(0.0, QColor.fromHsv(hue_one, 90, 90))
    gradient.setColorAt(1.0, QColor.fromHsv(hue_two, 110, 42))
    p.fillRect(rect, gradient)
    p.setPen(QPen(QColor(255, 255, 255, 8), 1))
    step = 22
    for offset in range(-int(height), int(width), step):
        p.drawLine(QPointF(offset, height), QPointF(offset + height, 0))
    p.end()
    return pixmap


class CoverLabel(QWidget):
    """Cover art with a generated placeholder, rounded corners and hover zoom."""

    def __init__(self, parent=None, radius: int = 13, top_only: bool = True, height: int = 246) -> None:
        super().__init__(parent)
        self._pixmap: QPixmap | None = None
        self._scaled_pixmap: QPixmap | None = None
        self._scaled_key: tuple | None = None
        self._allow_title_lookup = True
        self._title = ""
        self._cover_url: str | None = None
        self._page_url = ""
        self._platform: str | None = None
        self._title_requested = False
        self._radius = radius
        self._top_only = top_only
        self.setFixedHeight(height)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)

    def set_title(self, title: str) -> None:
        self._title = title or ""
        self.update()

    def set_source(self, url: str | None, title: str = "", platform: str | None = None,
                   page_url: str = "", lookup_title: bool = True) -> None:
        self._title = title or self._title
        self._platform = platform
        self._page_url = page_url or ""
        self._allow_title_lookup = bool(lookup_title)
        if url and not str(url).lower().startswith(("http://", "https://")):
            url = None
        self._cover_url = url
        self._title_requested = False
        self._pixmap = None
        self._scaled_pixmap = None
        self._scaled_key = None
        if url:
            try:
                from .workers import cover_loader
                cached = cover_loader().cached(url)
                if cached is not None:
                    self._pixmap = cached
            except Exception:
                pass
            if self._pixmap is None:
                QTimer.singleShot(0, lambda: self._request(url))
        self.update()

    def _request(self, url: str) -> None:
        try:
            from .workers import cover_loader
            cover_loader().request(url, self._on_cover)
        except Exception:
            pass

    def _request_title(self) -> None:
        try:
            from .workers import cover_loader
            cover_loader().request_title(
                self._title, self._platform, self._page_url, self._on_cover
            )
        except Exception:
            pass

    def _on_cover(self, url: str, pixmap: QPixmap) -> None:
        try:
            self._pixmap = pixmap
            self._scaled_pixmap = None
            self._scaled_key = None
            self.update()
        except RuntimeError:
            pass

    # ------------------------------------------------------------------ paint
    def paintEvent(self, event) -> None:  # noqa: N802
        if (self._allow_title_lookup and not self._pixmap and not self._cover_url
                and not self._title_requested and self._title):
            self._title_requested = True
            QTimer.singleShot(0, self._request_title)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(self.rect())
        path = QPainterPath()
        if self._top_only:
            path.addRoundedRect(rect.adjusted(-1, -1, 1, self._radius + 1),
                                self._radius, self._radius)
            clip = QPainterPath()
            clip.addRect(QRectF(0, 0, rect.width(), rect.height()))
            path = path.intersected(clip)
        else:
            path.addRoundedRect(rect, self._radius, self._radius)
        painter.setClipPath(path)

        if self._pixmap and not self._pixmap.isNull():
            dpr = self.devicePixelRatioF()
            key = (self.width(), self.height(), dpr, self._pixmap.cacheKey())
            if self._scaled_key != key or self._scaled_pixmap is None:
                scaled = self._pixmap.scaled(
                    self.size() * dpr,
                    Qt.KeepAspectRatioByExpanding,
                    Qt.SmoothTransformation,
                )
                scaled.setDevicePixelRatio(dpr)
                self._scaled_pixmap = scaled
                self._scaled_key = key
            scaled = self._scaled_pixmap
            x = (self.width() - scaled.width() / dpr) / 2
            y = (self.height() - scaled.height() / dpr) / 2
            painter.drawPixmap(QPointF(x, y), scaled)
            # subtle bottom fade for legibility
            fade = QLinearGradient(0, self.height() * 0.55, 0, self.height())
            fade.setColorAt(0.0, QColor(8, 11, 18, 0))
            fade.setColorAt(1.0, QColor(8, 11, 18, 120))
            painter.fillRect(rect, fade)
        else:
            dpr = self.devicePixelRatioF()
            seed = int(hashlib.md5((self._title or "game").encode()).hexdigest()[:6], 16)
            hue_one = 220 + ((seed % 70) // 10) * 10
            backdrop = _placeholder_background(
                hue_one, self.width(), self.height(), int(round(dpr * 100))
            )
            painter.drawPixmap(0, 0, backdrop)
            initials = "".join(word[0] for word in (self._title or "?").split()[:2]).upper()
            font = QFont(self.font())
            font.setPixelSize(int(self.height() * 0.22))
            font.setWeight(QFont.DemiBold)
            painter.setFont(font)
            painter.setPen(QColor(255, 255, 255, 44))
            painter.drawText(rect, Qt.AlignCenter, initials or "?")
        painter.end()


# ----------------------------------------------------------------------- badge
class Badge(QLabel):
    """Small coloured pill drawn directly (no per-widget stylesheet)."""

    def __init__(self, text: str = "", color: str = COLORS.accent, parent=None) -> None:
        super().__init__(text, parent)
        self._color = color
        self._font = QFont(self.font())
        self._font.setPixelSize(10)
        self._font.setWeight(QFont.Bold)
        self.setFont(self._font)
        self.setAlignment(Qt.AlignCenter)
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)

    def _restyle(self) -> None:
        self.updateGeometry()
        self.update()

    def set_color(self, color: str) -> None:
        self._color = color
        self._restyle()

    def setText(self, text: str) -> None:  # noqa: N802
        super().setText(text)
        self.updateGeometry()

    def sizeHint(self) -> QSize:  # noqa: N802
        metrics = QFontMetrics(self._font)
        return QSize(metrics.horizontalAdvance(self.text()) + 14, metrics.height() + 4)

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.sizeHint()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        color = QColor(self._color)
        background = QColor(color)
        background.setAlpha(30)
        rect = QRectF(0, 0, self.width(), self.height())
        painter.setPen(Qt.NoPen)
        painter.setBrush(background)
        painter.drawRoundedRect(rect, 7, 7)
        painter.setPen(color)
        painter.setFont(self._font)
        painter.drawText(rect, int(Qt.AlignCenter), self.text())
        painter.end()


class Dot(QWidget):
    def __init__(self, color: str = COLORS.success, size: int = 8, parent=None) -> None:
        super().__init__(parent)
        self._color = QColor(color)
        self.setFixedSize(size, size)

    def set_color(self, color: str) -> None:
        self._color = QColor(color)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setPen(Qt.NoPen)
        painter.setBrush(self._color)
        painter.drawEllipse(self.rect())


class Switch(QCheckBox):
    """An animated iOS-style switch."""

    def __init__(self, parent=None, checked: bool = True) -> None:
        super().__init__(parent)
        self._offset = 1.0 if checked else 0.0
        self.setChecked(checked)
        self.setCursor(Qt.PointingHandCursor)
        self.setText("")
        self.setFixedSize(38, 22)
        self._anim = QPropertyAnimation(self, b"offset", self)
        self._anim.setDuration(140)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self.toggled.connect(self._animate)

    def _animate(self, checked: bool) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._offset)
        self._anim.setEndValue(1.0 if checked else 0.0)
        self._anim.start()

    def get_offset(self) -> float:
        return self._offset

    def set_offset(self, value: float) -> None:
        self._offset = value
        self.update()

    offset = property(get_offset, set_offset)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(38, 22)

    def hitButton(self, pos: QPoint) -> bool:  # noqa: N802
        return self.rect().contains(pos)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(1, 1, self.width() - 2, self.height() - 2)
        base, hover, _, _ = accent_colors(COLORS.accent)
        off = QColor(COLORS.surface_3)
        on = QColor(base)
        track = QColor(
            int(off.red() + (on.red() - off.red()) * self._offset),
            int(off.green() + (on.green() - off.green()) * self._offset),
            int(off.blue() + (on.blue() - off.blue()) * self._offset),
        )
        painter.setPen(QPen(QColor(COLORS.border_strong), 1))
        painter.setBrush(track)
        painter.drawRoundedRect(rect, 10, 10)
        knob_r = 8
        x = 3 + self._offset * (rect.width() - knob_r * 2 - 4)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#FFFFFF") if self._offset > 0.4 else QColor(COLORS.muted))
        painter.drawEllipse(QPointF(x + knob_r, rect.height() / 2 + 0.5), knob_r, knob_r)


# -------------------------------------------------------------------- game card
class GameCard(QFrame):
    clicked = Signal(object)
    context_requested = Signal(object, QPoint)

    WIDTH = 202
    HEIGHT = 332

    def __init__(self, result: SearchResult, parent=None) -> None:
        super().__init__(parent)
        self.result = result
        self._selected = False
        self.setObjectName("GameCard")
        self.setProperty("hover", False)
        self.setProperty("selected", False)
        self.setFixedSize(self.WIDTH, self.HEIGHT)
        self.setCursor(Qt.PointingHandCursor)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.cover = CoverLabel(self, radius=13, top_only=True, height=252)
        self.cover.set_title(result.title)
        self.cover.set_source(
            result.cover,
            result.title,
            result.platform,
            result.url,
            lookup_title=not bool((result.extra or {}).get("skip_art")),
        )
        layout.addWidget(self.cover)

        body = QWidget(self)
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(11, 9, 11, 10)
        body_layout.setSpacing(5)

        self.title = QLabel(result.title)
        self.title.setObjectName("GameCardTitle")
        self.title.setWordWrap(True)
        self.title.setFixedHeight(34)
        body_layout.addWidget(self.title)

        meta = QHBoxLayout()
        meta.setSpacing(6)
        if result.platform:
            badge = Badge(result.platform, _platform_color(result.platform))
            meta.addWidget(badge)
        source = QLabel(_source_label(result))
        source.setObjectName("GameCardSource")
        meta.addWidget(source)
        meta.addStretch(1)
        if result.size:
            size = QLabel(result.size)
            size.setObjectName("GameCardSize")
            meta.addWidget(size)
        body_layout.addLayout(meta)

        layout.addWidget(body, 1)
        self.setToolTip(result.title + ("\n" + result.url if result.url else ""))

    def set_selected(self, selected: bool) -> None:
        self._selected = selected
        self.setProperty("selected", selected)
        self._repolish()

    def _repolish(self) -> None:
        self.style().unpolish(self)
        self.style().polish(self)

    def enterEvent(self, event) -> None:  # noqa: N802
        self.setProperty("hover", True)
        self._repolish()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self.setProperty("hover", False)
        self._repolish()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self.clicked.emit(self.result)
        super().mouseReleaseEvent(event)

    def contextMenuEvent(self, event) -> None:  # noqa: N802
        self.context_requested.emit(self.result, event.globalPos())


def _platform_color(platform: str) -> str:
    return {
        "PS5": "#8b7bff",
        "PS4": "#5b8cff",
        "PS3": "#4fb3ff",
        "PS2": "#38d0d6",
        "PSP": "#2dd4a7",
        "PS Vita": "#2dd4a7",
        "Switch": "#ff5d73",
        "Xbox": "#4ade80",
        "Wii": "#f9a8d4",
        "PC": "#ffb454",
        "Retro": "#a78bfa",
    }.get(platform or "", COLORS.muted)


def _source_label(result: SearchResult) -> str:
    if getattr(result, "source_name", None):
        return result.source_name
    names = {
        "dlpsgame": "DLPSGame",
        "superpsx": "SuperPSX",
        "nswpedia": "NSWpedia",
        "romslab": "Romslab",
        "romsfun": "ROMSFUN",
        "ovagames": "Ova Games",
        "fitgirl": "FitGirl",
        "dodi": "DODI",
    }
    return names.get(result.plugin_id, result.plugin_id.replace("-", " ").title())


# ------------------------------------------------------------------- misc bits
class ElidedLabel(QLabel):
    def __init__(self, text: str = "", parent=None) -> None:
        super().__init__(text, parent)
        self._full = text
        policy = QSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setSizePolicy(policy)

    def sizeHint(self) -> QSize:  # noqa: N802
        hint = super().sizeHint()
        return QSize(min(hint.width(), 220), hint.height())

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        hint = super().minimumSizeHint()
        return QSize(0, hint.height())

    def setText(self, text: str) -> None:  # noqa: N802
        self._full = text or ""
        super().setText(self._full)
        self.setToolTip(self._full)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        metrics = QFontMetrics(self.font())
        elided = metrics.elidedText(self._full, Qt.ElideRight, self.width() - 2)
        painter.setPen(self.palette().color(self.foregroundRole()))
        painter.drawText(self.rect(), int(self.alignment()), elided)


class Divider(QFrame):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("Separator")
        self.setFixedHeight(1)


class IconButton(QPushButton):
    def __init__(self, name: str, tooltip: str = "", color: str = COLORS.muted, size: int = 32,
                 icon_size: int = 17, parent=None) -> None:
        super().__init__(parent)
        self.setIcon(icon(name, color, icon_size))
        self.setFixedSize(size, size)
        self.setProperty("variant", "ghost")
        self.setCursor(Qt.PointingHandCursor)
        if tooltip:
            self.setToolTip(tooltip)


class EmptyState(QWidget):
    def __init__(self, glyph: str, title: str, text: str, parent=None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 40, 20, 40)
        layout.setSpacing(10)
        layout.setAlignment(Qt.AlignCenter)
        self.icon_label = QLabel()
        self.icon_label.setPixmap(pixmap(glyph, COLORS.faint, 42))
        self.icon_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.icon_label)
        self.heading = QLabel(title)
        self.heading.setAlignment(Qt.AlignCenter)
        self.heading.setStyleSheet(f"font-size: 16px; font-weight: 700; color: {COLORS.text};")
        layout.addWidget(self.heading)
        self.body = QLabel(text)
        self.body.setAlignment(Qt.AlignCenter)
        self.body.setWordWrap(True)
        self.body.setMaximumWidth(420)
        self.body.setStyleSheet(f"color: {COLORS.muted}; font-size: 12px;")
        layout.addWidget(self.body, alignment=Qt.AlignHCenter)

    def set_content(self, title: str, text: str, glyph: str | None = None) -> None:
        self.heading.setText(title)
        self.body.setText(text)
        if glyph:
            self.icon_label.setPixmap(pixmap(glyph, COLORS.faint, 42))


def destroy_widget(widget) -> None:
    """Remove and delete a widget without flashing a stray top-level window.

    Calling ``setParent(None)`` on a *visible* widget promotes it to a
    temporary native window for one frame, which looks like a pop-up.  Hide
    it first so the transition is invisible, then let Qt delete it.
    """
    try:
        widget.hide()
        widget.setParent(None)
        widget.deleteLater()
    except RuntimeError:
        pass


class SectionCard(QFrame):
    def __init__(self, title: str, subtitle: str = "", parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.layout_box = QVBoxLayout(self)
        self.layout_box.setContentsMargins(18, 16, 18, 16)
        self.layout_box.setSpacing(10)
        header = QLabel(title)
        header.setStyleSheet(f"font-size: 14px; font-weight: 700; color: {COLORS.text};")
        self.layout_box.addWidget(header)
        if subtitle:
            subtitle_label = QLabel(subtitle)
            subtitle_label.setWordWrap(True)
            subtitle_label.setStyleSheet(f"color: {COLORS.muted}; font-size: 11.5px;")
            self.layout_box.addWidget(subtitle_label)

    def add(self, widget) -> None:
        self.layout_box.addWidget(widget)

    def add_layout(self, layout) -> None:
        self.layout_box.addLayout(layout)


class SkeletonCard(QFrame):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setFixedSize(GameCard.WIDTH, GameCard.HEIGHT)
        self.setStyleSheet(
            f"QFrame {{ background: {COLORS.surface}; border: 1px solid {COLORS.border};"
            " border-radius: 14px; }}"
        )
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(40)

    def _tick(self) -> None:
        self._phase = (self._phase + 0.035) % 1.0
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = self.rect().adjusted(11, 11, -11, -11)
        painter.setPen(Qt.NoPen)
        base = QColor(COLORS.surface_2)
        highlight = QColor(COLORS.surface_3)
        x = -rect.width() + self._phase * rect.width() * 1.6
        gradient = QLinearGradient(x, 0, x + rect.width() * 0.7, rect.height())
        gradient.setColorAt(0.0, base)
        gradient.setColorAt(0.5, highlight)
        gradient.setColorAt(1.0, base)
        painter.setBrush(gradient)
        painter.drawRoundedRect(QRectF(0, 0, self.width(), 250), 13, 13)
        painter.setBrush(gradient)
        for i, width in enumerate((140, 90, 110)):
            painter.drawRoundedRect(QRectF(13, 266 + i * 20, width, 9), 4, 4)
        painter.end()

    def stop(self) -> None:
        self._timer.stop()
