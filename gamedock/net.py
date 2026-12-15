"""HTTP client used by plugins and the app.

Uses ``curl_cffi`` when available (best chance against Cloudflare / TLS
fingerprinting), and falls back to ``requests`` and finally ``urllib``.
Sessions are kept per (thread, host) so plugins can be searched in parallel.
"""

from __future__ import annotations

import json
import re
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlparse, urlencode, parse_qsl, urlunparse

DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

_BLOCK_MARKERS = (
    "just a moment",
    "attention required",
    "enable javascript and cookies to continue",
    "cf-browser-verification",
    "cf_chl_opt",
    "checking your browser",
    "ddos-guard",
)


class HttpError(Exception):
    """Raised when a request fails."""


class BlockedError(HttpError):
    """Raised when a site serves a bot-protection challenge."""


@dataclass
class Response:
    status: int
    url: str
    headers: dict[str, str] = field(default_factory=dict)
    content: bytes = b""
    _text: str | None = None

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300

    @property
    def text(self) -> str:
        if self._text is not None:
            return self._text
        charset = ""
        ctype = self.headers.get("content-type") or self.headers.get("Content-Type") or ""
        match = re.search(r"charset=[\"']?([\w-]+)", ctype, re.I)
        if match:
            charset = match.group(1)
        if not charset:
            head = self.content[:2048].decode("ascii", "ignore")
            match = re.search(r"charset=[\"']?([\w-]+)", head, re.I)
            if match:
                charset = match.group(1)
        for enc in filter(None, (charset, "utf-8", "cp1252", "latin-1")):
            try:
                self._text = self.content.decode(enc)
                break
            except (UnicodeDecodeError, LookupError):
                continue
        if self._text is None:
            self._text = self.content.decode("utf-8", "replace")
        return self._text

    def json(self):
        text = self.text.strip()
        if text.startswith(")]}',"):
            text = text.split("\n", 1)[-1]
        return json.loads(text)

    def __repr__(self) -> str:
        return f"<Response {self.status} {self.url[:80]}>"


class _Cache:
    def __init__(self, ttl: float = 300, size: int = 192, max_bytes: int = 64_000_000) -> None:
        self.ttl = ttl
        self.size = size
        self.max_bytes = max_bytes
        self._data: OrderedDict[str, tuple[float, Response]] = OrderedDict()
        self._bytes = 0
        self._lock = threading.Lock()

    def get(self, key: str) -> Response | None:
        with self._lock:
            item = self._data.get(key)
            if not item:
                return None
            stamp, response = item
            if time.time() - stamp > self.ttl:
                self._data.pop(key, None)
                self._bytes -= len(response.content)
                return None
            self._data.move_to_end(key)
            return response

    def put(self, key: str, response: Response) -> None:
        with self._lock:
            previous = self._data.pop(key, None)
            if previous is not None:
                self._bytes -= len(previous[1].content)
            # A single huge page should not push everything else out of the
            # cache; it is still returned to the caller, just not stored.
            if len(response.content) > self.max_bytes // 4:
                return
            self._data[key] = (time.time(), response)
            self._data.move_to_end(key)
            self._bytes += len(response.content)
            while len(self._data) > self.size or self._bytes > self.max_bytes:
                _key, (_stamp, evicted) = self._data.popitem(last=False)
                self._bytes -= len(evicted.content)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()
            self._bytes = 0


class HttpClient:
    def __init__(
        self,
        timeout: float = 25.0,
        proxy: str | None = None,
        user_agent: str = DEFAULT_UA,
        cache_ttl: float = 300.0,
    ) -> None:
        self.timeout = timeout
        self.proxy = proxy
        self.user_agent = user_agent
        self._local = threading.local()
        self._warmed: set[str] = set()
        self._warm_lock = threading.Lock()
        self.cache = _Cache(cache_ttl)
        self._backend = self._detect_backend()

    # ------------------------------------------------------------------ setup
    @staticmethod
    def _detect_backend() -> str:
        import importlib.util
        if importlib.util.find_spec("curl_cffi") is not None:
            return "curl_cffi"
        if importlib.util.find_spec("requests") is not None:
            return "requests"
        return "urllib"

    @property
    def backend(self) -> str:
        return self._backend

    def _proxies(self) -> dict[str, str] | None:
        if not self.proxy:
            return None
        return {"http": self.proxy, "https": self.proxy}

    def _session(self, url: str):
        store = getattr(self._local, "sessions", None)
        if store is None:
            store = self._local.sessions = {}
        host = urlparse(url).netloc
        session = store.get(host)
        if session is None:
            if self._backend == "curl_cffi":
                from curl_cffi import requests as curl_requests
                session = curl_requests.Session(impersonate="chrome")
                session.headers.update({
                    "Accept-Language": "en-US,en;q=0.9",
                    "User-Agent": self.user_agent,
                })
            elif self._backend == "requests":
                import requests
                session = requests.Session()
                session.headers.update({
                    "User-Agent": self.user_agent,
                    "Accept-Language": "en-US,en;q=0.9",
                })
            else:
                session = None
            store[host] = session
        return session

    # --------------------------------------------------------------- requests
    def request(
        self,
        method: str,
        url: str,
        *,
        params: dict | None = None,
        data: dict | None = None,
        json_body=None,
        headers: dict[str, str] | None = None,
        allow_redirects: bool = True,
        timeout: float | None = None,
        referer: str | None = None,
        cache: bool = False,
        retries: int = 1,
    ) -> Response:
        if params:
            parsed = urlparse(url)
            query = parse_qsl(parsed.query, keep_blank_values=True)
            query.extend((str(k), str(v)) for k, v in params.items() if v is not None)
            url = urlunparse(parsed._replace(query=urlencode(query)))

        req_headers = {
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/json;q=0.8,*/*;q=0.7",
            "Accept-Language": "en-US,en;q=0.9",
        }
        if referer:
            req_headers["Referer"] = referer
        if headers:
            req_headers.update(headers)

        cache_key = f"{method}:{url}"
        if cache:
            cached = self.cache.get(cache_key)
            if cached is not None:
                return cached

        host_root = "{0.scheme}://{0.netloc}/".format(urlparse(url))
        last_error: Exception | None = None
        result: Response | None = None

        for attempt in range(retries + 1):
            try:
                result = self._send(method, url, req_headers, data, json_body,
                                    allow_redirects, timeout)
            except Exception as exc:  # connection reset, timeout, DNS ...
                last_error = exc
                if attempt < retries:
                    time.sleep(0.8 + attempt)
                    continue
                raise HttpError(f"{method} {url} failed: {exc}") from exc

            if result.status in (403, 429, 503) and attempt < retries:
                # A normal browser first visits the homepage; do the same and
                # retry with a referer.  Helps with simple cookie walls.
                self._warm_up(host_root)
                req_headers.setdefault("Referer", host_root)
                time.sleep(1.2 + attempt)
                continue
            break

        if result is None:
            raise HttpError(f"{method} {url} failed: {last_error}")

        if result.status in (403, 429, 503) and self._looks_blocked(result):
            raise BlockedError(
                f"{urlparse(url).netloc} is protected by a bot check. "
                "Use the browser scan to open it in a real browser."
            )

        if cache and result.ok:
            self.cache.put(cache_key, result)
        return result

    def _send(
        self,
        method: str,
        url: str,
        headers: dict[str, str],
        data: dict | None,
        json_body,
        allow_redirects: bool,
        timeout: float | None,
    ) -> Response:
        timeout = timeout or self.timeout
        session = self._session(url)
        if self._backend == "urllib" or session is None:
            return self._send_urllib(method, url, headers, data, timeout)

        kwargs = {
            "headers": headers,
            "timeout": timeout,
            "allow_redirects": allow_redirects,
        }
        if data is not None:
            kwargs["data"] = data
        if json_body is not None:
            kwargs["json"] = json_body
        if self.proxy:
            kwargs["proxies"] = self._proxies()
        if self._backend == "requests" and method.upper() == "GET":
            kwargs.pop("data", None)

        response = session.request(method.upper(), url, **kwargs)
        raw_headers = {str(k).lower(): str(v) for k, v in response.headers.items()}
        return Response(
            status=int(response.status_code),
            url=str(getattr(response, "url", url)),
            headers=raw_headers,
            content=response.content or b"",
        )

    def _send_urllib(self, method, url, headers, data, timeout) -> Response:
        import urllib.request
        import urllib.error
        import gzip
        import zlib

        body = urlencode(data).encode() if data else None
        request = urllib.request.Request(url, data=body, headers=headers, method=method.upper())
        if self.proxy:
            handler = urllib.request.ProxyHandler(self._proxies() or {})
            opener = urllib.request.build_opener(handler)
        else:
            opener = urllib.request.build_opener()
        try:
            with opener.open(request, timeout=timeout) as resp:
                content = resp.read()
                if resp.headers.get("Content-Encoding") == "gzip":
                    content = gzip.decompress(content)
                elif resp.headers.get("Content-Encoding") == "deflate":
                    content = zlib.decompress(content)
                return Response(
                    status=resp.status,
                    url=resp.geturl(),
                    headers={k.lower(): v for k, v in resp.headers.items()},
                    content=content,
                )
        except urllib.error.HTTPError as exc:
            content = exc.read() if hasattr(exc, "read") else b""
            return Response(
                status=exc.code,
                url=url,
                headers={k.lower(): v for k, v in (exc.headers or {}).items()},
                content=content,
            )

    @staticmethod
    def _looks_blocked(response: Response) -> bool:
        snippet = response.text[:6000].lower()
        return any(marker in snippet for marker in _BLOCK_MARKERS)

    def _warm_up(self, root_url: str) -> None:
        with self._warm_lock:
            if root_url in self._warmed:
                return
            self._warmed.add(root_url)
        try:
            self._send("GET", root_url, {
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.7",
                "Accept-Language": "en-US,en;q=0.9",
                "User-Agent": self.user_agent,
            }, None, None, True, 20)
        except Exception:
            pass

    # --------------------------------------------------------------- helpers
    def get(self, url: str, **kwargs) -> Response:
        kwargs.setdefault("cache", True)
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs) -> Response:
        return self.request("POST", url, **kwargs)

    def get_json(self, url: str, **kwargs):
        kwargs.setdefault("cache", True)
        response = self.request("GET", url, **kwargs)
        if not response.ok:
            raise HttpError(f"HTTP {response.status} for {url}")
        return response.json()

    def follow(self, url: str, max_hops: int = 4, referer: str | None = None) -> str:
        """Follow HTTP redirects *and* simple JS/meta-refresh redirects."""
        current = url
        seen = {current}
        for _ in range(max_hops):
            try:
                response = self.request("GET", current, referer=referer, cache=True)
            except (HttpError, BlockedError):
                return current
            final = response.url or current
            if final != current and final not in seen:
                seen.add(final)
                current = final
                continue
            text = response.text[:20000]
            target = _find_redirect_target(text, current)
            if target and target not in seen:
                seen.add(target)
                current = target
                continue
            break
        return current


def _find_redirect_target(html_text: str, base: str) -> str | None:
    patterns = [
        r'<meta[^>]+http-equiv=["\']?refresh["\']?[^>]+content=["\'][^"\']*url=([^"\'>\s]+)',
        r'<meta[^>]+content=["\'][^"\']*url=([^"\'>\s]+)["\'][^>]+http-equiv=["\']?refresh',
        r'location\.href\s*=\s*["\']([^"\']+)["\']',
        r'location\.replace\(\s*["\']([^"\']+)["\']',
        r'window\.open\(\s*["\']([^"\']+)["\']',
        r'window\.location\s*=\s*["\']([^"\']+)["\']',
    ]
    for pattern in patterns:
        match = re.search(pattern, html_text, re.I)
        if match:
            target = urljoin(base, match.group(1).strip())
            if target.startswith("http"):
                return target
    return None
