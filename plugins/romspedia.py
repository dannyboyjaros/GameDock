"""Romspedia - retro and modern ROM downloads (NES to Switch, PS1/PS2/PSP)."""

from __future__ import annotations

import re
from urllib.parse import quote, unquote, urljoin, urlparse

from gamedock.sdk import (
    DownloadLink,
    GameDetails,
    Page,
    Plugin,
    SearchResult,
    find_passwords,
    find_size,
)

_PLATFORM = {
    "nintendo-3ds": "Retro",
    "nintendo-ds": "Retro",
    "nintendo-64": "Retro",
    "nintendo-gamecube": "Retro",
    "nintendo-wii": "Wii",
    "nintendo-wii-u": "Wii",
    "nintendo-switch": "Switch",
    "nintendo-switch-2": "Switch",
    "nintendo": "Retro",
    "super-nintendo": "Retro",
    "gameboy": "Retro",
    "gameboy-color": "Retro",
    "gameboy-advance": "Retro",
    "playstation-1": "Retro",
    "playstation-2": "PS2",
    "playstation-portable": "PSP",
    "psp": "PSP",
    "xbox": "Xbox",
    "mame": "Retro",
}

_GAME_RE = re.compile(r"^/roms/([a-z0-9-]+)/([a-z0-9][a-z0-9._-]+)$", re.I)
_FILE_RE = re.compile(r"https://downloads\.romspedia\.com/[^\"'<>\r\n]+")


def _platform_from_url(url: str) -> str | None:
    match = re.search(r"/roms/([a-z0-9-]+)/", url, re.I)
    return _PLATFORM.get(match.group(1).lower()) if match else None


def _title_from_url(url: str) -> str:
    slug = urlparse(url).path.rstrip("/").rsplit("/", 1)[-1]
    return re.sub(r"\s+", " ", unquote(slug).replace("-", " ")).strip().title()


def _quote_url(url: str) -> str:
    parts = urlparse(url)
    path = quote(unquote(parts.path), safe="/()_-.,'")
    return parts._replace(path=path).geturl()


class Romspedia(Plugin):
    id = "romspedia"
    name = "Romspedia"
    base_url = "https://www.romspedia.com"
    description = "ROMs and ISOs for NES, SNES, N64, GBA, NDS, 3DS, GameCube, Wii, PS1/PS2, PSP."
    version = "1.0"
    platforms = ("Retro", "Wii", "PS2", "PSP", "Switch", "Xbox")
    color = "#38bdf8"

    def search(self, ctx, query, platform=None, page=1):
        if int(page or 1) > 1:
            return []
        query = (query or "").strip()
        url = f"{self.base_url}/search/{quote(query)}" if query else f"{self.base_url}/"
        response = ctx.http.get(url)
        page_obj = Page(response.text, response.url)
        results: list[SearchResult] = []
        seen: set[str] = set()
        for anchor in page_obj.dom.select('a[href*="/roms/"]'):
            href = anchor.get("href") or ""
            if not _GAME_RE.match(urlparse(href).path):
                continue
            full = href if href.startswith("http") else f"{self.base_url}{href}"
            if full in seen:
                continue
            seen.add(full)
            image = anchor.find("img")
            results.append(SearchResult(
                plugin_id=self.id,
                title=_title_from_url(full),
                url=full,
                cover=urljoin(self.base_url, image.get("data-src") or image.get("src")) if image and (image.get("data-src") or image.get("src")) else None,
                platform=platform or _platform_from_url(full),
            ))
            if len(results) >= 24:
                break
        return results

    def details(self, ctx, result):
        response = ctx.http.get(result.url)
        page = Page(response.text, response.url)
        platform = result.platform or _platform_from_url(result.url)
        notes: list[str] = []
        links: list[DownloadLink] = []

        download_page = ""
        for anchor in page.dom.select('a[href*="/download"]'):
            href = anchor.get("href") or ""
            if "/download" in href:
                download_page = href if href.startswith("http") else f"{self.base_url}{href}"
                break

        if download_page:
            try:
                step = Page(ctx.http.get(download_page, referer=result.url).text, download_page)
                found = _FILE_RE.findall(step.html)
                if not found:
                    found = _FILE_RE.findall(step.text)
                for raw in dict.fromkeys(found):
                    url = _quote_url(raw.rstrip(".,;)"))
                    name = unquote(urlparse(url).path.rsplit("/", 1)[-1])
                    links.append(DownloadLink(
                        url=url,
                        label=name or "ROM download",
                        host="Romspedia",
                        kind="direct",
                    ))
                if not links:
                    notes.append("The download page did not expose a direct file - open it in the browser.")
            except Exception as exc:
                notes.append(f"Download page failed ({exc.__class__.__name__}).")

        if not links and download_page:
            links.append(DownloadLink(
                url=download_page,
                label="Download page (Romspedia)",
                host="Romspedia",
                kind="page",
            ))
        if not links:
            notes.append("No download page found - open the game page in the browser.")

        return GameDetails(
            title=result.title or page.title,
            source_url=result.url,
            plugin_id=self.id,
            cover=page.cover or result.cover,
            description=page.meta("og:description") or "",
            platform=platform,
            size=find_size(page.text) or result.size,
            links=links,
            passwords=find_passwords(page.text),
            notes=" ".join(dict.fromkeys(notes)),
        )


PLUGIN = Romspedia()
