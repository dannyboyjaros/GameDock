"""Browser based resolver (Qt WebEngine).

Some sites hide their download links behind Cloudflare challenges, JavaScript
or ad-link shorteners.  This module loads such pages in a real Chromium
browser (bundled with Qt), waits for the challenge to pass, optionally clicks
"continue"/"download" buttons, and captures every request that looks like a
file host.

It runs on the GUI thread because Qt WebEngine requires it, but is fully
asynchronous: results are delivered through signals.
"""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass, field
from urllib.parse import urlparse

from PySide6.QtCore import QObject, QTimer, QUrl, Signal

try:  # Qt WebEngine lives in PySide6-Addons (<= 6.8.x wheels)
    from PySide6.QtNetwork import QNetworkCookie
except Exception:  # pragma: no cover
    QNetworkCookie = None

try:
    from PySide6.QtWebEngineCore import (
        QWebEnginePage,
        QWebEngineProfile,
        QWebEngineScript,
        QWebEngineSettings,
        QWebEngineUrlRequestInterceptor,
    )
    from PySide6.QtWebEngineWidgets import QWebEngineView
    WEBENGINE_AVAILABLE = True

    class _SilentPage(QWebEnginePage):
        """Hidden scanner page: never create pop-up windows or modal dialogs."""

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

    class _SilentView(QWebEngineView):
        """Hidden view: even a misbehaving page cannot create native windows."""

        def createWindow(self, _window_type):  # noqa: N802 (Qt API)
            return None
except Exception as _webengine_error:  # pragma: no cover - depends on install
    WEBENGINE_AVAILABLE = False
    _WEBENGINE_IMPORT_ERROR = str(_webengine_error)
    QWebEnginePage = QWebEngineProfile = QWebEngineSettings = object
    QWebEngineUrlRequestInterceptor = object
    QWebEngineView = object
    _SilentPage = object
    _SilentView = object

from .paths import WEB_PROFILE_DIR
from .sdk import guess_host

log = logging.getLogger(__name__)

_FILE_EXT = re.compile(r"\.(rar|zip|7z|nsp|xci|nsz|xcz|pkg|iso|bin|cso|torrent|apk|nro)(\?|$)", re.I)

_CHALLENGE_MARKERS = (
    "just a moment",
    "checking your browser",
    "verify you are human",
    "security verification",
    "enable javascript and cookies",
    "ddos-guard",
    "attention required",
    "making sure you're not a bot",
)

# Injected before any page script.  The user never wants a page-created
# window or JavaScript dialog, whether the browser is visible or hidden.
_POPUP_BLOCK_JS = r"""
(function () {
  try {
    window.open = function () { return null; };
    window.alert = function () { return undefined; };
    window.confirm = function () { return false; };
    window.prompt = function () { return null; };
    window.print = function () { return undefined; };
  } catch (e) {}
})();
"""

_EXTRACT_JS = r"""
JSON.stringify((function () {
  function visible(el) {
    try {
      var rect = el.getBoundingClientRect();
      var style = getComputedStyle(el);
      return rect.width > 2 && rect.height > 2 &&
             style.visibility !== 'hidden' && style.display !== 'none' &&
             parseFloat(style.opacity || '1') > 0.05;
    } catch (e) { return false; }
  }
  var anchors = [];
  var nodes = document.querySelectorAll('a[href], [data-href]');
  for (var i = 0; i < nodes.length; i++) {
    var a = nodes[i];
    var href = a.href || a.getAttribute('data-href') || '';
    if (!href || href.indexOf('javascript:') === 0) continue;
    anchors.push({ href: href, text: (a.innerText || a.textContent || '').trim().slice(0, 180) });
  }
  return {
    href: location.href,
    title: document.title || '',
    text: (document.body ? document.body.innerText : '').slice(0, 120000),
    anchors: anchors
  };
})())
"""

_CLICK_JS = r"""
(function () {
  var words = /(prepare( download)?|continue|get ?link|download (now|file|link|·\s*[\d.]+ ?[KMGT]B)|download\s*·|proceed|click here|verify|unlock)/i;
  var skip = /(download rom|download game|guide|tutorial|faq|contact|report)/i;
  function visible(el) {
    try {
      var r = el.getBoundingClientRect();
      var s = getComputedStyle(el);
      return r.width > 2 && r.height > 2 && s.visibility !== 'hidden' && s.display !== 'none';
    } catch (e) { return false; }
  }
  var nodes = document.querySelectorAll('button, a, input[type="submit"], [role="button"]');
  for (var i = 0; i < nodes.length; i++) {
    var el = nodes[i];
    var label = (el.innerText || el.value || el.getAttribute('aria-label') || '').trim();
    if (!label || label.length > 70) continue;
    if (!words.test(label) || skip.test(label)) continue;
    if (!visible(el)) continue;
    el.click();
    return label;
  }
  return '';
})()
"""


@dataclass
class BrowserResult:
    url: str
    final_url: str = ""
    title: str = ""
    text: str = ""
    links: list[str] = field(default_factory=list)
    error: str | None = None
    clicks: list[str] = field(default_factory=list)
    elapsed: float = 0.0


class _Interceptor(QWebEngineUrlRequestInterceptor):
    def __init__(self, on_url) -> None:
        super().__init__()
        self._on_url = on_url

    def interceptRequest(self, info) -> None:  # noqa: N802 (Qt API)
        try:
            url = info.requestUrl().toString()
        except Exception:
            return
        if url:
            self._on_url(url)


def _looks_like_download(url: str) -> bool:
    if not url.startswith("http"):
        return False
    host = guess_host(url)
    if host and host.kind in ("direct", "container", "crypt", "torrent", "magnet"):
        return True
    if host and host.kind in ("shortener", "page"):
        return False
    return bool(_FILE_EXT.search(url))


def _is_challenge(text: str, title: str) -> bool:
    blob = f"{title}\n{text[:4000]}".lower()
    return any(marker in blob for marker in _CHALLENGE_MARKERS)


class BrowserResolver(QObject):
    """Resolve one or more URLs in a hidden Chromium page."""

    progress = Signal(str)
    page_loaded = Signal(str)          # url
    result = Signal(object)            # BrowserResult
    finished = Signal(list)            # list[BrowserResult]
    error = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._profile: QWebEngineProfile | None = None
        self._view: QWebEngineView | None = None
        self._page: QWebEnginePage | None = None
        self._queue: list[str] = []
        self._results: list[BrowserResult] = []
        self._current: BrowserResult | None = None
        self._captured: list[str] = []
        self._deadline = 0.0
        self._clicks = 0
        self._timers: list[QTimer] = []
        self._started_at = 0.0
        self._last_activity = 0.0
        self._busy = False
        self._timeout_ms = 40000

    # ------------------------------------------------------------------ setup
    def ensure_profile(self) -> QWebEngineProfile:
        if not WEBENGINE_AVAILABLE:
            raise RuntimeError(
                "Qt WebEngine is not available. Install it with: pip install \"PySide6==6.8.3\""
            )
        if self._profile is not None:
            return self._profile
        WEB_PROFILE_DIR.mkdir(parents=True, exist_ok=True)
        profile = QWebEngineProfile("GameDock", self)
        profile.setPersistentStoragePath(str(WEB_PROFILE_DIR))
        profile.setCachePath(str(WEB_PROFILE_DIR / "cache"))
        profile.setPersistentCookiesPolicy(QWebEngineProfile.AllowPersistentCookies)
        profile.setHttpCacheType(QWebEngineProfile.DiskHttpCache)
        try:
            profile.setUrlRequestInterceptor(_Interceptor(self._on_request))
        except Exception:
            pass
        try:
            profile.downloadRequested.connect(self._on_download_requested)
        except Exception:
            pass
        settings = profile.settings()
        settings.setAttribute(QWebEngineSettings.JavascriptEnabled, True)
        settings.setAttribute(QWebEngineSettings.LocalStorageEnabled, True)
        settings.setAttribute(QWebEngineSettings.PluginsEnabled, True)
        settings.setAttribute(QWebEngineSettings.AutoLoadImages, True)
        settings.setAttribute(QWebEngineSettings.JavascriptCanOpenWindows, False)
        try:
            script = QWebEngineScript()
            script.setName("gamedock-no-popups")
            script.setInjectionPoint(QWebEngineScript.DocumentCreation)
            script.setWorldId(QWebEngineScript.MainWorld)
            script.setRunsOnSubFrames(True)
            script.setSourceCode(_POPUP_BLOCK_JS)
            profile.scripts().insert(script)
        except Exception:
            pass
        self._profile = profile
        return profile

    def ensure_page(self) -> QWebEnginePage:
        if not WEBENGINE_AVAILABLE:
            raise RuntimeError(
                "Qt WebEngine is not available. Install it with: pip install \"PySide6==6.8.3\""
            )
        if self._page is not None:
            return self._page
        profile = self.ensure_profile()
        page = _SilentPage(profile, self)
        self._page = page
        view = _SilentView()
        view.setPage(page)
        view.resize(1280, 900)
        view.hide()
        self._view = view
        return page

    # --------------------------------------------------------------- public API
    def resolve(self, urls: list[str], timeout_ms: int = 40000) -> None:
        """Queue URLs for resolution.  Results arrive via signals."""
        if not WEBENGINE_AVAILABLE:
            self.error.emit("Qt WebEngine is not installed — browser scan is unavailable")
            self.finished.emit([])
            return
        if self._busy:
            self.error.emit("A browser scan is already running")
            return
        self._queue = [u for u in dict.fromkeys(urls) if u]
        self._results = []
        self._timeout_ms = max(12000, int(timeout_ms))
        self._busy = True
        self._start_next()

    @property
    def busy(self) -> bool:
        return self._busy

    # ------------------------------------------------------------- cookie import
    def apply_cookies(self, cookies: list[dict]) -> int:
        """Write imported browser cookies into the persistent WebEngine profile."""
        if not WEBENGINE_AVAILABLE or QNetworkCookie is None:
            raise RuntimeError("Qt WebEngine is not available")
        profile = self.ensure_profile()
        store = profile.cookieStore()
        applied = 0
        for item in cookies or []:
            try:
                domain = str(item.get("domain") or "").lstrip(".").strip()
                name = str(item.get("name") or "")
                if not domain or not name:
                    continue
                cookie = QNetworkCookie(name.encode("utf-8"), str(item.get("value") or "").encode("utf-8"))
                cookie.setDomain("." + domain if str(item.get("domain") or "").startswith(".") else domain)
                cookie.setPath(str(item.get("path") or "/"))
                cookie.setSecure(bool(item.get("secure")))
                cookie.setHttpOnly(bool(item.get("http_only")))
                expires = int(item.get("expires") or 0)
                if expires:
                    from PySide6.QtCore import QDateTime
                    cookie.setExpirationDate(QDateTime.fromSecsSinceEpoch(expires))
                store.setCookie(cookie, QUrl(f"https://{domain}/"))
                applied += 1
            except Exception as exc:
                log.debug("Could not apply cookie: %s", exc)
        return applied

    def clear_cookies(self) -> None:
        if not WEBENGINE_AVAILABLE:
            return
        try:
            self.ensure_profile().cookieStore().deleteAllCookies()
        except Exception as exc:
            log.debug("Could not clear cookies: %s", exc)

    def stop(self) -> None:
        self._clear_timers()
        self._queue = []
        self._busy = False
        if self._page and WEBENGINE_AVAILABLE:
            try:
                self._page.triggerAction(QWebEnginePage.Stop)
            except Exception:
                pass

    # --------------------------------------------------------------- internals
    def _clear_timers(self) -> None:
        for timer in self._timers:
            timer.stop()
            timer.deleteLater()
        self._timers.clear()

    def _schedule(self, ms: int, callback) -> None:
        timer = QTimer(self)
        timer.setSingleShot(True)
        timer.timeout.connect(callback)
        timer.start(max(50, int(ms)))
        self._timers.append(timer)

    def _start_next(self) -> None:
        self._clear_timers()
        if not self._queue:
            self._finish_all()
            return
        url = self._queue.pop(0)
        page = self.ensure_page()
        self._captured = []
        self._clicks = 0
        self._started_at = time.time()
        self._last_activity = time.time()
        self._current = BrowserResult(url=url)
        self._deadline = time.time() + self._timeout_ms / 1000.0
        self.progress.emit(f"Opening {urlparse(url).netloc}…")

        try:
            if getattr(self, "_connected", False):
                page.loadFinished.disconnect(self._on_load_finished)
        except Exception:
            pass
        page.loadFinished.connect(self._on_load_finished)
        self._connected = True
        page.load(QUrl(url))
        self._schedule(self._timeout_ms, self._finish_current)

    def _on_request(self, url: str) -> None:
        if not self._busy:
            return
        self._last_activity = time.time()
        if _looks_like_download(url) and url not in self._captured:
            self._captured.append(url)
            if self._current:
                self.progress.emit(f"Found link: {guess_host(url).name if guess_host(url) else urlparse(url).netloc}")

    def _on_download_requested(self, item) -> None:
        try:
            url = item.url().toString()
        except Exception:
            return
        if url.startswith("http") and url not in self._captured:
            self._captured.append(url)
            self.progress.emit("Captured a download request")
        try:
            item.cancel()
        except Exception:
            pass

    def _on_load_finished(self, ok: bool) -> None:
        self._last_activity = time.time()
        if self._current:
            self._current.final_url = self._page.url().toString() if self._page else self._current.url
        self.page_loaded.emit(self._current.final_url if self._current else "")
        self._schedule(1400, self._extract)

    def _extract(self) -> None:
        if not self._current or not self._page:
            return
        if time.time() > self._deadline:
            self._finish_current()
            return
        self._page.runJavaScript(_EXTRACT_JS, self._on_extracted)

    def _on_extracted(self, data) -> None:
        if not self._current:
            return
        if isinstance(data, (str, bytes)):
            try:
                import json as _json
                data = _json.loads(data)
            except Exception:
                data = None
        if not isinstance(data, dict):
            self._schedule(1500, self._extract)
            return
        text = data.get("text") or ""
        title = data.get("title") or ""
        href = data.get("href") or self._current.url
        self._current.final_url = href
        if not self._current.title:
            self._current.title = title
        if len(text) > len(self._current.text):
            self._current.text = text

        challenge = _is_challenge(text, title)
        elapsed = time.time() - self._started_at

        if challenge and time.time() < self._deadline - 1:
            self.progress.emit("Waiting for the browser check to finish…")
            self._schedule(2500, self._extract)
            return

        # Collect anchors pointing at file hosts.
        for anchor in data.get("anchors") or []:
            url = anchor.get("href") if isinstance(anchor, dict) else None
            if url and _looks_like_download(url) and url not in self._captured:
                self._captured.append(url)

        settled = (time.time() - self._last_activity) > 1.8
        if not self._captured and self._clicks < 4 and elapsed < 34:
            self._clicks += 1
            self.progress.emit("Looking for the download button…")
            self._page.runJavaScript(_CLICK_JS, self._on_clicked)
            return

        if self._captured and (settled or len(self._captured) >= 3):
            # Give the page a moment to start the real transfer, then finish.
            self._schedule(900, self._finish_current)
            return

        if elapsed >= (self._deadline - self._started_at) - 0.5:
            self._finish_current()
            return
        self._schedule(1800, self._extract)

    def _on_clicked(self, label) -> None:
        if label:
            self.progress.emit(f"Clicked “{label}”")
            if self._current:
                self._current.clicks.append(str(label))
            self._last_activity = time.time()
        self._schedule(2600, self._extract)

    def _finish_current(self) -> None:
        if not self._current:
            return
        result = self._current
        raw_links = list(self._captured)
        result.links = self._dedupe(raw_links, result)
        result.elapsed = time.time() - self._started_at
        result.text = result.text[:200000]
        self._results.append(result)
        self.result.emit(result)
        self._current = None
        self._schedule(250, self._start_next)

    @staticmethod
    def _dedupe(links: list[str], result: BrowserResult) -> list[str]:
        out: list[str] = []
        seen: set[str] = set()
        own_host = urlparse(result.final_url or result.url).netloc.lower().removeprefix("www.")
        for url in links:
            host = urlparse(url).netloc.lower().removeprefix("www.")
            if host == own_host:
                continue
            key = url.split("#")[0]
            if key in seen:
                continue
            seen.add(key)
            out.append(url)
        return out

    def _finish_all(self) -> None:
        self._busy = False
        self._clear_timers()
        results, self._results = self._results, []
        self.finished.emit(results)

