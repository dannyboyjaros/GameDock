"""ROMSFUN - retro and modern console ROMs (NES, SNES, N64, PS1/PS2, PSP, Switch...)."""

from __future__ import annotations

import re
from urllib.parse import quote_plus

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
    link_matches_title,
)

_CONSOLE_PLATFORM = {
    "playstation-5": "PS5",
    "playstation-4": "PS4",
    "playstation-3": "PS3",
    "playstation-2": "PS2",
    "playstation": "Retro",
    "playstation-portable": "PSP",
    "psp": "PSP",
    "nintendo-switch": "Switch",
    "nintendo-switch-2": "Switch",
    "windows": "PC",
    "pc": "PC",
    "nintendo-64": "Retro",
    "nes": "Retro",
    "snes": "Retro",
    "game-boy": "Retro",
    "game-boy-color": "Retro",
    "game-boy-advance": "Retro",
    "nintendo-ds": "Retro",
    "nintendo-3ds": "Retro",
    "gamecube": "Retro",
    "wii": "Wii",
    "wii-u": "Wii",
    "xbox": "Xbox",
    "xbox-360": "Xbox",
    "sega-genesis": "Retro",
    "sega-master-system": "Retro",
    "dreamcast": "Retro",
    "arcade": "Retro",
}

_GAME_RE = re.compile(r"/roms/([a-z0-9-]+)/([a-z0-9][a-z0-9._-]+?)(?:\.html)?$", re.I)
_DOWNLOAD_RE = re.compile(r"/download/[^/]+?-\d+(?:/\d+)?$", re.I)


def _platform_from_url(url: str) -> str | None:
    match = re.search(r"/roms/([a-z0-9-]+)/", url, re.I)
    if match:
        return _CONSOLE_PLATFORM.get(match.group(1).lower())
    return None


class Romsfun(Plugin):
    id = "romsfun"
    name = "ROMSFUN"
    base_url = "https://romsfun.com"
    description = "Retro and modern ROMs: NES, SNES, N64, GBA, PS1/PS2, PSP, Switch, Xbox."
    version = "1.0"
    platforms = ("Switch", "PSP", "Retro", "Wii", "Xbox")
    color = "#22c55e"

    # ------------------------------------------------------------------ search
    def search(self, ctx, query, platform=None, page=1):
        page = max(1, int(page or 1))
        if query.strip():
            base = f"{self.base_url}/?s={quote_plus(query)}"
            url = base if page == 1 else f"{self.base_url}/page/{page}/?s={quote_plus(query)}"
        else:
            url = f"{self.base_url}/" if page == 1 else f"{self.base_url}/page/{page}/"
        response = ctx.http.get(url)
        if page > 1 and response.status in (400, 404):
            return []
        return self._parse_cards(Page(response.text, response.url))

    def _parse_cards(self, page: Page) -> list[SearchResult]:
        results: list[SearchResult] = []
        seen: set[str] = set()
        for anchor in page.dom.select('a[href*="/roms/"]'):
            href = anchor.get("href") or ""
            if not _GAME_RE.search(href):
                continue
            if href in seen:
                continue
            seen.add(href)

            container = anchor.closest(".rf-li") or anchor.closest("article") or anchor.parent
            title = ""
            if container:
                title_node = container.find("h3 a") or container.find("h2 a") or anchor
                title = title_node.text.strip()
            if not title:
                slug = _GAME_RE.search(href)
                title = slug.group(2).replace("-", " ").title() if slug else href
            image = container.find("img") if container else None
            cover = None
            if image:
                cover = image.get("data-src") or image.get("src")
                if cover and cover.startswith("data:"):
                    cover = None

            results.append(SearchResult(
                plugin_id=self.id,
                title=clean_html(title),
                url=href,
                cover=cover,
                platform=_platform_from_url(href),
            ))
        return results

    # ----------------------------------------------------------------- details
    def details(self, ctx, result):
        response = ctx.http.get(result.url)
        page = Page(response.text, response.url)

        links: list[DownloadLink] = extract_links(page.dom, result.url)
        notes: list[str] = []

        queue: list[str] = []
        for anchor in page.dom.select('a[href*="/download/"]'):
            href = anchor.get("href") or ""
            if _DOWNLOAD_RE.search(href) and href not in queue:
                queue.append(href)

        visited: set[str] = set()
        while queue and len(visited) < 5:
            target = queue.pop(0)
            if target in visited:
                continue
            visited.add(target)
            try:
                step = Page(ctx.http.get(target, referer=result.url).text, target)
            except Exception as exc:
                notes.append(f"Download step failed ({exc.__class__.__name__}).")
                continue
            links.extend(extract_links(step.dom, target))
            for anchor in step.dom.select('a[href*="/download/"]'):
                href = anchor.get("href") or ""
                if (_DOWNLOAD_RE.search(href) and href not in visited
                        and href not in queue and href.rstrip("/") != target.rstrip("/")):
                    queue.append(href)

        links = dedupe_links(links)
        match_title = result.title
        if match_title.lower().startswith("http") or "://" in match_title:
            match_title = page.title
        filtered = [link for link in links if link_matches_title(link, match_title)]
        ignored = len(links) - len(filtered)
        if filtered:
            links = filtered
        elif len(links) > 1:
            # The page lists several games and none look like this one.
            links = []
            ignored = 0
        for link in links:
            if not link.size and link.label:
                link.size = find_size(link.label)
        if ignored:
            notes.append(f"{ignored} unrelated link(s) from other games were ignored.")
        if not links and "sign in" in page.text.lower():
            notes.append("This page may require a ROMSFUN account - sign in with the browser scan.")
        if not links:
            notes.append("No direct file found - try the browser scan.")

        page_size = next((link.size for link in links if link.size), None) or find_size(page.text)

        passwords = find_passwords(page.text)
        if not passwords and "romsfun.com" in page.text.lower():
            passwords = ["romsfun.com"]

        return GameDetails(
            title=result.title,
            source_url=result.url,
            plugin_id=self.id,
            cover=page.cover or result.cover,
            description=page.meta("og:description") or "",
            platform=result.platform or _platform_from_url(result.url),
            size=page_size or result.size,
            links=links,
            passwords=passwords,
            notes=" ".join(dict.fromkeys(notes)),
        )


PLUGIN = Romsfun()
