"""SteamGG - pre-installed Steam games."""

from gamedock.wp_plugin import WordPressGamePlugin


class SteamGG(WordPressGamePlugin):
    id = "steamgg"
    name = "SteamGG"
    base_url = "https://steamgg.net"
    description = "Pre-installed Steam games with GoFile, DataNodes, AkiraBox and FileKeeper."
    version = "1.0"
    platforms = ("PC",)
    color = "#22c55e"


PLUGIN = SteamGG()
