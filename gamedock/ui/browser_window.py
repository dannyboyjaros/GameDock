"""A visible embedded browser for signing in to gated sites.

It shares the same persistent Qt WebEngine profile as the hidden browser used
by the scan, so logging in here also authenticates the scan.
"""

from __future__ import annotations

import time

from PySide6.QtCore import QUrl, Signal
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from PySide6.QtWebEngineCore import QWebEnginePage
from PySide6.QtWebEngineWidgets import QWebEngineView

from ..browser import _EXTRACT_JS
from .icons import icon
from .theme import COLORS
from .widgets import IconButton


class _SafePage(QWebEnginePage):
    """Page used by the visible browser: block native pop-up windows."""

    def createWindow(self, _window_type):  # noqa: N802 (Qt API)
        return None

    def javaScriptAlert(self, _origin, _message):  # noqa: N802 (Qt API)
        return None

    def javaScriptConfirm(self, _origin, _message):  # noqa: N802 (Qt API)
        return False

    def javaScriptPrompt(self, _origin, _message, _default):  # noqa: N802 (Qt API)
        return False, ""

    def featurePermissionRequested(self, origin, feature):  # noqa: N802
        self.setFeaturePermission(
            origin, feature, QWebEnginePage.PermissionDeniedByUser
        )

    def authenticationRequired(self, _origin, authenticator):  # noqa: N802
        authenticator.cancel()

    def proxyAuthenticationRequired(self, _origin, authenticator, _proxy):  # noqa: N802
        authenticator.cancel()


class _SafeView(QWebEngineView):
    """View used by the visible browser: never spawn extra native windows."""

    def createWindow(self, _window_type):  # noqa: N802 (Qt API)
        return None


class BrowserWindow(QDialog):
    scan_requested = Signal(str)
    page_scanned = Signal(object)

    def __init__(self, resolver, parent=None) -> None:
        super().__init__(parent)
        self.resolver = resolver
        self.setWindowTitle("GameDock Browser — sign in")
        self.setMinimumSize(1100, 780)
        self.resize(1220, 850)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        bar = QWidget()
        bar.setStyleSheet(f"background: {COLORS.sidebar}; border-bottom: 1px solid {COLORS.border};")
        bar_layout = QHBoxLayout(bar)
        bar_layout.setContentsMargins(10, 8, 10, 8)
        bar_layout.setSpacing(6)

        self.back = IconButton("chevron_left", "Back", COLORS.muted, 30, 15)
        self.back.clicked.connect(lambda: self.view.back())
        self.back.setEnabled(False)
        bar_layout.addWidget(self.back)

        self.forward = IconButton("chevron_right", "Forward", COLORS.muted, 30, 15)
        self.forward.clicked.connect(lambda: self.view.forward())
        self.forward.setEnabled(False)
        bar_layout.addWidget(self.forward)

        reload_button = IconButton("refresh", "Reload", COLORS.muted, 30, 15)
        reload_button.clicked.connect(lambda: self.view.reload())
        bar_layout.addWidget(reload_button)

        self.url_field = QLineEdit()
        self.url_field.setPlaceholderText("https://…")
        self.url_field.returnPressed.connect(self._navigate)
        bar_layout.addWidget(self.url_field, 1)

        scan_button = QPushButton("Scan this page")
        scan_button.setProperty("variant", "primary")
        scan_button.setIcon(icon("search", "#FFFFFF", 15))
        scan_button.clicked.connect(self._scan)
        bar_layout.addWidget(scan_button)

        close_button = QPushButton("Close")
        close_button.clicked.connect(self.close)
        bar_layout.addWidget(close_button)
        outer.addWidget(bar)

        self.view = _SafeView(self)
        profile = resolver.ensure_profile()
        self.view.setPage(_SafePage(profile, self.view))
        self._popup_last = 0.0
        try:
            self.view.page().newWindowRequested.connect(self._new_window)
        except Exception:
            pass
        self.view.urlChanged.connect(self._url_changed)
        self.view.loadFinished.connect(self._load_finished)
        outer.addWidget(self.view, 1)

        footer = QWidget()
        footer.setStyleSheet(f"background: {COLORS.sidebar}; border-top: 1px solid {COLORS.border};")
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(12, 6, 12, 6)
        self.status = QLabel("Sign in on the site, then press “Scan this page”.")
        self.status.setStyleSheet(f"color: {COLORS.muted}; font-size: 11px;")
        footer_layout.addWidget(self.status)
        footer_layout.addStretch(1)
        outer.addWidget(footer)

    # ------------------------------------------------------------------ actions
    def open(self, url: str) -> None:
        if not url:
            return
        self.url_field.setText(url)
        self.view.load(QUrl(url))
        self.show()
        self.raise_()
        self.activateWindow()

    def _navigate(self) -> None:
        text = self.url_field.text().strip()
        if not text:
            return
        if "://" not in text:
            text = "https://" + text
        self.view.load(QUrl(text))

    def _scan(self) -> None:
        url = self.view.url().toString()
        if not url:
            return
        self.status.setText("Scanning the visible page…")
        self.view.page().runJavaScript(_EXTRACT_JS, self._on_extracted)

    def _on_extracted(self, data) -> None:
        import json

        if isinstance(data, (str, bytes)):
            try:
                data = json.loads(data)
            except Exception:
                data = None
        if not isinstance(data, dict):
            self.status.setText("Could not read the page; try reloading and scanning again.")
            return
        self.page_scanned.emit({
            "url": data.get("href") or self.view.url().toString(),
            "text": data.get("text") or "",
            "anchors": (data.get("anchors") or [])[:800],
        })
        self.status.setText("Captured the visible page — check the details panel.")

    def _url_changed(self, url: QUrl) -> None:
        self.url_field.setText(url.toString())
        self.back.setEnabled(self.view.history().canGoBack())
        self.forward.setEnabled(self.view.history().canGoForward())

    def _new_window(self, request) -> None:
        now = time.monotonic()
        if now - self._popup_last < 0.5:
            return
        try:
            url = request.requestedUrl().toString()
        except Exception:
            return
        if not url.lower().startswith(("http://", "https://", "magnet:")):
            return
        self._popup_last = now
        try:
            self.view.load(QUrl(url))
        except Exception:
            pass

    def _load_finished(self, ok: bool) -> None:
        if ok:
            self.status.setText("Sign in if needed, then press “Scan this page”.")
