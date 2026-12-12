"""Reloaded Steam - pre-installed Steam games."""

from gamedock.wp_plugin import WordPressGamePlugin


class ReloadedSteam(WordPressGamePlugin):
    id = "reloadedsteam"
    name = "Reloaded Steam"
    base_url = "https://reloadedsteam.com"
    description = "Pre-installed Steam games; DataNodes mirrors including redistributables."
    version = "1.0"
    platforms = ("PC",)
    color = "#a78bfa"


PLUGIN = ReloadedSteam()
