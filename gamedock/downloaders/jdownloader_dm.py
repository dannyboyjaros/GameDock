"""JDownloader adapter for the download-manager plugin API."""

from __future__ import annotations

from ..jdownloader import JDownloader
from .base import DownloaderPlugin, DownloaderStatus


class JDownloaderPlugin(DownloaderPlugin):
    id = "jdownloader"
    name = "JDownloader"
    description = "JDownloader local API, MyJDownloader, Folder Watch or clipboard."
    color = "#22c55e"
    homepage = "https://jdownloader.org/"
    hint = "JDownloader settings are in the cards below."

    def __init__(self, jd: JDownloader) -> None:
        self.jd = jd

    def status(self, config, options: dict) -> DownloaderStatus:
        status = self.jd.status(refresh=True)
        return DownloaderStatus(self.id, status.connected, status.label, status.detail)

    def test(self, config, options: dict) -> DownloaderStatus:
        status = self.jd.test()
        return DownloaderStatus(self.id, status.connected, status.label, status.detail)

    def send(self, config, options, package, urls, passwords, source_url="", download_dir=""):
        return self.jd.send(package, urls, passwords, source_url, download_dir)
