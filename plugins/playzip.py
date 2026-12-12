"""PlayZip - PC pre-installed games with a signed direct-download API.

PlayZip's public pages live on playzip.com / playzip.net / playzip.to.  The
download button calls a small JSON API with a SHA-256 token; this plugin
reproduces that call, so JDownloader receives the final CDN link directly.

The API allows one download every two minutes per IP.  When it answers 429 the
plugin keeps the previous link only if it belongs to the same game and explains
the limit in the notes.
"""

from __future__ import annotations

import hashlib
import re
import time
from urllib.parse import quote_plus, unquote, urlparse

from gamedock.sdk import (
    DownloadLink,
    GameDetails,
    Page,
    Plugin,
    SearchResult,
    clean_html,
    find_passwords,
    find_size,
    guess_host,
)

_SECRET = "f6i6@m29r3fwi^yqd"
_COOKIE = "key=NBQEah#h@6qHr7T!k; site_auth=1; language=english"
_GAME_RE = re.compile(r"/game/(\d+)", re.I)


def _game_id(url: str) -> str | None:
    match = _GAME_RE.search(urlparse(url).path)
    return match.group(1) if match else None


def _clean_title(text: str) -> str:
    text = clean_html(text or "")
    text = re.sub(r"\s*[-–—|:]\s*free download\s*$", "", text, flags=re.I)
    text = re.sub(r"\s+free download\s*$", "", text, flags=re.I)
    return text.strip()


class PlayZip(Plugin):
    id = "playzip"
    name = "PlayZip"
    base_url = "https://playzip.net"
    homepage = "https://playzip.com"
    description = "PC pre-installed games. Direct CDN downloads via PlayZip's signed API."
    version = "1.0"
    platforms = ("PC",)
    color = "#f97316"

    def search(self, ctx, query, platform=None, page=1):
        page = max(1, int(page or 1))
        query = (query or "").strip()
        params = []
        if query:
            params.append(f"keywords={quote_plus(query)}")
        if page > 1:
            params.append(f"page={page}")
        url = f"{self.base_url}/" + (f"?{'&'.join(params)}" if params else "")
        response = ctx.http.get(url)
        if page > 1 and response.status in (400, 404):
            return []
        page_obj = Page(response.text, response.url)
        results: list[SearchResult] = []
        seen: set[str] = set()
        for anchor in page_obj.dom.select("a.game_item[href]"):
            href = anchor.get("href") or ""
            match = _GAME_RE.search(href)
            if not match:
                continue
            full = f"{self.base_url}/game/{match.group(1)}"
            if full in seen:
                continue
            seen.add(full)
            image = anchor.find("img")
            cover = None
            if image:
                cover = image.get("data-src") or image.get("src")
            title_node = anchor.find(".game_info span") or anchor.find(".game_info")
            title = _clean_title(title_node.text if title_node else (image.get("alt") if image else ""))
            if not title:
                title = f"PlayZip game {match.group(1)}"
            results.append(SearchResult(
                plugin_id=self.id,
                title=title,
                url=full,
                cover=cover,
                platform="PC",
            ))
        return results

    def details(self, ctx, result):
        game_id = _game_id(result.url)
        if not game_id:
            raise ValueError(f"Could not read the PlayZip game id from {result.url}")

        game_page = Page(ctx.http.get(result.url).text, result.url)
        download_page_url = f"{self.base_url}/download/{game_id}"
        notes: list[str] = []
        download_text = ""
        try:
            download_page = Page(
                ctx.http.get(download_page_url, referer=result.url).text,
                download_page_url,
            )
            download_text = download_page.text
        except Exception as exc:
            notes.append(f"Could not open the download page ({exc.__class__.__name__}).")

        links: list[DownloadLink] = []
        link = self._resolve_download(ctx, game_id, download_page_url, notes)
        if link:
            host = guess_host(link)
            filename = unquote(urlparse(link).path.rsplit("/", 1)[-1])
            links.append(DownloadLink(
                url=link,
                label=filename or "Direct download",
                host=host.name if host else "PlayZip CDN",
                kind="direct",
            ))
        else:
            links.append(DownloadLink(
                url=download_page_url,
                label="Download page (PlayZip)",
                host="PlayZip",
                kind="page",
            ))
            notes.append("Open the download page in the browser if the direct link is unavailable.")

        title = _clean_title(result.title) or _clean_title(game_page.title)
        return GameDetails(
            title=title or result.title,
            source_url=result.url,
            plugin_id=self.id,
            cover=result.cover or game_page.cover,
            description=game_page.meta("og:description") or "",
            platform="PC",
            size=find_size(download_text) or find_size(game_page.text) or result.size,
            links=links,
            passwords=find_passwords(game_page.text + " " + download_text),
            notes=" ".join(dict.fromkeys(notes)),
        )

    def _resolve_download(self, ctx, game_id: str, download_page_url: str, notes: list[str]) -> str | None:
        timestamp = str(int(time.time()))
        token = hashlib.sha256((timestamp + game_id + _SECRET).encode("utf-8")).hexdigest()
        headers = {
            "Content-Type": "application/x-www-form-urlencoded",
            "Referer": download_page_url,
            "Origin": self.base_url,
            "Cookie": _COOKIE,
        }
        try:
            response = ctx.http.post(
                f"{self.base_url}/api/getGamesDownloadUrl",
                data={
                    "id": game_id,
                    "timestamp": timestamp,
                    "secretKey": token,
                    "canvasId": "0",
                },
                headers=headers,
            )
            payload = response.json()
        except Exception as exc:
            notes.append(f"PlayZip API failed ({exc.__class__.__name__}).")
            return None

        if isinstance(payload, str) and payload.startswith("http"):
            return payload

        if isinstance(payload, dict):
            previous = payload.get("downloadUrl")
            previous_id = str(payload.get("gameId") or "")
            if previous and previous_id == str(game_id):
                notes.append("PlayZip reuses the last link for two minutes; this is the link for this game.")
                return previous
            if response.status == 429 or previous:
                notes.append("PlayZip allows one download every 2 minutes. Try again in a minute.")
                return None

        notes.append(f"PlayZip returned an unexpected response (HTTP {response.status}).")
        return None


PLUGIN = PlayZip()
