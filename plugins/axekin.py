"""Axekin - ROM site with a browser challenge."""

from __future__ import annotations

from gamedock.sdk import DownloadLink, GameDetails, Page, Plugin


class Axekin(Plugin):
    id = "axekin"
    name = "Axekin"
    base_url = "https://axekin.com"
    description = "ROM downloads (browser challenge; use Browse/Browser scan)."
    version = "1.0"
    platforms = ("Retro",)
    color = "#f59e0b"

    def search(self, ctx, query, platform=None, page=1):
        raise RuntimeError(
            "Axekin uses an anti-bot challenge. Open the site with Browse and use Browser scan."
        )

    def details(self, ctx, result):
        page = Page(ctx.http.get(result.url).text, result.url)
        return GameDetails(
            title=result.title,
            source_url=result.url,
            plugin_id=self.id,
            cover=page.cover,
            platform="Retro",
            links=[DownloadLink(url=result.url, label="ROM page (Axekin)",
                                host="Axekin", kind="page")],
            notes="Use Browse and Browser scan for this protected site.",
        )


PLUGIN = Axekin()
