"""Kryoto - pre-installed PC games with API-backed mirrors."""

from __future__ import annotations

import json
import re
from urllib.parse import unquote, urljoin, urlparse

from gamedock.sdk import (
    DownloadLink,
    GameDetails,
    Page,
    Plugin,
    SearchResult,
    extract_links,
    find_passwords,
    find_size,
    sitemap_search,
)
from gamedock.wp_plugin import display_title


def _title_from_url(url: str) -> str:
    slug = unquote(urlparse(url).path.rstrip("/").rsplit("/", 1)[-1])
    return display_title(re.sub(r"[-_]+", " ", slug).strip().title()) or slug


def _links_json(html: str) -> list[dict]:
    html = (html or "").replace('\\"', '"')
    marker = '"links":'
    start = html.find(marker)
    while start >= 0:
        index = start + len(marker)
        while index < len(html) and html[index].isspace():
            index += 1
        if index < len(html) and html[index] == "[":
            depth = 0
            for pos in range(index, len(html)):
                char = html[pos]
                if char == "[":
                    depth += 1
                elif char == "]":
                    depth -= 1
                    if depth == 0:
                        try:
                            data = json.loads(html[index:pos + 1])
                        except Exception:
                            data = None
                        if isinstance(data, list):
                            return data
                        break
        start = html.find(marker, start + 1)
    return []


class Kryoto(Plugin):
    id = "kryoto"
    name = "Kryoto"
    base_url = "https://kryo.to"
    description = "Pre-installed PC games; API-backed Kryo, VikingFile and Mocha mirrors."
    version = "1.0"
    platforms = ("PC",)
    color = "#a855f7"

    def search(self, ctx, query, platform=None, page=1):
        urls = sitemap_search(
            ctx,
            f"{self.base_url}/sitemap.xml",
            "kryoto_games",
            query,
            per_page=24,
            page=page,
            include=r"kryo\.to/game/[^/]+/?$",
            ttl_hours=24,
        )
        return [
            SearchResult(plugin_id=self.id, title=_title_from_url(url), url=url, platform="PC")
            for url in urls
        ]

    def details(self, ctx, result):
        page = Page(ctx.http.get(result.url).text, result.url)
        links = extract_links(page.dom, result.url)
        for item in _links_json(page.html):
            if not isinstance(item, dict) or not item.get("url"):
                continue
            url = urljoin(self.base_url, str(item["url"]))
            host = str(item.get("host") or "")
            label = str(item.get("name") or item.get("label") or host or "Mirror")
            if any(link.url == url for link in links):
                continue
            links.append(DownloadLink(
                url=url,
                label=label,
                host=host or None,
                kind="direct",
            ))
        notes = []
        if not links:
            links.append(DownloadLink(
                url=result.url,
                label="Download page (Kryoto)",
                host="Kryoto",
                kind="page",
            ))
            notes.append("No API mirror was found; use Browse and Browser scan.")
        return GameDetails(
            title=_title_from_url(result.url),
            source_url=result.url,
            plugin_id=self.id,
            cover=page.cover,
            description=page.meta("og:description") or "",
            platform="PC",
            size=find_size(page.text) or result.size,
            links=links,
            passwords=find_passwords(page.text),
            notes=" ".join(notes),
        )


PLUGIN = Kryoto()
