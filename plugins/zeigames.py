"""ZeiGames - pre-installed PC games (IPS forum)."""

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

_SKIP = re.compile(r"(guide|discord|request|rules|faq|how to download)", re.I)


class ZeiGames(Plugin):
    id = "zeigames"
    name = "ZeiGames"
    base_url = "https://zeigames.com"
    description = "Pre-installed PC games; GoFile and mirror links."
    version = "1.0"
    platforms = ("PC",)
    color = "#22c55e"

    def search(self, ctx, query, platform=None, page=1):
        page = max(1, int(page or 1))
        if query.strip():
            url = f"{self.base_url}/search/?q={quote_plus(query)}&page={page}"
        else:
            url = f"{self.base_url}/forum/{page}/"
        response = ctx.http.get(url)
        page_obj = Page(response.text, response.url)
        results = []
        seen = set()
        for anchor in page_obj.dom.select('a[href*="/topic/"]'):
            href = anchor.get("href") or ""
            title = clean_html(anchor.text)
            if not title or _SKIP.search(title):
                continue
            match = re.search(r"/topic/(\d+)", href, re.I)
            if not match:
                continue
            key = match.group(1)
            if key in seen:
                continue
            seen.add(key)
            full = href.split("?")[0]
            if full.startswith("/"):
                full = self.base_url + full
            results.append(SearchResult(
                plugin_id=self.id,
                title=title,
                url=full,
                platform="PC",
            ))
        return results

    def details(self, ctx, result):
        page = Page(ctx.http.get(result.url).text, result.url)
        links = extract_links(page.dom, result.url)
        notes = []
        if not links:
            links.append(DownloadLink(
                url=result.url,
                label="Download page (ZeiGames)",
                host="ZeiGames",
                kind="page",
            ))
            notes.append("No host link was published; use Browse and Browser scan.")
        return GameDetails(
            title=result.title,
            source_url=result.url,
            plugin_id=self.id,
            cover=page.cover,
            description=page.meta("og:description") or "",
            platform="PC",
            size=find_size(page.text) or result.size,
            links=links,
            passwords=find_passwords(page.text),
            notes=" ".join(notes),
        )


PLUGIN = ZeiGames()
