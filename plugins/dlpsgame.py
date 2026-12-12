"""DLPSGame - huge PSX/PS2/PS3/PS4/PS5/Xbox/Switch archive.

The site hides its download links in base64 encoded ``secure-data`` blocks and
points to DownloadGamePS3 archive pages, which are Cloudflare protected.  The
app's browser scan can open those pages when a plain HTTP request is blocked.
"""

from __future__ import annotations

import re

from gamedock.firmware import enrich_links
from gamedock.net import BlockedError
from gamedock.sdk import (
    DownloadLink,
    GameDetails,
    Page,
    Plugin,
    SearchResult,
    b64_html,
    clean_html,
    dedupe_links,
    extract_links,
    find_passwords,
    find_size,
    guess_platform,
    wp_recent,
    wp_search,
)

_ARCHIVE_RE = re.compile(r"https?://(?:www\.)?downloadgameps3\.(?:net|com)/archives/[^\"'\s<>]+", re.I)


class DLPSGame(Plugin):
    id = "dlpsgame"
    name = "DLPSGame"
    base_url = "https://dlpsgame.com"
    description = "PSX, PS2, PS3, PS4, PS5, PSP, Vita, Switch, Wii and Xbox games."
    version = "1.0"
    platforms = ("PS5", "PS4", "PS3", "PS2", "PSP", "PS Vita", "Switch", "Xbox", "Wii")
    color = "#8b5cf6"

    def search(self, ctx, query, platform=None, page=1):
        if query.strip():
            # The posts endpoint returns unrelated posts for some DLPSGame
            # queries; the site-wide search endpoint is reliable.
            items = wp_search(ctx, self.base_url, query, page=page)
            results = []
            for item in items:
                title = clean_html(item.get("title", ""))
                url = item.get("url", "")
                if not title or not url:
                    continue
                if title.lower().startswith("daily update"):
                    continue
                results.append(SearchResult(
                    plugin_id=self.id,
                    title=title,
                    url=url,
                    platform=guess_platform(title, url),
                    size=find_size(title),
                ))
            return results

        posts = wp_recent(ctx, self.base_url, page=page)
        results = []
        for post in posts:
            title = clean_html(post.get("title", {}).get("rendered", ""))
            if title.lower().startswith("daily update"):
                continue
            results.append(SearchResult(
                plugin_id=self.id,
                title=title,
                url=post.get("link", ""),
                cover=post.get("jetpack_featured_media_url"),
                platform=guess_platform(title, post.get("link", "")),
                size=find_size(title),
            ))
        return results

    def details(self, ctx, result):
        response = ctx.http.get(result.url)
        page = Page(response.text, response.url)

        links = extract_links(page.dom, result.url)
        archive_pages: list[str] = []
        notes: list[str] = []

        # Decode the site's "secure-data" blocks into real HTML.
        decoded_html = []
        for node in page.dom.select("[data-payload]"):
            fragment = b64_html(node.get("data-payload") or "")
            if fragment:
                decoded_html.append(fragment)
                decoded = Page(fragment, result.url)
                links.extend(extract_links(decoded.dom, result.url))
        combined = "\n".join(decoded_html)

        for match in _ARCHIVE_RE.finditer(combined + "\n" + page.html):
            url = match.group(0).rstrip(".,;)\"'")
            if url not in archive_pages:
                archive_pages.append(url)

        # Follow the archive pages once.  They often are Cloudflare protected.
        for archive_url in archive_pages[:2]:
            try:
                archive_page = Page(ctx.http.get(archive_url, referer=result.url).text, archive_url)
                found = extract_links(archive_page.dom, archive_url)
                if found:
                    links.extend(found)
                    notes.append("Mirrors read from the DownloadGamePS3 archive page.")
            except BlockedError:
                notes.append("The mirror page is Cloudflare protected - use 'Scan with browser'.")
            except Exception as exc:
                notes.append(f"Mirror page could not be opened ({exc.__class__.__name__}).")

        links = dedupe_links(links)
        # Drop guides/help pages that happen to live on a known mirror domain.
        links = [link for link in links if not re.search(r"(guide|/tool|faq|tutorial)", link.url, re.I)]

        # Add the archive page itself, so the browser scan has something to open.
        for archive_url in archive_pages[:2]:
            if not any(link.url == archive_url for link in links):
                links.append(DownloadLink(
                    url=archive_url,
                    label="Mirror page (DownloadGamePS3)",
                    host="DownloadGamePS3",
                    kind="page",
                ))

        passwords = find_passwords(page.text)
        if not passwords and "dlpsgame" in page.text.lower():
            passwords = ["DLPSGAME.COM"]

        platform = result.platform or guess_platform(page.title, result.url)
        page_text = page.text + " " + result.title
        if combined:
            page_text += " " + Page(combined, result.url).text
        firmware_note = enrich_links(links, page_text, platform)
        if firmware_note:
            notes.append(firmware_note)

        if any(link.kind == "page" for link in links):
            notes.append("Open the mirror page with the browser scan to reveal its host links.")

        return GameDetails(
            title=result.title,
            source_url=result.url,
            plugin_id=self.id,
            cover=page.cover or result.cover,
            description=page.meta("og:description") or "",
            platform=platform,
            size=find_size(page.text) or result.size,
            links=links,
            passwords=passwords,
            notes=" ".join(dict.fromkeys(notes)),
        )


PLUGIN = DLPSGame()
