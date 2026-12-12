"""CS.RIN.RU - Steam Underground forum tracker (login required)."""

from __future__ import annotations

from urllib.parse import quote_plus

from gamedock.sdk import (
    DownloadLink,
    GameDetails,
    Page,
    Plugin,
    SearchResult,
    clean_html,
    extract_links,
)


class CsRin(Plugin):
    id = "csrin"
    name = "CS.RIN.RU"
    base_url = "https://cs.rin.ru"
    description = "Steam Underground forum; an account/login is required."
    version = "1.0"
    platforms = ("PC",)
    color = "#64748b"

    def search(self, ctx, query, platform=None, page=1):
        if not query.strip():
            return []
        url = f"{self.base_url}/forum/search.php?keywords={quote_plus(query)}"
        try:
            response = ctx.http.get(url)
        except Exception as exc:
            raise RuntimeError(f"CS.RIN.RU needs a browser/login: {exc}") from exc
        page_obj = Page(response.text, response.url)
        results = []
        seen = set()
        for anchor in page_obj.dom.select('a[href*="viewtopic.php?t="]'):
            href = anchor.get("href") or ""
            title = clean_html(anchor.text)
            if not title or href in seen:
                continue
            seen.add(href)
            results.append(SearchResult(
                plugin_id=self.id,
                title=title,
                url=href if href.startswith("http") else self.base_url + "/forum/" + href,
                platform="PC",
            ))
            if len(results) >= 24:
                break
        if not results:
            raise RuntimeError(
                "CS.RIN.RU requires an account/login. Use Browse to sign in, or keep it disabled."
            )
        return results

    def details(self, ctx, result):
        page = Page(ctx.http.get(result.url).text, result.url)
        links = extract_links(page.dom, result.url)
        if not links:
            links.append(DownloadLink(url=result.url, label="Forum page (CS.RIN.RU)",
                                      host="CS.RIN.RU", kind="page"))
        return GameDetails(
            title=result.title,
            source_url=result.url,
            plugin_id=self.id,
            platform="PC",
            links=links,
        )


PLUGIN = CsRin()
