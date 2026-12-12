"""Ziperto - ROM site with a browser challenge."""

from __future__ import annotations

from gamedock.sdk import DownloadLink, GameDetails, Page, Plugin


class Ziperto(Plugin):
    id = "ziperto"
    name = "Ziperto"
    base_url = "https://www.ziperto.com"
    description = "ROM downloads (Cloudflare-protected; use Browse/Browser scan)."
    version = "1.0"
    platforms = ("Retro", "Switch", "PS4")
    color = "#f43f5e"

    def search(self, ctx, query, platform=None, page=1):
        raise RuntimeError(
            "Ziperto is Cloudflare-protected. Open it with Browse and use Browser scan."
        )

    def details(self, ctx, result):
        page = Page(ctx.http.get(result.url).text, result.url)
        return GameDetails(
            title=result.title,
            source_url=result.url,
            plugin_id=self.id,
            cover=page.cover,
            platform=result.platform or "Retro",
            links=[DownloadLink(url=result.url, label="ROM page (Ziperto)",
                                host="Ziperto", kind="page")],
            notes="Use Browse and Browser scan for this Cloudflare-protected site.",
        )


PLUGIN = Ziperto()
