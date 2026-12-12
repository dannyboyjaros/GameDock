"""SteamOra - pre-installed Steam games."""

from gamedock.wp_plugin import WordPressGamePlugin


class SteamOra(WordPressGamePlugin):
    id = "steamora"
    name = "SteamOra"
    base_url = "https://steamora.net"
    description = "Pre-installed Steam games; DataNodes and direct mirrors."
    version = "1.0"
    platforms = ("PC",)
    color = "#f472b6"


PLUGIN = SteamOra()
