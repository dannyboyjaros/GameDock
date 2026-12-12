"""Vimm's Lair - classic console ROM archive."""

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


class Vimm(Plugin):
    id = "vimm"
    name = "Vimm's Lair"
    base_url = "https://vimm.net"
    description = "Classic console ROMs from The Vault."
    version = "1.0"
    platforms = ("Retro",)
    color = "#22c55e"

    def search(self, ctx, query, platform=None, page=1):
        query = (query or "").strip()
        if not query:
            return []
        url = f"{self.base_url}/vault/?p=list&q={quote_plus(query)}"
        response = ctx.http.get(url)
        page_obj = Page(response.text, response.url)
        results = []
        seen = set()
        for anchor in page_obj.dom.select('a[href^="/vault/"]'):
            href = anchor.get("href") or ""
            if not re.match(r"^/vault/\d+/?$", href):
                continue
            title = clean_html(anchor.text)
            if not title or href in seen:
                continue
            seen.add(href)
            results.append(SearchResult(
                plugin_id=self.id,
                title=title,
                url=f"{self.base_url}{href}",
                platform="Retro",
            ))
            if len(results) >= 24:
                break
        return results

    def details(self, ctx, result):
        page = Page(ctx.http.get(result.url).text, result.url)
        links = extract_links(page.dom, result.url)
        if not links:
            links.append(DownloadLink(
                url=result.url,
                label="Vault page (Vimm's Lair)",
                host="Vimm's Lair",
                kind="page",
            ))
        return GameDetails(
            title=result.title,
            source_url=result.url,
            plugin_id=self.id,
            cover=result.cover or page.cover,
            description=page.meta("og:description") or "",
            platform="Retro",
            size=find_size(page.text) or result.size,
            links=links,
            passwords=find_passwords(page.text),
            notes="" if len(links) > 1 else "Vimm protects the detail pages; use Browse and Browser scan.",
        )


PLUGIN = Vimm()
