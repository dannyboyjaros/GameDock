"""Romslab - Nintendo Switch NSP/XCI downloads."""

from __future__ import annotations

from gamedock.sdk import (
    GameDetails,
    Page,
    Plugin,
    SearchResult,
    clean_html,
    extract_links,
    find_passwords,
    find_size,
    guess_platform,
    wp_posts,
    wp_recent,
)

_SKIP = ("games-index", "game-updates", "retro-games", "emulators", "tutorials",
         "request", "contact", "dmca", "about")


class Romslab(Plugin):
    id = "romslab"
    name = "Romslab"
    base_url = "https://romslab.com"
    description = "Nintendo Switch NSP/XCI games with direct DataNodes and FileKeeper mirrors."
    version = "1.0"
    platforms = ("Switch",)
    color = "#a855f7"

    def search(self, ctx, query, platform=None, page=1):
        posts = wp_posts(ctx, self.base_url, query, page=page) if query.strip() else wp_recent(ctx, self.base_url, page=page)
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
                platform=guess_platform(title) or "Switch",
                size=find_size(title),
            ))
        return results

    def details(self, ctx, result):
        response = ctx.http.get(result.url)
        page = Page(response.text, response.url)
        links = extract_links(page.dom, result.url)

        notes = []
        if not links:
            notes.append("No direct links found - the download may be on an intermediate page.")
        notes.append("Switch ROMs are usually archives; check the page for an update or DLC.")

        return GameDetails(
            title=result.title,
            source_url=result.url,
            plugin_id=self.id,
            cover=page.cover or result.cover,
            description=page.meta("og:description") or "",
            platform="Switch",
            size=find_size(page.text) or result.size,
            links=links,
            passwords=find_passwords(page.text),
            notes=" ".join(notes),
        )


PLUGIN = Romslab()
