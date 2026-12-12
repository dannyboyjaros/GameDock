"""DODI Repacks - PC repacks with shortener links (ZOVO)."""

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
    guess_host,
    wp_posts,
    wp_recent,
)


class Dodi(Plugin):
    id = "dodi"
    name = "DODI Repacks"
    base_url = "https://dodi-repacks.site"
    description = "PC repacks by DODI. Some mirrors go through the ZOVO shortener."
    version = "1.0"
    platforms = ("PC",)
    color = "#ef4444"

    def search(self, ctx, query, platform=None, page=1):
        posts = wp_posts(ctx, self.base_url, query, page=page) if query.strip() else wp_recent(ctx, self.base_url, page=page)
        results = []
        for post in posts:
            title = clean_html(post.get("title", {}).get("rendered", ""))
            if "repack" not in title.lower():
                continue
            results.append(SearchResult(
                plugin_id=self.id,
                title=title,
                url=post.get("link", ""),
                cover=post.get("jetpack_featured_media_url"),
                platform="PC",
                size=find_size(title),
                tags=["repack"],
            ))
        return results

    def details(self, ctx, result):
        response = ctx.http.get(result.url)
        page = Page(response.text, response.url)

        links = extract_links(page.dom, result.url)
        # Try to unwrap shorteners server-side. If the site uses JavaScript the
        # link stays a shortener and the browser scan can take over.
        unwrapped: list[DownloadLink] = []
        for link in links:
            if link.kind == "shortener":
                try:
                    final = ctx.http.follow(link.url, max_hops=2)
                except Exception:
                    final = link.url
                host = guess_host(final)
                if host and host.kind != "shortener":
                    unwrapped.append(DownloadLink(
                        url=final,
                        label=host.name,
                        host=host.name,
                        kind=host.kind,
                    ))
                    continue
            unwrapped.append(link)

        notes = []
        if any(link.kind == "shortener" for link in unwrapped):
            notes.append("ZOVO shortener links need a browser scan (the button in the details panel).")
        if not unwrapped:
            notes.append("No links found on the page.")

        size_match = None
        for candidate in (result.size, find_size(page.text)):
            if candidate:
                size_match = candidate
                break

        return GameDetails(
            title=result.title,
            source_url=result.url,
            plugin_id=self.id,
            cover=page.cover or result.cover,
            description=page.meta("og:description") or "",
            platform="PC",
            size=size_match,
            links=unwrapped,
            passwords=find_passwords(page.text),
            notes=" ".join(notes),
        )


PLUGIN = Dodi()
