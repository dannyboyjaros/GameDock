"""itch.io - indie games."""

from __future__ import annotations

from urllib.parse import quote_plus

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
)


class Itch(Plugin):
    id = "itch"
    name = "itch.io"
    base_url = "https://itch.io"
    description = "Indie games, prototypes and game assets from itch.io."
    version = "1.0"
    platforms = ("PC",)
    color = "#fa5c5c"

    def search(self, ctx, query, platform=None, page=1):
        page = max(1, int(page or 1))
        query = (query or "").strip()
        if query:
            url = f"{self.base_url}/search?q={quote_plus(query)}&page={page}"
        else:
            url = f"{self.base_url}/games?page={page}"
        response = ctx.http.get(url)
        page_obj = Page(response.text, response.url)
        results = []
        seen = set()
        for cell in page_obj.dom.select("div.game_cell"):
            title_link = cell.find("a.title.game_link") or cell.find("a.game_link")
            if not title_link:
                continue
            href = title_link.get("href") or ""
            title = clean_html(title_link.text)
            if not href or not title or href in seen:
                continue
            seen.add(href)
            image = cell.find("img")
            cover = None
            if image:
                cover = image.get("data-lazy_src") or image.get("src")
            results.append(SearchResult(
                plugin_id=self.id,
                title=title,
                url=href,
                cover=cover,
                platform="PC",
            ))
            if len(results) >= 24:
                break
        return results

    def details(self, ctx, result):
        page = Page(ctx.http.get(result.url).text, result.url)
        links = extract_links(page.dom, result.url)
        if not links:
            links.append(DownloadLink(
                url=result.url,
                label="Game page (itch.io)",
                host="itch.io",
                kind="page",
            ))
        return GameDetails(
            title=result.title,
            source_url=result.url,
            plugin_id=self.id,
            cover=result.cover or page.cover,
            description=page.meta("og:description") or "",
            platform="PC",
            size=find_size(page.text) or result.size,
            links=links,
            passwords=find_passwords(page.text),
            notes="" if len(links) > 1 else "Free itch.io downloads may need a click in the embedded browser.",
        )


PLUGIN = Itch()
