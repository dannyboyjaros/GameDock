"""Gamdie - indie and PC games.

Gamdie's WordPress search ignores the query for some requests, so the plugin
searches the public post sitemaps (cached) and uses the REST API for latest.
"""

from __future__ import annotations

import re
from urllib.parse import unquote, urlparse

from gamedock.sdk import SearchResult, sitemap_search
from gamedock.wp_plugin import WordPressGamePlugin, display_title

_SITEMAPS = [
    "https://gamdie.com/post-sitemap.xml",
    "https://gamdie.com/post-sitemap2.xml",
    "https://gamdie.com/post-sitemap3.xml",
]


def _title_from_url(url: str) -> str:
    slug = unquote(urlparse(url).path.rstrip("/").rsplit("/", 1)[-1])
    title = re.sub(r"\s+", " ", slug.replace("-", " ")).strip().title()
    return display_title(title) or url


class Gamdie(WordPressGamePlugin):
    id = "gamdie"
    name = "Gamdie"
    base_url = "https://gamdie.com"
    description = "Indie and PC games; Buzzheavier and direct mirrors."
    version = "1.0"
    platforms = ("PC",)
    color = "#84cc16"

    def search(self, ctx, query, platform=None, page=1):
        query = (query or "").strip()
        if not query:
            return super().search(ctx, query, platform, page)
        urls = sitemap_search(
            ctx,
            _SITEMAPS,
            "gamdie_posts",
            query,
            per_page=24,
            page=page,
            include=r"gamdie\.com/[^/]+/?$",
            ttl_hours=24,
        )
        return [
            SearchResult(
                plugin_id=self.id,
                title=_title_from_url(url),
                url=url,
                platform="PC",
            )
            for url in urls
        ]


PLUGIN = Gamdie()
