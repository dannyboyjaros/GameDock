"""ApunKaGames - PC repacks with an AKGLinks download page."""

from __future__ import annotations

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
    wp_posts,
    wp_recent,
)


class ApunKaGames(Plugin):
    id = "apunkagames"
    name = "ApunKaGames"
    base_url = "https://www.aapunkagames.com"
    description = "Popular PC repacks. Downloads go through the AKGLinks page."
    version = "1.0"
    platforms = ("PC",)
    color = "#f472b6"

    def search(self, ctx, query, platform=None, page=1):
        posts = wp_posts(ctx, self.base_url, query, page=page) if query.strip() else wp_recent(ctx, self.base_url, page=page)
        results = []
        for post in posts:
            title = clean_html(post.get("title", {}).get("rendered", ""))
            href = post.get("link", "")
            if "winrar" in title.lower() or "how to download" in title.lower():
                continue
            if "/buy-game/" in href:
                continue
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
        links = extract_links(page.dom, result.url)
        # Ensure the AKGLinks page is present even if extract_links skipped it.
        for anchor in page.dom.select('a[href*="akglinks.com"]'):
            href = anchor.get("href")
            if href and not any(link.url == href for link in links):
                links.append(DownloadLink(
                    url=href,
                    label="Download page (AKGLinks)",
                    host="AKGLinks",
                    kind="shortener",
                ))

        passwords = find_passwords(page.text)
        if not passwords and "apunkagames" in page.text.lower():
            passwords = ["apunkagames"]
        size = find_size(page.text) or result.size

        notes = []
        if any(link.kind == "shortener" for link in links):
            notes.append("The download button opens AKGLinks; use Browser scan or open the page.")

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


PLUGIN = ApunKaGames()
