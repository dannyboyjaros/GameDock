"""CG-gamesPC - Cloudflare-protected PC game catalogue."""

from __future__ import annotations

from gamedock.sdk import DownloadLink, GameDetails, Page, Plugin


class CgGamesPC(Plugin):
    id = "cggames"
    name = "CG-gamesPC"
    base_url = "https://cg-gamespc.net"
    description = "PC games (Cloudflare-protected; use the embedded browser)."
    version = "1.0"
    platforms = ("PC",)
    color = "#64748b"

    def search(self, ctx, query, platform=None, page=1):
        raise RuntimeError(
            "CG-gamesPC is Cloudflare-protected. Enable it only if you plan to use Browse/Browser scan."
        )

    def details(self, ctx, result):
        page = Page(ctx.http.get(result.url).text, result.url)
        return GameDetails(
            title=result.title,
            source_url=result.url,
            plugin_id=self.id,
            cover=page.cover,
            description=page.meta("og:description") or "",
            platform="PC",
            links=[DownloadLink(url=result.url, label="Download page (CG-gamesPC)",
                                host="CG-gamesPC", kind="page")],
            notes="Use Browse and Browser scan for this Cloudflare-protected site.",
        )


PLUGIN = CgGamesPC()
