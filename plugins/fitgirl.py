"""FitGirl Repacks - very popular PC repacks (FileCrypt + direct mirrors)."""

from __future__ import annotations

import re

from gamedock.sdk import (
    DownloadLink,
    GameDetails,
    Page,
    Plugin,
    SearchResult,
    clean_html,
    dedupe_links,
    extract_links,
    find_passwords,
    find_size,
    wp_posts,
    wp_recent,
)

_SKIP_SLUGS = ("upcoming-repacks", "updates-digest", "all-my-repacks", "popular-repacks",
               "pop-repacks", "faq", "donate", "contact", "about", "support-me")


class FitGirl(Plugin):
    id = "fitgirl"
    name = "FitGirl Repacks"
    base_url = "https://fitgirl-repacks.site"
    description = "Highly compressed PC repacks. Direct mirrors and FileCrypt containers."
    version = "1.0"
    platforms = ("PC",)
    color = "#22c55e"

    def search(self, ctx, query, platform=None, page=1):
        posts = wp_posts(ctx, self.base_url, query, page=page) if query.strip() else wp_recent(ctx, self.base_url, page=page)
        results = []
        for post in posts:
            link = post.get("link", "")
            if any(slug in link for slug in _SKIP_SLUGS):
                continue
            results.append(SearchResult(
                plugin_id=self.id,
                title=clean_html(post.get("title", {}).get("rendered", "")),
                url=link,
                cover=post.get("jetpack_featured_media_url"),
                platform="PC",
                size=find_size(clean_html(post.get("title", {}).get("rendered", ""))),
            ))
        return results

    def details(self, ctx, result):
        response = ctx.http.get(result.url)
        page = Page(response.text, response.url)
        text = page.text

        links = extract_links(page.dom, result.url)
        # FitGirl posts also contain plain magnet links.
        for match in re.finditer(r'magnet:\?xt=urn:btih:[^\s"\'<>]+', page.html):
            links.append(DownloadLink(url=match.group(0), label="Magnet", host="Torrent", kind="magnet"))
        links = dedupe_links(links)

        passwords = find_passwords(text)
        size_match = re.search(r"(?:Repack Size|Original Size)\s*:?\s*([\d.,]+\s*[KMGT]B)", text, re.I)
        size = size_match.group(1) if size_match else find_size(text)

        notes = []
        if any(link.kind == "container" for link in links):
            notes.append("Pick your preferred mirror inside the FileCrypt container.")
        if any(link.kind == "magnet" for link in links):
            notes.append("Magnet links need a torrent client (JDownloader can handle them too).")
        if not links:
            notes.append("No links detected - try the browser scan.")

        return GameDetails(
            title=result.title,
            source_url=result.url,
            plugin_id=self.id,
            cover=page.cover or result.cover,
            description=page.meta("og:description") or "",
            platform="PC",
            size=size or result.size,
            links=links,
            passwords=passwords,
            notes=" ".join(notes),
        )


PLUGIN = FitGirl()
