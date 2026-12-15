"""Background workers: searches, details, sending to JDownloader, cover images."""

from __future__ import annotations

import hashlib
import logging
from collections import OrderedDict
from pathlib import Path
from typing import Callable
from urllib.parse import urljoin

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, QTimer, Signal, Slot
from PySide6.QtGui import QPixmap

from ..artwork import ArtworkFinder, thumbnail_url
from ..models import GameDetails, SearchResult
from ..net import HttpClient
from ..paths import COVER_CACHE_DIR
from ..plugins import PluginRegistry
from ..sdk import result_matches_query

log = logging.getLogger(__name__)

_active_workers: list["Worker"] = []


class WorkerSignals(QObject):
    finished = Signal(object)
    failed = Signal(str)


class Worker(QRunnable):
    def __init__(self, fn: Callable, *args, **kwargs) -> None:
        super().__init__()
        self.fn = fn
        self.args = args
        self.kwargs = kwargs
        # No QObject parent here: parenting every signals object to the
        # application would keep thousands of them alive for the whole
        # session.  ``_active_workers`` keeps this object alive until the
        # queued result is delivered.
        self.signals = WorkerSignals()
        self.setAutoDelete(True)
        _active_workers.append(self)
        if len(_active_workers) > 400:
            del _active_workers[:100]

    @Slot()
    def run(self) -> None:
        try:
            result = self.fn(*self.args, **self.kwargs)
        except Exception as exc:
            log.warning("Worker failed: %s", exc, exc_info=True)
            try:
                self.signals.failed.emit(f"{exc.__class__.__name__}: {exc}")
            except RuntimeError:
                pass
        else:
            try:
                self.signals.finished.emit(result)
            except RuntimeError:
                # The receiving widget was closed while the task was running.
                pass


def run_async(fn, *args, on_done=None, on_error=None, **kwargs) -> Worker:
    worker = Worker(fn, *args, **kwargs)
    if on_done:
        worker.signals.finished.connect(on_done)
    if on_error:
        worker.signals.failed.connect(on_error)
    QThreadPool.globalInstance().start(worker)
    return worker


# --------------------------------------------------------------------- covers
class _CoverSignals(QObject):
    loaded = Signal(str, bytes)


class _TitleSignals(QObject):
    found = Signal(str, str)


class CoverLoader(QObject):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        COVER_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        self._memory: OrderedDict[str, QPixmap] = OrderedDict()
        self._memory_bytes = 0
        self._pending: dict[str, list[Callable]] = {}
        self._inflight: set[str] = set()
        self._failed: set[str] = set()
        self._signals = _CoverSignals(self)
        self._signals.loaded.connect(self._on_loaded)
        self._title_signals = _TitleSignals(self)
        self._title_signals.found.connect(self._on_title_found)
        self._art = ArtworkFinder()
        self._title_urls: dict[str, str | None] = {}
        self._title_pending: dict[str, list[Callable]] = {}
        self._title_inflight: set[str] = set()
        self.enabled = True
        self._http = HttpClient(timeout=20, cache_ttl=3600)
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(8)
        self._lookup_pool = QThreadPool(self)
        self._lookup_pool.setMaxThreadCount(3)
        # Prune the on-disk cover cache after startup so opening the app does
        # not stat hundreds of files before the first paint.
        QTimer.singleShot(2500, self._start_cache_prune)

    def _start_cache_prune(self) -> None:
        try:
            self._pool.start(Worker(self._prune_disk_cache), -1)
        except Exception:
            pass

    @staticmethod
    def _prune_disk_cache(keep: int = 600) -> None:
        """Keep the cover cache from growing forever across sessions."""
        try:
            files = [
                (path.stat().st_mtime, path)
                for path in COVER_CACHE_DIR.glob("*.img")
            ]
            if len(files) <= keep:
                return
            files.sort()
            for _stamp, path in files[: len(files) - keep]:
                try:
                    path.unlink()
                except OSError:
                    pass
        except Exception:
            pass

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = bool(enabled)

    @staticmethod
    def _path(url: str) -> Path:
        digest = hashlib.sha1(url.encode("utf-8")).hexdigest()
        return COVER_CACHE_DIR / f"{digest}.img"

    def cached(self, url: str) -> QPixmap | None:
        if not url:
            return None
        pixmap = self._memory.get(url)
        if pixmap is not None:
            self._memory.move_to_end(url)
            return pixmap
        path = self._path(url)
        if path.exists() and path.stat().st_size > 400:
            candidate = QPixmap(str(path))
            if not candidate.isNull():
                candidate = self._prepare(candidate)
                self._remember(url, candidate)
                return candidate
        return None

    @staticmethod
    def _prepare(pixmap: QPixmap) -> QPixmap:
        """Downscale oversized art once instead of on every repaint."""
        if pixmap.width() > 700:
            return pixmap.scaled(
                700, 1050, Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
        return pixmap

    def _remember(self, url: str, pixmap: QPixmap) -> None:
        previous = self._memory.pop(url, None)
        if previous is not None:
            self._memory_bytes -= previous.width() * previous.height() * 4
        self._memory[url] = pixmap
        self._memory.move_to_end(url)
        self._memory_bytes += pixmap.width() * pixmap.height() * 4
        while self._memory and (
            len(self._memory) > 320 or self._memory_bytes > 96_000_000
        ):
            evicted_url, evicted = self._memory.popitem(last=False)
            self._memory_bytes -= evicted.width() * evicted.height() * 4

    def request(self, url: str, callback: Callable[[str, QPixmap], None]) -> None:
        if not url:
            return
        pixmap = self.cached(url)
        if pixmap is not None:
            callback(url, pixmap)
            return
        if not self.enabled:
            return
        if url in self._failed:
            return
        self._pending.setdefault(url, []).append(callback)
        if url in self._inflight:
            return
        self._inflight.add(url)
        self._pool.start(Worker(self._download, url))

    # ------------------------------------------------------------ title lookup
    def request_title(self, title: str, platform: str | None, source_url: str,
                      callback: Callable[[str, QPixmap], None]) -> None:
        if not self.enabled or not title:
            return
        key = f"{title.strip().lower()}|{(platform or '').lower()}"
        if key in self._title_urls:
            url = self._title_urls[key]
            if url:
                self.request(url, callback)
            return
        self._title_pending.setdefault(key, []).append(callback)
        if key in self._title_inflight:
            return
        self._title_inflight.add(key)
        self._lookup_pool.start(Worker(self._lookup_title, key, title, platform, source_url))

    def _lookup_title(self, key: str, title: str, platform: str | None, source_url: str) -> None:
        url = ""
        if self.enabled:
            try:
                url = self._art.find(title, platform, source_url) or ""
            except Exception as exc:
                log.debug("Cover lookup failed for %s: %s", title, exc)
        try:
            self._title_signals.found.emit(key, url)
        except RuntimeError:
            # The window was closed while the lookup was running.
            pass

    def _on_title_found(self, key: str, url: str) -> None:
        self._title_inflight.discard(key)
        callbacks = self._title_pending.pop(key, [])
        self._title_urls[key] = url or None
        if len(self._title_urls) > 2000:
            self._title_urls.pop(next(iter(self._title_urls)), None)
        if not url:
            return
        for callback in callbacks:
            self.request(url, callback)

    def _download(self, url: str) -> None:
        try:
            response = self._http.get(thumbnail_url(url), headers={"Accept": "image/*,*/*;q=0.8"})
            payload = response.content if response.ok and len(response.content) > 500 else b""
        except Exception:
            payload = b""
        try:
            self._signals.loaded.emit(url, payload)
        except RuntimeError:
            pass

    def _on_loaded(self, url: str, data: bytes) -> None:
        self._inflight.discard(url)
        callbacks = self._pending.pop(url, [])
        if not data:
            self._failed.add(url)
            if len(self._failed) > 1000:
                self._failed.clear()
            return
        pixmap = QPixmap()
        if not pixmap.loadFromData(data):
            self._failed.add(url)
            if len(self._failed) > 1000:
                self._failed.clear()
            return
        pixmap = self._prepare(pixmap)
        self._remember(url, pixmap)
        try:
            self._path(url).write_bytes(data)
        except Exception:
            pass
        for callback in callbacks:
            try:
                callback(url, pixmap)
            except Exception:
                pass


_cover_loader: CoverLoader | None = None


def cover_loader() -> CoverLoader:
    global _cover_loader
    if _cover_loader is None:
        _cover_loader = CoverLoader()
    return _cover_loader


# --------------------------------------------------------------------- search
class SearchController(QObject):
    started = Signal(str)
    plugin_results = Signal(str, list)
    plugin_failed = Signal(str, str)
    finished = Signal(int)

    def __init__(self, registry: PluginRegistry, http: HttpClient, config_data: dict, parent=None) -> None:
        super().__init__(parent)
        self.registry = registry
        self.http = http
        self.config_data = config_data
        self._generation = 0
        self._pending = 0
        self._total = 0
        self._queue: list[str] = []
        self._query = ""
        self._platform = None
        self._page = 1
        self._max_results = 24

    def search(self, plugin_ids: list[str], query: str, platform: str | None, page: int = 1) -> None:
        self._generation += 1
        generation = self._generation
        self._pending = len(plugin_ids)
        self._total = 0
        self._queue = list(plugin_ids)
        self._query = query
        self._platform = platform
        self._page = page
        try:
            self._max_results = max(1, min(200, int(
                (self.config_data.get("network") or {}).get("max_results", 24)
            )))
        except (TypeError, ValueError):
            self._max_results = 24
        if not plugin_ids:
            self.finished.emit(0)
            return
        self._start_batch(generation)

    def _start_batch(self, generation: int) -> None:
        if generation != self._generation:
            return
        # Start a few workers per event-loop turn instead of spawning every
        # source thread in one blocking page-switch click.
        for _ in range(6):
            if not self._queue:
                break
            plugin_id = self._queue.pop(0)
            loaded = self.registry.plugins.get(plugin_id)
            if not loaded:
                self._pending -= 1
                continue
            self.started.emit(plugin_id)
            worker = Worker(
                self._run_plugin, loaded.plugin, self._query, self._platform,
                self._max_results, self._page,
            )
            worker.signals.finished.connect(
                lambda payload, gen=generation: self._on_done(payload, gen)
            )
            worker.signals.failed.connect(
                lambda message, pid=plugin_id, gen=generation: self._on_fail(pid, message, gen)
            )
            QThreadPool.globalInstance().start(worker)
        if self._queue:
            QTimer.singleShot(5, lambda gen=generation: self._start_batch(gen))
        elif self._pending <= 0:
            self.finished.emit(self._total)

    def cancel(self) -> None:
        self._generation += 1
        self._pending = 0
        self._queue = []

    def _run_plugin(self, plugin, query: str, platform: str | None, max_results: int, page: int):
        ctx = self.registry.make_context(plugin.id, self.http, self.config_data)
        try:
            if query.strip():
                results = plugin.search(ctx, query, platform, page)
            else:
                results = plugin.latest(ctx, platform, page)
        except Exception as exc:
            raise RuntimeError(f"{exc.__class__.__name__}: {exc}") from exc
        results = [item for item in (results or []) if isinstance(item, SearchResult)]
        if query.strip():
            results = [
                result for result in results
                if result_matches_query(result.title, result.url, query)
            ]
        results = results[:max_results]
        for result in results:
            result.source_name = plugin.name
            if not result.plugin_id:
                result.plugin_id = plugin.id
            cover = (result.cover or "").strip()
            if cover.startswith("//"):
                result.cover = "https:" + cover
            elif cover and not cover.lower().startswith(("http://", "https://", "data:")):
                result.cover = (
                    urljoin(result.url, cover)
                    if result.url.lower().startswith(("http://", "https://"))
                    else None
                )
        return plugin.id, results

    def _on_done(self, payload, generation: int) -> None:
        if generation != self._generation:
            return
        try:
            plugin_id, results = payload
        except Exception:
            return
        self._total += len(results)
        self.plugin_results.emit(plugin_id, results)
        self._pending -= 1
        if self._pending <= 0:
            self.finished.emit(self._total)

    def _on_fail(self, plugin_id: str, message: str, generation: int) -> None:
        if generation != self._generation:
            return
        self.plugin_failed.emit(plugin_id, message)
        self._pending -= 1
        if self._pending <= 0:
            self.finished.emit(self._total)


class DetailsController(QObject):
    started = Signal(str)
    ready = Signal(object)
    failed = Signal(str)

    def __init__(self, registry: PluginRegistry, http: HttpClient, config_data: dict, parent=None) -> None:
        super().__init__(parent)
        self.registry = registry
        self.http = http
        self.config_data = config_data
        self._generation = 0

    def load(self, plugin_id: str, result) -> None:
        self._generation += 1
        generation = self._generation
        self.started.emit(result.url)
        worker = Worker(self._run, plugin_id, result)
        worker.signals.finished.connect(lambda data, gen=generation: self._done(data, gen))
        worker.signals.failed.connect(lambda msg, gen=generation: self._fail(msg, gen))
        QThreadPool.globalInstance().start(worker, 50)

    def _run(self, plugin_id: str, result):
        plugin = self.registry.get(plugin_id)
        if plugin is None:
            raise RuntimeError(f"Plugin '{plugin_id}' is not loaded")
        ctx = self.registry.make_context(plugin_id, self.http, self.config_data)
        details = plugin.details(ctx, result)
        if not isinstance(details, GameDetails):
            raise RuntimeError(f"Plugin '{plugin_id}' returned no GameDetails")
        return details

    def _done(self, details, generation: int) -> None:
        if generation == self._generation:
            self.ready.emit(details)

    def _fail(self, message: str, generation: int) -> None:
        if generation == self._generation:
            self.failed.emit(message)


class SendController(QObject):
    sent = Signal(object)
    failed = Signal(str)

    def __init__(self, downloaders, parent=None) -> None:
        super().__init__(parent)
        self.downloaders = downloaders

    def send(self, package: str, urls: list[str], passwords: list[str], source_url: str = "") -> None:
        worker = Worker(self.downloaders.send, package, urls, passwords, source_url)
        worker.signals.finished.connect(self.sent.emit)
        worker.signals.failed.connect(self.failed.emit)
        QThreadPool.globalInstance().start(worker, 100)


class SimpleTask(QObject):
    """Run any callable in the thread pool and deliver the result."""

    done = Signal(object)
    failed = Signal(str)

    def run(self, fn, *args, priority: int = 0, **kwargs) -> None:
        worker = Worker(fn, *args, **kwargs)
        worker.signals.finished.connect(self.done.emit)
        worker.signals.failed.connect(self.failed.emit)
        QThreadPool.globalInstance().start(worker, priority)
