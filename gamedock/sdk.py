"""The plugin SDK: import this in your plugin modules.

Example
-------
::

    from gamedock.sdk import Plugin, SearchResult, GameDetails, DownloadLink

    class MySite(Plugin):
        id = "mysite"
        name = "My Site"
        base_url = "https://example.com"

        def search(self, ctx, query, platform=None, page=1):
            html = ctx.http.get(f"{self.base_url}/search?q={query}").text
            ...

Everything exported here is considered stable API and documented in
``docs/plugin-development.md``.
"""

from __future__ import annotations

import html as html_module
import logging
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from typing import Iterable
from urllib.parse import urljoin, urlparse, unquote

from .htmldom import Node, parse
from .models import (
    PLATFORMS,
    DownloadLink,
    GameDetails,
    SearchResult,
    clean_text,
    normalise_platform,
)


@dataclass(frozen=True)
class Host:
    key: str
    name: str
    domains: tuple[str, ...]
    color: str = "#64748b"
    kind: str = "direct"


HOSTS: tuple[Host, ...] = (
    Host("1fichier", "1fichier", ("1fichier.com",), "#3b82f6"),
    Host("mega", "MEGA", ("mega.nz", "mega.co.nz"), "#e11d48"),
    Host("mediafire", "MediaFire", ("mediafire.com",), "#0ea5e9"),
    Host("gdrive", "Google Drive", ("drive.google.com", "docs.google.com"), "#22c55e"),
    Host("pixeldrain", "Pixeldrain", ("pixeldrain.com",), "#a855f7"),
    Host("gofile", "GoFile", ("gofile.io",), "#38bdf8"),
    Host("buzzheavier", "Buzzheavier", ("buzzheavier.com", "bzzhr.co", "bzzhr.com", "bzzhr.to"), "#f59e0b"),
    Host("qiwi", "Qiwi", ("qiwi.gg",), "#f97316"),
    Host("filecrypt", "FileCrypt", ("filecrypt.cc", "filecrypt.co", "filecrypt.to"), "#f43f5e", "container"),
    Host("ddownload", "DDownload", ("ddownload.com",), "#eab308"),
    Host("racaty", "Racaty", ("racaty.net", "racaty.io"), "#14b8a6"),
    Host("uptobox", "Uptobox", ("uptobox.com", "uptobox.eu"), "#8b5cf6"),
    Host("mixdrop", "MixDrop", ("mixdrop.co", "mixdrop.top", "mixdrop.sx"), "#ec4899"),
    Host("megaup", "MegaUp", ("megaup.net",), "#f97316"),
    Host("sendcm", "Send.cm", ("send.cm",), "#06b6d4"),
    Host("vikingfile", "VikingFile", ("vikingfile.com",), "#6366f1"),
    Host("mocha", "Mocha", ("mocha.my",), "#d946ef"),
    Host("akirabox", "AkiraBox", ("akirabox.to", "akirabox.com"), "#22c55e"),
    Host("filekeeper", "FileKeeper", ("filekeeper.net",), "#0d9488"),
    Host("rootz", "Rootz", ("rootz.so",), "#84cc16"),
    Host("1cloudfile", "1CloudFile", ("1cloudfile.com",), "#3b82f6"),
    Host("datanodes", "DataNodes", ("datanodes.to",), "#f59e0b"),
    Host("trashbytes", "TrashBytes", ("trashbytes.to",), "#22c55e"),
    Host("uploadee", "Upload.ee", ("upload.ee",), "#64748b"),
    Host("ranoz", "Ranoz", ("ranoz.gg",), "#a3e635"),
    Host("fuckingfast", "FuckingFast", ("fuckingfast.co",), "#ef4444"),
    Host("terabox", "TeraBox", ("terabox.com", "1024tera.com"), "#0ea5e9"),
    Host("romsfast", "RomsFast", ("romsfast.com",), "#22c55e"),
    Host("romsforever", "RomsForever", ("romsforever.co",), "#22c55e"),
    Host("dropdownload", "Drop.download", ("drop.download",), "#8b5cf6"),
    Host("krakenfiles", "KrakenFiles", ("krakenfiles.com",), "#14b8a6"),
    Host("fileditch", "FileDitch", ("fileditch.com", "fileditchfiles.me", "fileditchfiles.st", "fileditchfiles.com", "itsfileditchfiles.st", "itsfileditchfiles.me", "itsfileditchfiles.com"), "#f97316"),
    Host("clicknupload", "ClicknUpload", ("clicknupload.click", "clicknupload.org"), "#64748b"),
    Host("turbobit", "TurboBit", ("turbobit.net",), "#eab308"),
    Host("rapidgator", "Rapidgator", ("rapidgator.net",), "#22c55e"),
    Host("katfile", "KatFile", ("katfile.com",), "#f43f5e"),
    Host("nitroflare", "NitroFlare", ("nitroflare.com",), "#0ea5e9"),
    Host("zovo", "ZOVO", ("zovo.to",), "#f59e0b", "shortener"),
    Host("tpi", "TPI", ("tpi.li", "tpi.li"), "#f59e0b", "shortener"),
    Host("oiila", "Oii.la", ("oii.la",), "#f59e0b", "shortener"),
    Host("shrinkme", "ShrinkMe", ("shrinkme.click", "shrinkme.io"), "#f59e0b", "shortener"),
    Host("shrinke", "ShrinkE", ("shrinke.me",), "#f59e0b", "shortener"),
    Host("clksh", "CLK", ("clk.sh",), "#f59e0b", "shortener"),
    Host("adfly", "AdFly", ("adf.ly",), "#f59e0b", "shortener"),
    Host("ouo", "OUO", ("ouo.io", "ouo.press"), "#f59e0b", "shortener"),
    Host("exeio", "Exe.io", ("exe.io",), "#f59e0b", "shortener"),
    Host("gplinks", "GPLinks", ("gplinks.co", "gplinks.in"), "#f59e0b", "shortener"),
    Host("linkvertise", "Linkvertise", ("linkvertise.com",), "#f59e0b", "shortener"),
    Host("cuty", "Cuty", ("cuty.io",), "#f59e0b", "shortener"),
    Host("linkvault", "LinkVault", ("link-vault.org",), "#a78bfa", "shortener"),
    Host("akglinks", "AKGLinks", ("akglinks.com",), "#f59e0b", "shortener"),
    Host("sharezip", "share.zip", ("share.zip",), "#6366f1", "page"),
    Host("dlpsgame", "DLPSGame", ("dlpsgame.com",), "#8b5cf6", "page"),
    Host("dgp3", "DownloadGamePS3", ("downloadgameps3.net", "downloadgameps3.com"), "#f97316", "page"),
    Host("bluemedia", "BlueMediaFiles", ("bluemediafiles.com",), "#38bdf8", "page"),
    Host("torrent", "Torrent", (".torrent",), "#22c55e", "torrent"),
)

_DOMAIN_INDEX: dict[str, Host] = {}
for _host in HOSTS:
    for _domain in _host.domains:
        _DOMAIN_INDEX[_domain.lower()] = _host

_IGNORE_DOMAINS = {
    "facebook.com", "twitter.com", "x.com", "instagram.com", "youtube.com",
    "youtu.be", "discord.gg", "discord.com", "telegram.me", "t.me",
    "pinterest.com", "reddit.com", "tumblr.com", "linkedin.com", "whatsapp.com",
    "google.com", "gstatic.com", "googleapis.com", "cloudflare.com",
    "jdownloader.org", "paypal.com", "patreon.com", "ko-fi.com",
}


def guess_host(url: str) -> Host | None:
    """Return the known host for a URL (or None)."""
    if not url:
        return None
    if url.startswith("magnet:"):
        return Host("magnet", "Magnet", ("magnet:",), "#22c55e", "magnet")
    if url.lower().endswith(".torrent"):
        return _DOMAIN_INDEX[".torrent"]
    try:
        domain = urlparse(url).netloc.lower().split("@")[-1].split(":")[0]
    except Exception:
        return None
    domain = domain.removeprefix("www.")
    if not domain:
        return None
    if domain in _DOMAIN_INDEX:
        return _DOMAIN_INDEX[domain]
    for known, host in _DOMAIN_INDEX.items():
        if domain.endswith("." + known):
            return host
    return None


def host_name(url: str) -> str:
    host = guess_host(url)
    if host:
        return host.name
    try:
        domain = urlparse(url).netloc.removeprefix("www.")
        return domain.split(".")[0].capitalize() if domain else "Link"
    except Exception:
        return "Link"


def absolute_url(base: str, url: str) -> str:
    return urljoin(base, (url or "").strip())


def unique_links(links: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for url in links:
        if not url:
            continue
        key = url.split("#")[0]
        if key in seen:
            continue
        seen.add(key)
        out.append(url)
    return out


def extract_links(
    source: str | Node,
    base_url: str = "",
    *,
    include_unknown: bool = False,
    skip_domains: Iterable[str] = (),
) -> list[DownloadLink]:
    """Collect download links from an HTML string or DOM node.

    By default only links to known file hosts / containers are returned.
    ``include_unknown=True`` also returns other external links (useful for
    intermediate pages such as shorteners).
    """
    root = parse(source) if isinstance(source, str) else source
    skip = {d.lower() for d in skip_domains}
    if base_url:
        try:
            skip.add(urlparse(base_url).netloc.lower().removeprefix("www."))
        except Exception:
            pass

    results: list[DownloadLink] = []
    seen: set[str] = set()

    candidates: list[tuple[str, str]] = []
    for anchor in root.select("a[href]"):
        href = (anchor.get("href") or "").strip()
        if href:
            candidates.append((href, anchor.text))
    for node in root.select("[data-url], [data-href]"):
        href = (node.get("data-url") or node.get("data-href") or "").strip()
        if href:
            candidates.append((href, node.text))

    for href, label in candidates:
        if href.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue
        url = absolute_url(base_url, href) if base_url else href
        url = html_module.unescape(url)
        if not url.lower().startswith(("http://", "https://", "magnet:")):
            continue
        if url in seen:
            continue

        host = guess_host(url)
        if host is None:
            if not include_unknown:
                continue
            try:
                domain = urlparse(url).netloc.lower().removeprefix("www.")
            except Exception:
                continue
            if not domain or any(domain.endswith(skip_domain) for skip_domain in skip):
                continue
            if any(domain.endswith(ignored) for ignored in _IGNORE_DOMAINS):
                continue
            kind = "page"
        else:
            kind = host.kind
            if any(urlparse(url).netloc.lower().removeprefix("www.").endswith(s) for s in skip):
                continue

        seen.add(url)
        clean_label = clean_text(label) or _label_from_url(url)
        if clean_label.lower().startswith(("http://", "https://")):
            clean_label = _label_from_url(url)
        results.append(DownloadLink(
            url=url,
            label=clean_label,
            host=host.name if host else host_name(url),
            kind=kind,
        ))
    return results


def _label_from_url(url: str) -> str:
    try:
        path = urlparse(url).path.rstrip("/")
        name = path.rsplit("/", 1)[-1]
        return name or host_name(url)
    except Exception:
        return host_name(url)


_PASSWORD_PATTERNS = (
    r"(?:rar|zip|7z|archive|extract(?:ion)?|unrar)\s*(?:password|pass(?:word)?)\s*[:\-–=|]\s*([^\s<>\"']{2,80})",
    r"(?:password|pass(?:word)?)\s*[:\-–=|]\s*([^\s<>\"']{2,80})",
    r"(?:pw|pwd)\s*[:\-–=|]\s*([^\s<>\"']{2,80})",
)

_PASSWORD_BAD = {
    "protected", "required", "is", "not", "for", "the", "from", "page", "file",
    "files", "will", "you", "need", "use", "below", "above", "here", "none",
    "no", "yes", "and", "or", "with", "without", "this", "that",
}

_DOMAIN_TOKEN = re.compile(r"[（(]([A-Za-z0-9][A-Za-z0-9.\-]{2,60}\.(?:com|net|org|to|io|cc|xyz|site|me|co|tv|link|club|top|vip))[)）]", re.I)


def find_passwords(text: str) -> list[str]:
    """Extract likely archive passwords from page text."""
    if not text:
        return []
    found: list[str] = []
    seen: set[str] = set()

    def add(value: str) -> None:
        candidate = value.strip().strip("()[]{}.,;:!?\"'”’")
        candidate = candidate.replace("&nbsp;", " ").strip()
        if not candidate or len(candidate) > 64:
            return
        low = candidate.lower()
        if low in _PASSWORD_BAD or low.startswith("http"):
            return
        if candidate.isdigit() and len(candidate) < 5:
            return  # comment counters like "774", not archive passwords
        if not re.search(r"[A-Za-z0-9]", candidate):
            return
        if candidate not in seen:
            seen.add(candidate)
            found.append(candidate)

    for pattern in _PASSWORD_PATTERNS:
        for match in re.finditer(pattern, text, re.I):
            add(match.group(1))
    for match in _DOMAIN_TOKEN.finditer(text):
        add(match.group(1))
    return found


def find_size(text: str) -> str | None:
    """Find something like ``12.4 GB`` (or ``2.73 G``) in a text blob."""
    match = re.search(r"\b(\d+(?:[.,]\d+)?)\s?(KB?|MB?|GB?|TB?)\b", text or "", re.I)
    if not match:
        return None
    number, unit = match.group(1), match.group(2).upper()
    if len(unit) == 1:
        unit += "B"
    return f"{number} {unit}"


def find_largest_size(text: str) -> str | None:
    """Return the largest size mentioned in ``text``.

    Detail pages often mention update/patch sizes before the game size.  The
    largest value is usually the main download.
    """
    best: tuple[float, str] | None = None
    for match in re.finditer(r"\b(\d+(?:[.,]\d+)?)\s?(KB?|MB?|GB?|TB?)\b", text or "", re.I):
        number, unit = match.group(1), match.group(2).upper()
        if len(unit) == 1:
            unit += "B"
        multiplier = {"KB": 1, "MB": 1024, "GB": 1024 ** 2, "TB": 1024 ** 3}.get(unit, 1)
        try:
            value = float(number.replace(",", ".")) * multiplier
        except ValueError:
            continue
        if best is None or value > best[0]:
            best = (value, f"{number} {unit}")
    return best[1] if best else None


_QUERY_STOPWORDS = {
    "the", "and", "for", "with", "from", "game", "games", "ps5", "ps4",
    "ps3", "ps2", "pc", "switch", "xbox", "edition", "deluxe",
}

_TITLE_NOISE = {
    "the", "a", "an", "and", "of", "for", "with", "in", "on", "to", "from",
    "usa", "europe", "japan", "asia", "world", "pal", "ntsc", "region",
    "en", "fr", "de", "es", "it", "nl", "pt", "ru", "pl", "ja", "ko", "zh",
    "multi", "multilanguage", "english", "french", "german", "spanish",
    "italian", "japanese", "undub", "translated", "translation", "redump",
    "rom", "roms", "iso", "bin", "cue", "zip", "rar", "7z", "torrent",
    "repack", "version", "ver", "v", "rev", "revision", "beta", "demo",
    "proto", "unl", "kiosk", "download", "downloads", "free", "full",
    "game", "games", "edition", "fix", "update", "dlc",
    "ps1", "ps2", "ps3", "ps4", "ps5", "psp", "vita", "xbox", "switch",
    "wii", "pc", "console", "emulator", "nsp", "xci", "pkg", "iso",
}

_NUMERAL_RE = re.compile(r"^(?:\d+|[ivx]{1,4})$", re.I)


def _normalise(text: str) -> str:
    text = unicodedata.normalize("NFKD", unquote(text or ""))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return text.lower().replace("&", " and ").replace("+", " ")


def title_tokens(text: str) -> set[str]:
    """Significant tokens used to check whether a link belongs to a game."""
    tokens = re.findall(r"[a-z0-9]+", _normalise(text))
    return {token for token in tokens if token not in _TITLE_NOISE}


@lru_cache(maxsize=256)
def _query_match_tokens(query: str) -> tuple[str, ...]:
    return tuple(
        token for token in re.findall(r"[a-z0-9]+", _normalise(query))
        if len(token) > 2 and token not in _QUERY_STOPWORDS
    )


def result_matches_query(title: str, url: str, query: str) -> bool:
    """Cheap relevance check for fuzzy site searches."""
    tokens = _query_match_tokens(query)
    if not tokens:
        return True
    words = set(re.findall(r"[a-z0-9]+", _normalise(f"{title} {url}")))
    matches = len({token for token in tokens if token in words})
    needed = 2 if len(tokens) >= 2 else 1
    return matches >= min(needed, len(tokens))


def _numeral_value(token: str) -> int | None:
    if token.isdigit():
        return int(token)
    roman = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6,
             "vii": 7, "viii": 8, "ix": 9, "x": 10}
    return roman.get(token.lower())


def link_matches_title(link: "DownloadLink", title: str) -> bool:
    """True when a link's label/URL plausibly belongs to ``title``.

    Used by sources whose detail pages list several games (e.g. ROMSFUN).
    """
    wanted = title_tokens(title)
    if not wanted:
        return True
    found = title_tokens(f"{link.label or ''} {link.url or ''}")
    if not wanted.issubset(found):
        return False
    title_numerals = {
        value for value in (_numeral_value(token) for token in wanted if _NUMERAL_RE.match(token))
        if value is not None
    }
    # Only the URL/filename counts for numerals; labels often contain sizes
    # like "Download Now (2.73 G)" that are not part of the game title.
    path_tokens = title_tokens(unquote(urlparse(link.url or "").path))
    link_numerals = {
        value for value in (_numeral_value(token) for token in path_tokens if _NUMERAL_RE.match(token))
        if value is not None
    }
    # "Kingdom Hearts: Final Mix" must not match "Kingdom Hearts II: Final Mix".
    return link_numerals.issubset(title_numerals)


def guess_platform(*texts: str | None) -> str | None:
    blob = " ".join(t for t in texts if t).lower()
    checks = [
        ("ps5", "PS5"), ("playstation 5", "PS5"),
        ("ps4", "PS4"), ("playstation 4", "PS4"),
        ("ps3", "PS3"), ("playstation 3", "PS3"),
        ("ps vita", "PS Vita"), ("psvita", "PS Vita"),
        ("psp", "PSP"), ("ps2", "PS2"), ("playstation 2", "PS2"),
        ("nintendo switch", "Switch"), ("switch", "Switch"),
        ("xbox 360", "Xbox"), ("xbox", "Xbox"),
        ("wii u", "Wii"), ("wii", "Wii"),
        ("nsp", "Switch"), ("xci", "Switch"),
        ("pc game", "PC"), ("windows", "PC"),
    ]
    for needle, platform in checks:
        if needle in blob:
            return platform

    # Infer from URL slugs for ROM sites (/roms/nes/..., /roms/nintendo-switch/...).
    url_slugs = {
        "playstation-5": "PS5", "ps5": "PS5",
        "playstation-4": "PS4", "ps4": "PS4",
        "playstation-3": "PS3", "ps3": "PS3",
        "playstation-2": "PS2", "ps2": "PS2",
        "playstation-portable": "PSP", "psp": "PSP",
        "nintendo-switch": "Switch", "nintendo-switch-2": "Switch",
        "xbox-360": "Xbox", "xbox": "Xbox",
        "wii-u": "Wii", "wii": "Wii",
        "nes": "Retro", "snes": "Retro", "nintendo-64": "Retro", "n64": "Retro",
        "game-boy": "Retro", "game-boy-color": "Retro", "game-boy-advance": "Retro",
        "gba": "Retro", "gbc": "Retro", "nintendo-ds": "Retro", "nds": "Retro",
        "nintendo-3ds": "Retro", "3ds": "Retro", "gamecube": "Retro",
        "nintendo-gamecube": "Retro", "nintendo-wii-u": "Wii", "playstation-1": "Retro",
        "mame": "Retro", "gameboy": "Retro", "gameboy-color": "Retro",
        "gameboy-advance": "Retro",
        "sega-genesis": "Retro", "sega-master-system": "Retro", "dreamcast": "Retro",
        "arcade": "Retro",
    }
    from urllib.parse import urlparse
    for text in texts:
        if not text or not str(text).lower().startswith("http"):
            continue
        path = urlparse(str(text)).path.lower()
        for slug, platform in url_slugs.items():
            if f"/{slug}/" in path:
                return platform
    return None


class PluginContext:
    """Object passed to every plugin method.

    Attributes
    ----------
    http : HttpClient
        Shared HTTP client with cookies, retries and Cloudflare detection.
    config : dict
        User options for this plugin (from config.json).
    log : logging.Logger
        Logger that writes to the app log file.
    """

    def __init__(self, http, config: dict | None = None, logger=None, app_version: str = "") -> None:
        self.http = http
        self.config = config or {}
        self.log = logger or logging.getLogger("gamedock.plugin")
        self.app_version = app_version
        self.cache: dict = {}

    def option(self, key: str, default=None):
        return self.config.get(key, default)

    def page(self, url: str, **kwargs) -> "Page":
        response = self.http.get(url, **kwargs)
        return Page(response.text, response.url)

    def fetch(self, url: str, **kwargs):
        return self.http.get(url, **kwargs)


class Plugin:
    """Base class for download-site plugins.

    Subclass it, set the metadata attributes and implement :meth:`search`
    (and normally :meth:`details`).  Only ``id``, ``name`` and ``search`` are
    required, everything else is optional.
    """

    #: unique, lowercase identifier (letters, digits, dash, underscore)
    id: str = ""
    #: display name used in the UI
    name: str = ""
    #: site root, used for relative links and "open page"
    base_url: str = ""
    homepage: str = ""
    description: str = ""
    version: str = "1.0"
    author: str = ""
    #: accent colour for the source badge
    color: str = "#7c6cff"
    #: platforms this source covers, e.g. ("PS5", "PS4", "PC")
    platforms: tuple[str, ...] = ()
    supports_search: bool = True
    #: default user options, shown in the Plugins view
    options: dict = {}

    def search(self, ctx: PluginContext, query: str, platform: str | None = None, page: int = 1) -> list[SearchResult]:
        """Return search results for ``query``.  Empty query means 'latest'."""
        raise NotImplementedError

    def latest(self, ctx: PluginContext, platform: str | None = None, page: int = 1) -> list[SearchResult]:
        return self.search(ctx, "", platform, page)

    def details(self, ctx: PluginContext, result: SearchResult) -> GameDetails:
        """Return download links for one search result."""
        raise NotImplementedError

    def matches(self, url: str) -> bool:
        """Whether this plugin can handle a direct URL (used by 'resolve URL')."""
        if not self.base_url:
            return False
        host = urlparse(self.base_url).netloc.lower().removeprefix("www.")
        return host and host in urlparse(url).netloc.lower()

    def __repr__(self) -> str:
        return f"<Plugin {self.id}>"


class Page:
    """Convenience wrapper around a fetched HTML page."""

    def __init__(self, html_text: str, url: str = "") -> None:
        self.url = url
        self.html = html_text or ""
        self.dom = parse(self.html)

    @property
    def text(self) -> str:
        return self.dom.text

    @property
    def title(self) -> str:
        node = self.dom.find("title")
        if node and node.text:
            return node.text
        heading = self.dom.find("h1")
        return heading.text if heading else ""

    def meta(self, property_name: str) -> str | None:
        for node in self.dom.select("meta"):
            if (node.get("property") or node.get("name") or "").lower() == property_name.lower():
                return node.get("content")
        return None

    @property
    def cover(self) -> str | None:
        value = self.meta("og:image") or self.meta("twitter:image")
        if not value:
            image = self.dom.find("article img") or self.dom.find("img")
            if image:
                value = image.get("data-src") or image.get("src")
        if not value:
            return None
        value = str(value).strip()
        if value.startswith("//"):
            return "https:" + value
        if value and not value.lower().startswith(("http://", "https://", "data:")):
            return urljoin(self.url or "", value)
        return value or None

    def links(self, **kwargs) -> list[DownloadLink]:
        return extract_links(self.dom, self.url or "", **kwargs)

    def passwords(self) -> list[str]:
        return find_passwords(self.text)


# --------------------------------------------------------------------- helpers
def _wp_get(ctx, url: str, params: dict) -> list[dict]:
    """GET a WordPress REST collection, treating out-of-range pages as empty."""
    response = ctx.http.get(url, params=params)
    if response.status == 400:
        # WP returns 400 rest_post_invalid_page_number past the last page.
        return []
    if not response.ok:
        from .net import HttpError
        raise HttpError(f"HTTP {response.status} for {url}")
    data = response.json()
    return data if isinstance(data, list) else []


def wp_posts(ctx, base: str, query: str, per_page: int = 24, post_type: str = "posts",
             page: int = 1) -> list[dict]:
    """Search a WordPress site through its public REST API."""
    params = {
        "search": query,
        "per_page": str(per_page),
        "page": str(max(1, page)),
        "_fields": "link,title,excerpt,date,featured_media,jetpack_featured_media_url",
    }
    if post_type != "posts":
        params["type"] = post_type
    return _wp_get(ctx, f"{base.rstrip('/')}/wp-json/wp/v2/{post_type}", params)


def wp_search(ctx, base: str, query: str, per_page: int = 24, page: int = 1) -> list[dict]:
    """Search all content types on a WordPress site (posts, pages, CPTs)."""
    return _wp_get(ctx, f"{base.rstrip('/')}/wp-json/wp/v2/search", {
        "search": query,
        "per_page": str(per_page),
        "page": str(max(1, page)),
        "subtype": "any",
    })


def wp_recent(ctx, base: str, per_page: int = 24, page: int = 1) -> list[dict]:
    """Latest posts of a WordPress site."""
    return _wp_get(ctx, f"{base.rstrip('/')}/wp-json/wp/v2/posts", {
        "per_page": str(per_page),
        "page": str(max(1, page)),
        "orderby": "date",
        "order": "desc",
        "_fields": "link,title,excerpt,date,featured_media,jetpack_featured_media_url",
    })


def sitemap_urls(
    ctx,
    sitemaps: str | Iterable[str],
    cache_key: str,
    *,
    include: str | None = None,
    max_sitemaps: int = 40,
    ttl_hours: float = 12.0,
) -> list[str]:
    """Collect page URLs from one or more XML sitemaps (cached on disk).

    ``sitemaps`` may be a sitemap index (the child sitemaps are followed) or a
    list of post sitemaps.  This is a reliable way to search sites whose HTML
    search is protected by a bot check (for example IGG Games).

    ``include`` is an optional regular expression that page URLs must match.
    """
    import json
    import time
    from pathlib import Path

    from .paths import CACHE_DIR

    if isinstance(sitemaps, str):
        sitemaps = [sitemaps]
    sitemaps = [url for url in sitemaps if url]
    if not sitemaps:
        return []

    cache_dir = Path(CACHE_DIR) / "sitemaps"
    cache_file = cache_dir / f"{re.sub(r'[^a-zA-Z0-9_.-]', '_', cache_key)}.json"
    fresh_after = time.time() - max(0.0, ttl_hours) * 3600
    cached: list[str] = []
    try:
        if cache_file.exists():
            payload = json.loads(cache_file.read_text(encoding="utf-8"))
            cached = [str(url) for url in payload.get("urls") or []]
            if float(payload.get("stamp") or 0) > fresh_after and cached:
                return cached
    except Exception:
        cached = []

    pattern = re.compile(include) if include else None
    pages: list[str] = []
    seen: set[str] = set()
    first_error: Exception | None = None
    queue = list(sitemaps)
    visited_sitemaps = 0

    def add(page_url: str) -> None:
        if not page_url or not page_url.startswith("http"):
            return
        if pattern and not pattern.search(page_url):
            return
        if page_url in seen:
            return
        seen.add(page_url)
        pages.append(page_url)

    while queue and visited_sitemaps < max_sitemaps:
        url = queue.pop(0)
        visited_sitemaps += 1
        try:
            response = ctx.http.get(url, cache=True)
            locs = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", response.text, re.I)
        except Exception as exc:
            first_error = first_error or exc
            continue
        if not locs:
            continue
        # A sitemap index points at child sitemaps.
        children = [loc for loc in locs if re.search(r"\.xml(?:\.gz)?(?:\?|$)", loc, re.I)]
        if len(children) == len(locs):
            for loc in children[:max_sitemaps]:
                queue.append(html_module.unescape(loc))
            continue
        for loc in locs:
            add(html_module.unescape(loc))

    if pages:
        try:
            cache_dir.mkdir(parents=True, exist_ok=True)
            tmp = cache_file.with_suffix(".tmp")
            tmp.write_text(
                json.dumps({"stamp": time.time(), "urls": pages}, ensure_ascii=False),
                encoding="utf-8",
            )
            tmp.replace(cache_file)
        except Exception:
            pass
        return pages
    if cached:
        return cached
    if first_error is not None:
        raise first_error
    return []


def sitemap_search(
    ctx,
    sitemaps: str | Iterable[str],
    cache_key: str,
    query: str,
    *,
    per_page: int = 24,
    page: int = 1,
    include: str | None = None,
    ttl_hours: float = 12.0,
) -> list[str]:
    """Rank sitemap URLs by how well their slug matches ``query``."""
    urls = sitemap_urls(
        ctx, sitemaps, cache_key, include=include, ttl_hours=ttl_hours
    )
    tokens = [
        token for token in re.findall(r"[a-z0-9]+", _normalise(query))
        if len(token) > 2 and token not in _QUERY_STOPWORDS
    ]
    scored: list[tuple[int, int, str]] = []
    for url in urls:
        haystack = _normalise(unquote(urlparse(url).path))
        if tokens:
            score = sum(1 for token in tokens if token in haystack)
            if score < min(2, len(tokens)):
                continue
        else:
            score = 0
        # Prefer shorter, more specific slugs and pages that start with the title.
        scored.append((-score, len(haystack), url))
    if not tokens:
        scored = [(0, 0, url) for url in urls]
    scored.sort()
    start = max(0, (max(1, int(page or 1)) - 1) * per_page)
    return [url for _, _, url in scored[start:start + per_page]]


def b64_html(payload: str) -> str:
    """Decode a base64 encoded HTML fragment (including non-ASCII text)."""
    import base64
    import binascii

    compact = "".join((payload or "").split())
    if not compact:
        return ""
    try:
        raw = base64.b64decode(compact + "=" * (-len(compact) % 4), validate=False)
    except (binascii.Error, ValueError):
        return ""
    for encoding in ("utf-8", "utf-8-sig"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    try:
        return raw.decode("latin-1").encode("latin-1").decode("utf-8", "replace")
    except Exception:
        return raw.decode("utf-8", "replace")


def dedupe_links(links: list[DownloadLink]) -> list[DownloadLink]:
    seen: set[str] = set()
    out: list[DownloadLink] = []
    for link in links:
        key = link.url
        if key.lower().startswith("magnet:"):
            match = re.search(r"btih:([a-z0-9]+)", key, re.I)
            if match:
                key = "magnet:" + match.group(1).lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(link)
    return out


def clean_html(value: str | None) -> str:
    return clean_text(value)


def strip_tags(value: str | None) -> str:
    return clean_text(value)


def unescape(value: str) -> str:
    return html_module.unescape(value or "")


__all__ = [
    "Plugin", "PluginContext",
    "SearchResult", "DownloadLink", "GameDetails",
    "Host", "HOSTS", "guess_host", "host_name",
    "Page", "parse", "Node",
    "extract_links", "find_passwords", "find_size", "find_largest_size", "guess_platform",
    "result_matches_query", "title_tokens", "link_matches_title",
    "absolute_url", "unique_links", "clean_text", "clean_html", "strip_tags",
    "unescape", "normalise_platform", "PLATFORMS",
    "wp_posts", "wp_search", "wp_recent", "b64_html", "dedupe_links",
    "sitemap_urls", "sitemap_search",
]
