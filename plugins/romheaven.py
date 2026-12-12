"""RomHeaven - ROM archive with a browser challenge."""

from __future__ import annotations

from gamedock.sdk import DownloadLink, GameDetails, Page, Plugin


class RomHeaven(Plugin):
    id = "romheaven"
    name = "RomHeaven"
    base_url = "https://romheaven.com"
    description = "ROM archive (browser challenge; use Browse/Browser scan)."
    version = "1.0"
    platforms = ("Retro",)
    color = "#84cc16"

    def search(self, ctx, query, platform=None, page=1):
        raise RuntimeError(
            "RomHeaven returns a browser challenge. Open it with Browse and use Browser scan."
        )

    def details(self, ctx, result):
        page = Page(ctx.http.get(result.url).text, result.url)
        return GameDetails(
            title=result.title,
            source_url=result.url,
            plugin_id=self.id,
            cover=page.cover,
            platform="Retro",
            links=[DownloadLink(url=result.url, label="ROM page (RomHeaven)",
                                host="RomHeaven", kind="page")],
            notes="Use Browse and Browser scan for this protected site.",
        )


PLUGIN = RomHeaven()
