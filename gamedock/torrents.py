"""Torrent hand-off: configured download manager, magnet handler or client APIs."""

from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

from .config import SecretStore
from .sendresult import SendResult

MODE_LABELS = {
    "download_manager": "Use configured download manager",
    "magnet": "Open magnet with the default torrent app",
    "qbittorrent": "qBittorrent Web UI",
    "transmission": "Transmission RPC",
    "deluge": "Deluge Web UI",
}


@dataclass
class TorrentStatus:
    mode: str
    connected: bool
    label: str
    detail: str = ""


def _request(url: str, data: bytes | None = None, headers: dict | None = None,
             timeout: float = 10.0) -> tuple[int, str, dict[str, str]]:
    request = urllib.request.Request(url, data=data, headers=headers or {},
                                     method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return (response.status, response.read().decode("utf-8", "replace"),
                    {k.lower(): v for k, v in response.headers.items()})
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace") if hasattr(exc, "read") else ""
        return exc.code, body, {k.lower(): v for k, v in (exc.headers or {}).items()}
    except Exception as exc:
        raise RuntimeError(str(exc)) from exc


def _open_external(url: str) -> None:
    if sys.platform == "win32":
        os.startfile(url)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", url])
    else:
        subprocess.Popen(["xdg-open", url])


class TorrentManager:
    def __init__(self, config, downloaders) -> None:
        self.config = config
        self.downloaders = downloaders

    @property
    def mode(self) -> str:
        value = str(self.config.get("torrent.mode", "download_manager") or "download_manager")
        return value if value in MODE_LABELS else "download_manager"

    @property
    def label(self) -> str:
        if self.mode == "download_manager":
            return self.downloaders.selected_name
        return MODE_LABELS[self.mode]

    @property
    def short_label(self) -> str:
        """Compact name for buttons and status lines."""
        if self.mode == "download_manager":
            return self.downloaders.selected_name
        return {
            "magnet": "default torrent app",
            "qbittorrent": "qBittorrent",
            "transmission": "Transmission",
            "deluge": "Deluge",
        }.get(self.mode, MODE_LABELS[self.mode])

    def _password(self, section: str) -> str:
        raw = str(self.config.get(f"torrent.{section}.password_enc", "") or "")
        return SecretStore.unprotect(raw) if raw else ""

    def _base(self, section: str, default: str) -> str:
        return str(self.config.get(f"torrent.{section}.url", default) or default).rstrip("/")

    # ------------------------------------------------------------------- status
    def test(self) -> TorrentStatus:
        mode = self.mode
        if mode == "download_manager":
            status = self.downloaders.status()
            return TorrentStatus(mode, status.connected, status.label, status.detail)
        if mode == "magnet":
            return TorrentStatus(mode, True, "Default torrent app", "Magnet links open in Windows.")
        try:
            if mode == "qbittorrent":
                self._qb_login()
                return TorrentStatus(mode, True, "qBittorrent connected", self._base("qbittorrent", "http://127.0.0.1:8080"))
            if mode == "transmission":
                self._transmission("session-get", {})
                return TorrentStatus(mode, True, "Transmission connected", self._base("transmission", "http://127.0.0.1:9091"))
            if mode == "deluge":
                self._deluge_login()
                return TorrentStatus(mode, True, "Deluge connected", self._base("deluge", "http://127.0.0.1:8112"))
        except Exception as exc:
            return TorrentStatus(mode, False, f"{MODE_LABELS[mode]} unavailable", str(exc))
        return TorrentStatus(mode, False, "Unknown torrent mode")

    # --------------------------------------------------------------------- send
    def send(self, package, urls, passwords=None, source_url="", download_dir=None):
        urls = [url for url in dict.fromkeys(urls or []) if url]
        if not urls:
            return SendResult(False, "none", "No links to send")
        mode = self.mode
        if mode == "download_manager":
            return self.downloaders.send(package, urls, passwords, source_url, download_dir)
        if mode == "magnet":
            opened = 0
            first_error = ""
            try:
                _open_external(urls[0])
                opened = 1
            except Exception as exc:
                first_error = str(exc)
            if opened:
                detail = "Opened with the Windows default torrent app"
                if len(urls) > 1:
                    detail += f" · copied {len(urls) - 1} more magnet(s) instead of opening {len(urls)} windows"
                return SendResult(
                    True,
                    "clipboard" if len(urls) > 1 else "magnet",
                    "Opened 1 magnet link" + (f"; copied {len(urls) - 1} more" if len(urls) > 1 else ""),
                    detail,
                    copy_text="\n".join(urls[1:]) if len(urls) > 1 else "",
                )
            return SendResult(False, "magnet", "Could not open the magnet link", first_error)
        try:
            if mode == "qbittorrent":
                self._qb_add(urls, download_dir)
                return SendResult(True, "qbittorrent", f"Sent {len(urls)} torrent(s) to qBittorrent")
            if mode == "transmission":
                for url in urls:
                    self._transmission("torrent-add", {"filename": url})
                return SendResult(True, "transmission", f"Sent {len(urls)} torrent(s) to Transmission")
            if mode == "deluge":
                self._deluge_add(urls, download_dir)
                return SendResult(True, "deluge", f"Sent {len(urls)} torrent(s) to Deluge")
        except Exception as exc:
            return SendResult(False, mode, f"{MODE_LABELS[mode]} failed", str(exc))
        return SendResult(False, mode, "Unknown torrent mode")

    # ---------------------------------------------------------------- qBittorrent
    def _qb_login(self) -> str:
        base = self._base("qbittorrent", "http://127.0.0.1:8080")
        data = urllib.parse.urlencode({
            "username": str(self.config.get("torrent.qbittorrent.username", "admin") or "admin"),
            "password": self._password("qbittorrent"),
        }).encode()
        code, text, headers = _request(
            f"{base}/api/v2/auth/login", data,
            {"Content-Type": "application/x-www-form-urlencoded", "Referer": base + "/"},
        )
        if code != 200 or "fail" in text.lower():
            raise RuntimeError(f"login failed ({code}): {text[:120]}")
        cookie = headers.get("set-cookie", "").split(";", 1)[0]
        if not cookie:
            raise RuntimeError("login did not return a session cookie")
        return cookie

    def _qb_add(self, urls: list[str], download_dir: str | None) -> None:
        base = self._base("qbittorrent", "http://127.0.0.1:8080")
        cookie = self._qb_login()
        fields = {"urls": "\n".join(urls)}
        if download_dir:
            fields["savepath"] = download_dir
        code, text, _ = _request(
            f"{base}/api/v2/torrents/add",
            urllib.parse.urlencode(fields).encode(),
            {"Content-Type": "application/x-www-form-urlencoded", "Cookie": cookie,
             "Referer": base + "/"},
        )
        if code != 200 or "fail" in text.lower():
            raise RuntimeError(f"add failed ({code}): {text[:120]}")

    # --------------------------------------------------------------- Transmission
    def _transmission(self, method: str, arguments: dict) -> dict:
        base = self._base("transmission", "http://127.0.0.1:9091")
        url = f"{base}/transmission/rpc"
        headers = {"Content-Type": "application/json"}
        username = str(self.config.get("torrent.transmission.username", "") or "")
        password = self._password("transmission")
        if username:
            token = base64.b64encode(f"{username}:{password}".encode()).decode()
            headers["Authorization"] = f"Basic {token}"
        session_id = str(getattr(self, "_transmission_session", "") or "")
        body = json.dumps({"method": method, "arguments": arguments, "tag": 1}).encode()
        if session_id:
            headers["X-Transmission-Session-Id"] = session_id
        code, text, response_headers = _request(url, body, headers)
        if code == 409:
            session_id = response_headers.get("x-transmission-session-id", "")
            self._transmission_session = session_id
            headers["X-Transmission-Session-Id"] = session_id
            code, text, _ = _request(url, body, headers)
        if code != 200:
            raise RuntimeError(f"HTTP {code}: {text[:120]}")
        data = json.loads(text)
        if data.get("result") != "success":
            raise RuntimeError(str(data.get("result") or text[:120]))
        return data.get("arguments") or {}

    # -------------------------------------------------------------------- Deluge
    def _deluge_login(self) -> str:
        base = self._base("deluge", "http://127.0.0.1:8112")
        payload = {"method": "auth.login", "params": [self._password("deluge")], "id": 1}
        code, text, headers = _request(
            f"{base}/json", json.dumps(payload).encode(), {"Content-Type": "application/json"}
        )
        data = json.loads(text)
        if code != 200 or not data.get("result"):
            raise RuntimeError(data.get("error") or f"login failed ({code})")
        return headers.get("set-cookie", "").split(";", 1)[0]

    def _deluge_add(self, urls: list[str], download_dir: str | None) -> None:
        base = self._base("deluge", "http://127.0.0.1:8112")
        cookie = self._deluge_login()
        for index, url in enumerate(urls, start=2):
            options = {"add_paused": False}
            if download_dir:
                options["download_location"] = download_dir
            payload = {"method": "core.add_torrent_magnet", "params": [url, options], "id": index}
            code, text, _ = _request(
                f"{base}/json", json.dumps(payload).encode(),
                {"Content-Type": "application/json", "Cookie": cookie},
            )
            data = json.loads(text)
            if code != 200 or data.get("error"):
                raise RuntimeError(str(data.get("error") or f"HTTP {code}"))
