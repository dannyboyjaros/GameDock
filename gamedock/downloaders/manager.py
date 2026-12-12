"""Selects a download-manager plugin and routes sends to it."""

from __future__ import annotations

import logging

from ..sendresult import SendResult
from .base import DownloaderPlugin, DownloaderStatus
from .jdownloader_dm import JDownloaderPlugin
from .registry import DownloaderRegistry

log = logging.getLogger(__name__)


class DownloaderManager:
    def __init__(self, config, jd, registry: DownloaderRegistry | None = None) -> None:
        self.config = config
        self.jd = jd
        self.registry = registry or DownloaderRegistry().load()
        self.jd_plugin = JDownloaderPlugin(jd)

    # ------------------------------------------------------------------ plugins
    @property
    def plugins(self) -> list[DownloaderPlugin]:
        return [self.jd_plugin] + self.registry.all()

    @property
    def selected_id(self) -> str:
        selected = str(self.config.get("dm.plugin", "jdownloader") or "jdownloader")
        if selected in self.registry.plugins or selected == self.jd_plugin.id:
            return selected
        return self.jd_plugin.id

    @property
    def selected(self) -> DownloaderPlugin:
        plugin = self.get(self.selected_id)
        return plugin or self.jd_plugin

    @property
    def selected_name(self) -> str:
        return self.selected.name

    def get(self, plugin_id: str) -> DownloaderPlugin | None:
        if plugin_id == self.jd_plugin.id:
            return self.jd_plugin
        return self.registry.get(plugin_id)

    def select(self, plugin_id: str) -> None:
        if self.get(plugin_id):
            self.config.set("dm.plugin", plugin_id)
            self.config.save()

    # ----------------------------------------------------------------- options
    def options(self, plugin_id: str | None = None) -> dict:
        from ..config import SecretStore

        plugin = self.get(plugin_id or self.selected_id) or self.jd_plugin
        values = dict(self.config.get(f"dm.plugin_options.{plugin.id}", {}) or {})
        for field in plugin.fields:
            if field.key not in values:
                values[field.key] = field.default
            elif field.kind == "password" and isinstance(values[field.key], str):
                raw = values[field.key]
                if raw.startswith(("dpapi:", "keyring:", "plain:")):
                    values[field.key] = SecretStore.unprotect(raw)
        return values

    def status(self, plugin_id: str | None = None, refresh: bool = False) -> DownloaderStatus:
        plugin = self.get(plugin_id or self.selected_id) or self.jd_plugin
        try:
            return plugin.status(self.config, self.options(plugin.id))
        except Exception as exc:
            log.warning("Downloader status failed for %s: %s", plugin.id, exc)
            return DownloaderStatus(plugin.id, False, f"{plugin.name} unavailable", str(exc))

    def test(self, plugin_id: str | None = None) -> DownloaderStatus:
        plugin = self.get(plugin_id or self.selected_id) or self.jd_plugin
        try:
            return plugin.test(self.config, self.options(plugin.id))
        except Exception as exc:
            return DownloaderStatus(plugin.id, False, f"{plugin.name} test failed", str(exc))

    # -------------------------------------------------------------------- send
    def send(
        self,
        package: str,
        urls: list[str],
        passwords: list[str] | None = None,
        source_url: str = "",
        download_dir: str | None = None,
    ) -> SendResult:
        plugin = self.selected
        urls = [url for url in dict.fromkeys(urls or []) if url]
        passwords = [password for password in (passwords or []) if password]
        if not urls:
            return SendResult(False, "none", "No links to send")
        if download_dir is None:
            download_dir = str(self.config.get("jd.download_folder", "") or "")
        try:
            return plugin.send(
                self.config,
                self.options(plugin.id),
                package,
                urls,
                passwords,
                source_url,
                download_dir,
            )
        except Exception as exc:
            log.warning("Downloader %s failed: %s", plugin.id, exc, exc_info=True)
            return SendResult(False, plugin.id, f"{plugin.name} failed", str(exc))
