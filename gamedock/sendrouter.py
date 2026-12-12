"""Routes a send to the download manager or the torrent manager."""

from __future__ import annotations

from .sendresult import SendResult


def is_torrent_url(url: str) -> bool:
    value = (url or "").strip().lower()
    return value.startswith("magnet:") or value.split("?", 1)[0].endswith(".torrent")


class SendRouter:
    def __init__(self, downloaders, torrents) -> None:
        self.downloaders = downloaders
        self.torrents = torrents

    def send(self, package: str, urls: list[str], passwords=None, source_url: str = "") -> SendResult:
        urls = [url for url in dict.fromkeys(urls or []) if url]
        if not urls:
            return SendResult(False, "none", "No links to send")
        if any(is_torrent_url(url) for url in urls):
            return self.torrents.send(package, urls, passwords, source_url)
        return self.downloaders.send(package, urls, passwords, source_url)

    def label_for(self, urls: list[str]) -> str:
        if any(is_torrent_url(url) for url in urls or []):
            return self.torrents.label
        return self.downloaders.selected_name
