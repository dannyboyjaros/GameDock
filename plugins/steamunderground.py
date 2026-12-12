"""SteamUnderground - pre-installed PC games."""

from gamedock.wp_plugin import WordPressGamePlugin


class SteamUnderground(WordPressGamePlugin):
    id = "steamunderground"
    name = "SteamUnderground"
    base_url = "https://steamunderground.net"
    description = "Pre-installed PC games with DataNodes and AkiraBox mirrors."
    version = "1.0"
    platforms = ("PC",)
    color = "#38bdf8"


PLUGIN = SteamUnderground()
