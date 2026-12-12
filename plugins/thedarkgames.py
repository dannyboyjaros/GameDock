"""The Dark Games - pre-installed Steam games and repacks."""

from gamedock.wp_plugin import WordPressGamePlugin


class TheDarkGames(WordPressGamePlugin):
    id = "thedarkgames"
    name = "The Dark Games"
    base_url = "https://the-dark-games.com"
    description = "Pre-installed Steam games; installers are hosted on Upload.ee."
    version = "1.0"
    platforms = ("PC",)
    color = "#ef4444"


PLUGIN = TheDarkGames()
