"""GLOAD - German scene release board (PC, PlayStation, Xbox, Switch).

Downloads are collected in FileCrypt containers.  The site is WordPress and
the archive pages are plain HTML, so search works without a browser.
"""

from __future__ import annotations

import re
from urllib.parse import quote_plus

from gamedock.sdk import (
    GameDetails,
    Page,
    Plugin,
    SearchResult,
    clean_text,
    extract_links,
    find_passwords,
    find_size,
    guess_platform,
)

_PLATFORM_CLASSES = {
    "category-pc": "PC",
    "category-playstation-5": "PS5",
    "category-playstation-4": "PS4",
    "category-playstation-3": "PS3",
    "category-playstation-2": "PS2",
    "category-playstation-portable": "PSP",
    "category-xbox360": "Xbox",
    "category-xbox-one": "Xbox",
    "category-nintendo-switch": "Switch",
    "category-nintendo-switch-2": "Switch",
    "category-nintendo-wii": "Wii",
}


def _platform_from_classes(classes: str) -> str | None:
    for css_class, platform in _PLATFORM_CLASSES.items():
        if css_class in classes:
            return platform
    return None


class Gload(Plugin):
    id = "gload"
    name = "GLOAD"
    base_url = "https://gload.to"
    description = "German scene board with FileCrypt containers for PC, PS4/PS5, Xbox and Switch."
    version = "1.0"
    platforms = ("PC", "PS4", "PS3", "Xbox", "Switch")
    color = "#f59e0b"

    def search(self, ctx, query, platform=None, page=1):
        page = max(1, int(page or 1))
        query = (query or "").strip()
        if query:
            base = f"?s={quote_plus(query)}"
        else:
            base = ""
        url = f"{self.base_url}/" + (f"page/{page}/" if page > 1 else "") + base
        response = ctx.http.get(url)
        if page > 1 and response.status in (400, 404):
            return []
        return self._parse_cards(Page(response.text, response.url), platform)

    def _parse_cards(self, page: Page, platform: str | None = None) -> list[SearchResult]:
        results: list[SearchResult] = []
        seen: set[str] = set()
        for article in page.dom.select("article.game-archive-card"):
            anchor = article.find("a[href]")
            if not anchor:
                continue
            href = anchor.get("href") or ""
            if not href or href in seen:
                continue
            seen.add(href)
            classes = article.get("class") or ""
            title_node = article.find("h2.card-title") or article.find(".card-title")
            title = clean_text(title_node.text if title_node else anchor.get("aria-label", ""))
            title = re.sub(r"^Zum Spiel:\s*", "", title, flags=re.I)
            if not title:
                title = href.rstrip("/").rsplit("/", 1)[-1].replace("-", " ").title()
            image = article.find("img")
            cover = None
            if image:
                cover = image.get("data-src") or image.get("src")
            if not cover:
                style = anchor.get("style") or ""
                match = re.search(r"url\((https?://[^)]+)\)", style)
                cover = match.group(1) if match else None
            date_node = article.find(".card-date")
            results.append(SearchResult(
                plugin_id=self.id,
                title=title,
                url=href,
                cover=cover,
                platform=platform or _platform_from_classes(classes) or guess_platform(title, href),
                extra={"date": clean_text(date_node.text) if date_node else ""},
            ))
        return results

    def details(self, ctx, result):
        response = ctx.http.get(result.url)
        page = Page(response.text, response.url)
        links = extract_links(page.dom, result.url)
        passwords = find_passwords(page.text)
        notes: list[str] = []
        if any(link.kind in ("container", "crypt") for link in links):
            notes.append("FileCrypt containers open on the host overview; JDownloader can import them.")
        if not links:
            notes.append("No FileCrypt container found - use Browser scan or open the page.")
        return GameDetails(
            title=result.title or page.title,
            source_url=result.url,
            plugin_id=self.id,
            cover=page.cover or result.cover,
            description=page.meta("og:description") or "",
            platform=result.platform or _platform_from_classes("") or guess_platform(page.title),
            size=find_size(page.text) or result.size,
            links=links,
            passwords=passwords,
            notes=" ".join(dict.fromkeys(notes)),
        )


PLUGIN = Gload()
