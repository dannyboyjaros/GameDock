"""Main window: sidebar, search bar, results grid and orchestration."""

from __future__ import annotations

import logging
import time
from datetime import datetime

from PySide6.QtCore import QByteArray, QPoint, QThreadPool, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QComboBox,
    QCompleter,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..config import Config, load_queue
from ..jdownloader import JDownloader
from ..models import GameDetails, SearchResult
from ..net import HttpClient
from ..plugins import PluginRegistry
from ..sendrouter import SendRouter, is_torrent_url
from ..sdk import guess_host, title_tokens
from .detail_panel import DetailPanel
from .icons import app_icon, icon
from .queue_view import QueueView
from .settings_view import SettingsView
from .sources_view import SourcesView
from .theme import COLORS, apply_theme
from .widgets import (
    Divider,
    Dot,
    ElidedLabel,
    EmptyState,
    FlowLayout,
    FlowWidget,
    GameCard,
    IconButton,
    SkeletonCard,
    Switch,
    destroy_widget,
)
from .workers import DetailsController, SearchController, SendController, SimpleTask, cover_loader

log = logging.getLogger(__name__)

PLATFORM_FILTERS = ["All", "PS5", "PS4", "PS3", "PS2", "PSP", "Switch", "Xbox", "PC", "Retro"]


class SourceRow(QWidget):
    toggled = Signal(str, bool)

    def __init__(self, loaded, enabled: bool, compatible: bool = True, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("SourceRow")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(
            "QWidget#SourceRow { border-radius: 9px; }"
            f"QWidget#SourceRow:hover {{ background: {COLORS.surface}; }}"
        )
        layout = QHBoxLayout(self)
        layout.setContentsMargins(9, 6, 8, 6)
        layout.setSpacing(8)
        dot = Dot(loaded.plugin.color if compatible else COLORS.faint, 7)
        layout.addWidget(dot)
        text = QVBoxLayout()
        text.setSpacing(0)
        name = QLabel(loaded.plugin.name)
        name.setStyleSheet(
            f"color: {COLORS.text if compatible else COLORS.faint}; "
            "font-size: 11.5px; font-weight: 500;"
        )
        text.addWidget(name)
        self._platform_text = ", ".join(loaded.plugin.platforms[:3]) or "—"
        platforms = self._platform_text
        if not compatible:
            platforms = "not available for this platform"
        sub = QLabel(platforms)
        sub.setStyleSheet(f"color: {COLORS.faint}; font-size: 9.5px;")
        text.addWidget(sub)
        layout.addLayout(text, 1)
        switch = Switch(checked=enabled and compatible)
        switch.setEnabled(compatible)
        switch.toggled.connect(lambda value: self.toggled.emit(loaded.id, value))
        layout.addWidget(switch)

        self.loaded = loaded
        self.dot = dot
        self.name_label = name
        self.sub_label = sub
        self.switch = switch
        self.set_compatible(compatible, enabled)

    def set_compatible(self, compatible: bool, enabled: bool) -> None:
        self.switch.blockSignals(True)
        self.switch.setEnabled(bool(compatible))
        self.switch.setChecked(bool(enabled and compatible))
        self.switch.blockSignals(False)
        self.name_label.setStyleSheet(
            f"color: {COLORS.text if compatible else COLORS.faint}; "
            "font-size: 11.5px; font-weight: 500;"
        )
        self.dot.set_color(self.loaded.plugin.color if compatible else COLORS.faint)
        self.sub_label.setText(
            self._platform_text if compatible else "not available for this platform"
        )
        self.setToolTip(
            "" if compatible else "This source does not host games for the selected platform."
        )


class MainWindow(QMainWindow):
    def __init__(self, config: Config, registry: PluginRegistry, http: HttpClient,
                 jd: JDownloader, browser, downloaders=None, torrents=None, parent=None) -> None:
        super().__init__(parent)
        self.config = config
        self.registry = registry
        self.http = http
        self.jd = jd
        self.browser = browser
        if downloaders is None:
            from ..downloaders.manager import DownloaderManager
            downloaders = DownloaderManager(config, jd)
        self.downloaders = downloaders
        if torrents is None:
            from ..torrents import TorrentManager
            torrents = TorrentManager(config, downloaders)
        self.torrents = torrents
        self.send_router = SendRouter(downloaders, torrents)
        self.queue_items = load_queue()
        cover_loader().set_enabled(bool(config.get("network.fetch_covers", True)))

        self._cards: dict[str, GameCard] = {}
        self._visible_urls: set[str] = set()
        self._skeletons: list[SkeletonCard] = []
        self._current_platform = str(config.get("ui.last_platform", "All") or "All")
        self._mode = str(config.get("ui.mode", "web") or "web")
        if self._mode not in ("web", "torrent"):
            self._mode = "web"
        self._last_query = object()
        self._last_platform = object()
        self._selected_url = ""
        self._scan_links: list[str] = []
        self._scan_target = ""
        self._scan_details_url = ""
        self._scan_added = 0
        self._page = 1
        self._loading_more = False
        self._has_more = True
        self._page_new = 0
        self._browser_window = None
        self._pending_send = None
        self._pending_manager = ""
        self._search_errors: dict[str, str] = {}
        self._jd_task = SimpleTask(self)
        self._jd_task.done.connect(self._apply_dm_status)
        self._jd_task.failed.connect(self._on_dm_status_failed)
        self._result_cache: dict[tuple, tuple[float, dict[str, list]]] = {}
        self._current_results: dict[str, list] = {}
        self._pending_results: list[tuple[str, SearchResult]] = []
        self._pending_urls: set[str] = set()
        self._search_finished_total: int | None = None
        self._platform_timer = QTimer(self)
        self._platform_timer.setSingleShot(True)
        self._platform_timer.setInterval(140)
        self._platform_timer.timeout.connect(self._run_search)
        self._source_timer = QTimer(self)
        self._source_timer.setSingleShot(True)
        self._source_timer.setInterval(350)
        self._source_timer.timeout.connect(lambda: self._run_search(force=True, use_cache=False))
        self._ui_timer = QTimer(self)
        self._ui_timer.setSingleShot(True)
        self._ui_timer.setInterval(16)
        self._ui_timer.timeout.connect(self._flush_pending_results)

        self.setWindowTitle("GameDock")
        self.setWindowIcon(app_icon())
        self.resize(1460, 940)
        self.setMinimumSize(1120, 720)

        central = QWidget()
        central_layout = QHBoxLayout(central)
        central_layout.setContentsMargins(0, 0, 0, 0)
        central_layout.setSpacing(0)
        central_layout.addWidget(self._build_sidebar())

        content_wrap = QWidget()
        content_layout = QHBoxLayout(content_wrap)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)
        content_layout.addWidget(self._build_content(), 1)

        self.detail = DetailPanel()
        self.detail.set_downloader(self.downloaders.selected_name)
        self.detail.hide()
        content_layout.addWidget(self.detail)
        central_layout.addWidget(content_wrap, 1)
        self.setCentralWidget(central)

        self._notice_timer = QTimer(self)
        self._notice_timer.setSingleShot(True)
        self._notice_timer.timeout.connect(self._clear_notice)

        self._wire_panel()
        self._wire_search()
        self._wire_browser()
        self._restore_geometry()

        self._shortcut("Ctrl+K", self._focus_search)
        self._shortcut("Ctrl+R", self._refresh)
        self._shortcut("Escape", self._close_panel)
        for index in range(5):
            self._shortcut(f"Ctrl+{index + 1}", lambda i=index: self._switch_view(i))

        QTimer.singleShot(150, self._initial_load)

    # --------------------------------------------------------------- building
    def _build_sidebar(self) -> QWidget:
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setAttribute(Qt.WA_StyledBackground, True)
        sidebar.setFixedWidth(252)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        logo_box = QWidget()
        logo_layout = QHBoxLayout(logo_box)
        logo_layout.setContentsMargins(18, 18, 14, 14)
        logo_layout.setSpacing(9)
        logo = QLabel()
        logo.setPixmap(app_icon().pixmap(30, 30))
        logo_layout.addWidget(logo)
        names = QVBoxLayout()
        names.setSpacing(0)
        title = QLabel("GameDock")
        title.setStyleSheet("font-size: 16px; font-weight: 800; color: #E9EEF7; letter-spacing: 0.3px;")
        names.addWidget(title)
        tagline = QLabel("find · grab · download")
        tagline.setStyleSheet(f"color: {COLORS.faint}; font-size: 9.5px;")
        names.addWidget(tagline)
        logo_layout.addLayout(names)
        logo_layout.addStretch(1)
        layout.addWidget(logo_box)

        mode_box = QWidget()
        mode_layout = QHBoxLayout(mode_box)
        mode_layout.setContentsMargins(14, 0, 14, 10)
        mode_layout.setSpacing(6)
        self.mode_group = QButtonGroup(self)
        self.mode_group.setExclusive(True)
        self.mode_buttons = {}
        for value, text in (("web", "Web Sources"), ("torrent", "Torrents")):
            button = QPushButton(text)
            button.setProperty("variant", "pill")
            button.setCheckable(True)
            button.setChecked(self._mode == value)
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(lambda _=False, mode=value: self._set_mode(mode))
            self.mode_group.addButton(button)
            mode_layout.addWidget(button)
            self.mode_buttons[value] = button
        layout.addWidget(mode_box)

        nav = QWidget()
        nav_layout = QVBoxLayout(nav)
        nav_layout.setContentsMargins(0, 4, 0, 8)
        nav_layout.setSpacing(0)
        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.nav_buttons = []
        for index, (glyph, text) in enumerate([
            ("grid", "Discover"),
            ("queue", "Queue"),
            ("plug", "Sources"),
            ("shield", "Trackers"),
            ("settings", "Settings"),
        ]):
            button = QPushButton(f"  {text}")
            button.setIcon(icon(glyph, COLORS.muted, 17))
            button.setProperty("variant", "nav")
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(lambda _=False, i=index: self._switch_view(i))
            self.nav_group.addButton(button, index)
            nav_layout.addWidget(button)
            self.nav_buttons.append(button)
        self.nav_buttons[0].setChecked(True)
        layout.addWidget(nav)

        sources_header = QWidget()
        sources_header_layout = QHBoxLayout(sources_header)
        sources_header_layout.setContentsMargins(18, 12, 12, 6)
        label = QLabel("SOURCES")
        self.sources_label = label
        label.setStyleSheet(f"color: {COLORS.faint}; font-size: 9.5px; font-weight: 800; letter-spacing: 1.2px;")
        sources_header_layout.addWidget(label)
        sources_header_layout.addStretch(1)
        self.enabled_label = QLabel("")
        self.enabled_label.setStyleSheet(f"color: {COLORS.faint}; font-size: 9.5px;")
        sources_header_layout.addWidget(self.enabled_label)
        layout.addWidget(sources_header)

        self.sources_scroll = QScrollArea()
        self.sources_scroll.setWidgetResizable(True)
        self.sources_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.sources_stack = QStackedWidget()
        self.web_sources_content = QWidget()
        self.web_sources_layout = QVBoxLayout(self.web_sources_content)
        self.web_sources_layout.setContentsMargins(8, 0, 8, 6)
        self.web_sources_layout.setSpacing(1)
        self.web_sources_layout.addStretch(1)
        self.tracker_sources_content = QWidget()
        self.tracker_sources_layout = QVBoxLayout(self.tracker_sources_content)
        self.tracker_sources_layout.setContentsMargins(8, 0, 8, 6)
        self.tracker_sources_layout.setSpacing(1)
        self.tracker_sources_layout.addStretch(1)
        self.sources_stack.addWidget(self.web_sources_content)
        self.sources_stack.addWidget(self.tracker_sources_content)
        self.sources_stack.setCurrentIndex(1 if self._mode == "torrent" else 0)
        self.sources_scroll.setWidget(self.sources_stack)
        layout.addWidget(self.sources_scroll, 1)

        manage = QPushButton("Manage sources")
        self.manage_button = manage
        manage.setProperty("variant", "ghost")
        manage.setIcon(icon("settings", COLORS.faint, 14))
        manage.setCursor(Qt.PointingHandCursor)
        manage.setStyleSheet(f"color: {COLORS.faint}; font-size: 10.5px; text-align: left; padding-left: 18px;")
        manage.clicked.connect(lambda: self._switch_view(3 if self._mode == "torrent" else 2))
        layout.addWidget(manage)

        layout.addWidget(Divider())

        self.jd_card = QFrame()
        self.jd_card.setObjectName("Card")
        self.jd_card.setAttribute(Qt.WA_StyledBackground, True)
        self.jd_card.setCursor(Qt.PointingHandCursor)
        jd_layout = QVBoxLayout(self.jd_card)
        jd_layout.setContentsMargins(12, 10, 12, 10)
        jd_layout.setSpacing(4)
        top = QHBoxLayout()
        top.setSpacing(7)
        self.jd_dot = Dot(COLORS.warning, 8)
        top.addWidget(self.jd_dot)
        self.jd_title = QLabel(self.downloaders.selected_name)
        self.jd_title.setStyleSheet(f"color: {COLORS.text}; font-size: 11.5px; font-weight: 600;")
        top.addWidget(self.jd_title)
        top.addStretch(1)
        self.jd_refresh = IconButton("refresh", "Check connection", COLORS.faint, 22, 13)
        self.jd_refresh.clicked.connect(self.check_jd_status)
        top.addWidget(self.jd_refresh)
        jd_layout.addLayout(top)
        self.jd_detail = QLabel("Checking…")
        self.jd_detail.setWordWrap(True)
        self.jd_detail.setStyleSheet(f"color: {COLORS.faint}; font-size: 9.8px;")
        jd_layout.addWidget(self.jd_detail)
        self.jd_card.mouseReleaseEvent = lambda event: self._switch_view(4)  # type: ignore[assignment]
        holder = QWidget()
        holder_layout = QVBoxLayout(holder)
        holder_layout.setContentsMargins(12, 8, 12, 12)
        holder_layout.addWidget(self.jd_card)
        layout.addWidget(holder)
        return sidebar

    def _build_content(self) -> QWidget:
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # ------------------------------------------------------------ top bar
        top = QFrame()
        top.setObjectName("TopBar")
        top.setAttribute(Qt.WA_StyledBackground, True)
        top_layout = QVBoxLayout(top)
        top_layout.setContentsMargins(26, 16, 26, 10)
        top_layout.setSpacing(10)

        search_row = QHBoxLayout()
        search_row.setSpacing(9)
        self.search_field = QLineEdit()
        self.search_field.setObjectName("SearchField")
        self.search_field.setPlaceholderText("Search games across every source…")
        self.search_field.setClearButtonEnabled(True)
        self.search_field.addAction(icon("search", COLORS.faint, 17), QLineEdit.LeadingPosition)
        self.search_field.setMinimumHeight(44)
        search_row.addWidget(self.search_field, 1)
        self.refresh_button = IconButton("refresh", "Refresh results (Ctrl+R)", COLORS.muted, 42, 18)
        self.refresh_button.clicked.connect(self._refresh)
        search_row.addWidget(self.refresh_button)
        top_layout.addLayout(search_row)

        pills_row = QHBoxLayout()
        pills_row.setSpacing(6)
        self.platform_group = QButtonGroup(self)
        self.platform_group.setExclusive(True)
        self._platform_buttons = {}
        for platform in PLATFORM_FILTERS:
            button = QPushButton(platform)
            button.setProperty("variant", "pill")
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            button.setChecked(platform == self._current_platform)
            button.clicked.connect(lambda _=False, value=platform: self._set_platform(value))
            self.platform_group.addButton(button)
            self._platform_buttons[platform] = button
            pills_row.addWidget(button)
        pills_row.addStretch(1)
        self.retry_failed_button = QPushButton("Retry failed")
        self.retry_failed_button.setProperty("variant", "ghost")
        self.retry_failed_button.setIcon(icon("refresh", COLORS.warning, 14))
        self.retry_failed_button.setCursor(Qt.PointingHandCursor)
        self.retry_failed_button.setStyleSheet(f"color: {COLORS.warning}; font-size: 10.5px;")
        self.retry_failed_button.clicked.connect(self._refresh)
        self.retry_failed_button.hide()
        pills_row.addWidget(self.retry_failed_button)
        sort_label = QLabel("Sort")
        sort_label.setStyleSheet(f"color: {COLORS.faint}; font-size: 10.5px;")
        pills_row.addWidget(sort_label)
        self.sort_combo = QComboBox()
        self.sort_combo.addItem("Best match", "relevance")
        self.sort_combo.addItem("Title A–Z", "title")
        self.sort_combo.addItem("Source", "source")
        sort_value = str(self.config.get("ui.sort", "relevance") or "relevance")
        index = self.sort_combo.findData(sort_value)
        self.sort_combo.setCurrentIndex(index if index >= 0 else 0)
        self.sort_combo.setToolTip("Change the order of the result grid")
        self.sort_combo.currentIndexChanged.connect(self._on_sort_changed)
        pills_row.addWidget(self.sort_combo)
        self.count_label = QLabel("")
        self.count_label.setStyleSheet(f"color: {COLORS.faint}; font-size: 10.5px;")
        pills_row.addWidget(self.count_label)
        top_layout.addLayout(pills_row)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(3)
        self.progress.hide()
        top_layout.addWidget(self.progress)
        layout.addWidget(top)

        # --------------------------------------------------------------- views
        self.stack = QStackedWidget()
        self.discover = self._build_discover()
        self.queue_view = QueueView(self.queue_items)
        self.sources_view = SourcesView(self.registry, self.config)
        self.trackers_view = SourcesView(self.registry, self.config, kind="tracker")
        self.settings_view = SettingsView(self.config, self.jd, self.browser, self.downloaders, self.torrents)
        self.stack.addWidget(self.discover)
        self.stack.addWidget(self.queue_view)
        self.stack.addWidget(self.sources_view)
        self.stack.addWidget(self.trackers_view)
        self.stack.addWidget(self.settings_view)
        layout.addWidget(self.stack, 1)

        # ----------------------------------------------------------- status bar
        status = QFrame()
        status.setStyleSheet(f"QFrame {{ background: {COLORS.sidebar}; border-top: 1px solid {COLORS.border}; }}")
        status_layout = QHBoxLayout(status)
        status_layout.setContentsMargins(26, 0, 26, 0)
        status_layout.setSpacing(10)
        self.status_text = QLabel("Ready")
        self.status_text.setStyleSheet(f"color: {COLORS.faint}; font-size: 10.5px;")
        status_layout.addWidget(self.status_text)
        self.notice_label = QLabel("")
        self.notice_label.setStyleSheet(f"color: {COLORS.muted}; font-size: 10.5px;")
        status_layout.addWidget(self.notice_label)
        status_layout.addStretch(1)
        self.hint_label = QLabel("Ctrl+K search   ·   Esc close panel   ·   Ctrl+1…5 views")
        self.hint_label.setStyleSheet(f"color: {COLORS.faint}; font-size: 10px;")
        status_layout.addWidget(self.hint_label)
        status.setFixedHeight(30)
        layout.addWidget(status)
        return content

    def _build_discover(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.discover_scroll = scroll
        scroll.verticalScrollBar().valueChanged.connect(self._maybe_auto_load)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(26, 18, 26, 26)
        layout.setSpacing(12)

        heading_row = QHBoxLayout()
        titles = QVBoxLayout()
        titles.setSpacing(2)
        self.heading = QLabel("Latest releases")
        self.heading.setProperty("role", "h1")
        titles.addWidget(self.heading)
        self.subheading = QLabel("Pulled from your enabled sources. Type a title to search.")
        self.subheading.setStyleSheet(f"color: {COLORS.muted}; font-size: 11.5px;")
        titles.addWidget(self.subheading)
        heading_row.addLayout(titles)
        heading_row.addStretch(1)
        layout.addLayout(heading_row)

        self.source_status = ElidedLabel("")
        self.source_status.setStyleSheet(f"color: {COLORS.faint}; font-size: 10.5px;")
        self.source_status.hide()
        layout.addWidget(self.source_status)

        self.grid_widget = FlowWidget(FlowLayout(None, 0, 16, 16))
        self.grid_layout = self.grid_widget.layout()
        layout.addWidget(self.grid_widget)

        self.load_more_box = QWidget()
        load_more_layout = QHBoxLayout(self.load_more_box)
        load_more_layout.setContentsMargins(0, 4, 0, 10)
        load_more_layout.setSpacing(8)
        load_more_layout.addStretch(1)
        self.load_more_button = QPushButton("Load more results")
        self.load_more_button.setIcon(icon("chevron_down", COLORS.muted, 15))
        self.load_more_button.setCursor(Qt.PointingHandCursor)
        self.load_more_button.setMinimumHeight(36)
        self.load_more_button.clicked.connect(self._load_more)
        load_more_layout.addWidget(self.load_more_button)
        load_more_layout.addStretch(1)
        self.load_more_box.hide()
        layout.addWidget(self.load_more_box)

        self.empty = EmptyState(
            "sparkles",
            "Search for a game",
            "Type a title in the search bar. GameDock queries every enabled site in parallel and "
            "collects the download links for you.",
        )
        layout.addWidget(self.empty)
        layout.addStretch(1)
        scroll.setWidget(content)
        return scroll

    # ------------------------------------------------------------------ wiring
    def _wire_search(self) -> None:
        self.search_controller = SearchController(self.registry, self.http, self.config.data, self)
        self.search_controller.started.connect(lambda _pid: None)
        self.search_controller.plugin_results.connect(self._on_plugin_results)
        self.search_controller.plugin_failed.connect(self._on_plugin_failed)
        self.search_controller.finished.connect(self._on_search_finished)

        self.details_controller = DetailsController(self.registry, self.http, self.config.data, self)
        self.details_controller.ready.connect(self._on_details_ready)
        self.details_controller.failed.connect(self._on_details_failed)

        self.send_controller = SendController(self.send_router, self)
        self.send_controller.sent.connect(self._on_sent)
        self.send_controller.failed.connect(self._on_send_failed)

        self.sources_view.plugins_changed.connect(self._reload_sources)
        self.sources_view.notify.connect(self._toast)
        self.trackers_view.plugins_changed.connect(self._reload_sources)
        self.trackers_view.notify.connect(self._toast)
        self.settings_view.notify.connect(self._toast)
        self.settings_view.changed.connect(self._on_settings_changed)
        self.settings_view.theme_changed.connect(self._on_theme_changed)
        self.settings_view.downloader_changed.connect(self._on_downloader_changed)
        self.settings_view.torrent_changed.connect(self._on_torrent_changed)

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(450)
        self._debounce.timeout.connect(self._on_query_debounced)
        self.search_field.textChanged.connect(lambda _text: self._debounce.start())
        self.search_field.returnPressed.connect(self._run_search_now)

        history = self.config.get("ui.search_history", []) or []
        self._search_history = [str(item) for item in history if isinstance(item, str)][:12]
        self._set_search_completer()
        self._rebuild_sources()

    def _wire_panel(self) -> None:
        self.detail.close_requested.connect(self._close_panel)
        self.detail.send_requested.connect(self._send_to_jd)
        self.detail.browser_scan_requested.connect(self._start_scan)
        self.detail.browser_requested.connect(self._open_browser)
        self.detail.copied.connect(lambda message: self._toast(message, "success"))

    def _wire_browser(self) -> None:
        try:
            self.browser.progress.connect(self._on_scan_progress)
            self.browser.result.connect(self._on_scan_result)
            self.browser.finished.connect(self._on_scan_finished)
            self.browser.error.connect(lambda message: self._toast(message, "warning"))
        except Exception as exc:
            log.warning("Browser resolver unavailable: %s", exc)

    # ------------------------------------------------------------------ startup
    def _shortcut(self, sequence: str, callback) -> None:
        shortcut = QShortcut(QKeySequence(sequence), self)
        shortcut.activated.connect(callback)

    def _initial_load(self) -> None:
        self.check_jd_status()
        self._run_search(force=True)

    def _restore_geometry(self) -> None:
        geometry = self.config.get("ui.geometry")
        if geometry:
            try:
                self.restoreGeometry(QByteArray.fromBase64(geometry.encode("ascii")))
            except Exception:
                pass

    def closeEvent(self, event) -> None:  # noqa: N802
        try:
            self.config.set("ui.geometry", bytes(self.saveGeometry().toBase64()).decode("ascii"))
            self.config.save()
            self._debounce.stop()
            self._platform_timer.stop()
            self._source_timer.stop()
            self._ui_timer.stop()
            QThreadPool.globalInstance().clear()
            self.browser.stop()
            if self._browser_window is not None:
                self._browser_window.close()
        except Exception:
            pass
        super().closeEvent(event)

    # ------------------------------------------------------------------ sources
    def _source_layout(self, mode: str | None = None):
        return self.tracker_sources_layout if (mode or self._mode) == "torrent" else self.web_sources_layout

    def _rebuild_sources(self) -> None:
        for layout, items in (
            (self.web_sources_layout, self.registry.web()),
            (self.tracker_sources_layout, self.registry.trackers()),
        ):
            while layout.count() > 1:
                item = layout.takeAt(0)
                widget = item.widget()
                if widget:
                    destroy_widget(widget)
            for loaded in items:
                enabled = self.config.plugin_enabled(loaded.id)
                row = SourceRow(loaded, enabled, True)
                row.toggled.connect(self._on_source_toggled)
                layout.insertWidget(layout.count() - 1, row)
        self.sources_stack.setCurrentIndex(1 if self._mode == "torrent" else 0)
        self._refresh_mode_labels()
        self._update_source_compatibility()

    def _refresh_mode_labels(self) -> None:
        items = self._mode_items()
        platform = None if self._current_platform == "All" else self._current_platform
        enabled_count = sum(
            1 for item in items
            if self.config.plugin_enabled(item.id)
            and self._plugin_supports_platform(item.plugin, platform)
        )
        self.enabled_label.setText(f"{enabled_count}/{len(items)}")
        self.sources_label.setText("TRACKERS" if self._mode == "torrent" else "SOURCES")
        self.manage_button.setText("Manage trackers" if self._mode == "torrent" else "Manage sources")

    def _update_source_compatibility(self) -> None:
        platform = None if self._current_platform == "All" else self._current_platform
        for layout in (self.web_sources_layout, self.tracker_sources_layout):
            for index in range(layout.count()):
                row = layout.itemAt(index).widget()
                if isinstance(row, SourceRow):
                    enabled = self.config.plugin_enabled(row.loaded.id)
                    compatible = self._plugin_supports_platform(row.loaded.plugin, platform)
                    row.set_compatible(compatible, enabled)
        self._refresh_mode_labels()

    def _on_source_toggled(self, plugin_id: str, enabled: bool) -> None:
        self.config.set_plugin_enabled(plugin_id, enabled)
        self.config.save()
        self._result_cache.clear()
        self._refresh_mode_labels()
        self._source_timer.start()

    def _reload_sources(self) -> None:
        self._result_cache.clear()
        self._rebuild_sources()
        self._run_search(force=True, use_cache=False)

    # ------------------------------------------------------------------- search
    def _focus_search(self) -> None:
        self.search_field.setFocus()
        self.search_field.selectAll()

    def _refresh(self) -> None:
        self._run_search(force=True, use_cache=False)

    def _run_search_now(self) -> None:
        self._debounce.stop()
        self._run_search(force=True)

    def _on_query_debounced(self) -> None:
        # One-letter queries would query every source for noise; wait until the
        # user typed a real word (Enter still searches immediately).
        if len(self.search_field.text().strip()) == 1:
            return
        self._run_search()

    def _set_search_completer(self) -> None:
        completer = QCompleter(self._search_history, self)
        completer.setCaseSensitivity(Qt.CaseInsensitive)
        completer.setFilterMode(Qt.MatchContains)
        completer.setMaxVisibleItems(8)
        self.search_field.setCompleter(completer)
        self._completer = completer

    def _remember_query(self, query: str) -> None:
        query = (query or "").strip()
        if len(query) < 2:
            return
        if self._search_history and self._search_history[0].lower() == query.lower():
            return
        history = [item for item in self._search_history if item.lower() != query.lower()]
        history.insert(0, query)
        self._search_history = history[:12]
        self.config.set("ui.search_history", self._search_history)
        self.config.save()
        self._set_search_completer()

    def _on_sort_changed(self, _index: int) -> None:
        self.config.set("ui.sort", self.sort_combo.currentData())
        self.config.save()
        self._apply_sort()

    def _relevance_score(self, result: SearchResult) -> int:
        query = getattr(self, "_active_query", "")
        wanted = title_tokens(query)
        if not wanted:
            return 0
        found = title_tokens(f"{result.title} {result.url}")
        return len(wanted & found)

    def _apply_sort(self) -> None:
        if not self._cards:
            return
        mode = self.sort_combo.currentData()
        items = list(self._cards.items())
        if mode == "title":
            items.sort(key=lambda item: item[1].result.title.lower())
        elif mode == "source":
            items.sort(key=lambda item: (
                self.registry.plugins[item[1].result.plugin_id].plugin.name.lower()
                if item[1].result.plugin_id in self.registry.plugins else "",
                item[1].result.title.lower(),
            ))
        elif mode == "relevance":
            items.sort(key=lambda item: (
                -self._relevance_score(item[1].result),
                item[1].result.title.lower(),
            ))
        desired = [card for _url, card in items]
        current = [
            self.grid_layout.itemAt(index).widget()
            for index in range(self.grid_layout.count())
        ]
        if current == desired:
            # Cards already appear in the requested order; re-adding them all
            # would rebuild the whole layout for nothing.
            return
        self.grid_widget.setUpdatesEnabled(False)
        try:
            for card in self._cards.values():
                self.grid_layout.removeWidget(card)
            for card in desired:
                self.grid_layout.addWidget(card)
        finally:
            self.grid_widget.setUpdatesEnabled(True)
        self.grid_layout.invalidate()

    def _set_platform(self, platform: str) -> None:
        platform = (platform or "All").strip() or "All"
        self._current_platform = platform
        button = getattr(self, "_platform_buttons", {}).get(platform)
        if button is not None and not button.isChecked():
            button.setChecked(True)
        self.config.set("ui.last_platform", platform)
        self.config.save()
        self._apply_platform_filter()
        self._update_source_compatibility()
        self._platform_timer.start()

    def _set_mode(self, mode: str) -> None:
        if mode not in ("web", "torrent") or mode == self._mode:
            return
        self._mode = mode
        self.config.set("ui.mode", mode)
        self.config.save()
        for value, button in self.mode_buttons.items():
            button.setChecked(value == mode)
        self.sources_stack.setCurrentIndex(1 if mode == "torrent" else 0)
        self._refresh_mode_labels()
        self._update_source_compatibility()
        self._run_search(force=True, use_cache=True)

    def _mode_items(self):
        return self.registry.trackers() if self._mode == "torrent" else self.registry.web()

    @staticmethod
    def _plugin_supports_platform(plugin, platform: str | None) -> bool:
        if not platform or platform == "All":
            return True
        platforms = tuple(getattr(plugin, "platforms", ()) or ())
        if not platforms:
            return True
        return platform in platforms

    def _eligible_plugin_ids(self) -> list[str]:
        platform = None if self._current_platform == "All" else self._current_platform
        return [
            item.id for item in self._mode_items()
            if self.config.plugin_enabled(item.id)
            and self._plugin_supports_platform(item.plugin, platform)
        ]

    def _run_search(self, force: bool = False, use_cache: bool = True) -> None:
        self._platform_timer.stop()
        self._source_timer.stop()
        query = self.search_field.text().strip()
        platform = None if self._current_platform == "All" else self._current_platform
        if (not force and query.casefold() == str(self._last_query).casefold()
                and platform == self._last_platform):
            return
        key = (self._mode, query, platform or "")
        self._last_query = query
        self._last_platform = platform
        self._active_query = query
        self._remember_query(query)
        self._page = 1
        self._loading_more = False
        self._has_more = True
        self._page_new = 0
        self.load_more_box.hide()
        self.load_more_button.setEnabled(True)
        self.load_more_button.setText("Load more results")

        plugin_ids = self._eligible_plugin_ids()
        self._clear_grid()
        self._search_errors = {}
        self._source_counts = {pid: None for pid in plugin_ids}
        self._refresh_source_status()
        self.source_status.show()
        if query:
            self.heading.setText(f"Results for “{query}”")
        else:
            self.heading.setText("Latest torrents" if self._mode == "torrent" else "Latest releases")
        self.subheading.setText(
            f"{len(plugin_ids)} {'tracker' if self._mode == 'torrent' else 'source'}(s) · "
            f"{'searching…' if query else 'loading newest posts…'}"
        )
        self.status_text.setText("Searching…")
        self.progress.show()
        self.count_label.setText("")
        self.retry_failed_button.hide()
        self.empty.hide()

        cached = self._result_cache.get(key)
        if use_cache and cached and time.time() - cached[0] < 180:
            self.progress.hide()
            self._source_counts = {}
            self._current_results = {}
            for plugin_id, results in cached[1].items():
                self._on_plugin_results(plugin_id, results)
            self._on_search_finished(sum(len(items) for items in cached[1].values()))
            return

        self._current_results = {}
        for _index in range(min(6, max(1, len(plugin_ids)))):
            skeleton = SkeletonCard()
            self.grid_layout.addWidget(skeleton)
            self._skeletons.append(skeleton)
        self.search_controller.search(plugin_ids, query, platform, page=1)

    def _clear_grid(self) -> None:
        self._ui_timer.stop()
        self._pending_results.clear()
        self._pending_urls.clear()
        self._search_finished_total = None
        self._current_results = {}
        for card in self._cards.values():
            destroy_widget(card)
        self._cards.clear()
        self._visible_urls.clear()
        for skeleton in self._skeletons:
            skeleton.stop()
            destroy_widget(skeleton)
        self._skeletons.clear()

    def _refresh_source_status(self) -> None:
        bits = []
        tips = []
        for plugin_id, count in getattr(self, "_source_counts", {}).items():
            loaded = self.registry.plugins.get(plugin_id)
            if not loaded:
                continue
            name = loaded.plugin.name
            if plugin_id in self._search_errors:
                bits.append(f"{name} · error")
                tips.append(f"{name}: {self._search_errors[plugin_id]}")
            elif count is None:
                bits.append(f"{name} · …")
            else:
                bits.append(f"{name} · {count}")
        self.source_status.setText("      ".join(bits))
        self.source_status.setToolTip("\n\n".join(tips) if tips else "")
        if hasattr(self, "retry_failed_button"):
            self.retry_failed_button.setVisible(bool(self._search_errors))

    def _on_plugin_results(self, plugin_id: str, results: list[SearchResult]) -> None:
        self._remove_skeleton()
        if self._loading_more:
            self._current_results.setdefault(plugin_id, []).extend(results)
        else:
            self._current_results[plugin_id] = list(results)
        queued = 0
        for result in results:
            if not result.url or result.url in self._cards or result.url in self._pending_urls:
                continue
            self._pending_results.append((plugin_id, result))
            self._pending_urls.add(result.url)
            queued += 1
        self._source_counts[plugin_id] = (
            (self._source_counts.get(plugin_id) or 0) + queued if self._loading_more else queued
        )
        if self._loading_more:
            self._page_new += queued
        self._refresh_source_status()
        self._schedule_flush()

    def _schedule_flush(self) -> None:
        if self._pending_results and not self._ui_timer.isActive():
            self._ui_timer.start(16)

    def _flush_pending_results(self) -> None:
        if not self._pending_results:
            self._maybe_finalize_search()
            return
        self.grid_widget.setUpdatesEnabled(False)
        created = 0
        platform = None if self._current_platform == "All" else self._current_platform
        while self._pending_results and created < 4:
            _plugin_id, result = self._pending_results.pop(0)
            self._pending_urls.discard(result.url)
            if result.url in self._cards:
                continue
            if platform and result.platform not in (None, platform):
                continue
            card = GameCard(result)
            card.clicked.connect(self._open_details)
            card.context_requested.connect(self._card_context_menu)
            self.grid_layout.addWidget(card)
            self._cards[result.url] = card
            created += 1
        self.grid_widget.setUpdatesEnabled(True)
        if self._pending_results:
            self._ui_timer.start(1)
        else:
            self._apply_platform_filter()
            self.empty.setVisible(not self._visible_urls and not self._skeletons)
            self._maybe_finalize_search()

    def _maybe_finalize_search(self) -> None:
        if self._search_finished_total is None or self._pending_results:
            return
        total = self._search_finished_total
        self._search_finished_total = None
        self._finalize_search(total)

    def _on_plugin_failed(self, plugin_id: str, message: str) -> None:
        self._remove_skeleton()
        self._search_errors[plugin_id] = message
        if not self._loading_more:
            self._source_counts[plugin_id] = 0
        self._refresh_source_status()

    def _remove_skeleton(self) -> None:
        if self._skeletons:
            skeleton = self._skeletons.pop()
            skeleton.stop()
            destroy_widget(skeleton)

    def _on_search_finished(self, total: int) -> None:
        if self._pending_results:
            self._search_finished_total = total
            return
        self._finalize_search(total)

    def _finalize_search(self, total: int) -> None:
        if self._loading_more:
            self._loading_more = False
            self.load_more_button.setEnabled(True)
            self.load_more_button.setText("Load more results")
            self._apply_sort()
            self._apply_platform_filter()
            self.subheading.setText(
                f"{len(getattr(self, '_source_counts', {}))} source(s) · "
                f"{len(self._cards)} result(s)"
            )
            if self._page_new <= 0:
                self._has_more = False
                self.load_more_box.hide()
                self.status_text.setText("No more results")
            else:
                self._has_more = True
                self.load_more_box.show()
                self.status_text.setText(f"Page {self._page} · {len(self._cards)} result(s)")
            self._store_results_cache()
            return

        self.progress.hide()
        for skeleton in self._skeletons:
            skeleton.stop()
            destroy_widget(skeleton)
        self._skeletons.clear()
        self._apply_sort()
        self._apply_platform_filter()
        errors = len(self._search_errors)
        sources = len(getattr(self, "_source_counts", {}))
        self.status_text.setText(
            f"{len(self._visible_urls)} result(s) from {sources} source(s)"
            + (f" · {errors} source error(s)" if errors else "")
        )
        self.subheading.setText(
            f"{len(getattr(self, '_source_counts', {}))} source(s) · "
            f"{len(self._cards)} result(s)"
            + (" · some sources failed" if errors else "")
        )
        self._has_more = bool(self._cards)
        self.load_more_button.setEnabled(True)
        self.load_more_button.setText("Load more results")
        self.load_more_box.setVisible(bool(self._cards))
        if not self._cards:
            self._show_empty("No results", "Try another spelling, a shorter title, or enable more sources.")
        self._store_results_cache()

    def _store_results_cache(self) -> None:
        if not self._current_results:
            return
        key = (self._mode, self._active_query, self._last_platform or "")
        self._result_cache[key] = (time.time(), {
            plugin_id: list(results) for plugin_id, results in self._current_results.items()
        })
        if len(self._result_cache) > 12:
            oldest = min(self._result_cache, key=lambda item: self._result_cache[item][0])
            self._result_cache.pop(oldest, None)

    # --------------------------------------------------------------- pagination
    def _load_more(self) -> None:
        if self._loading_more or not self._has_more or not self._cards:
            return
        plugin_ids = self._eligible_plugin_ids()
        if not plugin_ids:
            self._has_more = False
            self.load_more_box.hide()
            return
        query = self.search_field.text().strip()
        platform = None if self._current_platform == "All" else self._current_platform
        self._page += 1
        self._loading_more = True
        self._page_new = 0
        self.load_more_button.setEnabled(False)
        self.load_more_button.setText(f"Loading page {self._page}…")
        self.status_text.setText(f"Loading more results (page {self._page})…")
        self.search_controller.search(plugin_ids, query, platform, page=self._page)

    def _maybe_auto_load(self, value: int) -> None:
        if self._loading_more or not self._has_more or not self._cards:
            return
        if value <= 0:
            return
        bar = self.discover_scroll.verticalScrollBar()
        if bar.maximum() <= 0:
            return
        if value >= bar.maximum() - 420:
            self._load_more()

    def _show_empty(self, title: str, text: str) -> None:
        self.empty.set_content(title, text)
        self.empty.show()
        self.empty.raise_()

    def _apply_platform_filter(self) -> None:
        platform = self._current_platform
        visible = 0
        self.grid_widget.setUpdatesEnabled(False)
        try:
            for url, card in self._cards.items():
                card_platform = card.result.platform
                show = platform == "All" or card_platform is None or card_platform == platform
                card.setVisible(show)
                if show:
                    visible += 1
        finally:
            self.grid_widget.setUpdatesEnabled(True)
        self._visible_urls = {
            url for url, card in self._cards.items()
            if not card.isHidden()
        }
        self.count_label.setText(f"{visible} result(s)" if visible else "")
        if visible:
            if self.empty.isVisible():
                self.empty.hide()
        elif self._cards:
            label = platform if platform != "All" else "matching"
            self.empty.set_content(
                f"No {label} games here",
                "Switch the platform filter to All or pick another platform.",
            )
            self.empty.setVisible(True)
            self.empty.raise_()

    # ------------------------------------------------------------------ details
    def _open_details(self, result: SearchResult) -> None:
        previous = self._selected_url
        self._selected_url = result.url
        if previous and previous != result.url and previous in self._cards:
            self._cards[previous].set_selected(False)
        card = self._cards.get(result.url)
        if card is not None:
            card.set_selected(True)
        self.detail.show()
        self.detail.show_loading(result)
        self.details_controller.load(result.plugin_id, result)

    def _on_details_ready(self, details: GameDetails) -> None:
        if details.source_url.rstrip("/") != self._selected_url.rstrip("/"):
            return
        self.detail.set_details(details)
        self._update_send_label()
        has_vault = any("link-vault.org" in link.url for link in details.links)
        if has_vault:
            self._toast(
                "SuperPSX mirrors are on LinkVault — press Browse, complete the check, then “Scan this page”.",
                "info",
            )
        if (bool(self.config.get("network.browser_scan", True))
                and details.links and details.needs_browser and not has_vault):
            urls = self.detail.scan_urls()
            if urls:
                QTimer.singleShot(250, lambda: self._start_scan(details, urls))

    def _on_details_failed(self, message: str) -> None:
        self.detail.show_error(message)
        self._toast(f"Could not load links: {message}", "error")

    def _close_panel(self) -> None:
        if self.browser.busy:
            self.browser.stop()
        self.detail.hide()
        previous = self._selected_url
        if previous and previous in self._cards:
            self._cards[previous].set_selected(False)
        self._selected_url = ""
        self._scan_target = ""
        self._scan_links = []
        self._scan_added = 0

    def _card_context_menu(self, result: SearchResult, pos: QPoint) -> None:
        menu = QMenu(self)
        open_action = QAction(icon("external", COLORS.muted, 15), "Open page", menu)
        open_action.triggered.connect(lambda: QDesktopServices.openUrl(QUrl(result.url)))
        menu.addAction(open_action)
        details_action = QAction(icon("search", COLORS.muted, 15), "Show download links", menu)
        details_action.triggered.connect(lambda: self._open_details(result))
        menu.addAction(details_action)
        menu.addSeparator()
        copy_link = QAction(icon("copy", COLORS.muted, 15), "Copy link", menu)
        copy_link.triggered.connect(lambda: self._copy(result.url))
        menu.addAction(copy_link)
        copy_title = QAction(icon("copy", COLORS.muted, 15), "Copy title", menu)
        copy_title.triggered.connect(lambda: self._copy(result.title))
        menu.addAction(copy_title)
        menu.exec(pos)

    def _copy(self, text: str) -> None:
        QApplication.clipboard().setText(text)
        self._toast("Copied to clipboard", "success")

    # ------------------------------------------------------------------- browser
    def _on_scan_progress(self, message: str) -> None:
        self.detail.set_scanning(True, message)
        self.status_text.setText(message)

    def _on_scan_result(self, result) -> None:
        new_urls = [url for url in (getattr(result, "links", []) or []) if url not in self._scan_links]
        if not new_urls:
            return
        self._scan_links.extend(new_urls)
        if self._panel_matches_scan():
            self._scan_added += self.detail.add_scan_links(new_urls, getattr(result, "text", ""))

    def _panel_matches_scan(self) -> bool:
        details = self.detail._details
        if not details or not self.detail.isVisible():
            return False
        return details.source_url.rstrip("/") == getattr(self, "_scan_details_url", "").rstrip("/")

    def _start_scan(self, details: GameDetails, urls: list[str]) -> None:
        if not urls:
            return
        if details.source_url.rstrip("/") != self._selected_url.rstrip("/"):
            # The user selected another game between scheduling and running.
            return
        if self.browser.busy:
            self._toast("A browser scan is already running", "warning")
            return
        key = details.source_url + "|" + "|".join(urls)
        if key == self._scan_target and self._scan_links:
            return
        self._scan_target = key
        self._scan_details_url = details.source_url
        self._scan_links = []
        self._scan_added = 0
        host = guess_host(urls[0])
        self.detail.set_scanning(True, f"Opening {host.name if host else 'page'} in the browser…")
        self.status_text.setText("Browser scan running…")
        self.browser.resolve(urls[:2], timeout_ms=30000)

    def _open_browser(self, url: str) -> None:
        if not url:
            return
        try:
            from .browser_window import BrowserWindow
        except Exception as exc:
            self._toast(f"Embedded browser is unavailable: {exc}", "warning")
            return
        try:
            if self._browser_window is None:
                self._browser_window = BrowserWindow(self.browser, self)
                self._browser_window.page_scanned.connect(self._on_visible_scan)
            self._browser_window.open(url)
            self._toast("Sign in, then press “Scan this page”.", "info")
        except Exception as exc:
            self._toast(f"Could not open the browser: {exc}", "warning")

    def _on_visible_scan(self, payload: dict) -> None:
        if not self.detail.isVisible() or not self.detail._details:
            self._toast("Open a game first, then scan from the browser", "info")
            return
        import html as html_module

        from ..sdk import extract_links

        url = str(payload.get("url") or "")
        text = str(payload.get("text") or "")
        anchors = (payload.get("anchors") or [])[:800]
        markup = "".join(
            f'<a href="{html_module.escape(str(a.get("href") or ""), quote=True)}">'
            f'{html_module.escape(str(a.get("text") or ""))}</a>'
            for a in anchors
            if isinstance(a, dict) and a.get("href")
        )
        found = extract_links(markup, url)
        urls = [
            link.url for link in found
            if link.kind in ("direct", "container", "crypt", "torrent", "magnet")
        ]
        added = self.detail.add_scan_links(urls, text) if urls else 0
        self.detail.apply_scan_metadata(text)
        if added:
            self._toast(f"Added {added} link(s) from the visible page", "success")
        else:
            self._toast(
                "No file links on the visible page yet — click a host/Download button, then scan again.",
                "warning",
            )

    def _scan_from_browser(self, url: str) -> None:
        if not self.detail.isVisible() or not self.detail._details:
            self._toast("Open a game first, then scan from the browser", "info")
            return
        self._scan_target = ""
        self._scan_links = []
        self._start_scan(self.detail._details, [url])
    def _on_scan_finished(self, results) -> None:
        for result in results:
            new_urls = [url for url in (getattr(result, "links", []) or []) if url not in self._scan_links]
            if new_urls:
                self._scan_links.extend(new_urls)
                if self._panel_matches_scan():
                    self._scan_added += self.detail.add_scan_links(new_urls, getattr(result, "text", ""))
            if self._panel_matches_scan() and getattr(result, "text", ""):
                self.detail.apply_scan_metadata(result.text)
        self.detail.set_scanning(False)
        self.status_text.setText("Ready")
        if self._scan_added:
            self._toast(f"Browser scan found {self._scan_added} extra link(s)", "success")
        elif self._scan_links:
            self._toast("The links were already in the list", "info")
        else:
            self._toast("No final links found — the mirror may need a manual step", "warning")

    # ---------------------------------------------------------------------- send
    def _send_to_jd(self, details: GameDetails, urls: list[str], passwords: list[str]) -> None:
        self._pending_send = (details, len(urls))
        self._pending_manager = self.send_router.label_for(urls)
        self.status_text.setText(f"Sending to {self._pending_manager}…")
        self.send_controller.send(details.title, urls, passwords, details.source_url)

    def _on_sent(self, result) -> None:
        if not getattr(result, "ok", True):
            self._pending_send = None
            self._pending_manager = ""
            self.detail.send_finished(False)
            self.status_text.setText(result.message or "Send failed")
            detail = f": {result.detail}" if getattr(result, "detail", "") else ""
            self._toast(f"{result.message or 'Send failed'}{detail}", "error")
            return
        self.detail.send_finished(True)
        self.status_text.setText(result.message)
        if result.copy_text:
            QApplication.clipboard().setText(result.copy_text)
        if result.mode == "clipboard":
            self._toast(result.message or "Links copied to clipboard", "warning")
        else:
            self._toast(result.message, "success")
        pending = getattr(self, "_pending_send", None)
        if pending:
            details, link_count = pending
            self.queue_view.add({
                "title": details.title,
                "source_url": details.source_url,
                "plugin_id": details.plugin_id,
                "links": link_count,
                "mode": result.mode,
                "manager": getattr(self, "_pending_manager", self.downloaders.selected_name),
                "time": datetime.now().strftime("%d %b %H:%M"),
                "status": "sent",
            })
            self._pending_send = None
        self.check_jd_status()

    def _on_send_failed(self, message: str) -> None:
        self._pending_send = None
        self._pending_manager = ""
        self.detail.send_finished(False)
        self.status_text.setText("Send failed")
        self._toast(f"Send failed: {message}", "error")

    # ------------------------------------------------------------------- download manager
    def check_jd_status(self) -> None:
        if getattr(self, "_jd_checking", False):
            return
        self._jd_checking = True
        self._jd_task.run(self.downloaders.status, priority=20)

    def _apply_dm_status(self, status) -> None:
        self._jd_checking = False
        color = COLORS.success if status.connected else COLORS.warning
        self.jd_dot.set_color(color)
        label = status.label
        self.jd_title.setText(label if len(label) < 30 else self.downloaders.selected_name)
        self.jd_detail.setText(status.detail or ("Connected" if status.connected else "Not connected"))
        self.jd_card.setToolTip(f"{status.label}\n{status.detail}")
        self.settings_view.update_dm_status(status)

    def _on_dm_status_failed(self, message: str) -> None:
        self._jd_checking = False
        log.warning("Download manager status failed: %s", message)
        self.jd_dot.set_color(COLORS.danger)
        self.jd_title.setText(self.downloaders.selected_name)
        self.jd_detail.setText(message[:160])
        self.settings_view.dm_test_button.setEnabled(True)
        self.settings_view.dm_status_label.setText("Download manager unavailable")
        self.settings_view.dm_status_detail.setText(message[:240])

    def _on_downloader_changed(self, _plugin_id: str) -> None:
        self._update_send_label()
        self.jd_title.setText(self.downloaders.selected_name)
        self._toast(f"Download manager: {self.downloaders.selected_name}", "info")
        self.check_jd_status()

    def _update_send_label(self) -> None:
        details = self.detail._details
        has_torrent = bool(details and any(
            is_torrent_url(link.url) or link.kind in ("torrent", "magnet")
            for link in details.links
        ))
        name = self.torrents.short_label if has_torrent else self.downloaders.selected_name
        self.detail.set_downloader(name)

    def _on_torrent_changed(self) -> None:
        self._update_send_label()
        self._toast(f"Torrent manager: {self.torrents.short_label}", "info")

    # -------------------------------------------------------------------- views
    def _switch_view(self, index: int) -> None:
        if index != 0 and self.detail.isVisible():
            self._close_panel()
        self.stack.setCurrentIndex(index)
        if 0 <= index < len(self.nav_buttons):
            self.nav_buttons[index].setChecked(True)
        if index == 2:
            self.sources_view.refresh()
        elif index == 3:
            self.trackers_view.refresh()
        elif index == 4:
            self.settings_view.refresh_status()

    def _on_settings_changed(self) -> None:
        cover_loader().set_enabled(bool(self.config.get("network.fetch_covers", True)))
        self.check_jd_status()
        self._result_cache.clear()
        self._run_search(force=True, use_cache=False)

    def _on_theme_changed(self, color: str) -> None:
        apply_theme(QApplication.instance(), color)
        self.update()

    # -------------------------------------------------------------------- misc
    def _toast(self, message: str, kind: str = "info") -> None:
        """Show a short, inline status message — never a floating window."""
        log.info("%s", message)
        if not hasattr(self, "notice_label"):
            return
        color = {
            "success": COLORS.success,
            "warning": COLORS.warning,
            "error": COLORS.danger,
        }.get(kind, COLORS.muted)
        try:
            self.notice_label.setStyleSheet(f"color: {color}; font-size: 10.5px;")
            self.notice_label.setText(str(message).splitlines()[-1][:160])
            self._notice_timer.start(6000)
        except RuntimeError:
            pass

    def _clear_notice(self) -> None:
        try:
            self.notice_label.setText("")
        except RuntimeError:
            pass

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
