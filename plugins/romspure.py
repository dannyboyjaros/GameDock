"""RomsPure - Nintendo/Sony ROMs and ROM hacks.

RomsPure generates the final file link after a short countdown, so the plugin
returns version pages and lets the browser scan resolve them.
"""

from __future__ import annotations

import re
from urllib.parse import quote_plus

from gamedock.firmware import enrich_links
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
)

_CONSOLE_PLATFORM = {
    "sony-playstation-5": "PS5",
    "sony-playstation-4": "PS4",
    "sony-playstation-3": "PS3",
    "sony-playstation-2": "PS2",
    "sony-playstation": "Retro",
    "sony-playstation-portable": "PSP",
    "nintendo-switch": "Switch",
    "nintendo-switch-2": "Switch",
    "nintendo-wii-u": "Wii",
    "nintendo-wii": "Wii",
    "nintendo-gamecube": "Retro",
    "nintendo-64": "Retro",
    "nintendo-ds": "Retro",
    "nintendo-3ds": "Retro",
    "nintendo-nes": "Retro",
    "nintendo-snes": "Retro",
    "nintendo-game-boy": "Retro",
    "nintendo-game-boy-color": "Retro",
    "nintendo-game-boy-advance": "Retro",
    "nintendo-gamecube": "Retro",
    "gameboy": "Retro",
    "gameboy-color": "Retro",
    "gameboy-advance": "Retro",
    "sega-genesis": "Retro",
    "sega-master-system": "Retro",
    "sega-saturn": "Retro",
    "sega-dreamcast": "Retro",
    "mame": "Retro",
    "arcade": "Retro",
}

_GAME_RE = re.compile(r"/(?:roms|hacks)/([^/]+)/([^/]+)/?$", re.I)
_DOWNLOAD_RE = re.compile(r"/download/[^/]+-\d+(?:/\d+)?/?$", re.I)


def _platform_from_url(url: str) -> str | None:
    match = re.search(r"/(?:roms|hacks)/([^/]+)/", url, re.I)
    return _CONSOLE_PLATFORM.get(match.group(1).lower()) if match else None


class RomsPure(Plugin):
    id = "romspure"
    name = "RomsPure"
    base_url = "https://romspure.cc"
    description = "Nintendo, PlayStation and Sega ROMs plus ROM hacks. Final links are generated after a countdown."
    version = "1.0"
    platforms = ("PS5", "PS4", "PS3", "PS2", "PSP", "Switch", "Wii", "Retro")
    color = "#fbbf24"

    # ------------------------------------------------------------------ search
    def search(self, ctx, query, platform=None, page=1):
        if query.strip():
            url = f"{self.base_url}/page/{page}/?s={quote_plus(query)}" if page > 1 else f"{self.base_url}/?s={quote_plus(query)}"
        else:
            url = f"{self.base_url}/" if page == 1 else f"{self.base_url}/page/{page}/"
        response = ctx.http.get(url)
        if page > 1 and not response.ok:
            return []
        return self._parse_cards(Page(response.text, response.url))

    def _parse_cards(self, page: Page) -> list[SearchResult]:
        roms: list[SearchResult] = []
        hacks: list[SearchResult] = []
        seen: set[str] = set()
        for card in page.dom.select("article.rom-item"):
            anchor = card.find('a[href*="/roms/"]') or card.find('a[href*="/hacks/"]')
            if not anchor:
                continue
            href = anchor.get("href") or ""
            if not _GAME_RE.search(href) or href in seen:
                continue
            seen.add(href)
            heading = card.find("h2") or card.find("h3") or anchor
            title = clean_html(heading.text) if heading else ""
            if not title:
                continue
            image = card.find("img")
            cover = None
            if image:
                cover = image.get("data-src") or image.get("src")
            result = SearchResult(
                plugin_id=self.id,
                title=title,
                url=href,
                cover=cover,
                platform=_platform_from_url(href),
                size=find_size(card.text),
                tags=["Hack"] if "/hacks/" in href else [],
            )
            (hacks if "/hacks/" in href else roms).append(result)
        return roms + hacks

    # ----------------------------------------------------------------- details
    def details(self, ctx, result):
        response = ctx.http.get(result.url)
        page = Page(response.text, response.url)

        links: list[DownloadLink] = dedupe_links(extract_links(page.dom, result.url))
        extra_text = page.text + " " + result.title
        download_pages: list[str] = []
        for anchor in page.dom.select('a[href*="/download/"]'):
            href = anchor.get("href") or ""
            if _DOWNLOAD_RE.search(href) and href not in download_pages:
                download_pages.append(href)

        if download_pages:
            try:
                download_page = Page(ctx.http.get(download_pages[0], referer=result.url).text, download_pages[0])
                extra_text += " " + download_page.text
            except Exception:
                download_page = None
            if download_page is not None:
                versions = []
                for anchor in download_page.dom.select('a[href*="/download/"]'):
                    href = anchor.get("href") or ""
                    if re.search(r"/download/.+/\d+/?$", href) and href not in versions:
                        versions.append(href)
                        links.append(DownloadLink(
                            url=href,
                            label=anchor.text or "Version",
                            host="RomsPure",
                            size=find_size(anchor.text),
                            kind="page",
                        ))
                if not versions:
                    links.append(DownloadLink(
                        url=download_pages[0],
                        label="Download page",
                        host="RomsPure",
                        kind="page",
                    ))

        links = dedupe_links(links)
        platform = result.platform or _platform_from_url(result.url)
        size = next((link.size for link in links if link.size), None) or find_size(page.text) or result.size
        notes = []
        firmware_note = enrich_links(links, extra_text, platform)
        if firmware_note:
            notes.append(firmware_note)
        if any(link.kind == "page" for link in links):
            notes.append("RomsPure generates the final file link after a short countdown - use Browser scan.")
        if not links:
            notes.append("No download page found on this entry.")
        if result.tags and "Hack" in result.tags:
            notes.append("This is a ROM hack, not the original game.")

        return GameDetails(
            title=result.title,
            source_url=result.url,
            plugin_id=self.id,
            cover=page.cover or result.cover,
            description=page.meta("og:description") or "",
            platform=platform,
            size=size,
            links=links,
            passwords=find_passwords(page.text),
            notes=" ".join(notes),
        )


PLUGIN = RomsPure()
