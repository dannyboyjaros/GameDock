"""EXT Torrent - direct magnet search."""

from __future__ import annotations

from urllib.parse import parse_qs, quote_plus, unquote_plus, urlparse

from gamedock.sdk import (
    DownloadLink,
    GameDetails,
    Page,
    Plugin,
    SearchResult,
    guess_platform,
)


def _magnet_title(url: str) -> str:
    try:
        values = parse_qs(urlparse(url).query).get("dn") or []
        if values:
            return unquote_plus(values[0]).replace("+", " ")
    except Exception:
        pass
    return "Torrent"


class Extto(Plugin):
    id = "extto"
    name = "EXT Torrent"
    base_url = "https://extto.org"
    description = "Public torrent index; search returns magnet links directly."
    version = "1.0"
    platforms = ("PC", "PS5", "PS4", "PS3", "Switch", "Xbox", "Retro")
    color = "#38bdf8"

    def search(self, ctx, query, platform=None, page=1):
        page = max(1, int(page or 1))
        if query.strip():
            url = f"{self.base_url}/browse/?q={quote_plus(query)}&filter=c=Games&page={page}"
        else:
            url = f"{self.base_url}/browse/?filter=c=Games&page={page}"
        response = ctx.http.get(url)
        page_obj = Page(response.text, response.url)
        magnets = []
        for anchor in page_obj.dom.select('a[href^="magnet:"]'):
            href = anchor.get("href") or ""
            if href and href not in magnets:
                magnets.append(href)
        results = []
        for magnet in magnets[:24]:
            title = _magnet_title(magnet)
            results.append(SearchResult(
                plugin_id=self.id,
                title=title,
                url=magnet,
                platform=guess_platform(title) or None,
                extra={"magnet": magnet, "skip_art": True},
            ))
        return results

    def details(self, ctx, result):
        magnet = str((result.extra or {}).get("magnet") or result.url)
        return GameDetails(
            title=result.title,
            source_url=result.url,
            plugin_id=self.id,
            platform=result.platform or "PC",
            links=[DownloadLink(
                url=magnet,
                label=result.title,
                host="Magnet",
                kind="magnet",
            )],
            passwords=[],
        )


PLUGIN = Extto()
