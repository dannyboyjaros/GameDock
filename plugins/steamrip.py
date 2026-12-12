"""SteamRIP - pre-installed Steam games with direct mirrors."""

from __future__ import annotations

import re

from gamedock.sdk import (
    GameDetails,
    Page,
    Plugin,
    SearchResult,
    clean_html,
    dedupe_links,
    extract_links,
    find_passwords,
    find_size,
    wp_recent,
    wp_search,
)

_SKIP = ("dmca", "contact", "request", "how-to", "privacy", "about", "faq")


class SteamRIP(Plugin):
    id = "steamrip"
    name = "SteamRIP"
    base_url = "https://steamrip.com"
    description = "Pre-installed Steam games with GoFile, 1fichier, FileDitch and Buzzheavier mirrors."
    version = "1.0"
    platforms = ("PC",)
    color = "#0ea5e9"

    def search(self, ctx, query, platform=None, page=1):
        if query.strip():
            items = wp_search(ctx, self.base_url, query, page=page)
            results = []
            for item in items:
                href = item.get("url", "")
                title = clean_html(item.get("title", ""))
                if not title or not href or any(part in href for part in _SKIP):
                    continue
                results.append(SearchResult(
                    plugin_id=self.id,
                    title=title,
                    url=href,
                    platform="PC",
                    size=find_size(title),
                ))
            return results

        posts = wp_recent(ctx, self.base_url, page=page)
        results = []
        for post in posts:
            href = post.get("link", "")
            if any(part in href for part in _SKIP):
                continue
            title = clean_html(post.get("title", {}).get("rendered", ""))
            results.append(SearchResult(
                plugin_id=self.id,
                title=title,
                url=href,
                cover=post.get("jetpack_featured_media_url"),
                platform="PC",
                size=find_size(title),
            ))
        return results

    def details(self, ctx, result):
        response = ctx.http.get(result.url)
        page = Page(response.text, response.url)
        links = dedupe_links([
            link for link in extract_links(page.dom, result.url)
            if not re.search(r"(guide|faq|how-to|contact|request)", link.url, re.I)
        ])
        passwords = find_passwords(page.text)
        size = find_size(page.text) or result.size

        notes = []
        if any(link.kind == "page" for link in links):
            notes.append("Some mirrors need the browser scan.")
        if not passwords and links:
            notes.append("No archive password is required.")

        return GameDetails(
            title=result.title,
            source_url=result.url,
            plugin_id=self.id,
            cover=page.cover or result.cover,
            description=page.meta("og:description") or "",
            platform="PC",
            size=size,
            links=links,
            passwords=passwords,
            notes=" ".join(notes),
        )


PLUGIN = SteamRIP()
