"""Plain data models shared by the app, the plugins and the CLI."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field, asdict
from typing import Any

# Standard platform names used by filters and plugins.
PLATFORMS = [
    "PS5",
    "PS4",
    "PS3",
    "PS2",
    "PSP",
    "PS Vita",
    "Switch",
    "Xbox",
    "Wii",
    "Retro",
    "PC",
]

PLATFORM_ALIASES = {
    "playstation 5": "PS5",
    "ps5": "PS5",
    "playstation 4": "PS4",
    "ps4": "PS4",
    "playstation 3": "PS3",
    "ps3": "PS3",
    "playstation 2": "PS2",
    "ps2": "PS2",
    "psp": "PSP",
    "ps vita": "PS Vita",
    "psvita": "PS Vita",
    "vita": "PS Vita",
    "nintendo switch": "Switch",
    "switch": "Switch",
    "nsp": "Switch",
    "xci": "Switch",
    "xbox 360": "Xbox",
    "xbox": "Xbox",
    "wii u": "Wii",
    "wii": "Wii",
    "pc": "PC",
    "windows": "PC",
    "retro": "Retro",
    "nes": "Retro",
    "snes": "Retro",
    "gba": "Retro",
    "n64": "Retro",
}


def normalise_platform(value: str | None) -> str | None:
    if not value:
        return None
    key = str(value).strip().lower()
    return PLATFORM_ALIASES.get(key, str(value).strip())


def clean_text(value: str | None) -> str:
    """Strip HTML, collapse whitespace and decode entities."""
    if not value:
        return ""
    text = re.sub(r"<script.*?</script>", " ", value, flags=re.S | re.I)
    text = re.sub(r"<style.*?</style>", " ", text, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


@dataclass
class SearchResult:
    """One game as shown in the results grid."""

    plugin_id: str
    title: str
    url: str
    cover: str | None = None
    platform: str | None = None
    size: str | None = None
    version: str | None = None
    tags: list[str] = field(default_factory=list)
    snippet: str | None = None
    source_name: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.title = clean_text(self.title)
        self.platform = normalise_platform(self.platform)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DownloadLink:
    """A link that can be handed to JDownloader."""

    url: str
    label: str | None = None
    host: str | None = None
    size: str | None = None
    # direct  -> downloadable file
    # container / crypt -> JD container (filecrypt, dlc, ...)
    # shortener -> go through a redirect/ad page
    # page -> an intermediate page that needs a browser
    # torrent / magnet
    kind: str = "direct"
    password: str | None = None
    note: str | None = None
    # PS4/PS5 package hints (detected from filenames or page text).
    firmware: str | None = None
    backport: str | None = None
    firmware_note: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class GameDetails:
    """Everything known about one game, ready to be queued."""

    title: str
    source_url: str
    plugin_id: str
    cover: str | None = None
    description: str | None = None
    platform: str | None = None
    version: str | None = None
    size: str | None = None
    links: list[DownloadLink] = field(default_factory=list)
    passwords: list[str] = field(default_factory=list)
    notes: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.title = clean_text(self.title)
        self.platform = normalise_platform(self.platform)

    @property
    def direct_links(self) -> list[DownloadLink]:
        return [l for l in self.links if l.kind in ("direct", "container", "crypt", "torrent", "magnet")]

    @property
    def needs_browser(self) -> bool:
        """True when a browser scan could find more links."""
        if not self.links:
            return True
        if self.direct_links:
            return False
        return any(l.kind in ("page", "shortener") for l in self.links)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        return data
