"""GamezDL - scene releases, GOG, repacks and Switch games."""

from __future__ import annotations

import re
from urllib.parse import quote_plus

from gamedock.sdk import (
    DownloadLink,
    GameDetails,
    Page,
    Plugin,
    SearchResult,
    clean_html,
    extract_links,
    find_passwords,
    find_size,
)

_GAME_PATH = re.compile(
    r"/index\.php/(pc-games|repacks|gog-games|switch-games)/[a-z0-9][a-z0-9-]+", re.I
)


class GamezDL(Plugin):
    id = "gamezdl"
    name = "GamezDL"
    base_url = "https://gamezdl.cc"
    description = "Scene releases, GOG games, repacks and Switch titles with FileCrypt."
    version = "1.0"
    platforms = ("PC", "Switch")
    color = "#f59e0b"

    def search(self, ctx, query, platform=None, page=1):
        page = max(1, int(page or 1))
        query = (query or "").strip()
        if query:
            url = (f"{self.base_url}/index.php/component/finder/search?"
                   f"q={quote_plus(query)}&Itemid=101&start={(page - 1) * 10}")
        else:
            url = f"{self.base_url}/index.php?start={(page - 1) * 9}"
        response = ctx.http.get(url)
        page_obj = Page(response.text, response.url)
        results = []
        seen = set()
        for anchor in page_obj.dom.select("a[href]"):
            href = anchor.get("href") or ""
            title = clean_html(anchor.text)
            if not title or not _GAME_PATH.search(href):
                continue
            if "highlight=" in href:
                href = href.split("?", 1)[0]
            if href.startswith("/"):
                href = self.base_url + href
            if href in seen:
                continue
            seen.add(href)
            platform_guess = "Switch" if "/switch-games/" in href else "PC"
            results.append(SearchResult(
                plugin_id=self.id,
                title=title,
                url=href,
                platform=platform_guess,
            ))
        return results

    def details(self, ctx, result):
        page = Page(ctx.http.get(result.url).text, result.url)
        links = extract_links(page.dom, result.url)
        notes = []
        if not links:
            links.append(DownloadLink(
                url=result.url,
                label="Download page (GamezDL)",
                host="GamezDL",
                kind="page",
            ))
            notes.append("No FileCrypt container was found; use Browser scan.")
        return GameDetails(
            title=result.title,
            source_url=result.url,
            plugin_id=self.id,
            cover=page.cover,
            description=page.meta("og:description") or "",
            platform=result.platform or "PC",
            size=find_size(page.text) or result.size,
            links=links,
            passwords=find_passwords(page.text),
            notes=" ".join(notes),
        )


PLUGIN = GamezDL()
