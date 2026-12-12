"""IGG Games - large PC repack catalogue.

IGG's HTML search and WordPress REST API are protected by Cloudflare, so the
plugin searches the public post sitemaps instead (cached for a day) and uses
the RSS feed for the latest releases.
"""

from __future__ import annotations

import html as html_module
import re
from urllib.parse import unquote, urlparse

from gamedock.sdk import (
    DownloadLink,
    GameDetails,
    Page,
    Plugin,
    SearchResult,
    clean_text,
    extract_links,
    find_passwords,
    find_size,
    result_matches_query,
    sitemap_search,
)

_POST_SITEMAPS = [
    f"https://igg-games.com/wp-sitemap-posts-post-{index}.xml" for index in range(1, 11)
]

_SKIP_LABELS = re.compile(
    r"^(contact me|game request|request|report|home|dmca|privacy|about)$", re.I
)
_SKIP_URLS = re.compile(
    r"adf\.ly/(?:tag/|if-any-problem|game-request)|/tag/|/category/|/author/", re.I
)


def _clean_title(text: str) -> str:
    text = re.sub(
        r"\s*[-–—|:]\s*(free download|download|torrent|repack|crack)\s*$",
        "",
        text,
        flags=re.I,
    )
    text = re.sub(r"\s+(free download|download|torrent|repack|crack)\s*$", "", text, flags=re.I)
    return text.strip() or text


def _title_from_url(url: str) -> str:
    slug = urlparse(url).path.rstrip("/").rsplit("/", 1)[-1]
    slug = unquote(slug).removesuffix(".html").removesuffix(".htm")
    words = [part for part in re.split(r"[-_]+", slug) if part]
    if not words:
        return url
    title = " ".join(word if word.isupper() and len(word) <= 3 else word.capitalize()
                     for word in words)
    return _clean_title(title)


class IggGames(Plugin):
    id = "igg"
    name = "IGG Games"
    base_url = "https://igg-games.com"
    description = "Huge PC repack catalogue. Search uses the public sitemaps (Cloudflare-safe)."
    version = "1.0"
    platforms = ("PC",)
    color = "#60a5fa"

    def search(self, ctx, query, platform=None, page=1):
        page = max(1, int(page or 1))
        query = (query or "").strip()
        if not query:
            return self._latest(ctx, page)
        urls = sitemap_search(
            ctx,
            _POST_SITEMAPS,
            "igg_posts",
            query,
            per_page=24,
            page=page,
            include=r"igg-games\.com/[^/]+\.html?$",
            ttl_hours=24,
        )
        results = []
        for url in urls:
            results.append(SearchResult(
                plugin_id=self.id,
                title=_title_from_url(url),
                url=url,
                platform="PC",
            ))
        if len(results) < 3:
            results.extend(self._brave_search(ctx, query, page, exclude={
                item.url.rstrip("/") for item in results
            }))
        results.sort(key=lambda item: (
            0 if "free-download" in item.url else 1,
            item.title.lower(),
        ))
        unique: list[SearchResult] = []
        seen_titles: set[str] = set()
        for item in results:
            key = item.title.lower().strip()
            if not key or key in seen_titles:
                continue
            seen_titles.add(key)
            unique.append(item)
        return unique[:24]

    def _brave_search(self, ctx, query: str, page: int, exclude: set[str] | None = None) -> list[SearchResult]:
        """Fallback search through Brave's public result page.

        IGG rotates the sitemap and hides its own search behind Cloudflare, so
        the sitemap alone misses games.  Brave's result text contains the IGG
        breadcrumb (``igg-games.com › home › elden ring free download``), which
        is enough to rebuild the page URL.  Results are cached so a temporary
        rate-limit does not break search.
        """
        import hashlib
        import json
        import time
        from pathlib import Path
        from urllib.parse import quote_plus

        from gamedock.paths import CACHE_DIR

        exclude = exclude or set()
        cache_dir = Path(CACHE_DIR) / "search"
        key = hashlib.sha1(f"brave|{query.lower()}|{page}".encode("utf-8")).hexdigest()[:16]
        cache_file = cache_dir / f"igg_{key}.json"
        cached: list[dict] = []
        try:
            if cache_file.exists():
                payload = json.loads(cache_file.read_text(encoding="utf-8"))
                if float(payload.get("stamp") or 0) > time.time() - 12 * 3600:
                    cached = payload.get("items") or []
        except Exception:
            cached = []
        if cached:
            return [
                SearchResult(plugin_id=self.id, title=item["title"], url=item["url"], platform="PC")
                for item in cached
                if item.get("url") and item["url"] not in exclude
            ][:16]

        url = f"https://search.brave.com/search?q={quote_plus('site:igg-games.com ' + query)}"
        if page > 1:
            url += f"&offset={page - 1}"
        try:
            response = ctx.http.get(url)
            if response.status == 429:
                return []
            page_obj = Page(response.text, url)
        except Exception:
            return []

        items: list[dict] = []
        seen = set(exclude)
        for anchor in page_obj.dom.select('a[href^="/go/v1/"]'):
            text = re.sub(r"\s+", " ", anchor.text or "")
            if "igg-games.com" not in text.lower():
                continue
            match = re.search(r"home\s*›\s*(.+?)(?:\s*[A-Z]|\(|«|$)", text)
            if not match:
                continue
            phrase = match.group(1).strip()
            slug = re.sub(r"[^a-z0-9]+", "-", phrase.lower()).strip("-")
            if len(slug) < 4:
                continue
            candidate = f"{self.base_url}/{slug}.html"
            if candidate in seen:
                continue
            title = _clean_title(" ".join(word.capitalize() for word in slug.split("-")))
            if not result_matches_query(title, candidate, query):
                continue
            seen.add(candidate)
            items.append({"title": title, "url": candidate})
            if len(items) >= 16:
                break
        if items:
            try:
                cache_dir.mkdir(parents=True, exist_ok=True)
                tmp = cache_file.with_suffix(".tmp")
                tmp.write_text(
                    json.dumps({"stamp": time.time(), "items": items}, ensure_ascii=False),
                    encoding="utf-8",
                )
                tmp.replace(cache_file)
            except Exception:
                pass
        return [
            SearchResult(plugin_id=self.id, title=item["title"], url=item["url"], platform="PC")
            for item in items
        ]

    def _latest(self, ctx, page: int) -> list[SearchResult]:
        response = ctx.http.get(f"{self.base_url}/feed/")
        items = re.findall(r"<item>(.*?)</item>", response.text, re.S | re.I)
        results = []
        for item in items:
            title = re.search(r"<title>(.*?)</title>", item, re.S | re.I)
            link = re.search(r"<link>(.*?)</link>", item, re.S | re.I)
            if not link:
                continue
            image = re.search(
                r'<media:(?:content|thumbnail)[^>]+url=["\']([^"\']+)', item, re.I
            ) or re.search(r'<enclosure[^>]+url=["\']([^"\']+\.(?:jpg|jpeg|png|webp))', item, re.I)
            results.append(SearchResult(
                plugin_id=self.id,
                title=_clean_title(
                    clean_text(html_module.unescape(title.group(1))) if title
                    else _title_from_url(link.group(1))
                ),
                url=html_module.unescape(link.group(1).strip()),
                cover=html_module.unescape(image.group(1)) if image else None,
                platform="PC",
            ))
        if page > 1:
            return []
        return results

    def details(self, ctx, result):
        response = ctx.http.get(result.url)
        page = Page(response.text, response.url)
        raw_links = extract_links(page.dom, result.url)
        links: list[DownloadLink] = []
        for link in raw_links:
            label = (link.label or "").strip()
            if _SKIP_URLS.search(link.url) or _SKIP_LABELS.match(label):
                continue
            # IGG puts its own "download" page in the middle of the article;
            # skip self-links that are clearly navigation.
            if "igg-games.com" in link.url and link.kind == "page":
                continue
            if any(existing.url == link.url for existing in links):
                continue
            links.append(link)

        notes: list[str] = []
        if any(link.kind == "shortener" for link in links):
            notes.append("Some mirrors are ad shorteners; use Browser scan if they do not open in JDownloader.")
        if not links:
            notes.append("No public mirrors found on this page.")
        passwords = find_passwords(page.text)
        platform = result.platform or "PC"

        return GameDetails(
            title=result.title or page.title,
            source_url=result.url,
            plugin_id=self.id,
            cover=page.cover or result.cover,
            description=page.meta("og:description") or "",
            platform=platform,
            version=None,
            size=find_size(page.text) or result.size,
            links=links,
            passwords=passwords,
            notes=" ".join(dict.fromkeys(notes)),
        )


PLUGIN = IggGames()
