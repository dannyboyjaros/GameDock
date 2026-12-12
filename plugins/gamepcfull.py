"""GamePCFull - PC scene releases with FileCrypt containers."""

from gamedock.wp_plugin import WordPressGamePlugin


class GamePCFull(WordPressGamePlugin):
    id = "gamepcfull"
    name = "GamePCFull"
    base_url = "https://gamepcfull.com"
    description = "PC scene releases with FileCrypt containers for every major host."
    version = "1.0"
    platforms = ("PC",)
    color = "#f59e0b"


PLUGIN = GamePCFull()
