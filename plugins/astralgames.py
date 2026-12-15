"""AstralGames - pre-installed PC games."""

from __future__ import annotations

import re
from urllib.parse import unquote, urljoin, urlparse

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
    result_matches_query,
)


def _title_from_url(url: str) -> str:
    slug = unquote(urlparse(url).path.rstrip("/").rsplit("/", 1)[-1])
    return re.sub(r"[-_]+", " ", slug).strip().title()


class AstralGames(Plugin):
    id = "astralgames"
    name = "AstralGames"
    base_url = "https://astralgames.net"
    description = "Pre-installed PC games with a browsable catalogue."
    version = "1.0"
    platforms = ("PC",)
    color = "#818cf8"

    def search(self, ctx, query, platform=None, page=1):
        page = max(1, int(page or 1))
        response = ctx.http.get(f"{self.base_url}/all-games?page={page}")
        page_obj = Page(response.text, response.url)
        results = []
        seen = set()
        for anchor in page_obj.dom.select('a[href*="/game/"]'):
            href = anchor.get("href") or ""
            if not re.search(r"/game/[^/]+", href):
                continue
            full = href if href.startswith("http") else f"{self.base_url}{href}"
            if full in seen:
                continue
            seen.add(full)
            image = anchor.find("img")
            title = clean_html(anchor.text) or _title_from_url(full)
            if query.strip() and not result_matches_query(title, full, query):
                continue
            results.append(SearchResult(
                plugin_id=self.id,
                title=title,
                url=full,
                cover=urljoin(self.base_url, image.get("data-src") or image.get("src")) if image and (image.get("data-src") or image.get("src")) else None,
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
                label="Download page (AstralGames)",
                host="AstralGames",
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
            notes="" if len(links) > 1 else "Use Browse and Browser scan for the download panel.",
        )


PLUGIN = AstralGames()
