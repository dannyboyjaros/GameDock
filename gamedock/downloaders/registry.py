"""Discover download-manager plugins.

Built-in plugins live in this package.  User plugins can be dropped into
``%APPDATA%/GameDock/downloaders`` and expose a module-level ``PLUGIN`` or a
:class:`DownloaderPlugin` subclass.
"""

from __future__ import annotations

import importlib
import importlib.util
import logging
import re
import sys
import traceback
from pathlib import Path

from .base import DownloaderPlugin

log = logging.getLogger(__name__)

_BUILTIN_MODULES = (
    "aria2",
    "motrix",
    "uget",
    "idm",
    "xdm",
    "fdm",
    "pyload",
    "freerapid",
    "mister",
)

ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,40}$")


class DownloaderRegistry:
    def __init__(self) -> None:
        self.plugins: dict[str, DownloaderPlugin] = {}
        self.failed: list[tuple[str, str]] = []

    def load(self, user_dir: Path | None = None) -> "DownloaderRegistry":
        self.plugins.clear()
        self.failed.clear()
        for name in _BUILTIN_MODULES:
            try:
                module = importlib.import_module(f"{__package__}.{name}")
                plugin = getattr(module, "PLUGIN", None)
                if not isinstance(plugin, DownloaderPlugin):
                    raise RuntimeError("module has no DownloaderPlugin PLUGIN")
                self._add(plugin)
            except Exception:
                message = traceback.format_exc(limit=4)
                self.failed.append((name, message))
                log.warning("Downloader %s failed: %s", name, message.splitlines()[-1])
        if user_dir is None:
            from ..paths import DOWNLOADER_PLUGIN_DIR
            user_dir = DOWNLOADER_PLUGIN_DIR
        self._load_user_dir(Path(user_dir))
        log.info("Loaded %d downloader plugins (%d failed)", len(self.plugins), len(self.failed))
        return self

    def add(self, plugin: DownloaderPlugin) -> None:
        self._add(plugin)

    def _add(self, plugin: DownloaderPlugin) -> None:
        if not ID_RE.match(plugin.id or ""):
            raise ValueError(f"invalid downloader id {plugin.id!r}")
        if plugin.id in self.plugins:
            raise ValueError(f"duplicate downloader id {plugin.id!r}")
        self.plugins[plugin.id] = plugin

    def _load_user_dir(self, directory: Path) -> None:
        if not directory or not directory.exists():
            return
        for path in sorted(directory.glob("*.py")):
            if path.name.startswith("_"):
                continue
            module_name = f"gamedock_downloaders.{path.stem}"
            try:
                spec = importlib.util.spec_from_file_location(module_name, path)
                if spec is None or spec.loader is None:
                    raise RuntimeError("could not create import spec")
                module = importlib.util.module_from_spec(spec)
                sys.modules[module_name] = module
                spec.loader.exec_module(module)
            except Exception:
                self.failed.append((str(path), traceback.format_exc(limit=4)))
                continue
            finally:
                sys.modules.pop(module_name, None)
            plugin = getattr(module, "PLUGIN", None)
            if not isinstance(plugin, DownloaderPlugin):
                candidates = [
                    value for value in vars(module).values()
                    if isinstance(value, type) and issubclass(value, DownloaderPlugin)
                    and value is not DownloaderPlugin
                ]
                plugin = candidates[-1]() if candidates else None
            if not isinstance(plugin, DownloaderPlugin):
                self.failed.append((str(path), "no DownloaderPlugin found"))
                continue
            try:
                self._add(plugin)
            except Exception as exc:
                self.failed.append((str(path), str(exc)))

    def all(self) -> list[DownloaderPlugin]:
        return sorted(self.plugins.values(), key=lambda item: item.name.lower())

    def get(self, plugin_id: str) -> DownloaderPlugin | None:
        return self.plugins.get(plugin_id)
