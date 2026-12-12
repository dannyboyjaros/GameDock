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
        torrent_urls = [url for url in urls if is_torrent_url(url)]
        normal_urls = [url for url in urls if not is_torrent_url(url)]
        if torrent_urls and normal_urls:
            # Never hand magnet/.torrent links to a regular download manager or
            # HTTP links to a torrent client; split the batch instead.
            torrent_result = self.torrents.send(package, torrent_urls, passwords, source_url)
            normal_result = self.downloaders.send(package, normal_urls, passwords, source_url)
            message = "; ".join(
                part for part in (torrent_result.message, normal_result.message) if part
            )
            detail = "\n".join(
                part for part in (torrent_result.detail, normal_result.detail) if part
            )
            copy_text = "\n".join(
                part for part in (torrent_result.copy_text, normal_result.copy_text) if part
            )
            return SendResult(
                torrent_result.ok and normal_result.ok,
                "mixed",
                message or "Sent",
                detail,
                copy_text,
            )
        if torrent_urls:
            return self.torrents.send(package, torrent_urls, passwords, source_url)
        return self.downloaders.send(package, normal_urls, passwords, source_url)

    def label_for(self, urls: list[str]) -> str:
        if any(is_torrent_url(url) for url in urls or []):
            return getattr(self.torrents, "short_label", self.torrents.label)
        return self.downloaders.selected_name
