"""GAMESPACK - pre-installed PC games (WordPress)."""

from __future__ import annotations

from gamedock.sdk import DownloadLink
from gamedock.wp_plugin import WordPressGamePlugin


class GamesPack(WordPressGamePlugin):
    id = "gamespack"
    name = "GAMESPACK"
    base_url = "https://gamespack.net"
    description = "Pre-installed PC and console games with WordPress search."
    version = "1.0"
    platforms = ("PC", "PS5", "Switch")
    color = "#ef4444"

    def details(self, ctx, result):
        details = super().details(ctx, result)
        if not details.links:
            details.links.append(DownloadLink(
                url=result.url,
                label="Download page (GAMESPACK)",
                host="GAMESPACK",
                kind="page",
            ))
            details.notes = "Download buttons are script-generated; use Browse and Browser scan."
        return details


PLUGIN = GamesPack()
