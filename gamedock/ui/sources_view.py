"""Sources / plugin manager view."""

from __future__ import annotations

import logging
import re

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..config import Config
from ..paths import PLUGIN_DIR, TRACKER_DIR, bundle_root, open_in_file_manager
from ..plugins import PluginRegistry, create_template
from .icons import icon, pixmap
from .theme import COLORS
from .widgets import Badge, Divider, ElidedLabel, Switch, destroy_widget

log = logging.getLogger(__name__)


class PluginCard(QFrame):
    toggled = Signal(str, bool)
    open_requested = Signal(str)

    def __init__(self, loaded, enabled: bool, parent=None) -> None:
        super().__init__(parent)
        self.loaded = loaded
        plugin = loaded.plugin
        self.setObjectName("Card")
        self.setAttribute(Qt.WA_StyledBackground, True)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(13)

        mark = QWidget()
        mark.setFixedSize(4, 46)
        mark.setStyleSheet(f"background: {plugin.color}; border-radius: 2px;")
        layout.addWidget(mark, alignment=Qt.AlignTop)

        text = QVBoxLayout()
        text.setSpacing(3)

        title_row = QHBoxLayout()
        title_row.setSpacing(7)
        name = QLabel(plugin.name)
        name.setStyleSheet(f"color: {COLORS.text}; font-size: 13px; font-weight: 700;")
        title_row.addWidget(name)
        kind = "BUILT-IN" if loaded.builtin else "USER"
        title_row.addWidget(Badge(kind, COLORS.accent if loaded.builtin else COLORS.success))
        if plugin.platforms:
            title_row.addWidget(Badge(" · ".join(plugin.platforms), COLORS.muted))
        title_row.addStretch(1)
        text.addLayout(title_row)

        description = QLabel(plugin.description or "No description")
        description.setWordWrap(True)
        description.setStyleSheet(f"color: {COLORS.muted}; font-size: 11.5px;")
        text.addWidget(description)

        path = ElidedLabel(str(loaded.path))
        path.setStyleSheet(f"color: {COLORS.faint}; font-size: 10px;")
        text.addWidget(path)
        if loaded.plugin.author:
            author = QLabel(f"by {plugin.author} · v{plugin.version}")
            author.setStyleSheet(f"color: {COLORS.faint}; font-size: 10px;")
            text.addWidget(author)
        if loaded.error:
            error = QLabel(loaded.error.strip().splitlines()[-1])
            error.setWordWrap(True)
            error.setStyleSheet(f"color: {COLORS.danger}; font-size: 10.5px;")
            text.addWidget(error)

        layout.addLayout(text, 1)

        actions = QVBoxLayout()
        actions.setSpacing(6)
        actions.setAlignment(Qt.AlignTop)
        switch = Switch(checked=enabled)
        switch.toggled.connect(lambda value: self.toggled.emit(plugin.id, value))
        actions.addWidget(switch, alignment=Qt.AlignRight)
        open_button = QPushButton("Open")
        open_button.setProperty("variant", "ghost")
        open_button.setIcon(icon("external", COLORS.muted, 14))
        open_button.setCursor(Qt.PointingHandCursor)
        open_button.clicked.connect(lambda: self.open_requested.emit(plugin.base_url))
        actions.addWidget(open_button, alignment=Qt.AlignRight)
        layout.addLayout(actions)


class NewPluginDialog(QDialog):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("New plugin")
        self.setMinimumWidth(440)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(12)

        intro = QLabel("A starter file will be created in your plugins folder. Edit it with any code editor.")
        intro.setWordWrap(True)
        intro.setStyleSheet(f"color: {COLORS.muted}; font-size: 11.5px;")
        layout.addWidget(intro)

        form = QFormLayout()
        form.setSpacing(10)
        self.id_field = QLineEdit()
        self.id_field.setPlaceholderText("mysite")
        self.name_field = QLineEdit()
        self.name_field.setPlaceholderText("My Site")
        self.url_field = QLineEdit()
        self.url_field.setPlaceholderText("https://example.com")
        form.addRow("Plugin id", self.id_field)
        form.addRow("Display name", self.name_field)
        form.addRow("Base URL", self.url_field)
        layout.addLayout(form)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _accept(self) -> None:
        plugin_id = re.sub(r"[^a-z0-9_-]", "", self.id_field.text().strip().lower())
        name = self.name_field.text().strip()
        if not plugin_id or not name:
            QMessageBox.warning(self, "Missing information", "Please enter a plugin id and a display name.")
            return
        target = PLUGIN_DIR / f"{plugin_id}.py"
        if target.exists():
            QMessageBox.warning(self, "Already exists", f"{target.name} already exists in your plugins folder.")
            return
        create_template(target, plugin_id, name, self.url_field.text().strip())
        self.created_path = target
        self.accept()


class SourcesView(QWidget):
    plugins_changed = Signal()
    notify = Signal(str, str)

    def __init__(self, registry: PluginRegistry, config: Config, kind: str = "web", parent=None) -> None:
        super().__init__(parent)
        self.registry = registry
        self.config = config
        self.kind = kind
        is_tracker = kind == "tracker"
        plugin_dir = TRACKER_DIR if is_tracker else PLUGIN_DIR

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        header = QWidget()
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(26, 20, 26, 14)
        header_layout.setSpacing(8)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        title = QLabel("Trackers" if is_tracker else "Sources")
        title.setProperty("role", "h1")
        titles.addWidget(title)
        subtitle = QLabel(
            "Torrent search plugins. Toggle trackers on or off; login-gated trackers use Browser scan."
            if is_tracker else
            "Each site is a plugin. Toggle sources on or off, or drop your own plugin into the folder."
        )
        subtitle.setWordWrap(True)
        subtitle.setStyleSheet(f"color: {COLORS.muted}; font-size: 11.5px;")
        titles.addWidget(subtitle)
        header_layout.addLayout(titles, 1)
        header_layout.addStretch(1)

        reload_button = QPushButton("Reload")
        reload_button.setIcon(icon("refresh", COLORS.muted, 15))
        reload_button.clicked.connect(self.reload_plugins)
        header_layout.addWidget(reload_button)

        folder_button = QPushButton("Open folder")
        folder_button.setIcon(icon("folder", COLORS.muted, 15))
        folder_button.clicked.connect(lambda: open_in_file_manager(plugin_dir))
        header_layout.addWidget(folder_button)

        if not is_tracker:
            new_button = QPushButton("New plugin")
            new_button.setProperty("variant", "primary")
            new_button.setIcon(icon("sparkles", "#FFFFFF", 15))
            new_button.clicked.connect(self.new_plugin)
            header_layout.addWidget(new_button)
        outer.addWidget(header)
        outer.addWidget(Divider())

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        self.content_layout = QVBoxLayout(content)
        self.content_layout.setContentsMargins(26, 16, 26, 26)
        self.content_layout.setSpacing(10)
        scroll.setWidget(content)
        outer.addWidget(scroll, 1)

        self.cards_box = QVBoxLayout()
        self.cards_box.setSpacing(9)
        self.content_layout.addLayout(self.cards_box)

        hint = QFrame()
        hint.setObjectName("Card")
        hint.setAttribute(Qt.WA_StyledBackground, True)
        hint_layout = QHBoxLayout(hint)
        hint_layout.setContentsMargins(14, 12, 14, 12)
        hint_layout.setSpacing(10)
        info = QLabel()
        info.setPixmap(pixmap("info", COLORS.accent, 18))
        hint_layout.addWidget(info, alignment=Qt.AlignTop)
        hint_text = QLabel(
            "Writing a plugin takes ~30 lines of Python. The in-app template already loads a "
            "search page and extracts links. Read the developer guide for the full API."
        )
        hint_text.setWordWrap(True)
        hint_text.setStyleSheet(f"color: {COLORS.muted}; font-size: 11.5px;")
        hint_layout.addWidget(hint_text, 1)
        guide = QPushButton("Plugin guide")
        guide.setProperty("variant", "ghost")
        guide.setIcon(icon("external", COLORS.muted, 14))
        guide.clicked.connect(self._open_guide)
        hint_layout.addWidget(guide)
        self.content_layout.addWidget(hint)
        self.content_layout.addStretch(1)

    # ------------------------------------------------------------------ public
    def refresh(self) -> None:
        while self.cards_box.count():
            item = self.cards_box.takeAt(0)
            widget = item.widget()
            if widget:
                destroy_widget(widget)
        for loaded in (self.registry.trackers() if self.kind == "tracker" else self.registry.web()):
            enabled = self.config.plugin_enabled(loaded.id)
            card = PluginCard(loaded, enabled)
            card.toggled.connect(self._on_toggle)
            card.open_requested.connect(self._open_url)
            self.cards_box.addWidget(card)
        if self.registry.failed:
            for path, error in self.registry.failed:
                card = QFrame()
                card.setObjectName("Card")
                card.setAttribute(Qt.WA_StyledBackground, True)
                layout = QVBoxLayout(card)
                layout.setContentsMargins(16, 12, 16, 12)
                title = QLabel(f"Failed to load: {path.name}")
                title.setStyleSheet(f"color: {COLORS.danger}; font-size: 12px; font-weight: 700;")
                layout.addWidget(title)
                body = QLabel(error.strip().splitlines()[-1])
                body.setWordWrap(True)
                body.setStyleSheet(f"color: {COLORS.muted}; font-size: 11px;")
                layout.addWidget(body)
                self.cards_box.addWidget(card)

    def reload_plugins(self) -> None:
        self.registry.load()
        self.refresh()
        self.plugins_changed.emit()
        count = len(self.registry.trackers() if self.kind == "tracker" else self.registry.web())
        self.notify.emit(f"Reloaded {count} {'tracker' if self.kind == 'tracker' else 'plugin'}(s)", "success")

    def new_plugin(self) -> None:
        dialog = NewPluginDialog(self)
        if dialog.exec() == QDialog.Accepted:
            self.reload_plugins()
            self.notify.emit(f"Created {getattr(dialog, 'created_path', 'plugin')} — edit it and press Reload", "success")
            open_in_file_manager(PLUGIN_DIR)

    # ------------------------------------------------------------------ slots
    def _on_toggle(self, plugin_id: str, enabled: bool) -> None:
        self.config.set_plugin_enabled(plugin_id, enabled)
        self.config.save()
        self.plugins_changed.emit()

    def _open_url(self, url: str) -> None:
        if url:
            QDesktopServices.openUrl(QUrl(url))

    def _open_guide(self) -> None:
        guide = bundle_root() / "docs" / "plugin-development.md"
        if guide.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(guide)))
        else:
            open_in_file_manager(PLUGIN_DIR)
