"""Settings view: JDownloader, MyJDownloader, network and appearance."""

from __future__ import annotations

import logging

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from ..config import Config, SecretStore
from ..cookies import detect_profiles, import_cookies
from ..jdownloader import JDownloader, detect_folderwatch
from ..paths import CACHE_DIR, CONFIG_DIR, open_in_file_manager
from ..torrents import MODE_LABELS
from .icons import icon
from .theme import COLORS
from .widgets import Divider, Dot, SectionCard, Switch, destroy_widget
from .workers import SimpleTask

log = logging.getLogger(__name__)

_MODES = [
    ("auto", "Automatic (recommended)"),
    ("local", "Local JDownloader API"),
    ("myjd", "MyJDownloader (remote)"),
    ("crawljob", "Folder Watch (.crawljob)"),
    ("clipboard", "Clipboard only"),
]

_ACCENTS = ["#7C6CFF", "#5B8CFF", "#22D3A6", "#FFB454", "#FF5D73", "#F472B6"]


def _hint(text: str) -> QLabel:
    label = QLabel(text)
    label.setWordWrap(True)
    label.setStyleSheet(f"color: {COLORS.faint}; font-size: 10.5px;")
    return label


def _field(label_text: str, widget: QWidget, hint: str = "") -> QWidget:
    box = QWidget()
    layout = QVBoxLayout(box)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(4)
    label = QLabel(label_text)
    label.setStyleSheet(f"color: {COLORS.muted}; font-size: 10.5px; font-weight: 600;")
    layout.addWidget(label)
    layout.addWidget(widget)
    if hint:
        layout.addWidget(_hint(hint))
    return box


class SettingsView(QWidget):
    changed = Signal()
    theme_changed = Signal(str)
    notify = Signal(str, str)
    downloader_changed = Signal(str)
    torrent_changed = Signal()

    def __init__(self, config: Config, jd: JDownloader, browser=None,
                 downloaders=None, torrents=None, parent=None) -> None:
        super().__init__(parent)
        self.config = config
        self.jd = jd
        self.browser = browser
        self.downloaders = downloaders
        self.torrents = torrents
        self._task = SimpleTask(self)
        self._task.done.connect(self._on_test_done)
        self._task.failed.connect(lambda message: self._testing(False, message))
        self._dm_task = SimpleTask(self)
        self._dm_task.done.connect(self._on_dm_test_done)
        self._dm_task.failed.connect(self._on_dm_test_failed)
        self._torrent_task = SimpleTask(self)
        self._torrent_task.done.connect(self._on_torrent_test_done)
        self._torrent_task.failed.connect(self._on_torrent_test_failed)
        self._cookie_task = SimpleTask(self)
        self._cookie_task.done.connect(self._on_cookies_loaded)
        self._cookie_task.failed.connect(self._on_cookies_failed)
        self._cookie_profile_label = ""
        self._dm_loading = False
        self._dm_widgets: dict[str, object] = {}
        self._dm_field_defs = []
        self._torrent_widgets: dict[str, QLineEdit] = {}

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        header = QWidget()
        header_layout = QVBoxLayout(header)
        header_layout.setContentsMargins(26, 20, 26, 14)
        header_layout.setSpacing(2)
        title = QLabel("Settings")
        title.setProperty("role", "h1")
        header_layout.addWidget(title)
        subtitle = QLabel("Choose a download manager, connect JDownloader, tune the search limits and change the look.")
        subtitle.setWordWrap(True)
        subtitle.setStyleSheet(f"color: {COLORS.muted}; font-size: 11.5px;")
        header_layout.addWidget(subtitle)
        outer.addWidget(header)
        outer.addWidget(Divider())

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        self.content_layout = QVBoxLayout(content)
        self.content_layout.setContentsMargins(26, 16, 26, 28)
        self.content_layout.setSpacing(12)
        scroll.setWidget(content)
        outer.addWidget(scroll, 1)

        self._build_jd_card()
        self._build_myjd_card()
        self._build_network_card()
        self._build_gated_card()
        self._build_appearance_card()
        self._build_manager_card()
        self._build_torrent_card()
        self.content_layout.addStretch(1)
        self._loading = False
        self.refresh_status()

    # -------------------------------------------------------------------- build
    def _build_jd_card(self) -> None:
        card = SectionCard("JDownloader", "Where should links go? Automatic tries local API → MyJDownloader → Folder Watch → clipboard.")
        self.jd_card = card
        self.content_layout.addWidget(card)

        status_row = QHBoxLayout()
        status_row.setSpacing(8)
        self.status_dot = Dot(COLORS.warning, 9)
        status_row.addWidget(self.status_dot)
        self.status_label = QLabel("Checking…")
        self.status_label.setStyleSheet(f"color: {COLORS.text}; font-size: 12px; font-weight: 600;")
        status_row.addWidget(self.status_label)
        status_row.addStretch(1)
        self.test_button = QPushButton("Test connection")
        self.test_button.setIcon(icon("plug", COLORS.muted, 15))
        self.test_button.clicked.connect(self._test_connection)
        status_row.addWidget(self.test_button)
        card.add_layout(status_row)
        self.status_detail = QLabel("")
        self.status_detail.setWordWrap(True)
        self.status_detail.setStyleSheet(f"color: {COLORS.muted}; font-size: 11px;")
        card.add(self.status_detail)

        self.mode_combo = QComboBox()
        for value, label in _MODES:
            self.mode_combo.addItem(label, value)
        self._set_combo(self.mode_combo, self.config.get("jd.mode", "auto"))
        self.mode_combo.currentIndexChanged.connect(self._save)
        card.add(_field("Transfer mode", self.mode_combo))

        row = QHBoxLayout()
        row.setSpacing(10)
        self.host_field = QLineEdit(self.config.get("jd.local_host", "127.0.0.1"))
        self.port_field = QSpinBox()
        self.port_field.setRange(1, 65535)
        self.port_field.setValue(int(self.config.get("jd.local_port", 9666)))
        row.addWidget(_field("Local host", self.host_field), 2)
        row.addWidget(_field("Port", self.port_field), 1)
        card.add_layout(row)

        folder_row = QHBoxLayout()
        folder_row.setSpacing(6)
        self.folder_field = QLineEdit(self.config.get("jd.folderwatch", ""))
        self.folder_field.setPlaceholderText("Auto-detect")
        folder_row.addWidget(self.folder_field, 1)
        browse = QPushButton("Browse")
        browse.clicked.connect(self._browse_folder)
        folder_row.addWidget(browse)
        auto = QPushButton("Auto-detect")
        auto.clicked.connect(self._detect_folder)
        folder_row.addWidget(auto)
        card.add(_field("Folder Watch directory", _wrap(folder_row), "JDownloader → Settings → Folder Watch. Required for .crawljob mode."))

        download_row = QHBoxLayout()
        download_row.setSpacing(6)
        self.download_field = QLineEdit(self.config.get("jd.download_folder", ""))
        self.download_field.setPlaceholderText("JDownloader default")
        download_row.addWidget(self.download_field, 1)
        download_browse = QPushButton("Browse")
        download_browse.clicked.connect(self._browse_download)
        download_row.addWidget(download_browse)
        card.add(_field("Download folder (optional)", _wrap(download_row)))

        switches = QHBoxLayout()
        switches.setSpacing(26)
        self.autostart_switch = Switch(checked=bool(self.config.get("jd.autostart", False)))
        self.autoextract_switch = Switch(checked=bool(self.config.get("jd.autoextract", True)))
        switches.addLayout(_switch_field("Start downloads automatically", self.autostart_switch))
        switches.addLayout(_switch_field("Extract archives", self.autoextract_switch))
        switches.addStretch(1)
        card.add_layout(switches)

        for widget in (self.host_field, self.folder_field, self.download_field):
            widget.editingFinished.connect(self._save)
        self.port_field.valueChanged.connect(self._save)
        self.autostart_switch.toggled.connect(self._save)
        self.autoextract_switch.toggled.connect(self._save)

    def _build_myjd_card(self) -> None:
        card = SectionCard("MyJDownloader", "Optional. Use this when JDownloader runs on a NAS, server or another PC.")
        self.myjd_card = card
        self.content_layout.addWidget(card)

        row = QHBoxLayout()
        row.setSpacing(10)
        self.email_field = QLineEdit(self.config.get("jd.email", ""))
        self.email_field.setPlaceholderText("you@example.com")
        self.password_field = QLineEdit(self.config.session_password)
        self.password_field.setEchoMode(QLineEdit.Password)
        self.password_field.setPlaceholderText("MyJDownloader password")
        row.addWidget(_field("Email", self.email_field), 1)
        row.addWidget(_field("Password", self.password_field), 1)
        card.add_layout(row)

        row2 = QHBoxLayout()
        row2.setSpacing(20)
        self.remember_switch = Switch(checked=bool(self.config.get("jd.remember_password", False)))
        self.device_field = QLineEdit(self.config.get("jd.device", ""))
        self.device_field.setPlaceholderText("First device")
        row2.addLayout(_switch_field("Remember password", self.remember_switch))
        row2.addWidget(_field("Device name", self.device_field), 1)
        card.add_layout(row2)

        self.device_combo = QComboBox()
        self.device_combo.hide()
        self.device_combo.currentIndexChanged.connect(self._device_selected)
        card.add(self.device_combo)
        card.add(_hint("Passwords are encrypted with Windows DPAPI when available."))

        self.email_field.editingFinished.connect(self._save)
        self.password_field.editingFinished.connect(self._save)
        self.device_field.editingFinished.connect(self._save)
        self.remember_switch.toggled.connect(self._save)

    def _build_network_card(self) -> None:
        card = SectionCard("Search & network", "Limits and browser behaviour.")
        self.content_layout.addWidget(card)

        row = QHBoxLayout()
        row.setSpacing(10)
        self.timeout_field = QSpinBox()
        self.timeout_field.setRange(5, 120)
        self.timeout_field.setSuffix(" s")
        self.timeout_field.setValue(int(self.config.get("network.timeout", 25)))
        self.results_field = QSpinBox()
        self.results_field.setRange(4, 80)
        self.results_field.setValue(int(self.config.get("network.max_results", 24)))
        row.addWidget(_field("Request timeout", self.timeout_field), 1)
        row.addWidget(_field("Results per page", self.results_field), 1)
        card.add_layout(row)
        card.add(_hint("Each “Load more” fetches another page of results from every enabled source."))

        self.proxy_field = QLineEdit(self.config.get("network.proxy", ""))
        self.proxy_field.setPlaceholderText("http://127.0.0.1:8080 (optional)")
        card.add(_field("Proxy", self.proxy_field))

        self.browser_switch = Switch(checked=bool(self.config.get("network.browser_scan", True)))
        card.add_layout(_switch_field(
            "Automatically use the built-in browser for protected pages",
            self.browser_switch,
        ))
        card.add(_hint("Cloudflare checks, JavaScript download pages and shorteners need this. It uses more time and memory."))

        self.covers_switch = Switch(checked=bool(self.config.get("network.fetch_covers", True)))
        card.add_layout(_switch_field(
            "Fetch missing cover art (Steam / Wikipedia / site image)",
            self.covers_switch,
        ))
        card.add(_hint("Only cards without a cover are looked up, when they become visible. Results are cached for 30 days."))

        self.timeout_field.valueChanged.connect(self._save)
        self.results_field.valueChanged.connect(self._save)
        self.proxy_field.editingFinished.connect(self._save)
        self.browser_switch.toggled.connect(self._save)
        self.covers_switch.toggled.connect(self._save)

    def _build_gated_card(self) -> None:
        card = SectionCard(
            "Gated sites & cookies",
            "Copy the login from Chrome/Edge so SuperPSX, LinkVault or IGG mirrors open without signing in again.",
        )
        self.content_layout.addWidget(card)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.browser_combo = QComboBox()
        self.browser_combo.setMinimumWidth(230)
        row.addWidget(_field("Browser profile", self.browser_combo), 1)
        self.cookie_import_button = QPushButton("Import cookies")
        self.cookie_import_button.setIcon(icon("download", COLORS.muted, 15))
        self.cookie_import_button.setEnabled(False)
        self.cookie_import_button.clicked.connect(self._import_cookies)
        row.addWidget(self.cookie_import_button, alignment=Qt.AlignBottom)
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self._refresh_browser_profiles)
        row.addWidget(refresh, alignment=Qt.AlignBottom)
        card.add_layout(row)

        self.cookie_domains = QLineEdit(str(self.config.get("network.cookie_domains", "")))
        self.cookie_domains.setPlaceholderText("superpsx.com, link-vault.org (empty = all cookies)")
        card.add(_field("Only these domains", self.cookie_domains))

        actions = QHBoxLayout()
        actions.setSpacing(8)
        clear = QPushButton("Clear GameDock cookies")
        clear.setIcon(icon("close", COLORS.muted, 14))
        clear.clicked.connect(self._clear_cookies)
        actions.addWidget(clear)
        actions.addStretch(1)
        card.add_layout(actions)
        card.add(_hint(
            "Cookies are written only into GameDock's private WebEngine profile. "
            "Chrome 127+ may protect some cookies with app-bound encryption; sign in once "
            "with the embedded browser if a site still asks for a login."
        ))

        self.cookie_domains.editingFinished.connect(self._save)
        self._profiles_loaded = False

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if not self._profiles_loaded:
            self._profiles_loaded = True
            self._refresh_browser_profiles()

    def _refresh_browser_profiles(self) -> None:
        self.browser_combo.clear()
        try:
            profiles = detect_profiles()
        except Exception as exc:
            profiles = []
            self.notify.emit(f"Could not read browser profiles: {exc}", "warning")
        for profile in profiles:
            self.browser_combo.addItem(profile.label, profile)
        if not profiles:
            self.browser_combo.addItem("No Chromium browser found", None)
        self.cookie_import_button.setEnabled(bool(profiles) and self.browser is not None)

    def _import_cookies(self) -> None:
        profile = self.browser_combo.currentData()
        if not profile:
            self.notify.emit("No browser profile selected", "warning")
            return
        if self.browser is None:
            self.notify.emit("The embedded browser is unavailable", "warning")
            return
        domains = [
            part.strip() for part in self.cookie_domains.text().split(",") if part.strip()
        ]
        self._cookie_profile_label = profile.label
        self.cookie_import_button.setEnabled(False)
        self.cookie_import_button.setText("Importing…")
        # Reading another browser's cookie database can take a moment; keep it
        # off the UI thread and apply the cookies back on the UI thread.
        self._cookie_task.run(import_cookies, profile, domains=domains or None)

    def _on_cookies_loaded(self, payload) -> None:
        self.cookie_import_button.setEnabled(self.browser is not None)
        self.cookie_import_button.setText("Import cookies")
        try:
            cookies, stats = payload
        except Exception:
            self.notify.emit("Cookie import returned an unexpected result", "error")
            return
        label = self._cookie_profile_label or "browser"
        if self.browser is None:
            self.notify.emit("The embedded browser is unavailable", "warning")
            return
        try:
            applied = self.browser.apply_cookies(cookies)
        except Exception as exc:
            self.notify.emit(f"Cookie import failed: {exc}", "error")
            return
        if applied:
            detail = f"{applied} cookie(s) from {label}"
            if stats.get("failed"):
                detail += f" · {stats['failed']} protected/skipped"
            self.notify.emit(f"Imported {detail}", "success")
        else:
            self.notify.emit(
                f"No cookies could be imported from {label} "
                f"({stats.get('failed', 0)} protected)",
                "warning",
            )

    def _on_cookies_failed(self, message: str) -> None:
        self.cookie_import_button.setEnabled(self.browser is not None)
        self.cookie_import_button.setText("Import cookies")
        self.notify.emit(f"Cookie import failed: {message}", "error")

    def _clear_cookies(self) -> None:
        if self.browser is None:
            return
        self.browser.clear_cookies()
        self.notify.emit("GameDock browser cookies cleared", "info")

    def _build_manager_card(self) -> None:
        card = SectionCard(
            "Download manager",
            "Every manager is a separate plugin. Pick one, fill in its connection details and use Test.",
        )
        self.dm_card = card
        self.content_layout.insertWidget(0, card)

        status_row = QHBoxLayout()
        status_row.setSpacing(8)
        self.dm_dot = Dot(COLORS.warning, 9)
        status_row.addWidget(self.dm_dot)
        self.dm_status_label = QLabel("Checking…")
        self.dm_status_label.setStyleSheet(
            f"color: {COLORS.text}; font-size: 12px; font-weight: 600;")
        status_row.addWidget(self.dm_status_label)
        status_row.addStretch(1)
        self.dm_test_button = QPushButton("Test")
        self.dm_test_button.setIcon(icon("plug", COLORS.muted, 15))
        self.dm_test_button.clicked.connect(self._test_dm)
        status_row.addWidget(self.dm_test_button)
        card.add_layout(status_row)

        self.dm_status_detail = QLabel("")
        self.dm_status_detail.setWordWrap(True)
        self.dm_status_detail.setStyleSheet(f"color: {COLORS.muted}; font-size: 11px;")
        card.add(self.dm_status_detail)

        self.dm_combo = QComboBox()
        self.dm_combo.setMinimumWidth(260)
        plugins = self.downloaders.plugins if self.downloaders is not None else []
        self._dm_loading = True
        if plugins:
            for plugin in plugins:
                self.dm_combo.addItem(plugin.name, plugin.id)
            selected = str(self.config.get("dm.plugin", "jdownloader") or "jdownloader")
            index = self.dm_combo.findData(selected)
            self.dm_combo.setCurrentIndex(index if index >= 0 else 0)
        else:
            self.dm_combo.addItem("JDownloader", "jdownloader")
            self.dm_combo.setEnabled(False)
            self.dm_test_button.setEnabled(False)
        self._dm_loading = False
        self.dm_combo.currentIndexChanged.connect(self._on_dm_changed)
        card.add(_field("Active manager", self.dm_combo))

        self.dm_options_box = QWidget()
        self.dm_options_layout = QVBoxLayout(self.dm_options_box)
        self.dm_options_layout.setContentsMargins(0, 0, 0, 0)
        self.dm_options_layout.setSpacing(9)
        card.add(self.dm_options_box)
        self.dm_hint = _hint("")
        card.add(self.dm_hint)
        self._build_dm_fields()
        self._toggle_jd_cards(self.dm_combo.currentData())

    def _current_dm_plugin(self):
        if self.downloaders is None:
            return None
        return self.downloaders.get(str(self.dm_combo.currentData() or "jdownloader"))

    def _clear_dm_fields(self) -> None:
        self._dm_widgets = {}
        self._dm_field_defs = []
        while self.dm_options_layout.count():
            item = self.dm_options_layout.takeAt(0)
            widget = item.widget()
            if widget:
                destroy_widget(widget)
            layout = item.layout()
            if layout is not None:
                while layout.count():
                    child = layout.takeAt(0)
                    if child.widget():
                        destroy_widget(child.widget())

    def _build_dm_fields(self) -> None:
        self._clear_dm_fields()
        plugin = self._current_dm_plugin()
        if plugin is None or not plugin.fields:
            if plugin is None or plugin.id == "jdownloader":
                self.dm_hint.setText("JDownloader settings are in the cards below.")
            else:
                self.dm_hint.setText(plugin.hint or "")
            return
        options = self.downloaders.options(plugin.id)
        self.dm_hint.setText(plugin.hint or plugin.description)
        self._dm_loading = True
        for field in plugin.fields:
            value = options.get(field.key, field.default)
            if field.kind == "int":
                widget = QSpinBox()
                widget.setRange(1, 65535)
                try:
                    widget.setValue(int(value or field.default or 1))
                except Exception:
                    widget.setValue(1)
                widget.valueChanged.connect(lambda _value: self._save_dm_options())
            elif field.kind == "bool":
                widget = Switch(checked=bool(value))
                widget.toggled.connect(lambda _value: self._save_dm_options())
            else:
                widget = QLineEdit(str(value or ""))
                widget.setPlaceholderText(field.placeholder)
                if field.kind == "password":
                    widget.setEchoMode(QLineEdit.Password)
                widget.editingFinished.connect(self._save_dm_options)
                if field.kind in ("file", "folder"):
                    row = QHBoxLayout()
                    row.setSpacing(6)
                    row.addWidget(widget, 1)
                    browse = QPushButton("Browse")
                    browse.clicked.connect(
                        lambda _=False, key=field.key, kind=field.kind: self._browse_dm_field(key, kind)
                    )
                    row.addWidget(browse)
                    holder = QWidget()
                    holder.setLayout(row)
                    row.setContentsMargins(0, 0, 0, 0)
                    self.dm_options_layout.addWidget(
                        _field(field.label, holder, field.hint)
                    )
                    self._dm_widgets[field.key] = widget
                    self._dm_field_defs.append(field)
                    continue
            self.dm_options_layout.addWidget(_field(field.label, widget, field.hint))
            self._dm_widgets[field.key] = widget
            self._dm_field_defs.append(field)
        self._dm_loading = False

    def _browse_dm_field(self, key: str, kind: str) -> None:
        widget = self._dm_widgets.get(key)
        if not isinstance(widget, QLineEdit):
            return
        if kind == "folder":
            folder = QFileDialog.getExistingDirectory(self, "Select folder", widget.text() or "")
            if folder:
                widget.setText(folder)
                self._save_dm_options()
        else:
            filename, _ = QFileDialog.getOpenFileName(self, "Select executable", widget.text() or "")
            if filename:
                widget.setText(filename)
                self._save_dm_options()

    def _save_dm_options(self) -> None:
        if self._dm_loading or self.downloaders is None:
            return
        plugin = self._current_dm_plugin()
        if plugin is None:
            return
        prefix = f"dm.plugin_options.{plugin.id}"
        for field in self._dm_field_defs:
            widget = self._dm_widgets.get(field.key)
            if widget is None:
                continue
            if isinstance(widget, QSpinBox):
                value = int(widget.value())
            elif isinstance(widget, Switch):
                value = bool(widget.isChecked())
            elif isinstance(widget, QLineEdit):
                value = widget.text().strip()
                if field.kind == "password" and value:
                    from ..config import SecretStore
                    value = SecretStore.protect(value)
            else:
                continue
            self.config.set(f"{prefix}.{field.key}", value)
        self.config.save()

    def _on_dm_changed(self, _index: int) -> None:
        if self._dm_loading:
            return
        plugin_id = str(self.dm_combo.currentData() or "jdownloader")
        if self.downloaders is not None:
            self.downloaders.select(plugin_id)
        else:
            self.config.set("dm.plugin", plugin_id)
            self.config.save()
        self._build_dm_fields()
        self._toggle_jd_cards(plugin_id)
        self.refresh_dm_status()
        self.downloader_changed.emit(plugin_id)

    def _toggle_jd_cards(self, plugin_id: str | None) -> None:
        visible = plugin_id in (None, "jdownloader")
        if hasattr(self, "jd_card"):
            self.jd_card.setVisible(visible)
        if hasattr(self, "myjd_card"):
            self.myjd_card.setVisible(visible)

    def refresh_dm_status(self) -> None:
        if self.downloaders is None:
            return
        self.dm_status_label.setText("Checking…")
        self.dm_status_detail.setText("")
        self.dm_test_button.setEnabled(False)
        self._dm_testing = False
        self._dm_task.run(self.downloaders.status)

    def _test_dm(self) -> None:
        if self.downloaders is None:
            return
        self._dm_testing = True
        self.dm_status_label.setText("Testing…")
        self.dm_status_detail.setText("")
        self.dm_test_button.setEnabled(False)
        self._dm_task.run(self.downloaders.test)

    def _on_dm_test_done(self, status) -> None:
        self.update_dm_status(status)
        if getattr(self, "_dm_testing", False):
            self._dm_testing = False
            kind = "success" if status.connected else "warning"
            self.notify.emit(f"{status.label}", kind)

    def update_dm_status(self, status) -> None:
        self.dm_test_button.setEnabled(True)
        self.dm_dot.set_color(COLORS.success if status.connected else COLORS.warning)
        self.dm_status_label.setText(status.label)
        self.dm_status_detail.setText(status.detail)

    def _on_dm_test_failed(self, message: str) -> None:
        self._dm_testing = False
        self.dm_test_button.setEnabled(True)
        self.dm_dot.set_color(COLORS.danger)
        self.dm_status_label.setText("Download manager test failed")
        self.dm_status_detail.setText(message)
        self.notify.emit(f"Download manager test failed: {message}", "error")

    def _build_torrent_card(self) -> None:
        card = SectionCard(
            "Torrent manager",
            "Choose what happens when a result contains a magnet link or .torrent file.",
        )
        self.torrent_card = card
        self.content_layout.insertWidget(1, card)

        status_row = QHBoxLayout()
        status_row.setSpacing(8)
        self.torrent_dot = Dot(COLORS.warning, 9)
        status_row.addWidget(self.torrent_dot)
        self.torrent_status_label = QLabel(MODE_LABELS.get(str(self.config.get("torrent.mode", "download_manager")), "Torrent manager"))
        self.torrent_status_label.setStyleSheet(f"color: {COLORS.text}; font-size: 12px; font-weight: 600;")
        status_row.addWidget(self.torrent_status_label)
        status_row.addStretch(1)
        self.torrent_test_button = QPushButton("Test")
        self.torrent_test_button.setIcon(icon("plug", COLORS.muted, 15))
        self.torrent_test_button.clicked.connect(self._test_torrent)
        status_row.addWidget(self.torrent_test_button)
        card.add_layout(status_row)

        self.torrent_status_detail = QLabel("")
        self.torrent_status_detail.setWordWrap(True)
        self.torrent_status_detail.setStyleSheet(f"color: {COLORS.muted}; font-size: 11px;")
        card.add(self.torrent_status_detail)

        self.torrent_combo = QComboBox()
        for mode, label in MODE_LABELS.items():
            self.torrent_combo.addItem(label, mode)
        index = self.torrent_combo.findData(str(self.config.get("torrent.mode", "download_manager")))
        self.torrent_combo.setCurrentIndex(index if index >= 0 else 0)
        self.torrent_combo.currentIndexChanged.connect(self._on_torrent_mode_changed)
        card.add(_field("Torrent handling", self.torrent_combo))

        self.torrent_fields_box = QWidget()
        self.torrent_fields_layout = QVBoxLayout(self.torrent_fields_box)
        self.torrent_fields_layout.setContentsMargins(0, 0, 0, 0)
        self.torrent_fields_layout.setSpacing(9)
        card.add(self.torrent_fields_box)

        self.torrent_hint = _hint("")
        card.add(self.torrent_hint)
        self._build_torrent_fields()

    def _build_torrent_fields(self) -> None:
        while self.torrent_fields_layout.count():
            item = self.torrent_fields_layout.takeAt(0)
            widget = item.widget()
            if widget:
                destroy_widget(widget)
        self._torrent_widgets = {}
        mode = str(self.torrent_combo.currentData() or "download_manager")
        if mode == "download_manager":
            name = self.downloaders.selected_name if self.downloaders is not None else "JDownloader"
            self.torrent_hint.setText(f"Magnet links are handed to the selected download manager ({name}).")
            return
        if mode == "magnet":
            self.torrent_hint.setText("GameDock opens the magnet link with Windows' default torrent application.")
            return
        section = mode
        if mode not in ("qbittorrent", "transmission", "deluge"):
            return
        fields = [
            ("url", "Web UI URL", "http://127.0.0.1:8080" if mode == "qbittorrent" else (
                "http://127.0.0.1:9091" if mode == "transmission" else "http://127.0.0.1:8112")),
        ]
        if mode in ("qbittorrent", "transmission"):
            fields.append(("username", "Username", "admin" if mode == "qbittorrent" else ""))
        fields.append(("password", "Password", "", True))
        for key, label, default, *secret in fields:
            if key == "password":
                raw = str(self.config.get(f"torrent.{section}.password_enc", "") or "")
                value = SecretStore.unprotect(raw) if raw else ""
            else:
                value = str(self.config.get(f"torrent.{section}.{key}", default) or default)
            widget = QLineEdit(value)
            if key == "password":
                widget.setEchoMode(QLineEdit.Password)
            widget.editingFinished.connect(self._save_torrent)
            self.torrent_fields_layout.addWidget(_field(label, widget))
            self._torrent_widgets[key] = widget
        self.torrent_hint.setText("Credentials are stored with DPAPI/keyring protection.")

    def _on_torrent_mode_changed(self, _index: int) -> None:
        if getattr(self, "_torrent_loading", False):
            return
        mode = str(self.torrent_combo.currentData() or "download_manager")
        self.config.set("torrent.mode", mode)
        self.config.save()
        self._build_torrent_fields()
        self.torrent_status_label.setText(MODE_LABELS.get(mode, mode))
        self.torrent_changed.emit()

    def _save_torrent(self) -> None:
        if not self._torrent_widgets:
            return
        mode = str(self.torrent_combo.currentData() or "download_manager")
        if mode not in ("qbittorrent", "transmission", "deluge"):
            return
        for key, widget in self._torrent_widgets.items():
            value = widget.text().strip()
            if key == "password":
                self.config.set(f"torrent.{mode}.password_enc", SecretStore.protect(value) if value else "")
            else:
                self.config.set(f"torrent.{mode}.{key}", value)
        self.config.save()

    def _test_torrent(self) -> None:
        if self.torrents is None:
            return
        self.torrent_test_button.setEnabled(False)
        self.torrent_status_label.setText("Testing…")
        self.torrent_status_detail.setText("")
        self._torrent_task.run(self.torrents.test)

    def _on_torrent_test_done(self, status) -> None:
        self.torrent_test_button.setEnabled(True)
        self.torrent_dot.set_color(COLORS.success if status.connected else COLORS.warning)
        self.torrent_status_label.setText(status.label)
        self.torrent_status_detail.setText(status.detail)
        self.notify.emit(status.label, "success" if status.connected else "warning")

    def _on_torrent_test_failed(self, message: str) -> None:
        self.torrent_test_button.setEnabled(True)
        self.torrent_dot.set_color(COLORS.danger)
        self.torrent_status_label.setText("Torrent test failed")
        self.torrent_status_detail.setText(message)
        self.notify.emit(f"Torrent test failed: {message}", "error")

    def _build_appearance_card(self) -> None:
        card = SectionCard("Appearance & data", "")
        self.content_layout.addWidget(card)

        accent_label = QLabel("Accent colour")
        accent_label.setStyleSheet(f"color: {COLORS.muted}; font-size: 10.5px; font-weight: 600;")
        card.add(accent_label)
        row = QHBoxLayout()
        row.setSpacing(8)
        current = str(self.config.get("ui.accent", COLORS.accent)).upper()
        self._accent_buttons = []
        for color in _ACCENTS:
            button = QPushButton()
            button.setFixedSize(30, 30)
            button.setCursor(Qt.PointingHandCursor)
            button.setProperty("accent", color)
            button.clicked.connect(lambda _=False, value=color: self._set_accent(value))
            row.addWidget(button)
            self._accent_buttons.append(button)
        self._style_accent_buttons(current)
        row.addStretch(1)
        card.add_layout(row)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        config_button = QPushButton("Open config folder")
        config_button.setIcon(icon("folder", COLORS.muted, 15))
        config_button.clicked.connect(lambda: open_in_file_manager(CONFIG_DIR))
        actions.addWidget(config_button)
        cache_button = QPushButton("Open cache folder")
        cache_button.setIcon(icon("folder", COLORS.muted, 15))
        cache_button.clicked.connect(lambda: open_in_file_manager(CACHE_DIR))
        actions.addWidget(cache_button)
        actions.addStretch(1)
        card.add_layout(actions)

        about_row = QHBoxLayout()
        about_row.setSpacing(8)
        about = QLabel(f"GameDock {__version__} · native Qt app · plugins are plain Python files")
        about.setStyleSheet(f"color: {COLORS.faint}; font-size: 10.5px;")
        about_row.addWidget(about)
        about_row.addStretch(1)
        github = QLabel(
            f'<a href="https://github.com/dannyboyjaros/GameDock" '
            f'style="color: {COLORS.accent}; text-decoration: none;">GitHub</a>'
        )
        github.setOpenExternalLinks(True)
        github.setTextInteractionFlags(Qt.TextBrowserInteraction)
        github.setCursor(Qt.PointingHandCursor)
        github.setToolTip("https://github.com/dannyboyjaros/GameDock")
        about_row.addWidget(github)
        card.add_layout(about_row)

    # ------------------------------------------------------------------ actions
    def refresh_status(self) -> None:
        if self.downloaders is not None:
            self.refresh_dm_status()
        status = self.jd.peek_status()
        self._apply_status(status)

    def _apply_status(self, status) -> None:
        color = COLORS.success if status.connected else (
            COLORS.warning if status.mode in ("crawljob", "clipboard") else COLORS.danger
        )
        self.status_dot.set_color(color)
        self.status_label.setText(status.label)
        detail = status.detail
        if status.mode == "clipboard":
            detail = "Start JDownloader, or set a Folder Watch directory. Links will be copied to the clipboard until then."
        self.status_detail.setText(detail)

    def _test_connection(self) -> None:
        if getattr(self, "_testing_now", False):
            return
        self._testing(True, "Testing connection…")
        self._task.run(self.jd.test)

    def _testing(self, active: bool, message: str = "") -> None:
        self._testing_now = active
        self.test_button.setEnabled(not active)
        if message:
            self.status_detail.setText(message)

    def _on_test_done(self, status) -> None:
        self._testing(False)
        self._apply_status(status)
        if status.connected:
            self.notify.emit(f"Connected · {status.label}", "success")
        else:
            self.notify.emit(f"Not connected · {status.label}", "warning")
        devices = getattr(status, "devices", []) or []
        if devices:
            self.device_combo.blockSignals(True)
            self.device_combo.clear()
            for device in devices:
                self.device_combo.addItem(device.get("name") or device.get("id"), device.get("name") or "")
            saved = self.config.get("jd.device", "")
            index = self.device_combo.findData(saved)
            self.device_combo.setCurrentIndex(index if index >= 0 else 0)
            self.device_combo.blockSignals(False)
            self.device_combo.show()
        else:
            self.device_combo.hide()

    def _device_selected(self, index: int) -> None:
        name = self.device_combo.itemData(index)
        if name:
            self.device_field.setText(name)
            self.config.set("jd.device", name)
            self.config.save()
            self.changed.emit()

    def _browse_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select JDownloader Folder Watch directory",
                                                  self.folder_field.text() or "")
        if folder:
            self.folder_field.setText(folder)
            self._save()

    def _browse_download(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select download folder",
                                                  self.download_field.text() or "")
        if folder:
            self.download_field.setText(folder)
            self._save()

    def _detect_folder(self) -> None:
        folder = detect_folderwatch()
        if folder:
            self.folder_field.setText(str(folder))
            self._save()
            self.notify.emit(f"Found Folder Watch: {folder}", "success")
        else:
            self.notify.emit("No Folder Watch folder found — enable the extension in JDownloader first", "warning")

    def _set_accent(self, color: str) -> None:
        self.config.set("ui.accent", color)
        self.config.save()
        self._style_accent_buttons(color.upper())
        self.theme_changed.emit(color)

    def _style_accent_buttons(self, current: str) -> None:
        for button in self._accent_buttons:
            color = button.property("accent") or COLORS.accent
            selected = color.upper() == current.upper()
            button.setStyleSheet(
                f"QPushButton {{ background: {color}; border-radius: 15px; border: 2px solid "
                f"{'#FFFFFF' if selected else 'transparent'}; }}"
                "QPushButton:hover { border: 2px solid #FFFFFF; }"
            )

    def _set_combo(self, combo: QComboBox, value: str) -> None:
        index = combo.findData(value)
        combo.setCurrentIndex(index if index >= 0 else 0)

    def _save(self) -> None:
        if getattr(self, "_loading", True):
            return
        self.config.set("jd.mode", self.mode_combo.currentData())
        self.config.set("jd.local_host", self.host_field.text().strip() or "127.0.0.1")
        self.config.set("jd.local_port", int(self.port_field.value()))
        self.config.set("jd.folderwatch", self.folder_field.text().strip())
        self.config.set("jd.download_folder", self.download_field.text().strip())
        self.config.set("jd.autostart", bool(self.autostart_switch.isChecked()))
        self.config.set("jd.autoextract", bool(self.autoextract_switch.isChecked()))
        self.config.set("jd.email", self.email_field.text().strip())
        self.config.set("jd.device", self.device_field.text().strip())
        self.config.set("jd.remember_password", bool(self.remember_switch.isChecked()))
        self.config.set_jd_password(
            self.password_field.text(),
            remember=bool(self.remember_switch.isChecked()),
        )
        self.config.set("network.timeout", int(self.timeout_field.value()))
        self.config.set("network.max_results", int(self.results_field.value()))
        self.config.set("network.proxy", self.proxy_field.text().strip())
        self.config.set("network.browser_scan", bool(self.browser_switch.isChecked()))
        self.config.set("network.fetch_covers", bool(self.covers_switch.isChecked()))
        self.config.set("network.cookie_domains", self.cookie_domains.text().strip())
        self.config.save()
        self.changed.emit()

    def _status_cache_reset(self) -> None:
        try:
            self.jd._status_cache = None
        except Exception:
            pass
        self.refresh_status()


def _wrap(layout) -> QWidget:
    widget = QWidget()
    layout.setContentsMargins(0, 0, 0, 0)
    widget.setLayout(layout)
    return widget


def _switch_field(text: str, switch: Switch) -> QHBoxLayout:
    layout = QHBoxLayout()
    layout.setSpacing(9)
    label = QLabel(text)
    label.setStyleSheet(f"color: {COLORS.text}; font-size: 11.5px;")
    layout.addWidget(label)
    layout.addWidget(switch)
    return layout
