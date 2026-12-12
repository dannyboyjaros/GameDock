"""pyLoad integration through its HTTP API."""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request

from ..sendresult import SendResult
from .base import DownloaderField, DownloaderPlugin, DownloaderStatus


class PyLoad(DownloaderPlugin):
    id = "pyload"
    name = "pyLoad"
    description = "pyLoad / pyLoad-NG HTTP API (local or remote)."
    color = "#14b8a6"
    homepage = "https://pyload.net/"
    hint = "Enable the pyLoad web interface and use its API URL; usually http://127.0.0.1:8000."
    fields = (
        DownloaderField("url", "pyLoad URL", "http://127.0.0.1:8000",
                        placeholder="http://127.0.0.1:8000"),
        DownloaderField("username", "Username", "pyload"),
        DownloaderField("password", "Password", "", kind="password"),
        DownloaderField("folder", "Destination folder", "", kind="folder",
                        hint="Optional pyLoad download folder."),
    )

    def base_url(self, options: dict) -> str:
        return str(self.option(options, "url", "http://127.0.0.1:8000")).rstrip("/")

    def _request(self, options: dict, path: str, data: dict | None = None,
                 timeout: float = 10.0, cookie: str = "") -> tuple[int, str, str]:
        url = f"{self.base_url(options)}{path}"
        body = urllib.parse.urlencode(data).encode("utf-8") if data is not None else None
        headers = {"Accept": "application/json,text/plain,*/*"}
        if data is not None:
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        if cookie:
            headers["Cookie"] = cookie
        request = urllib.request.Request(url, data=body, headers=headers,
                                         method="POST" if data is not None else "GET")
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw = response.read().decode("utf-8", "replace")
                set_cookie = response.headers.get("Set-Cookie") or ""
                return response.status, raw, set_cookie
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", "replace") if hasattr(exc, "read") else ""
            return exc.code, raw, exc.headers.get("Set-Cookie", "") if exc.headers else ""
        except Exception as exc:
            raise RuntimeError(str(exc)) from exc

    def status(self, config, options: dict) -> DownloaderStatus:
        for path in ("/api/getServerStatus", "/api/status", "/api/"):
            try:
                code, text, _ = self._request(options, path, timeout=3.0)
            except Exception as exc:
                return DownloaderStatus(self.id, False, "pyLoad not reachable", str(exc))
            if 200 <= code < 300:
                label = "pyLoad connected"
                detail = self.base_url(options)
                try:
                    data = json.loads(text)
                    if isinstance(data, dict):
                        detail = f"{detail} · {data.get('status') or data.get('version') or 'online'}"
                except Exception:
                    pass
                return DownloaderStatus(self.id, True, label, detail)
        return DownloaderStatus(self.id, False, "pyLoad API not found",
                                f"Tried {self.base_url(options)}/api/")

    def send(self, config, options, package, urls, passwords, source_url="", download_dir=""):
        username = str(self.option(options, "username", "pyload") or "")
        password = str(self.option(options, "password", "") or "")
        folder = (download_dir or self.option(options, "folder", "") or "").strip()
        try:
            code, text, set_cookie = self._request(
                options, "/api/login", {"username": username, "password": password}
            )
        except Exception as exc:
            return SendResult(False, self.id, "Could not reach pyLoad", str(exc))
        if not (200 <= code < 300):
            return SendResult(False, self.id, f"pyLoad login failed ({code})", text[:250])

        session = ""
        try:
            data = json.loads(text)
            if isinstance(data, str):
                session = data
            elif isinstance(data, dict):
                session = str(data.get("session") or data.get("sid") or "")
        except Exception:
            session = text.strip().strip('"')
        cookie = ""
        if set_cookie:
            cookie = set_cookie.split(";", 1)[0].strip()
        if session and not cookie:
            cookie = f"session={session}"

        common = {
            "name": package,
            "links": "\n".join(urls),
            "dest": folder,
        }
        if passwords:
            common["password"] = passwords[0]
        if session:
            common["session"] = session
        variants = [
            common,
            {"add_name": package, "add_links": "\n".join(urls), "add_dest": folder,
             **({"session": session} if session else {})},
            {"name": package, "links": json.dumps(urls), "dest": folder,
             **({"session": session} if session else {})},
        ]
        last = ""
        for payload in variants:
            try:
                code, text, _ = self._request(options, "/api/addPackage", payload,
                                              cookie=cookie)
            except Exception as exc:
                last = str(exc)
                continue
            last = text[:300]
            if 200 <= code < 300 and not any(
                marker in text.lower() for marker in ('"false"', "'false'", "error")
            ):
                return SendResult(True, self.id, f"Sent {len(urls)} link(s) to pyLoad",
                                  f"package: {package}")
        return SendResult(False, self.id, "pyLoad rejected the package", last)


PLUGIN = PyLoad()
