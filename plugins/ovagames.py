"""Ova Games - PC game repacks with FileCrypt containers."""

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
    wp_posts,
    wp_recent,
)


class OvaGames(Plugin):
    id = "ovagames"
    name = "Ova Games"
    base_url = "https://www.ovagames.com"
    description = "PC game repacks and pre-installed games. Links are FileCrypt containers."
    version = "1.0"
    platforms = ("PC",)
    color = "#f97316"

    # ------------------------------------------------------------------ search
    def search(self, ctx, query, platform=None, page=1):
        posts = wp_posts(ctx, self.base_url, query, page=page) if query.strip() else wp_recent(ctx, self.base_url, page=page)
        return [self._to_result(post) for post in posts if post.get("link")]

    def _to_result(self, post: dict) -> SearchResult:
        title = clean_html(post.get("title", {}).get("rendered", ""))
        excerpt = clean_html(post.get("excerpt", {}).get("rendered", ""))
        return SearchResult(
            plugin_id=self.id,
            title=title,
            url=post["link"],
            cover=post.get("jetpack_featured_media_url"),
            platform="PC",
            size=find_size(title) or find_size(excerpt),
            snippet=excerpt[:220] or None,
        )

    # ----------------------------------------------------------------- details
    def details(self, ctx, result):
        response = ctx.http.get(result.url)
        page = Page(response.text, response.url)
        text = page.text

        links = extract_links(page.dom, result.url)
        passwords = find_passwords(text)
        size = find_size(text) or result.size

        # FileCrypt containers are perfect for JDownloader, but a direct host
        # link is nicer when the post offers one.
        containers = [l for l in links if l.kind == "container"]
        for link in containers:
            link.label = link.label or "FileCrypt container"

        notes = []
        if containers:
            notes.append("FileCrypt containers: JDownloader resolves them and asks for the mirror you want.")
        if passwords:
            notes.append("Archive password detected and auto-applied.")
        if not links:
            notes.append("No links found. Try the browser scan or open the page in a browser.")

        return GameDetails(
            title=result.title,
            source_url=result.url,
            plugin_id=self.id,
            cover=page.cover or result.cover,
            description=page.meta("og:description") or result.snippet or "",
            platform="PC",
            size=size,
            links=links,
            passwords=passwords,
            notes=" ".join(notes),
        )


PLUGIN = OvaGames()
