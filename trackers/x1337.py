"""1337x - public torrent search."""

from __future__ import annotations

from urllib.parse import quote

from gamedock.sdk import (
    DownloadLink,
    GameDetails,
    Page,
    Plugin,
    SearchResult,
    guess_platform,
    clean_html,
    extract_links,
)

_BASES = ("https://1337x.la", "https://1337x.to", "https://1337x.st")


class X1337(Plugin):
    id = "1337x"
    name = "1337x"
    base_url = "https://1337x.la"
    description = "Public torrent index (Cloudflare may require Browser scan)."
    version = "1.0"
    platforms = ("PC", "PS5", "PS4", "PS3", "Switch", "Xbox", "Retro")
    color = "#f59e0b"

    def search(self, ctx, query, platform=None, page=1):
        query = (query or "").strip()
        last_error = ""
        for base in _BASES:
            # The plain /search/ endpoint returns mixed categories and recent
            # non-game uploads; category-search keeps it in Games.
            url = (f"{base}/category-search/{quote(query)}/Games/{max(1, int(page or 1))}/"
                   if query else f"{base}/popular-games")
            try:
                response = ctx.http.get(url)
            except Exception as exc:
                last_error = str(exc)
                continue
            if response.status != 200 or len(response.text) < 500:
                last_error = f"HTTP {response.status}"
                continue
            page_obj = Page(response.text, response.url)
            results = []
            seen = set()
            for anchor in page_obj.dom.select('a[href*="/torrent/"]'):
                href = anchor.get("href") or ""
                title = clean_html(anchor.text)
                if not title or href in seen:
                    continue
                seen.add(href)
                full = href if href.startswith("http") else base + href
                results.append(SearchResult(
                    plugin_id=self.id,
                    title=title,
                    url=full,
                    platform=guess_platform(title) or None,
                    extra={"skip_art": True},
                ))
                if len(results) >= 24:
                    break
            if results:
                return results
            last_error = "No results returned"
        raise RuntimeError(f"1337x unavailable ({last_error}). Use Browse/Browser scan.")

    def details(self, ctx, result):
        page = Page(ctx.http.get(result.url, referer=result.url).text, result.url)
        links = extract_links(page.dom, result.url)
        if not links:
            links.append(DownloadLink(url=result.url, label="Torrent page (1337x)",
                                      host="1337x", kind="page"))
        return GameDetails(
            title=result.title,
            source_url=result.url,
            plugin_id=self.id,
            platform=result.platform or "PC",
            links=links,
        )


PLUGIN = X1337()
