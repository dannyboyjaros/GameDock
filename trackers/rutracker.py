"""RuTracker - Russian torrent tracker (login/Cloudflare may be required)."""

from __future__ import annotations

from urllib.parse import quote_plus

from gamedock.sdk import (
    DownloadLink,
    GameDetails,
    Page,
    Plugin,
    SearchResult,
    clean_html,
    extract_links,
)


class Rutracker(Plugin):
    id = "rutracker"
    name = "RuTracker"
    base_url = "https://rutracker.org"
    description = "Russian game tracker; login may be required."
    version = "1.0"
    platforms = ("PC", "PS5", "PS4", "PS3", "Switch", "Xbox", "Retro")
    color = "#3b82f6"

    def search(self, ctx, query, platform=None, page=1):
        if not query.strip():
            return []
        url = f"{self.base_url}/forum/tracker.php?nm={quote_plus(query)}"
        try:
            response = ctx.http.get(url)
        except Exception as exc:
            raise RuntimeError(f"RuTracker needs a browser/login: {exc}") from exc
        page_obj = Page(response.text, response.url)
        results = []
        seen = set()
        for anchor in page_obj.dom.select('a[href*="viewtopic.php?t="]'):
            href = anchor.get("href") or ""
            title = clean_html(anchor.text)
            if not title or href in seen:
                continue
            seen.add(href)
            results.append(SearchResult(
                plugin_id=self.id,
                title=title,
                url=href if href.startswith("http") else self.base_url + "/forum/" + href,
                platform=platform or "PC",
            ))
            if len(results) >= 24:
                break
        return results

    def details(self, ctx, result):
        page = Page(ctx.http.get(result.url).text, result.url)
        links = extract_links(page.dom, result.url)
        if not links:
            links.append(DownloadLink(url=result.url, label="Torrent page (RuTracker)",
                                      host="RuTracker", kind="page"))
        return GameDetails(
            title=result.title,
            source_url=result.url,
            plugin_id=self.id,
            platform=result.platform or "PC",
            links=links,
        )


PLUGIN = Rutracker()
