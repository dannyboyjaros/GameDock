"""Shared base class for the many WordPress-based game sites.

Most direct-download sites in the r/Piracy list run WordPress and expose a
public REST search.  Subclass :class:`WordPressGamePlugin`, set the metadata and
you get search, pagination and details extraction for free.
"""

from __future__ import annotations

import re

from .sdk import (
    GameDetails,
    Page,
    Plugin,
    SearchResult,
    clean_html,
    dedupe_links,
    extract_links,
    find_largest_size,
    find_passwords,
    find_size,
)

_DISPLAY_SUFFIX = re.compile(
    r"\s*(?:[-–—|:]\s*)?(?:free|direct)\s+download\b.*$", re.I
)
_DISPLAY_FREE = re.compile(r"\s+(?:free|direct)(?:\s*\([^)]*\))?\s*$", re.I)


def display_title(title: str) -> str:
    """Trim marketing suffixes such as "Free Download (v1.2)"."""
    original = clean_html(title)
    cleaned = _DISPLAY_SUFFIX.sub("", original)
    cleaned = _DISPLAY_FREE.sub("", cleaned).strip(" -–—|:")
    if not cleaned:
        return original
    return cleaned


class WordPressGamePlugin(Plugin):
    """Default implementation for a WordPress post-based download site."""

    platform = "PC"
    per_page = 24

    def search(self, ctx, query, platform=None, page=1):
        from .sdk import wp_posts, wp_recent

        page = max(1, int(page or 1))
        query = (query or "").strip()
        if query:
            posts = wp_posts(ctx, self.base_url, query, per_page=self.per_page, page=page)
        else:
            posts = wp_recent(ctx, self.base_url, per_page=self.per_page, page=page)
        results: list[SearchResult] = []
        seen: set[str] = set()
        for post in posts:
            title = clean_html((post.get("title") or {}).get("rendered", ""))
            href = post.get("link") or ""
            if not title or not href or href in seen:
                continue
            seen.add(href)
            results.append(SearchResult(
                plugin_id=self.id,
                title=display_title(title),
                url=href,
                cover=post.get("jetpack_featured_media_url"),
                platform=self.platform,
                size=find_size(title),
            ))
        return results

    def details(self, ctx, result):
        response = ctx.http.get(result.url)
        page = Page(response.text, response.url)
        links = dedupe_links(extract_links(page.dom, result.url))
        notes: list[str] = []
        if not links:
            notes.append("No public mirrors found on this page - use Browser scan.")
        return GameDetails(
            title=display_title(result.title or page.title),
            source_url=result.url,
            plugin_id=self.id,
            cover=page.cover or result.cover,
            description=page.meta("og:description") or "",
            platform=result.platform or self.platform,
            size=find_largest_size(page.text) or result.size,
            links=links,
            passwords=find_passwords(page.text),
            notes=" ".join(notes),
        )
