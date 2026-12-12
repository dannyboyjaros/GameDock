"""RexaGames - pre-installed PC games."""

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
    return display_title(re.sub(r"[-_]+", " ", slug).strip().title()) or slug


class RexaGames(Plugin):
    id = "rexagames"
    name = "RexaGames"
    base_url = "https://rexagames.com"
    description = "Pre-installed PC games with versioned builds."
    version = "1.0"
    platforms = ("PC",)
    color = "#38bdf8"

    def search(self, ctx, query, platform=None, page=1):
        urls = sitemap_search(
            ctx,
            f"{self.base_url}/sitemap-games-1.xml",
            "rexa_games",
            query,
            per_page=24,
            page=page,
            include=r"rexagames\.com/[a-z0-9][a-z0-9-]*/?$",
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
                label="Download page (RexaGames)",
                host="RexaGames",
                kind="page",
            ))
            notes.append("RexaGames opens its download panel through Livewire; use Browse and Browser scan.")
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


PLUGIN = RexaGames()
