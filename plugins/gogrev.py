"""GoG Revived - DRM-free GoG-style PC releases."""

from __future__ import annotations

import re
from urllib.parse import unquote, urlparse

from gamedock.sdk import (
    DownloadLink,
    GameDetails,
    Page,
    Plugin,
    SearchResult,
    extract_links,
    find_passwords,
    find_size,
    sitemap_search,
)
from gamedock.wp_plugin import display_title


def _title_from_url(url: str) -> str:
    slug = unquote(urlparse(url).path.rstrip("/").rsplit("/", 1)[-1])
    title = re.sub(r"[_-]+", " ", slug).strip().title()
    return display_title(title) or slug


class GogRevived(Plugin):
    id = "gogrev"
    name = "GoG Revived"
    base_url = "https://gog-rev.com"
    description = "DRM-free GoG-style PC releases with direct mirror pages."
    version = "1.0"
    platforms = ("PC",)
    color = "#a78bfa"

    def search(self, ctx, query, platform=None, page=1):
        urls = sitemap_search(
            ctx,
            f"{self.base_url}/sitemap-0.xml",
            "gogrev_games",
            query,
            per_page=24,
            page=page,
            include=r"gog-rev\.com/games/[^/]+/?$",
            ttl_hours=24,
        )
        return [
            SearchResult(plugin_id=self.id, title=_title_from_url(url), url=url, platform="PC")
            for url in urls
        ]

    def details(self, ctx, result):
        page = Page(ctx.http.get(result.url).text, result.url)
        links = extract_links(page.dom, result.url)
        notes = []
        if not links:
            links.append(DownloadLink(
                url=result.url,
                label="Download page (GoG Revived)",
                host="GoG Revived",
                kind="page",
            ))
            notes.append("Mirror links are sealed; press Browse and use Browser scan.")
        return GameDetails(
            title=_title_from_url(result.url),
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


PLUGIN = GogRevived()
