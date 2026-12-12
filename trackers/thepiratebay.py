"""The Pirate Bay - game torrents through the public APIBay JSON API."""

from __future__ import annotations

import urllib.parse

from gamedock.sdk import DownloadLink, GameDetails, Plugin, SearchResult, guess_platform


def _size(value) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return ""
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if number < 1024 or unit == "TB":
            return f"{number:.1f} {unit}"
        number /= 1024
    return ""


def _magnet(info_hash: str, name: str) -> str:
    trackers = (
        "&tr=udp%3A%2F%2Ftracker.opentrackr.org%3A1337%2Fannounce"
        "&tr=udp%3A%2F%2Ftracker.openbittorrent.com%3A6969%2Fannounce"
        "&tr=udp%3A%2F%2Ftracker.torrent.eu.org%3A451%2Fannounce"
    )
    return (f"magnet:?xt=urn:btih:{info_hash}"
            f"&dn={urllib.parse.quote(name)}{trackers}")


class PirateBay(Plugin):
    id = "tpb"
    name = "The Pirate Bay"
    base_url = "https://thepiratebay.org"
    description = "Game torrents via the public APIBay index."
    version = "1.0"
    platforms = ("PC", "PS5", "PS4", "PS3", "Switch", "Xbox", "Retro")
    color = "#22c55e"

    def search(self, ctx, query, platform=None, page=1):
        query = (query or "").strip()
        if query:
            url = f"https://apibay.org/q.php?q={urllib.parse.quote_plus(query)}&cat=400"
        else:
            url = "https://apibay.org/precompiled/data_top100_400.json"
        response = ctx.http.get(url)
        try:
            data = response.json()
        except Exception:
            return []
        results = []
        for item in data if isinstance(data, list) else []:
            try:
                info_hash = str(item.get("info_hash") or "")
                name = str(item.get("name") or "")
            except Exception:
                continue
            if not info_hash or not name or item.get("id") in (0, "0"):
                continue
            results.append(SearchResult(
                plugin_id=self.id,
                title=name,
                url=f"{self.base_url}/description.php?id={item.get('id')}",
                platform=guess_platform(name) or None,
                size=_size(item.get("size")),
                extra={"magnet": _magnet(info_hash, name), "skip_art": True},
            ))
            if len(results) >= 24:
                break
        return results

    def details(self, ctx, result):
        magnet = str((result.extra or {}).get("magnet") or "")
        links = []
        if magnet:
            links.append(DownloadLink(url=magnet, label=result.title, host="Magnet", kind="magnet"))
        links.append(DownloadLink(url=result.url, label="Torrent page (TPB)",
                                  host="The Pirate Bay", kind="page"))
        return GameDetails(
            title=result.title,
            source_url=result.url,
            plugin_id=self.id,
            platform=result.platform or "PC",
            size=result.size,
            links=links,
        )


PLUGIN = PirateBay()
