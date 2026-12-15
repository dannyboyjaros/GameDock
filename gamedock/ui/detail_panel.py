"""The right-hand game details panel."""

from __future__ import annotations

import re
import time
import unicodedata
from urllib.parse import unquote, urlparse

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..models import DownloadLink, GameDetails, SearchResult
from ..sdk import guess_host
from .icons import icon, pixmap
from .theme import COLORS
from .widgets import (
    Badge,
    CoverLabel,
    Divider,
    ElidedLabel,
    IconButton,
    _platform_color,
    _source_label,
    destroy_widget,
)

_KIND_META = {
    "direct": ("DIRECT", COLORS.success),
    "container": ("CONTAINER", "#f43f5e"),
    "crypt": ("CONTAINER", "#f43f5e"),
    "shortener": ("SHORTENER", COLORS.warning),
    "page": ("PAGE", COLORS.muted),
    "torrent": ("TORRENT", COLORS.success),
    "magnet": ("MAGNET", COLORS.success),
}


class LinkRow(QFrame):
    toggled = Signal(str, bool)
    copy_requested = Signal(str)
    browse_requested = Signal(str)

    def __init__(self, link: DownloadLink, checked: bool = True, parent=None) -> None:
        super().__init__(parent)
        self.link = link
        self.setObjectName("LinkRow")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setCursor(Qt.PointingHandCursor)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 8, 8, 8)
        layout.setSpacing(9)

        self.checkbox = QCheckBox()
        self.checkbox.setChecked(checked)
        self.checkbox.toggled.connect(lambda value: self.toggled.emit(self.link.url, value))
        layout.addWidget(self.checkbox, alignment=Qt.AlignTop)

        text_box = QVBoxLayout()
        text_box.setSpacing(1)

        top = QHBoxLayout()
        top.setSpacing(6)
        host = QLabel(link.host or (guess_host(link.url).name if guess_host(link.url) else "Link"))
        host.setObjectName("LinkHost")
        top.addWidget(host)
        kind_label, kind_color = _KIND_META.get(link.kind, ("LINK", COLORS.muted))
        badge = Badge(kind_label, kind_color)
        top.addWidget(badge)
        if link.firmware:
            fw_badge = Badge(f"FW {link.firmware}", COLORS.warning)
            fw_badge.setToolTip(link.firmware_note or f"Requires firmware {link.firmware}")
            top.addWidget(fw_badge)
        if link.backport:
            bp_badge = Badge(f"BP {link.backport}", COLORS.success)
            bp_badge.setToolTip(link.firmware_note or f"Backported to firmware {link.backport}")
            top.addWidget(bp_badge)
        if link.size:
            size = QLabel(link.size)
            size.setObjectName("LinkSize")
            top.addWidget(size)
        if link.label and link.label.lower() not in (host.text().lower(), ""):
            label = ElidedLabel(link.label)
            label.setObjectName("LinkLabel")
            label.setMaximumWidth(160)
            label.setMinimumWidth(80)
            label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
            label.setToolTip(link.label)
            top.addWidget(label)
        top.addStretch(1)
        text_box.addLayout(top)

        url_label = ElidedLabel(link.url)
        url_label.setObjectName("LinkUrl")
        text_box.addWidget(url_label)
        layout.addLayout(text_box, 1)

        copy_button = IconButton("copy", "Copy link", COLORS.faint, 26, 14)
        copy_button.clicked.connect(lambda: self.copy_requested.emit(self.link.url))
        layout.addWidget(copy_button, alignment=Qt.AlignTop)
        browse_button = IconButton("browser", "Open in the embedded browser", COLORS.faint, 26, 14)
        browse_button.clicked.connect(lambda: self.browse_requested.emit(self.link.url))
        layout.addWidget(browse_button, alignment=Qt.AlignTop)

    def is_checked(self) -> bool:
        return self.checkbox.isChecked()

    def set_checked(self, value: bool) -> None:
        self.checkbox.setChecked(value)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self.checkbox.toggle()
        super().mouseReleaseEvent(event)


class DetailPanel(QFrame):
    close_requested = Signal()
    send_requested = Signal(object, list, list)   # details, urls, passwords
    browser_scan_requested = Signal(object, list)
    browser_requested = Signal(str)
    copied = Signal(str)

    WIDTH = 436

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("Panel")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedWidth(self.WIDTH)
        self._details: GameDetails | None = None
        self._result: SearchResult | None = None
        self._rows: list[LinkRow] = []
        self._scanning = False
        self._description_full = ""
        self._pending_link_rows: list[tuple[DownloadLink, bool]] = []
        self._links_rendering = False
        self._render_links_timer = QTimer(self)
        self._render_links_timer.setInterval(0)
        self._render_links_timer.timeout.connect(self._render_link_batch)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # ------------------------------------------------------------- top bar
        top = QWidget()
        top_layout = QHBoxLayout(top)
        top_layout.setContentsMargins(14, 12, 12, 10)
        top_layout.setSpacing(6)
        close = IconButton("close", "Close details (Esc)", COLORS.muted, 30, 16)
        close.clicked.connect(self.close_requested.emit)
        top_layout.addWidget(close)
        title = QLabel("Game details")
        title.setStyleSheet(f"color: {COLORS.muted}; font-size: 11.5px; font-weight: 600;")
        top_layout.addWidget(title)
        top_layout.addStretch(1)
        self.open_button = QPushButton("Open page")
        self.open_button.setProperty("variant", "ghost")
        self.open_button.setIcon(icon("external", COLORS.muted, 14))
        self.open_button.setCursor(Qt.PointingHandCursor)
        self.open_button.clicked.connect(self._open_page)
        top_layout.addWidget(self.open_button)
        outer.addWidget(top)
        outer.addWidget(Divider())

        # -------------------------------------------------------------- scroll
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        self.content_layout = QVBoxLayout(content)
        self.content_layout.setContentsMargins(16, 12, 16, 16)
        self.content_layout.setSpacing(12)
        self.scroll.setWidget(content)
        outer.addWidget(self.scroll, 1)

        # --------------------------------------------------------------- header
        header = QHBoxLayout()
        header.setSpacing(13)
        self.cover = CoverLabel(self, radius=11, top_only=False, height=150)
        self.cover.setFixedWidth(112)
        header.addWidget(self.cover, alignment=Qt.AlignTop)
        info = QVBoxLayout()
        info.setSpacing(6)
        self.title_label = QLabel("")
        self.title_label.setWordWrap(True)
        self.title_label.setStyleSheet("font-size: 15.5px; font-weight: 700; color: #E9EEF7;")
        info.addWidget(self.title_label)
        self.badges = QHBoxLayout()
        self.badges.setSpacing(5)
        info.addLayout(self.badges)
        self.meta_label = QLabel("")
        self.meta_label.setWordWrap(True)
        self.meta_label.setStyleSheet(f"color: {COLORS.muted}; font-size: 11px;")
        info.addWidget(self.meta_label)
        info.addStretch(1)
        header.addLayout(info, 1)
        self.content_layout.addLayout(header)

        # --------------------------------------------------------------- status
        self.status_box = QFrame()
        self.status_box.setObjectName("Card")
        self.status_box.setAttribute(Qt.WA_StyledBackground, True)
        status_layout = QVBoxLayout(self.status_box)
        status_layout.setContentsMargins(12, 10, 12, 10)
        status_layout.setSpacing(7)
        self.status_label = QLabel("Loading download links…")
        self.status_label.setStyleSheet(f"color: {COLORS.muted}; font-size: 11.5px;")
        self.status_label.setWordWrap(True)
        status_layout.addWidget(self.status_label)
        self.status_bar = QProgressBar()
        self.status_bar.setRange(0, 0)
        self.status_bar.setTextVisible(False)
        self.status_bar.setFixedHeight(5)
        status_layout.addWidget(self.status_bar)
        self.content_layout.addWidget(self.status_box)

        # ------------------------------------------------------------- pass box
        self.password_box = QFrame()
        self.password_box.setObjectName("Card")
        self.password_box.setAttribute(Qt.WA_StyledBackground, True)
        pw_layout = QVBoxLayout(self.password_box)
        pw_layout.setContentsMargins(12, 10, 12, 10)
        pw_layout.setSpacing(7)
        pw_title = QLabel("Archive password")
        pw_title.setStyleSheet(f"color: {COLORS.muted}; font-size: 10.5px; font-weight: 700;")
        pw_layout.addWidget(pw_title)
        self.password_rows = QVBoxLayout()
        self.password_rows.setSpacing(5)
        pw_layout.addLayout(self.password_rows)
        hint = QLabel("Applied automatically when sending to JDownloader.")
        hint.setStyleSheet(f"color: {COLORS.faint}; font-size: 10px;")
        pw_layout.addWidget(hint)
        self.password_box.hide()
        self.content_layout.addWidget(self.password_box)

        # ----------------------------------------------------------------- note
        self.note_box = QFrame()
        self.note_box.setObjectName("NoteBox")
        self.note_box.setAttribute(Qt.WA_StyledBackground, True)
        note_layout = QHBoxLayout(self.note_box)
        note_layout.setContentsMargins(11, 9, 11, 9)
        note_layout.setSpacing(8)
        note_icon = QLabel()
        note_icon.setPixmap(pixmap("info", COLORS.warning, 15))
        note_layout.addWidget(note_icon, alignment=Qt.AlignTop)
        self.note_label = QLabel("")
        self.note_label.setWordWrap(True)
        self.note_label.setStyleSheet(f"color: {COLORS.warning}; font-size: 10.8px;")
        note_layout.addWidget(self.note_label, 1)
        self.note_box.hide()
        self.content_layout.addWidget(self.note_box)

        # ---------------------------------------------------------------- links
        links_header = QHBoxLayout()
        self.links_title = QLabel("Links")
        self.links_title.setStyleSheet(f"color: {COLORS.text}; font-size: 12.5px; font-weight: 700;")
        links_header.addWidget(self.links_title)
        links_header.addStretch(1)
        self.fw_filter = QComboBox()
        self.fw_filter.setToolTip("Show only links that match a firmware or backport target")
        self.fw_filter.setMinimumWidth(120)
        self.fw_filter.currentIndexChanged.connect(lambda _index: self._apply_firmware_filter())
        self.fw_filter.hide()
        links_header.addWidget(self.fw_filter)
        self.select_all = QCheckBox("Select all")
        self.select_all.setStyleSheet(f"color: {COLORS.muted}; font-size: 11px;")
        self.select_all.setToolTip("Select every mirror. The same file may then be downloaded more than once.")
        self.select_all.toggled.connect(self._toggle_all)
        links_header.addWidget(self.select_all)
        self.content_layout.addLayout(links_header)

        self.mirror_hint = QLabel("Mirrors are grouped — one host per file is preselected.")
        self.mirror_hint.setStyleSheet(f"color: {COLORS.faint}; font-size: 10px;")
        self.mirror_hint.hide()
        self.content_layout.addWidget(self.mirror_hint)

        self.firmware_hint = QLabel("FW = required firmware  ·  BP = backported firmware (detected from filenames/page text)")
        self.firmware_hint.setWordWrap(True)
        self.firmware_hint.setStyleSheet(f"color: {COLORS.faint}; font-size: 10px;")
        self.firmware_hint.hide()
        self.content_layout.addWidget(self.firmware_hint)

        self.links_container = QVBoxLayout()
        self.links_container.setSpacing(6)
        self.content_layout.addLayout(self.links_container)

        self.empty_links = QLabel("")
        self.empty_links.setWordWrap(True)
        self.empty_links.setStyleSheet(f"color: {COLORS.faint}; font-size: 11.5px;")
        self.empty_links.hide()
        self.content_layout.addWidget(self.empty_links)

        # ---------------------------------------------------------- description
        self.about_header = QLabel("About")
        self.about_header.setStyleSheet(f"color: {COLORS.text}; font-size: 12.5px; font-weight: 700;")
        self.content_layout.addWidget(self.about_header)
        self.description = QLabel("")
        self.description.setWordWrap(True)
        self.description.setStyleSheet(f"color: {COLORS.muted}; font-size: 11.5px;")
        self.content_layout.addWidget(self.description)
        self.more_button = QPushButton("Show more")
        self.more_button.setProperty("variant", "ghost")
        self.more_button.setCursor(Qt.PointingHandCursor)
        self.more_button.setStyleSheet(f"color: {COLORS.accent}; font-size: 11px; text-align: left;")
        self.more_button.clicked.connect(self._toggle_description)
        self.more_button.hide()
        self.content_layout.addWidget(self.more_button, alignment=Qt.AlignLeft)
        self.content_layout.addStretch(1)

        # --------------------------------------------------------------- footer
        footer = QFrame()
        footer.setObjectName("Footer")
        footer.setStyleSheet(f"QFrame#Footer {{ background: {COLORS.sidebar}; border-top: 1px solid {COLORS.border}; }}")
        footer_layout = QVBoxLayout(footer)
        footer_layout.setContentsMargins(16, 11, 16, 13)
        footer_layout.setSpacing(8)
        self.summary_label = QLabel("")
        self.summary_label.setStyleSheet(f"color: {COLORS.faint}; font-size: 10.5px;")
        footer_layout.addWidget(self.summary_label)
        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self.copy_button = QPushButton("Copy links")
        self.copy_button.setIcon(icon("copy", COLORS.muted, 15))
        self.copy_button.setCursor(Qt.PointingHandCursor)
        self.copy_button.clicked.connect(self._copy_links)
        buttons.addWidget(self.copy_button)
        self.browse_button = QPushButton("Browse")
        self.browse_button.setIcon(icon("browser", COLORS.muted, 15))
        self.browse_button.setToolTip(
            "Open the page in the embedded browser to sign in to gated sites"
        )
        self.browse_button.setCursor(Qt.PointingHandCursor)
        self.browse_button.clicked.connect(self._browse)
        buttons.addWidget(self.browse_button)
        self.scan_button = QPushButton("Browser scan")
        self.scan_button.setIcon(icon("browser", COLORS.muted, 15))
        self.scan_button.setToolTip("Open intermediate pages in a real browser to find the final links")
        self.scan_button.setCursor(Qt.PointingHandCursor)
        self.scan_button.clicked.connect(self._scan)
        buttons.addWidget(self.scan_button)
        buttons.addStretch(1)
        footer_layout.addLayout(buttons)
        self.send_button = QPushButton("Send to JDownloader")
        self.send_button.setProperty("variant", "primary")
        self.send_button.setIcon(icon("download", "#FFFFFF", 17))
        self.send_button.setCursor(Qt.PointingHandCursor)
        self.send_button.setMinimumHeight(42)
        self.send_button.setStyleSheet("font-size: 13.5px; font-weight: 700;")
        self.send_button.clicked.connect(self._send)
        footer_layout.addWidget(self.send_button)
        outer.addWidget(footer)

        self._set_busy(False)

    # ------------------------------------------------------------------ public
    def set_downloader(self, name: str) -> None:
        name = (name or "JDownloader").strip()
        self.send_button.setText(f"Send to {name}")
        self.send_button.setToolTip(f"Send the selected links to {name}")
        self.scan_button.setToolTip("Open intermediate pages in a real browser to find the final links")

    def show_loading(self, result: SearchResult) -> None:
        self._result = result
        self._details = None
        self._rows = []
        self.title_label.setText(result.title)
        self.cover.set_title(result.title)
        self.cover.set_source(
            result.cover,
            result.title,
            result.platform,
            result.url,
            lookup_title=not bool((result.extra or {}).get("skip_art")),
        )
        self._clear_badges()
        if result.platform:
            self.badges.addWidget(Badge(result.platform, _platform_color(result.platform)))
        self.badges.addWidget(Badge(_source_label(result), COLORS.accent))
        self.meta_label.setText("Fetching links…")
        self._clear_links()
        self.password_box.hide()
        self.note_box.hide()
        self.description.setText("")
        self.about_header.hide()
        self.description.hide()
        self.more_button.hide()
        self.status_box.show()
        self.status_label.setText("Loading download links…")
        self.send_button.setEnabled(False)
        self.summary_label.setText("")
        self._scanning = False
        self.scan_button.setEnabled(False)

    def show_error(self, message: str) -> None:
        self.status_box.show()
        self.status_label.setText(f"Could not load links: {message}")
        self.status_bar.hide()
        self.send_button.setEnabled(False)
        self.scan_button.setEnabled(self._result is not None)

    def set_details(self, details: GameDetails) -> None:
        self._details = details
        self.title_label.setText(details.title or (self._result.title if self._result else ""))
        self.cover.set_title(details.title)
        self.cover.set_source(
            details.cover or (self._result.cover if self._result else None),
            details.title,
            details.platform,
            details.source_url,
        )
        self._clear_badges()
        if details.platform:
            self.badges.addWidget(Badge(details.platform, _platform_color(details.platform)))
        if self._result:
            self.badges.addWidget(Badge(_source_label(self._result), COLORS.accent))
        if details.version:
            self.badges.addWidget(Badge(f"v{details.version.lstrip('v')}", COLORS.muted))
        if details.size:
            self.badges.addWidget(Badge(details.size, COLORS.muted))
        self.badges.addStretch(1)

        meta_bits = []
        if details.size:
            meta_bits.append(details.size)
        if details.version:
            meta_bits.append(f"Version {details.version}")
        meta_bits.append(f"{len(details.links)} link(s)")
        self.meta_label.setText("  ·  ".join(meta_bits))

        self.status_box.hide()
        self._populate_passwords(details.passwords)
        self._populate_notes(details.notes, details.links)
        self._populate_description(details.description or "")
        self._populate_links(details.links)
        self._update_meta()
        self.scan_button.setEnabled(True)
        self._set_busy(False)
        self._update_summary()

    def ensure_details_for_scan(self) -> GameDetails | None:
        """Create an empty details record so Browser scan works after an error."""
        if self._details is None and self._result is not None:
            self._details = GameDetails(
                title=self._result.title,
                source_url=self._result.url,
                plugin_id=self._result.plugin_id,
                cover=self._result.cover,
                platform=self._result.platform or "",
            )
            self._populate_links([])
            self.status_box.hide()
            self.scan_button.setEnabled(True)
            self._update_meta()
            self._update_summary()
        return self._details

    def add_scan_links(self, urls: list[str], page_text: str = "") -> int:
        if not urls:
            return 0
        if self._details is None:
            self.ensure_details_for_scan()
        if not self._details:
            return 0
        existing = {link.url for link in self._details.links}
        new_links: list[DownloadLink] = []
        for url in urls:
            if url in existing:
                continue
            host = guess_host(url)
            link = DownloadLink(
                url=url,
                label=f"{host.name if host else 'Browser'} link",
                host=host.name if host else None,
                kind=(host.kind if host and host.kind in ("direct", "container", "magnet", "torrent") else "direct"),
            )
            self._details.links.append(link)
            new_links.append(link)
            existing.add(url)
        if new_links:
            from ..firmware import enrich_links
            enrich_links(new_links, page_text, self._details.platform)
            self._populate_links(self._details.links)
            self._update_meta()
            self._populate_notes(self._details.notes, self._details.links)
            self._update_summary()
        return len(new_links)

    def _update_meta(self) -> None:
        if not self._details:
            return
        bits = []
        if self._details.size:
            bits.append(self._details.size)
        if self._details.version:
            bits.append(f"Version {self._details.version}")
        bits.append(f"{len(self._details.links)} link(s)")
        firmware = sorted({link.firmware for link in self._details.links if link.firmware})
        backports = sorted({link.backport for link in self._details.links if link.backport})
        if firmware:
            text = "FW " + ", ".join(firmware[:3])
            if len(firmware) > 3:
                text += f" +{len(firmware) - 3}"
            bits.append(text)
        if backports:
            text = "BP " + ", ".join(backports[:3])
            if len(backports) > 3:
                text += f" +{len(backports) - 3}"
            bits.append(text)
        self.meta_label.setText("  ·  ".join(bits))
        self.links_title.setText(f"Links ({len(self._details.links)})")
        has_firmware = bool(firmware or backports)
        links = self._details.links
        is_playstation = (
            (self._details.platform or "").upper() in ("PS4", "PS5")
            or any(
                token in f"{link.url} {link.label or ''}".lower()
                for link in links
                for token in (".pkg", "fpkg", "-ps4", "-ps5")
            )
        )
        if has_firmware:
            self.firmware_hint.setText(
                "FW = required firmware  ·  BP = backported firmware (detected from filenames/page text)"
            )
            self.firmware_hint.show()
        elif is_playstation and links:
            self.firmware_hint.setText(
                "No firmware/backport information was published for these links."
            )
            self.firmware_hint.show()
        else:
            self.firmware_hint.hide()

    def set_scanning(self, scanning: bool, message: str = "") -> None:
        self._scanning = scanning
        if scanning:
            self.status_box.show()
            self.status_label.setText(message or "Scanning with browser…")
            self.status_bar.setRange(0, 0)
            self.status_bar.show()
            self.scan_button.setEnabled(False)
        else:
            self.status_bar.hide()
            self.scan_button.setEnabled(self._details is not None)
            if self._details is not None:
                self.status_box.hide()
            self._update_summary()

    def scan_urls(self) -> list[str]:
        if not self._details:
            return [self._result.url] if self._result and self._result.url else []
        skip = re.compile(r"(guide|faq|tutorial|contact|privacy|dmca|/tag/|/author/)", re.I)
        urls = [
            link.url for link in self._details.links
            if link.kind in ("page", "shortener") and not skip.search(link.url)
        ]
        if not urls and self._result:
            urls = [self._result.url]
        return urls[:2]

    # ----------------------------------------------------------------- internals
    def _set_busy(self, busy: bool) -> None:
        self.send_button.setEnabled(not busy and bool(self._details and self._details.links))
        self.copy_button.setEnabled(bool(self._details and self._details.links))

    def _clear_badges(self) -> None:
        while self.badges.count():
            item = self.badges.takeAt(0)
            widget = item.widget()
            if widget:
                destroy_widget(widget)

    def _clear_links(self) -> None:
        self._render_links_timer.stop()
        self._pending_link_rows = []
        self._links_rendering = False
        self._rows = []
        while self.links_container.count():
            item = self.links_container.takeAt(0)
            widget = item.widget()
            if widget:
                destroy_widget(widget)
        self.empty_links.hide()
        self.links_title.setText("Links")
        self.mirror_hint.hide()
        self.firmware_hint.hide()
        self.fw_filter.blockSignals(True)
        self.fw_filter.clear()
        self.fw_filter.blockSignals(False)
        self.fw_filter.hide()
        self.select_all.setChecked(False)
        self.select_all.show()

    def _append_link_row(self, link: DownloadLink, checked: bool = True) -> None:
        row = LinkRow(link, checked)
        row.toggled.connect(lambda *_: self._update_summary())
        row.copy_requested.connect(self._copy_text)
        row.browse_requested.connect(self.browser_requested.emit)
        self.links_container.addWidget(row)
        row._filter_visible = True
        row.show()
        self._rows.append(row)

    _LINKS_INITIAL = 12
    _LINKS_BATCH = 2

    def _populate_links(self, links: list[DownloadLink]) -> None:
        self._clear_links()
        content = self.scroll.widget()
        if content is not None:
            content.setUpdatesEnabled(False)
        try:
            self.links_title.setText(f"Links ({len(links)})" if links else "Links")
            direct_links = [link for link in links if link.kind == "direct"]
            containers = [link for link in links if link.kind in ("container", "crypt")]
            alternates = [link for link in links if link.kind in ("torrent", "magnet")]
            prefer_containers = not direct_links and bool(containers)
            prefer_alternates = not direct_links and not containers and bool(alternates)
            first_container = containers[0].url if containers else ""
            first_alternate = alternates[0].url if alternates else ""
            seen_groups: set[str] = set()
            groups: dict[str, int] = {}
            planned: list[tuple[DownloadLink, bool]] = []
            for link in links:
                if link.kind not in ("direct", "container", "crypt", "torrent", "magnet"):
                    planned.append((link, False))
                    continue
                key = self._file_key(link)
                groups[key] = groups.get(key, 0) + 1
                if link.kind == "direct":
                    checked = key not in seen_groups
                    seen_groups.add(key)
                elif link.kind in ("container", "crypt"):
                    checked = prefer_containers and link.url == first_container
                else:
                    checked = prefer_alternates and link.url == first_alternate
                planned.append((link, checked))
            has_duplicates = any(count > 1 for count in groups.values())
            self.mirror_hint.setVisible(has_duplicates)
            initial = planned[: self._LINKS_INITIAL]
            for link, checked in initial:
                self._append_link_row(link, checked=checked)
            self._pending_link_rows = planned[len(initial):]
            self._links_rendering = bool(self._pending_link_rows)
            self._rebuild_firmware_filter(links)
            if not links:
                self.empty_links.setText("No links were found on this page. Try the browser scan or open the page manually.")
                self.empty_links.show()
                self.select_all.hide()
            else:
                self.select_all.show()
                self.select_all.setEnabled(not self._links_rendering)
                if not self._links_rendering and all(row.is_checked() for row in self._rows):
                    self.select_all.blockSignals(True)
                    self.select_all.setChecked(True)
                    self.select_all.blockSignals(False)
                if self._links_rendering:
                    self._render_links_timer.start()
        finally:
            if content is not None:
                content.setUpdatesEnabled(True)

    def _render_link_batch(self) -> None:
        if not self._pending_link_rows:
            self._finish_link_render()
            return
        started = time.perf_counter()
        added = 0
        content = self.scroll.widget()
        if content is not None:
            content.setUpdatesEnabled(False)
        try:
            while self._pending_link_rows and (
                added < self._LINKS_BATCH or time.perf_counter() - started < 0.007
            ):
                link, checked = self._pending_link_rows.pop(0)
                self._append_link_row(link, checked=checked)
                added += 1
        finally:
            if content is not None:
                content.setUpdatesEnabled(True)
        if not self._pending_link_rows:
            self._finish_link_render()
        else:
            self._update_summary()

    def _finish_link_render(self) -> None:
        self._render_links_timer.stop()
        self._links_rendering = False
        self.select_all.setEnabled(True)
        self._set_busy(False)
        if self._details and self._details.links:
            self._apply_firmware_filter()
            if all(row.is_checked() for row in self._rows if not row.isHidden()):
                self.select_all.blockSignals(True)
                self.select_all.setChecked(True)
                self.select_all.blockSignals(False)
        self._update_summary()

    def _file_key(self, link: DownloadLink) -> str:
        if link.kind in ("container", "crypt"):
            return "container"
        for text in (
            link.label or "",
            unquote(urlparse(link.url).path.rsplit("/", 1)[-1]),
        ):
            name = unquote(text).strip().split("?")[0].rsplit("/", 1)[-1]
            if not re.search(r"\.(?:rar|zip|7z|nsp|xci|nsz|xcz|pkg|iso|tar|gz|torrent)$", name, re.I):
                continue
            name = unicodedata.normalize("NFKD", name).lower()
            name = name.replace("–", "-").replace("—", "-").replace("_", "-")
            name = re.sub(r"-+", "-", name)
            name = re.sub(r"\s+", "", name)
            return name
        return f"url:{link.url}"

    def _populate_passwords(self, passwords: list[str]) -> None:
        while self.password_rows.count():
            item = self.password_rows.takeAt(0)
            widget = item.widget()
            if widget:
                destroy_widget(widget)
        if not passwords:
            self.password_box.hide()
            return
        for password in passwords[:4]:
            chip = QFrame()
            chip.setObjectName("PasswordChip")
            chip.setAttribute(Qt.WA_StyledBackground, True)
            row = QHBoxLayout(chip)
            row.setContentsMargins(9, 5, 6, 5)
            row.setSpacing(6)
            key = QLabel()
            key.setPixmap(pixmap("key", COLORS.accent, 13))
            row.addWidget(key)
            label = QLabel(password)
            label.setTextInteractionFlags(Qt.TextSelectableByMouse)
            label.setStyleSheet(f"color: {COLORS.text}; font-family: 'Consolas', monospace; font-size: 11.5px;")
            row.addWidget(label, 1)
            copy = IconButton("copy", "Copy password", COLORS.faint, 24, 13)
            copy.clicked.connect(lambda _=False, p=password: self._copy_text(p))
            row.addWidget(copy)
            self.password_rows.addWidget(chip)
        self.password_box.show()

    def _populate_notes(self, notes: str | None, links: list[DownloadLink]) -> None:
        notes_text = (notes or "").strip()
        has_direct = any(link.kind in ("direct", "container", "crypt", "torrent", "magnet") for link in links)
        if has_direct and notes_text:
            # Drop "Cloudflare / use the browser scan" hints once the scan succeeded.
            notes_text = re.sub(r"[^.]*\b(browser|cloudflare)\b[^.]*\.", "", notes_text, flags=re.I)
            notes_text = re.sub(r"\s{2,}", " ", notes_text).strip()
        bits = [notes_text] if notes_text else []
        if not has_direct and any(link.kind in ("page", "shortener") for link in links):
            if "intermediate page" not in notes_text.lower():
                bits.append("Some links are intermediate pages. Use “Browser scan” if JDownloader cannot open them.")
        if bits:
            self.note_label.setText(" ".join(dict.fromkeys(bits)))
            self.note_box.show()
        else:
            self.note_box.hide()

    def _populate_description(self, text: str) -> None:
        self._description_full = text or ""
        if not text:
            self.about_header.hide()
            self.description.hide()
            self.more_button.hide()
            return
        self.about_header.show()
        self.description.show()
        self.description.setMaximumHeight(self.description.fontMetrics().lineSpacing() * 4 + 6)
        self.description.setText(text)
        long = len(text) > 260
        self.more_button.setVisible(long)
        self.more_button.setText("Show more")
        self._desc_expanded = False

    def _toggle_description(self) -> None:
        expanded = getattr(self, "_desc_expanded", False)
        self._desc_expanded = not expanded
        if expanded:
            self.description.setMaximumHeight(self.description.fontMetrics().lineSpacing() * 4 + 6)
            self.more_button.setText("Show more")
        else:
            self.description.setMaximumHeight(16777215)
            self.more_button.setText("Show less")

    def _toggle_all(self, checked: bool) -> None:
        if self._links_rendering:
            return
        for row in self._rows:
            if row.isHidden():
                continue
            row.checkbox.blockSignals(True)
            row.set_checked(checked)
            row.checkbox.blockSignals(False)
        self._update_summary()

    def _rebuild_firmware_filter(self, links: list[DownloadLink]) -> None:
        previous = self.fw_filter.currentData() if self.fw_filter.count() else None
        firmware = sorted({link.firmware for link in links if link.firmware})
        backports = sorted({link.backport for link in links if link.backport})
        self.fw_filter.blockSignals(True)
        self.fw_filter.clear()
        self.fw_filter.addItem("All firmware", None)
        for value in firmware:
            self.fw_filter.addItem(f"FW {value}", f"firmware::{value}")
        for value in backports:
            self.fw_filter.addItem(f"BP {value}", f"backport::{value}")
        if previous is not None:
            index = self.fw_filter.findData(previous)
            if index >= 0:
                self.fw_filter.setCurrentIndex(index)
        self.fw_filter.blockSignals(False)
        self.fw_filter.setVisible(bool(firmware or backports))
        self._apply_firmware_filter()

    def _apply_firmware_filter(self) -> None:
        selected = self.fw_filter.currentData() if self.fw_filter.count() else None
        visible = 0
        for row in self._rows:
            link = row.link
            show = True
            if selected:
                field, value = selected.split("::", 1)
                show = getattr(link, field, None) == value
            if show != getattr(row, "_filter_visible", True):
                row._filter_visible = show
                row.setVisible(show)
            if show:
                visible += 1
            elif row.is_checked():
                row.set_checked(False)
        if self._details and self._details.links:
            if visible:
                if self.empty_links.isVisible():
                    self.empty_links.hide()
            else:
                self.empty_links.setText("No links match the selected firmware filter.")
                self.empty_links.show()
        self._update_summary()

    def _update_summary(self) -> None:
        if not self._details:
            return
        if self._links_rendering:
            total = len(self._rows) + len(self._pending_link_rows)
            self.summary_label.setText(f"Loading links… {len(self._rows)} of {total}")
            self.send_button.setEnabled(False)
            self.copy_button.setEnabled(False)
            return
        visible_rows = [row for row in self._rows if not row.isHidden()]
        checked = [row for row in visible_rows if row.is_checked()]
        total = len(visible_rows)
        size = next((link.size for link in self._details.links if link.size), None)
        bits = [f"{len(checked)} of {total} link(s) selected"]
        selected = self.fw_filter.currentData() if self.fw_filter.count() else None
        if selected:
            field, value = selected.split("::", 1)
            bits.append(("FW " if field == "firmware" else "BP ") + value)
        if size:
            bits.append(size)
        if self._details.passwords:
            bits.append("password ready")
        self.summary_label.setText("  ·  ".join(bits))
        self.send_button.setEnabled(bool(checked) and not self._scanning)

    def _send(self) -> None:
        if not self._details or self._links_rendering:
            return
        urls = [
            row.link.url for row in self._rows
            if row.is_checked() and not row.isHidden()
        ]
        if not urls:
            return
        self.send_button.setEnabled(False)
        self.send_requested.emit(self._details, urls, self._details.passwords)

    def send_finished(self, ok: bool) -> None:
        self._update_summary()
        if not ok:
            return

    def _scan(self) -> None:
        if self._details is None and self._result is None:
            return
        urls = self.scan_urls()
        if not urls:
            return
        details = self.ensure_details_for_scan()
        if details is None:
            return
        self.browser_scan_requested.emit(details, urls)

    def _browse(self) -> None:
        if self._details:
            pages = [link.url for link in self._details.links if link.kind in ("page", "shortener")]
            url = pages[0] if pages else self._details.source_url
        elif self._result:
            url = self._result.url
        else:
            return
        if url:
            self.browser_requested.emit(url)

    def apply_scan_metadata(self, page_text: str) -> None:
        """Carry passwords/firmware from a browser scan into the panel."""
        if not self._details or not page_text:
            return
        from ..firmware import enrich_links
        from ..sdk import find_passwords

        changed = False
        for password in find_passwords(page_text):
            if password not in self._details.passwords:
                self._details.passwords.append(password)
                changed = True
        if changed:
            self._populate_passwords(self._details.passwords)

        before = [(link.firmware, link.backport) for link in self._details.links]
        note = enrich_links(self._details.links, page_text, self._details.platform)
        after = [(link.firmware, link.backport) for link in self._details.links]
        if before != after:
            changed = True
            self._populate_links(self._details.links)
        if note:
            self._details.notes = " ".join(
                part for part in (self._details.notes, note) if part
            )
            self._populate_notes(self._details.notes, self._details.links)
        if changed:
            self._update_meta()
            self._update_summary()
            self.copied.emit("Updated details from the browser page")

    def _copy_links(self) -> None:
        if not self._details or self._links_rendering:
            return
        urls = [
            row.link.url for row in self._rows
            if row.is_checked() and not row.isHidden()
        ]
        text = "\n".join(urls)
        if self._details.passwords:
            text += "\n\nArchive password: " + " / ".join(self._details.passwords)
        self._copy_text(text)

    def _copy_text(self, text: str) -> None:
        from PySide6.QtWidgets import QApplication
        QApplication.clipboard().setText(text)
        self.copied.emit("Copied to clipboard")

    def _open_page(self) -> None:
        if self._details:
            QDesktopServices.openUrl(QUrl(self._details.source_url))
        elif self._result:
            QDesktopServices.openUrl(QUrl(self._result.url))
