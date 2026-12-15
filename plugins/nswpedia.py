"""NSWpedia - Nintendo Switch NSP / XCI ROMs."""

from __future__ import annotations

import re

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
    wp_recent,
    wp_search,
)


class Nswpedia(Plugin):
    id = "nswpedia"
    name = "NSWpedia"
    base_url = "https://nswpedia.com"
    description = "Nintendo Switch NSP/XCI ROMs with base game and update files."
    version = "1.0"
    platforms = ("Switch",)
    color = "#f43f5e"

    def search(self, ctx, query, platform=None, page=1):
        if not query.strip():
            # No search term: newest NSP releases.
            data = wp_recent(ctx, self.base_url, page=page)
            rows = [(item.get("title", {}).get("rendered", ""), item.get("link", ""),
                     item.get("jetpack_featured_media_url")) for item in data]
        else:
            rows = []
            for item in wp_search(ctx, self.base_url, query, page=page):
                if item.get("subtype") not in ("post", "page") and item.get("type") != "post":
                    continue
                rows.append((item.get("title", ""), item.get("url", ""), None))

        results = []
        for title, url, cover in rows:
            if not url:
                continue
            clean = clean_html(title)
            results.append(SearchResult(
                plugin_id=self.id,
                title=clean,
                url=url,
                cover=cover,
                platform="Switch",
                size=find_size(clean),
                tags=["NSP"],
            ))
        return results

    def details(self, ctx, result):
        response = ctx.http.get(result.url)
        page = Page(response.text, response.url)

        # The "Download for Free" button leads to a download page with one row
        # per version (base game, update, DLC).
        download_pages = []
        for anchor in page.dom.select('a[href*="/download/"]'):
            href = (anchor.get("href") or "").rstrip("/")
            if re.search(r"/download/[^/]+-\d+$", href) and href not in download_pages:
                download_pages.append(href)

        links: list[DownloadLink] = extract_links(page.dom, result.url)
        notes: list[str] = []

        for download_url in download_pages[:1]:
            try:
                download_page = Page(ctx.http.get(download_url).text, download_url)
            except Exception as exc:
                notes.append(f"Download page failed ({exc.__class__.__name__}).")
                continue
            links.extend(extract_links(download_page.dom, download_url))

            versions = []
            for anchor in download_page.dom.select('a[href*="download_list"]'):
                version_url = anchor.get("href")
                if not version_url:
                    continue
                row = anchor.closest("tr")
                cells = [cell.text for cell in row.select("td")] if row is not None else []
                versions.append({
                    "url": version_url,
                    "label": (cells[0] if cells else anchor.text) or "Download",
                    "size": cells[1] if len(cells) > 1 else None,
                    "type": cells[2] if len(cells) > 2 else None,
                })

            for version in versions[:3]:
                if not version["url"]:
                    continue
                try:
                    list_page = Page(ctx.http.get(version["url"]).text, version["url"])
                except Exception:
                    continue
                links.extend(extract_links(list_page.dom, version["url"]))
                for anchor in list_page.dom.select("a#download-link, a[href*='share.zip/file/']"):
                    href = anchor.get("href")
                    if not href:
                        continue
                    label = version["label"] or "Download"
                    if version.get("type"):
                        label += f" · {version['type']}"
                    links.append(DownloadLink(
                        url=href,
                        label=label,
                        host="share.zip",
                        size=version.get("size"),
                        kind="page",
                    ))

            if versions:
                notes.append(f"{len(versions)} file version(s) found (base game / updates).")

        links = dedupe_links(links)
        if any(link.kind == "page" for link in links):
            notes.append("share.zip opens a download page - use 'Scan with browser' to get the final file link.")
        if not links:
            notes.append("No download links found on this page.")

        return GameDetails(
            title=result.title,
            source_url=result.url,
            plugin_id=self.id,
            cover=page.cover or result.cover,
            description=page.meta("og:description") or "",
            platform="Switch",
            size=find_size(page.text) or result.size,
            links=links,
            passwords=find_passwords(page.text),
            notes=" ".join(dict.fromkeys(notes)),
        )


PLUGIN = Nswpedia()
