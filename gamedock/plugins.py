"""Plugin discovery and loading.

Plugins are plain ``.py`` files.  They are loaded from two places:

1. ``<app>/plugins``       - shipped with GameDock
2. ``<user data>/plugins`` - your own plugins (override built-ins by id)

A plugin file must expose either:

* a :class:`gamedock.sdk.Plugin` subclass (the last one in the file is used), or
* a module level ``PLUGIN = MyPlugin()`` instance.
"""

from __future__ import annotations

import importlib.util
import logging
import re
import sys
import traceback
from dataclasses import dataclass, field
from pathlib import Path

from . import __version__
from .paths import BUILTIN_PLUGIN_DIR, BUILTIN_TRACKER_DIR, PLUGIN_DIR, TRACKER_DIR
from .sdk import Plugin, PluginContext

log = logging.getLogger(__name__)

ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,40}$")


@dataclass
class LoadedPlugin:
    plugin: Plugin
    path: Path
    builtin: bool = False
    kind: str = "web"
    error: str | None = None

    @property
    def id(self) -> str:
        return self.plugin.id

    @property
    def ok(self) -> bool:
        return self.error is None


@dataclass
class LoadReport:
    loaded: list[LoadedPlugin] = field(default_factory=list)
    failed: list[tuple[Path, str]] = field(default_factory=list)


class PluginRegistry:
    def __init__(self) -> None:
        self.plugins: dict[str, LoadedPlugin] = {}
        self.failed: list[tuple[Path, str]] = []
        self.last_report = LoadReport()

    # ------------------------------------------------------------------ load
    def load(self, extra_dirs: list[Path] | None = None) -> LoadReport:
        self.plugins.clear()
        self.failed.clear()
        report = LoadReport()
        directories: list[tuple[Path, bool, str]] = [
            (BUILTIN_PLUGIN_DIR, True, "web"),
            (PLUGIN_DIR, False, "web"),
            (BUILTIN_TRACKER_DIR, True, "tracker"),
            (TRACKER_DIR, False, "tracker"),
        ]
        for extra in extra_dirs or []:
            directories.append((Path(extra), False, "web"))

        seen_paths: set[Path] = set()
        for directory, builtin, kind in directories:
            if not directory or not directory.exists():
                continue
            for path in sorted(directory.glob("*.py")):
                if path.name.startswith("_"):
                    continue
                resolved = path.resolve()
                if resolved in seen_paths:
                    continue
                seen_paths.add(resolved)
                loaded = self._load_file(path, builtin, kind)
                if isinstance(loaded, str):
                    self.failed.append((path, loaded))
                    report.failed.append((path, loaded))
                    log.warning("Plugin %s failed: %s", path.name, loaded)
                    continue
                if loaded.id in self.plugins:
                    existing = self.plugins[loaded.id]
                    if existing.builtin and not builtin:
                        log.info("User plugin %s overrides built-in plugin", loaded.id)
                    else:
                        message = f"duplicate plugin id '{loaded.id}' (already loaded from {existing.path})"
                        self.failed.append((path, message))
                        report.failed.append((path, message))
                        continue
                self.plugins[loaded.id] = loaded
                report.loaded.append(loaded)

        self.last_report = report
        log.info("Loaded %d plugins (%d failed)", len(self.plugins), len(self.failed))
        return report

    def _load_file(self, path: Path, builtin: bool, kind: str = "web") -> LoadedPlugin | str:
        module_name = f"gamedock_plugins.{path.stem}_{abs(hash(path)) & 0xFFFFFF:x}"
        try:
            spec = importlib.util.spec_from_file_location(module_name, path)
            if spec is None or spec.loader is None:
                return "could not create import spec"
            module = importlib.util.module_from_spec(spec)
            sys.modules[module_name] = module
            plugin_dir = str(path.parent)
            if plugin_dir not in sys.path:
                sys.path.insert(0, plugin_dir)
            spec.loader.exec_module(module)
        except Exception:
            return traceback.format_exc(limit=4)
        finally:
            sys.modules.pop(module_name, None)

        plugin = getattr(module, "PLUGIN", None)
        if not isinstance(plugin, Plugin):
            candidates = [
                value for value in vars(module).values()
                if isinstance(value, type) and issubclass(value, Plugin) and value is not Plugin
            ]
            if candidates:
                try:
                    plugin = candidates[-1]()
                except Exception as exc:
                    return f"could not instantiate plugin class: {exc}"
        if not isinstance(plugin, Plugin):
            return "no Plugin subclass or PLUGIN instance found"

        if not ID_RE.match(plugin.id or ""):
            return f"invalid plugin id {plugin.id!r} (use lowercase letters, digits, - or _)"
        if not plugin.name:
            return "plugin.name is empty"
        if not callable(getattr(plugin, "search", None)):
            return "plugin has no search() method"
        return LoadedPlugin(plugin=plugin, path=path, builtin=builtin, kind=kind)

    # --------------------------------------------------------------- queries
    def all(self) -> list[LoadedPlugin]:
        return sorted(self.plugins.values(), key=lambda item: item.plugin.name.lower())

    def web(self) -> list[LoadedPlugin]:
        return [item for item in self.all() if item.kind == "web"]

    def trackers(self) -> list[LoadedPlugin]:
        return [item for item in self.all() if item.kind == "tracker"]

    def get(self, plugin_id: str) -> Plugin | None:
        item = self.plugins.get(plugin_id)
        return item.plugin if item else None

    def make_context(self, plugin_id: str, http, config: dict | None = None) -> PluginContext:
        logger = logging.getLogger(f"gamedock.plugin.{plugin_id}")
        options = {}
        if config:
            options = (config.get("plugin_options") or {}).get(plugin_id) or {}
        return PluginContext(http=http, config=options, logger=logger, app_version=__version__)

    def summary(self) -> list[dict]:
        return [
            {
                "id": item.id,
                "name": item.plugin.name,
                "description": item.plugin.description,
                "version": item.plugin.version,
                "author": item.plugin.author,
                "platforms": list(item.plugin.platforms),
                "color": item.plugin.color,
                "builtin": item.builtin,
                "kind": item.kind,
                "path": str(item.path),
                "error": item.error,
            }
            for item in self.all()
        ]


TEMPLATE = '''"""Plugin template for GameDock.

Copy this file into your plugins folder, rename it, then edit the constants
and the two methods below.  See docs/plugin-development.md for the full guide.
"""

from gamedock.sdk import (
    Plugin, SearchResult, GameDetails, DownloadLink,
    Page, extract_links, find_passwords, guess_platform, find_size,
)


class {class_name}(Plugin):
    id = "{plugin_id}"
    name = "{plugin_name}"
    base_url = "{base_url}"
    description = "Describe your site here."
    version = "1.0"
    author = "your name"
    color = "#7c6cff"
    platforms = ("PC",)  # e.g. ("PS5", "PS4")

    def search(self, ctx, query, platform=None, page=1):
        """Return a list of SearchResult.

        ``query`` is the text the user typed.  An empty query means the user
        opened the source with no search term (show latest releases).
        """
        results = []
        url = f"{{self.base_url}}/search?q={{query}}"
        html = ctx.http.get(url).text
        dom = Page(html, url).dom

        for card in dom.select("article"):
            link = card.find("h2 a") or card.find("a")
            if not link:
                continue
            title = link.text
            href = link.get("href")
            if not title or not href:
                continue
            results.append(SearchResult(
                plugin_id=self.id,
                title=title,
                url=href if href.startswith("http") else self.base_url + "/" + href.lstrip("/"),
                platform=platform or guess_platform(title),
                cover=(card.find("img").get("src") if card.find("img") else None),
            ))
        return results

    def details(self, ctx, result):
        """Open one game page and return its download links."""
        response = ctx.http.get(result.url)
        page = Page(response.text, result.url)

        links = extract_links(page.dom, result.url)
        passwords = find_passwords(page.text)

        return GameDetails(
            title=result.title,
            source_url=result.url,
            plugin_id=self.id,
            cover=page.cover or result.cover,
            description=page.meta("og:description") or "",
            platform=result.platform or guess_platform(page.title),
            size=find_size(page.text),
            links=links,
            passwords=passwords,
            notes=f"Found {{len(links)}} link(s).",
        )
'''


def create_template(target: Path, plugin_id: str, name: str, base_url: str) -> Path:
    class_name = "".join(part.capitalize() for part in re.split(r"[\s_-]+", name)) or "MySite"
    class_name = re.sub(r"[^A-Za-z0-9_]", "", class_name) or "MyPlugin"
    if not class_name[0].isalpha():
        class_name = "Site" + class_name
    target.write_text(
        TEMPLATE.format(
            class_name=class_name,
            plugin_id=plugin_id,
            plugin_name=name,
            base_url=base_url or "https://example.com",
        ),
        encoding="utf-8",
    )
    return target
