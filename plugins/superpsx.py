"""SuperPSX - PS2/PS3/PS4/PS5, Xbox and PC game downloads."""

from __future__ import annotations

from gamedock.firmware import enrich_links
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
    guess_platform,
    wp_posts,
    wp_recent,
)


class SuperPSX(Plugin):
    id = "superpsx"
    name = "SuperPSX"
    base_url = "https://www.superpsx.com"
    description = "PS2, PS3, PS4, PS5, Xbox 360 and PC games. Download pages list several mirrors."
    version = "1.0"
    platforms = ("PS5", "PS4", "PS3", "PS2", "Xbox", "PC")
    color = "#38bdf8"

    def search(self, ctx, query, platform=None, page=1):
        posts = wp_posts(ctx, self.base_url, query, page=page) if query.strip() else wp_recent(ctx, self.base_url, page=page)
        results = []
        for post in posts:
            title = clean_html(post.get("title", {}).get("rendered", ""))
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
        notes: list[str] = []
        mirror_text = page.text + " " + result.title

        # Many games keep the mirrors on a /dll-... page linked from the post.
        download_pages = []
        for anchor in page.dom.select('a[href*="/dll-"]'):
            href = anchor.get("href")
            if href and href not in download_pages:
                download_pages.append(href)

        for download_url in download_pages[:2]:
            try:
                extra_page = Page(ctx.http.get(download_url).text, download_url)
                mirror_text += " " + extra_page.text
                extra_links = extract_links(extra_page.dom, download_url)
                links.extend(extra_links)
                if extra_links:
                    notes.append(f"Mirrors read from {download_url.rsplit('/', 2)[-2]}.")
            except Exception as exc:
                notes.append(f"Could not open the mirror page ({exc.__class__.__name__}).")

        # De-duplicate while keeping order.
        unique = []
        seen = set()
        for link in links:
            if link.url not in seen:
                seen.add(link.url)
                unique.append(link)

        size = find_size(page.text) or result.size
        platform = result.platform or guess_platform(page.title, result.url)
        if not unique and download_pages:
            for download_url in download_pages[:2]:
                unique.append(DownloadLink(
                    url=download_url,
                    label="Download page (SuperPSX)",
                    host="SuperPSX",
                    kind="page",
                ))
        firmware_note = enrich_links(unique, mirror_text, platform)
        if firmware_note:
            notes.append(firmware_note)
        _propagate_firmware(unique)
        vault_links = [link for link in unique if "link-vault.org" in link.url]
        for index, link in enumerate(vault_links):
            if len(vault_links) > 1:
                link.label = "Game mirrors" if index == 0 else "Backport mirrors"
            else:
                link.label = "MultiHost mirrors"
        if any(link.kind == "page" for link in unique):
            notes.append("SuperPSX mirrors may require an account. Use Browse to sign in, then Browser scan.")
        elif unique and all(link.kind == "shortener" for link in unique):
            notes.append("LinkVault is Cloudflare protected. Use Browse, complete the check, then Scan this page.")
        elif not unique:
            notes.append("No public mirrors found - this game may require a SuperPSX account.")

        passwords = find_passwords(page.text + " " + mirror_text)
        if not passwords:
            # SuperPSX archives use the site name as the archive password.
            passwords = ["SuperPSX"]

        return GameDetails(
            title=result.title,
            source_url=result.url,
            plugin_id=self.id,
            cover=page.cover or result.cover,
            description=page.meta("og:description") or "",
            platform=platform,
            version=None,
            size=size,
            links=unique,
            passwords=passwords,
            notes=" ".join(notes),
        )


PLUGIN = SuperPSX()


def _propagate_firmware(links) -> None:
    """Apply a firmware hint to every mirror in the same version block.

    SuperPSX lists four hosts per version (Mocha, FileKeeper, VikingFile,
    1fichier) but only the FileKeeper filename carries ``(5.05)``.  A new block
    starts when a host repeats.
    """
    blocks = []
    current = []
    hosts: set[str] = set()
    for link in links:
        if link.host in hosts:
            blocks.append(current)
            current = []
            hosts = set()
        current.append(link)
        hosts.add(link.host)
    if current:
        blocks.append(current)

    for block in blocks:
        firmware = next((link.firmware for link in block if link.firmware), None)
        backport = next((link.backport for link in block if link.backport), None)
        note = next((link.firmware_note for link in block if link.firmware_note), None)
        for link in block:
            if firmware and not link.firmware:
                link.firmware = firmware
                link.firmware_note = link.firmware_note or note
            if backport and not link.backport:
                link.backport = backport
                link.firmware_note = link.firmware_note or note
