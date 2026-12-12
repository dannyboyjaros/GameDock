"""Application entry point for the native GameDock window."""

from __future__ import annotations

import argparse
import logging
import logging.handlers
import os
import sys
import traceback

from PySide6.QtCore import QCoreApplication, QTimer, Qt
from PySide6.QtWidgets import QApplication, QMessageBox

from . import __version__
from .browser import BrowserResolver
from .config import Config
from .jdownloader import JDownloader
from .net import HttpClient
from .paths import LOG_DIR, ensure_dirs
from .plugins import PluginRegistry

log = logging.getLogger("gamedock")

_WINDOW_GUARD = None


def _setup_logging(debug: bool = False) -> None:
    ensure_dirs()
    level = logging.DEBUG if debug else logging.INFO
    root = logging.getLogger()
    root.setLevel(level)
    formatter = logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s")

    console = logging.StreamHandler()
    console.setFormatter(formatter)
    root.addHandler(console)

    try:
        file_handler = logging.handlers.RotatingFileHandler(
            LOG_DIR / "gamedock.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8"
        )
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)
    except Exception:
        pass


def _set_windows_app_id() -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("GameDock.Desktop.2")
    except Exception:
        pass


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="gamedock", description="GameDock desktop app")
    parser.add_argument("--screenshot", metavar="PATH", help="render the window and save a PNG, then exit")
    parser.add_argument("--query", default="", help="prefill the search field (useful with --screenshot)")
    parser.add_argument("--platform", default="", help="prefill the platform filter")
    parser.add_argument("--debug", action="store_true", help="verbose logging")
    parser.add_argument("--version", action="version", version=f"GameDock {__version__}")
    args = parser.parse_args(argv)

    _setup_logging(args.debug)
    _set_windows_app_id()

    QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
    QCoreApplication.setOrganizationName("GameDock")
    QCoreApplication.setApplicationName("GameDock")
    QCoreApplication.setApplicationVersion(__version__)

    app = QApplication([sys.argv[0]])
    app.setApplicationDisplayName("GameDock")
    app.setDesktopFileName("gamedock")
    app.setStyle("Fusion")

    from .ui.window_guard import NoStrayWindowGuard
    global _WINDOW_GUARD
    _WINDOW_GUARD = NoStrayWindowGuard(app)
    app._window_guard = _WINDOW_GUARD

    from PySide6.QtCore import QThreadPool
    QThreadPool.globalInstance().setMaxThreadCount(max(10, (os.cpu_count() or 4) * 2))

    config = Config()
    from .ui.theme import apply_theme
    apply_theme(app, str(config.get("ui.accent", "#7C6CFF")))

    try:
        timeout = float(config.get("network.timeout", 25) or 25)
    except (TypeError, ValueError):
        timeout = 25.0
    http = HttpClient(
        timeout=timeout,
        proxy=str(config.get("network.proxy") or "") or None,
    )
    registry = PluginRegistry()
    report = registry.load()
    if report.failed:
        for path, error in report.failed:
            log.warning("Plugin %s failed: %s", path, error.splitlines()[-1] if error else "?")

    jd = JDownloader(config)
    resolver = BrowserResolver()

    from .downloaders.manager import DownloaderManager
    from .downloaders.registry import DownloaderRegistry
    downloader_registry = DownloaderRegistry().load()
    if downloader_registry.failed:
        for name, error in downloader_registry.failed:
            log.warning("Downloader plugin %s failed: %s", name, error.splitlines()[-1] if error else "?")
    downloaders = DownloaderManager(config, jd, downloader_registry)
    from .torrents import TorrentManager
    torrents = TorrentManager(config, downloaders)

    from .ui.main_window import MainWindow
    window = MainWindow(config, registry, http, jd, resolver, downloaders, torrents)

    from .ui.icons import app_icon
    app.setWindowIcon(app_icon())
    window.show()

    if args.query:
        window.search_field.setText(args.query)
    if args.platform:
        window._set_platform(args.platform)

    def _fail(exc_type, exc_value, exc_tb):
        details = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        log.error("Unhandled exception:\n%s", details)
        QMessageBox.critical(
            window, "GameDock error",
            f"Something went wrong:\n\n{exc_value}\n\nDetails were written to:\n{LOG_DIR / 'gamedock.log'}",
        )

    sys.excepthook = _fail

    if args.screenshot:
        def capture() -> None:
            try:
                window.grab().save(args.screenshot)
                log.info("Saved screenshot to %s", args.screenshot)
            except Exception as exc:
                log.error("Screenshot failed: %s", exc)
            app.quit()

        QTimer.singleShot(9000, capture)

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
