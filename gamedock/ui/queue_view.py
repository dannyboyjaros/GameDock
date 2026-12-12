"""Send history / queue view."""

from __future__ import annotations

from PySide6.QtCore import QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..config import save_queue
from .icons import icon
from .theme import COLORS
from .widgets import Divider, EmptyState

_MODE_LABEL = {
    "local": "Local API",
    "myjd": "MyJDownloader",
    "crawljob": "Folder Watch",
    "clipboard": "Clipboard",
    "aria2": "aria2",
    "motrix": "Motrix",
    "uget": "uGet",
    "idm": "IDM",
    "xdm": "XDM",
    "fdm": "Free Download Manager",
    "pyload": "pyLoad",
    "freerapid": "FreeRapid",
    "mister": "Mister Download Manager",
    "magnet": "Magnet / default app",
    "qbittorrent": "qBittorrent",
    "transmission": "Transmission",
    "deluge": "Deluge",
    "mixed": "Torrents + downloads",
}


class QueueView(QWidget):
    cleared = Signal()

    def __init__(self, items: list[dict], parent=None) -> None:
        super().__init__(parent)
        self.items = items

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        header = QWidget()
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(26, 20, 26, 14)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        title = QLabel("Queue")
        title.setProperty("role", "h1")
        titles.addWidget(title)
        self.subtitle = QLabel("Games you sent to your download manager.")
        self.subtitle.setStyleSheet(f"color: {COLORS.muted}; font-size: 11.5px;")
        titles.addWidget(self.subtitle)
        header_layout.addLayout(titles)
        header_layout.addStretch(1)
        self.clear_button = QPushButton("Clear history")
        self.clear_button.setProperty("variant", "ghost")
        self.clear_button.setIcon(icon("trash", COLORS.muted, 15))
        self.clear_button.clicked.connect(self._clear)
        header_layout.addWidget(self.clear_button)
        outer.addWidget(header)
        outer.addWidget(Divider())

        body = QWidget()
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(26, 16, 26, 22)
        body_layout.setSpacing(10)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Game", "Source", "Links", "Mode", "When", "Status"])
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setDefaultSectionSize(40)
        header_view = self.table.horizontalHeader()
        header_view.setSectionResizeMode(0, QHeaderView.Stretch)
        for column in (1, 2, 3, 4, 5):
            header_view.setSectionResizeMode(column, QHeaderView.ResizeToContents)
        self.table.cellDoubleClicked.connect(self._open_row)
        body_layout.addWidget(self.table, 1)

        self.empty = EmptyState(
            "queue",
            "Nothing sent yet",
            "Find a game, open its details and press “Send”. Every transfer shows up here.",
        )
        body_layout.addWidget(self.empty, 1)
        outer.addWidget(body, 1)

        self.refresh()

    def refresh(self) -> None:
        self.table.setRowCount(0)
        for row, item in enumerate(reversed(self.items[-100:])):
            self.table.insertRow(row)
            title = QTableWidgetItem(item.get("title", "Untitled"))
            title.setToolTip(item.get("source_url", ""))
            self.table.setItem(row, 0, title)
            self.table.setItem(row, 1, QTableWidgetItem(item.get("plugin_id", "")))
            self.table.setItem(row, 2, QTableWidgetItem(str(item.get("links", 0))))
            mode = _MODE_LABEL.get(item.get("mode", ""), item.get("mode", ""))
            manager = item.get("manager", "")
            mode_text = f"{manager} · {mode}" if manager and mode else (manager or mode)
            self.table.setItem(row, 3, QTableWidgetItem(mode_text))
            self.table.setItem(row, 4, QTableWidgetItem(item.get("time", "")))
            status = QTableWidgetItem(item.get("status", "sent"))
            status.setForeground(QColor(COLORS.success if item.get("status") == "sent" else COLORS.warning))
            self.table.setItem(row, 5, status)
        has_items = bool(self.items)
        self.table.setVisible(has_items)
        self.empty.setVisible(not has_items)
        self.clear_button.setEnabled(has_items)
        self.subtitle.setText(
            f"{len(self.items)} transfer(s) · double-click a row to open the source page"
            if has_items else "Games you sent to your download manager."
        )

    def add(self, item: dict) -> None:
        self.items.append(item)
        if len(self.items) > 500:
            del self.items[:-400]
        save_queue(self.items)
        self.refresh()

    def _clear(self) -> None:
        self.items.clear()
        save_queue(self.items)
        self.refresh()
        self.cleared.emit()

    def _open_row(self, row: int, _column: int) -> None:
        # Rows are shown newest-first, so table row 0 is the last item.
        index = len(self.items) - 1 - row
        if 0 <= index < len(self.items):
            url = self.items[index].get("source_url")
            if url:
                QDesktopServices.openUrl(QUrl(url))
