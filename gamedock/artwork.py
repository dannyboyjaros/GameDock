"""Cover-art fallback lookup.

Many sources do not expose a cover in their search results.  When a card is
actually visible, GameDock tries to find box art from:

1. Steam's public store search (excellent for PC games, no API key)
2. Wikipedia's page images (console games, no API key)
3. The site's own ``og:image`` (exact art, one page request)

Results are cached on disk for a month, so a title is looked up only once.
"""

from __future__ import annotations

import json
import logging
import os
import re
import tempfile
import threading
import time
from pathlib import Path

from .net import HttpClient
from .paths import CACHE_DIR
from .sdk import Page, title_tokens

log = logging.getLogger(__name__)

_HIT_TTL = 30 * 24 * 3600
_MISS_TTL = 3 * 24 * 3600


def clean_title(title: str) -> str:
    text = (title or "").replace("&amp;", "&")
    text = re.sub(r"^\s*\d+\s*[-.)]\s*", "", text)               # "977- "
    text = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", text)            # [DODI Repack], (...)
    text = text.split(" + ")[0]                                   # "+ 9 DLCs/Bonuses"
    text = re.sub(r"\bMULTi\d+\b|\bElAmigos\b|\bCODEX\b|\bDODI\b|\bFitGirl\b",
                  " ", text, flags=re.I)
    text = re.sub(r"\b(?:PS[1-5]|PSP|PS\s?Vita|Switch|Xbox(?:\s?360)?|Wii\s?U?|PC)\b",
                  " ", text, flags=re.I)
    text = re.sub(r"\b(?:NSP|XCI|PKG|ISO|ROM|Repack|Free Download|Download)\b",
                  " ", text, flags=re.I)
    # Versions/builds, but keep numbers that are part of titles (2.8, 1.5, GTA V).
    text = re.sub(r"\b(?:v\.?\d+(?:\.\d+)+|build\s*\d+|version\s*\d+(?:[./]\d+)*)\b",
                  " ", text, flags=re.I)
    text = re.sub(r"[,–—-]\s*(?:v\.?\d|build|from|update|dlc|bonus|multiplayer|windows).*$",
                  " ", text, flags=re.I)
    text = re.sub(r"\b(?:DLCs?|Bonuses?|Bonus\s*OST|CrackFix|Windows\s*7\s*Fix|"
                  r"Multiplayer|Languages?)\b.*$", " ", text, flags=re.I)
    text = re.sub(r"\s+", " ", text).strip(" -:–—,/.")
    return text[:140]


def _overlap(a: str, b: str) -> float:
    left, right = title_tokens(a), title_tokens(b)
    if not left:
        return 0.0
    return len(left & right) / len(left)


def _match_title(query: str, candidate: str) -> bool:
    """True when a provider result is the same game (or its base game)."""
    left = title_tokens(query)
    right = title_tokens(candidate)
    if not left or not right:
        return False
    if left.issubset(right):
        return True
    # The result may be a shorter base title: "Kingdom Hearts" for
    # "Kingdom Hearts: Final Mix".  Requiring two words avoids "The Guy Game"
    # matching "The Last Guy".
    if len(right) >= 2 and left.issuperset(right):
        return True
    return _overlap(query, candidate) >= 0.75


class ArtworkFinder:
    def __init__(self, cache_path: Path | None = None) -> None:
        self.http = HttpClient(timeout=10, cache_ttl=3600)
        self.cache_path = Path(cache_path or (CACHE_DIR / "artwork.json"))
        self._lock = threading.Lock()
        self._cache: dict[str, dict] = self._load()

    # ------------------------------------------------------------------ cache
    def _load(self) -> dict:
        try:
            if self.cache_path.exists():
                data = json.loads(self.cache_path.read_text(encoding="utf-8"))
                return data if isinstance(data, dict) else {}
        except Exception:
            pass
        return {}

    def _save(self) -> None:
        try:
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            # Serialize under the lock: lookups run on several threads and
            # json.dumps() must not iterate a dict that another thread mutates.
            with self._lock:
                payload = json.dumps(self._cache, ensure_ascii=False)
            fd, tmp = tempfile.mkstemp(prefix="artwork-", suffix=".json", dir=str(self.cache_path.parent))
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(payload)
            os.replace(tmp, self.cache_path)
        except Exception as exc:
            log.debug("Could not save artwork cache: %s", exc)

    def _get(self, key: str) -> str | None:
        with self._lock:
            item = self._cache.get(key)
        if not item:
            return None
        age = time.time() - float(item.get("time", 0))
        url = item.get("url") or ""
        if url and age < _HIT_TTL:
            return url
        if not url and age < _MISS_TTL:
            return ""
        return None

    def _put(self, key: str, url: str | None) -> None:
        with self._lock:
            self._cache[key] = {"url": url or "", "time": time.time()}
        self._save()

    # -------------------------------------------------------------------- find
    def find(self, title: str, platform: str | None = None, source_url: str = "") -> str | None:
        clean = clean_title(title)
        if not clean:
            return None
        key = f"{clean.lower()}|{(platform or '').lower()}"
        cached = self._get(key)
        if cached is not None:
            return cached or None

        variants = [clean]
        for separator in (":", " - "):
            if separator in clean:
                base = clean.split(separator, 1)[0].strip()
                if len(base) > 3 and base not in variants:
                    variants.append(base)

        for variant in variants:
            candidates: list[str] = []
            if (platform or "").upper() in ("PC", ""):
                candidates += [self._steam(variant), self._wikipedia(variant, platform)]
            else:
                candidates += [self._wikipedia(variant, platform), self._steam(variant)]
            for url in candidates:
                if url and self._available(url):
                    self._put(key, url)
                    return url

        if source_url:
            og = self._page_og(source_url)
            if og:
                self._put(key, og)
                return og
        self._put(key, None)
        return None

    def _available(self, url: str) -> bool:
        try:
            response = self.http.request("HEAD", url, cache=False)
            return response.status == 200 and "image" in (response.headers.get("content-type") or "")
        except Exception:
            return False

    # ------------------------------------------------------------------ steam
    def _steam(self, title: str) -> str | None:
        try:
            data = self.http.get_json(
                "https://store.steampowered.com/api/storesearch/",
                params={"term": title, "l": "english", "cc": "US"},
            )
        except Exception:
            return None
        best = None
        best_score = 0.0
        for item in (data.get("items") or [])[:5]:
            if not _match_title(title, item.get("name", "")):
                continue
            score = _overlap(title, item.get("name", ""))
            if score > best_score:
                best, best_score = item, score
        if not best:
            return None
        app_id = best.get("id")
        if not app_id:
            return None
        return f"https://cdn.cloudflare.steamstatic.com/steam/apps/{app_id}/library_600x900.jpg"

    # -------------------------------------------------------------- wikipedia
    def _wikipedia(self, title: str, platform: str | None) -> str | None:
        query = f"{title} video game"
        try:
            data = self.http.get_json("https://en.wikipedia.org/w/api.php", params={
                "action": "query",
                "generator": "search",
                "gsrsearch": query,
                "gsrlimit": "4",
                "prop": "pageimages",
                "pithumbsize": "600",
                "pilicense": "any",
                "redirects": "1",
                "format": "json",
            })
        except Exception:
            return None
        pages = list(((data.get("query") or {}).get("pages") or {}).values())
        pages.sort(key=lambda page: page.get("index", 99))
        best_url = None
        best_score = 0.0
        for page in pages:
            thumb = (page.get("thumbnail") or {}).get("source")
            if not thumb:
                continue
            if re.search(r"(logo|icon|symbol|wordmark)", thumb, re.I):
                continue
            if not _match_title(title, page.get("title", "")):
                continue
            score = _overlap(title, page.get("title", ""))
            if platform and platform.lower() in (page.get("title") or "").lower():
                score += 0.1
            if score > best_score:
                best_score, best_url = score, thumb
        if best_url:
            best_url = re.sub(r"\?utm_[^&]+(&utm_[^&]+)*$", "", best_url)
        return best_url

    # ---------------------------------------------------------------- og:image
    def _page_og(self, source_url: str) -> str | None:
        try:
            response = self.http.get(source_url, timeout=12)
            if not response.ok:
                return None
            page = Page(response.text, source_url)
            value = page.meta("og:image") or page.meta("twitter:image")
            if value and value.startswith("http"):
                return value
        except Exception:
            pass
        return None


def thumbnail_url(url: str) -> str:
    """Ask WordPress' CDN for a card-sized image when possible."""
    if not url:
        return url
    if re.search(r"i[0-3]\.wp\.com/", url) and "w=" not in url:
        sep = "&" if "?" in url else "?"
        return f"{url}{sep}w=420&quality=75"
    return url
