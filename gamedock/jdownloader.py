"""JDownloader integration.

Four ways to hand links over, in order of preference:

``local``
    JDownloader's Click'n'Load API on ``127.0.0.1:9666``.  Instant, supports
    package names and archive passwords.
``myjd``
    The MyJDownloader cloud API (works when JD runs on another machine).
``crawljob``
    Writes ``.crawljob`` files into JD's Folder Watch directory.  No API
    needed, perfect when JD is not running yet.
``clipboard``
    Last resort: copies the links (and passwords) to the clipboard.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .config import Config
from .sendresult import SendResult

log = logging.getLogger(__name__)

API_ROOT = "https://api.jdownloader.org"


class JDownloaderError(Exception):
    pass


@dataclass
class JDStatus:
    mode: str
    connected: bool
    label: str
    detail: str = ""
    devices: list[dict] = field(default_factory=list)


# --------------------------------------------------------------------- helpers
def _http(method: str, url: str, body: bytes | None = None, content_type: str | None = None,
          timeout: float = 12.0) -> tuple[int, bytes, dict[str, str]]:
    request = urllib.request.Request(url, data=body, method=method)
    if content_type:
        request.add_header("Content-Type", content_type)
    request.add_header("Accept", "*/*")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read(), dict(response.headers)
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read() if hasattr(exc, "read") else b"", dict(exc.headers or {})
    except (urllib.error.URLError, socket.timeout, ConnectionError) as exc:
        raise JDownloaderError(str(exc)) from exc


def _post_form(url: str, fields: dict[str, str], timeout: float = 12.0) -> tuple[int, str]:
    body = urllib.parse.urlencode(fields).encode("utf-8")
    status, raw, _ = _http("POST", url, body, "application/x-www-form-urlencoded", timeout)
    return status, raw.decode("utf-8", "replace")


# ---------------------------------------------------------------- local (CNL)
def local_endpoint(host: str, port: int) -> str:
    return f"http://{host}:{int(port)}"


def local_alive(host: str = "127.0.0.1", port: int = 9666, timeout: float = 1.5) -> bool:
    endpoint = local_endpoint(host, port)
    # Different JDownloader builds expose different health endpoints.  The
    # Click'n'Load root is the most reliable one; /jdcheck is 404 on some builds.
    for path in ("/flash/", "/jdcheck", "/help"):
        try:
            status, raw, _ = _http("GET", f"{endpoint}{path}", timeout=timeout)
        except Exception:
            continue
        if status == 200 and b"jdownloader" in raw.lower():
            return True
    return False


def send_local(
    host: str,
    port: int,
    package: str,
    urls: list[str],
    passwords: list[str],
    source_url: str = "",
    download_dir: str = "",
    autostart: bool = False,
) -> SendResult:
    if not urls:
        return SendResult(False, "local", "No links to send")
    endpoint = local_endpoint(host, port)
    fields = {
        "urls": "\n".join(urls),
        "package": package,
        "source": source_url or "GameDock",
        "comment": "Added by GameDock",
    }
    if passwords:
        fields["passwords"] = passwords[0]
    if download_dir:
        fields["dir"] = download_dir
    if autostart:
        fields["autostart"] = "1"
    try:
        status, text = _post_form(f"{endpoint}/flash/add", fields, timeout=20)
    except JDownloaderError as exc:
        return SendResult(False, "local", f"Could not reach JDownloader: {exc}")

    if status != 200 or "success" not in text.lower():
        if "permission" in text.lower():
            return SendResult(
                False, "local",
                "JDownloader asked for permission",
                "Confirm the dialog in JDownloader, then try again.",
            )
        return SendResult(False, "local", f"JDownloader rejected the request ({status})", text[:300])

    # Put the remaining passwords into JD's global extraction password list.
    for password in passwords[1:]:
        try:
            _http("GET", f"{endpoint}/extraction/addArchivePassword?"
                  + urllib.parse.urlencode({"password": password}), timeout=4)
        except Exception:
            pass
    return SendResult(True, "local", f"Sent {len(urls)} link(s) to JDownloader")


# --------------------------------------------------------------- MyJDownloader
class MyJDClient:
    """Minimal MyJDownloader API client (AES encrypted protocol)."""

    def __init__(self, email: str, password: str, appkey: str = "gamedock", timeout: float = 20.0) -> None:
        self.email = email.strip()
        self.password = password
        self.appkey = appkey or "gamedock"
        self.timeout = timeout
        self.session_token = ""
        self.server_token = b""
        self.device_token = b""
        self.devices: list[dict] = []
        self._rid = int(time.time() * 1000)

    # ------------------------------------------------------------------ crypto
    @staticmethod
    def _secret(email: str, password: str, domain: str) -> bytes:
        return hashlib.sha256(f"{email.lower()}{password}{domain}".encode("utf-8")).digest()

    @staticmethod
    def _encrypt(token: bytes, data: bytes) -> str:
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
        iv, key = token[:16], token[16:32]
        pad = 16 - (len(data) % 16)
        data = data + bytes([pad]) * pad
        encryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
        return base64.b64encode(encryptor.update(data) + encryptor.finalize()).decode("ascii")

    @staticmethod
    def _decrypt(token: bytes, data: str) -> bytes:
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
        raw = base64.b64decode(data)
        iv, key = token[:16], token[16:32]
        decryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
        plain = decryptor.update(raw) + decryptor.finalize()
        pad = plain[-1] if plain else 0
        if 1 <= pad <= 16:
            plain = plain[:-pad]
        return plain

    def _next_rid(self) -> int:
        self._rid = max(self._rid + 1, int(time.time() * 1000))
        return self._rid

    # ------------------------------------------------------------------- login
    def connect(self) -> None:
        import importlib.util
        if importlib.util.find_spec("cryptography") is None:
            raise JDownloaderError(
                "MyJDownloader support needs the 'cryptography' package. "
                "Install it with: pip install cryptography"
            )

        login_secret = self._secret(self.email, self.password, "server")
        device_secret = self._secret(self.email, self.password, "device")
        query = urllib.parse.urlencode({"email": self.email, "appkey": self.appkey})
        path = "/my/connect"
        signature = hmac.new(login_secret, f"{path}?{query}".encode(), hashlib.sha256).hexdigest()
        url = f"{API_ROOT}{path}?{query}&rid={self._next_rid()}&signature={signature}"
        status, raw, _ = _http("GET", url, timeout=self.timeout)
        payload = raw.decode("utf-8", "replace")
        if status != 200:
            raise JDownloaderError(f"MyJDownloader login failed ({status}): {payload[:200]}")
        data = self._decode(payload, login_secret)
        if "sessiontoken" not in data:
            raise JDownloaderError(f"MyJDownloader login failed: {data}")
        self.session_token = data["sessiontoken"]
        session_bytes = bytes.fromhex(self.session_token)
        self.server_token = hashlib.sha256(login_secret + session_bytes).digest()
        self.device_token = hashlib.sha256(device_secret + session_bytes).digest()
        self.devices = self._list_devices()

    def _decode(self, payload: str, token: bytes) -> dict:
        payload = payload.strip()
        if payload.startswith("{"):
            try:
                return json.loads(payload)
            except Exception:
                pass
        try:
            return json.loads(self._decrypt(token, payload).decode("utf-8"))
        except Exception as exc:
            raise JDownloaderError(f"Could not decode MyJDownloader response: {payload[:120]}") from exc

    def _signed_get(self, path: str, params: dict[str, Any]) -> dict:
        query = urllib.parse.urlencode(params)
        signature = hmac.new(self.server_token, f"{path}?{query}".encode(), hashlib.sha256).hexdigest()
        url = f"{API_ROOT}{path}?{query}&rid={self._next_rid()}&signature={signature}"
        status, raw, _ = _http("GET", url, timeout=self.timeout)
        payload = raw.decode("utf-8", "replace")
        if status != 200:
            raise JDownloaderError(f"MyJDownloader request failed ({status}): {payload[:200]}")
        return self._decode(payload, self.server_token)

    def _list_devices(self) -> list[dict]:
        data = self._signed_get("/my/listdevices", {"sessiontoken": self.session_token})
        return data.get("data") or []

    def device_action(self, device_id: str, path: str, params: list[Any]) -> Any:
        envelope = {
            "url": path,
            "params": [json.dumps(p) if isinstance(p, dict) else p for p in params],
            "rid": self._next_rid(),
            "apiVer": 1,
        }
        body = self._encrypt(self.device_token, json.dumps(envelope).encode("utf-8"))
        url = f"{API_ROOT}/t_{self.session_token}_{device_id}{path}"
        status, raw, _ = _http(
            "POST", url, body.encode("ascii"),
            "application/aesjson-jd; charset=utf-8", self.timeout,
        )
        payload = raw.decode("utf-8", "replace")
        if status != 200:
            raise JDownloaderError(f"JDownloader device error ({status}): {payload[:250]}")
        data = self._decode(payload, self.device_token)
        if isinstance(data, dict) and "data" in data:
            return data["data"]
        return data

    # ------------------------------------------------------------------ actions
    def pick_device(self, name: str = "") -> dict:
        if not self.devices:
            raise JDownloaderError("No JDownloader device is connected to this MyJDownloader account")
        if name:
            for device in self.devices:
                if device.get("name") == name or device.get("id") == name:
                    return device
            raise JDownloaderError(f"Device '{name}' not found in MyJDownloader account")
        return self.devices[0]

    def add_links(
        self,
        device_id: str,
        package: str,
        urls: list[str],
        password: str = "",
        download_dir: str = "",
        autostart: bool = False,
        autoextract: bool = True,
        source_url: str = "",
    ) -> None:
        options = {
            "links": "\n".join(urls),
            "packageName": package,
            "autostart": bool(autostart),
            "autoExtract": bool(autoextract),
            "overwritePackagizerRules": True,
            "priority": "DEFAULT",
        }
        if password:
            options["extractPassword"] = password
        if download_dir:
            options["destinationFolder"] = download_dir
        if source_url:
            options["sourceUrl"] = source_url
        self.device_action(device_id, "/linkgrabberv2/addLinks", [options])

    def add_archive_password(self, device_id: str, password: str) -> None:
        try:
            self.device_action(device_id, "/extraction/addArchivePassword", [password])
        except Exception:
            pass


# -------------------------------------------------------------------- crawljob
def detect_jd_roots() -> list[Path]:
    candidates: list[Path] = []
    home = Path.home()
    if sys.platform == "win32":
        local = Path(os.environ.get("LOCALAPPDATA", home / "AppData" / "Local"))
        candidates += [
            local / "JDownloader 2",
            local / "JDownloader",
            Path(os.environ.get("PROGRAMFILES", "C:/Program Files")) / "JDownloader",
            Path(os.environ.get("PROGRAMFILES(X86)", "C:/Program Files (x86)")) / "JDownloader",
            home / "JDownloader",
        ]
    elif sys.platform == "darwin":
        candidates += [
            Path("/Applications/JDownloader2.app/Contents/Resources/app"),
            home / "JDownloader",
            home / "Library" / "Application Support" / "JDownloader",
        ]
    else:
        candidates += [
            home / "JDownloader",
            home / ".jd_home",
            Path("/opt/JDownloader"),
            Path("/usr/share/jdownloader"),
        ]
    return [path for path in candidates if path.exists()]


def detect_folderwatch() -> Path | None:
    for root in detect_jd_roots():
        candidate = root / "folderwatch"
        if candidate.is_dir():
            return candidate
    return None


def write_crawljob(
    folder: Path,
    package: str,
    urls: list[str],
    passwords: list[str],
    download_dir: str = "",
    autostart: bool = False,
    autoextract: bool = True,
    source_url: str = "",
) -> SendResult:
    if not urls:
        return SendResult(False, "crawljob", "No links to send")
    folder = Path(folder)
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except Exception as exc:
        return SendResult(False, "crawljob", f"Cannot create Folder Watch directory: {exc}")

    stamp = time.strftime("%Y%m%d_%H%M%S")
    written = 0
    try:
        for index, url in enumerate(urls, start=1):
            lines = [
                f"packageName={package}",
                f"text={url}",
                "enabled=TRUE",
                f"autoStart={'TRUE' if autostart else 'FALSE'}",
                "autoConfirm=TRUE",
                f"extractAfterDownload={'TRUE' if autoextract else 'FALSE'}",
                "deepAnalyseEnabled=TRUE",
                "overwritePackagizerEnabled=TRUE",
                f"comment=Added by GameDock{f' ({source_url})' if source_url else ''}",
            ]
            if passwords:
                lines.append("extractPasswords=" + json.dumps(passwords))
            if download_dir:
                lines.append(f"downloadFolder={download_dir}")
            target = folder / f"gamedock_{stamp}_{index:03d}.crawljob"
            target.write_text("\n".join(lines) + "\n", encoding="utf-8")
            written += 1
    except Exception as exc:
        return SendResult(False, "crawljob", f"Could not write .crawljob: {exc}")
    return SendResult(
        True, "crawljob",
        f"Wrote {written} .crawljob file(s) to Folder Watch",
        "JDownloader picks them up within a few seconds.",
    )


# ------------------------------------------------------------------ orchestrator
class JDownloader:
    def __init__(self, config: Config) -> None:
        self.config = config
        self._myjd: MyJDClient | None = None
        self._myjd_key: tuple[str, str] | None = None
        self._status_cache: tuple[float, JDStatus] | None = None

    # ------------------------------------------------------------------ config
    @property
    def host(self) -> str:
        return self.config.get("jd.local_host", "127.0.0.1")

    @property
    def port(self) -> int:
        return int(self.config.get("jd.local_port", 9666))

    @property
    def mode(self) -> str:
        return self.config.get("jd.mode", "auto")

    @property
    def folderwatch(self) -> Path | None:
        configured = (self.config.get("jd.folderwatch", "") or "").strip()
        if configured:
            return Path(configured)
        return detect_folderwatch()

    def _credentials(self) -> tuple[str, str]:
        email = (self.config.get("jd.email", "") or "").strip()
        password = self.config.session_password
        return email, password

    def _get_myjd(self) -> MyJDClient:
        email, password = self._credentials()
        if not email or not password:
            raise JDownloaderError("MyJDownloader email/password are not configured")
        key = (email, password)
        if self._myjd is None or self._myjd_key != key:
            client = MyJDClient(email, password, self.config.get("jd.appkey", "gamedock"))
            client.connect()
            self._myjd = client
            self._myjd_key = key
        return self._myjd

    # ------------------------------------------------------------------ status
    def status(self, refresh: bool = False, with_devices: bool = False) -> JDStatus:
        if not refresh and self._status_cache and time.time() - self._status_cache[0] < 15:
            cached = self._status_cache[1]
            if not with_devices or cached.devices:
                return cached
        mode = self.mode
        if mode in ("auto", "local"):
            if local_alive(self.host, self.port):
                status = JDStatus("local", True, "Local JDownloader", f"{self.host}:{self.port}")
                self._status_cache = (time.time(), status)
                return status
            if mode == "local":
                status = JDStatus("local", False, "JDownloader not running",
                                  f"Nothing listening on {self.host}:{self.port}")
                self._status_cache = (time.time(), status)
                return status
        email, password = self._credentials()
        if mode in ("auto", "myjd") and email and password:
            try:
                client = self._get_myjd()
                devices = client.devices if with_devices else []
                label = f"MyJDownloader · {len(client.devices)} device(s)"
                status = JDStatus("myjd", True, label,
                                  ", ".join(d.get("name", "") for d in client.devices), devices)
                self._status_cache = (time.time(), status)
                return status
            except JDownloaderError as exc:
                if mode == "myjd":
                    status = JDStatus("myjd", False, "MyJDownloader unavailable", str(exc))
                    self._status_cache = (time.time(), status)
                    return status
        folder = self.folderwatch
        if folder:
            status = JDStatus("crawljob", True, "Folder Watch ready", str(folder))
            self._status_cache = (time.time(), status)
            return status
        status = JDStatus(
            "clipboard", False, "Clipboard mode",
            "Start JDownloader or enable Folder Watch for automatic transfer.",
        )
        self._status_cache = (time.time(), status)
        return status

    def test(self) -> JDStatus:
        self._status_cache = None
        return self.status(refresh=True, with_devices=True)

    def peek_status(self) -> JDStatus:
        """Last known status without touching the network."""
        if self._status_cache:
            return self._status_cache[1]
        return JDStatus(self.mode, False, "Checking…", "")

    # -------------------------------------------------------------------- send
    def send(
        self,
        package: str,
        urls: list[str],
        passwords: list[str] | None = None,
        source_url: str = "",
        download_dir: str | None = None,
    ) -> SendResult:
        urls = [u for u in dict.fromkeys(urls) if u]
        passwords = [p for p in (passwords or []) if p]
        if not urls:
            return SendResult(False, "none", "No links to send")
        mode = self.mode
        autostart = bool(self.config.get("jd.autostart", False))
        autoextract = bool(self.config.get("jd.autoextract", True))
        directory = (download_dir if download_dir is not None
                     else (self.config.get("jd.download_folder", "") or "")).strip()

        attempts: list[str] = []
        if mode in ("auto", "local"):
            if local_alive(self.host, self.port, timeout=1.2):
                result = send_local(self.host, self.port, package, urls, passwords,
                                    source_url, directory, autostart)
                if result.ok:
                    return result
                attempts.append(result.message)
            elif mode == "local":
                return SendResult(False, "local", "JDownloader is not running",
                                  f"Nothing listening on {self.host}:{self.port}")

        if mode in ("auto", "myjd"):
            email, password = self._credentials()
            if email and password:
                try:
                    client = self._get_myjd()
                    device = client.pick_device(self.config.get("jd.device", ""))
                    client.add_links(
                        device["id"], package, urls, passwords[0] if passwords else "",
                        directory, autostart, autoextract, source_url,
                    )
                    for extra in passwords[1:]:
                        client.add_archive_password(device["id"], extra)
                    return SendResult(True, "myjd",
                                      f"Sent {len(urls)} link(s) to {device.get('name', 'JDownloader')}")
                except JDownloaderError as exc:
                    attempts.append(str(exc))
            elif mode == "myjd":
                return SendResult(False, "myjd", "MyJDownloader is not configured",
                                  "Add your email and password in Settings.")

        if mode in ("auto", "crawljob"):
            folder = self.folderwatch
            if folder:
                result = write_crawljob(folder, package, urls, passwords, directory,
                                        autostart, autoextract, source_url)
                if result.ok:
                    return result
                attempts.append(result.message)
            elif mode == "crawljob":
                return SendResult(False, "crawljob", "Folder Watch directory not found",
                                  "Enable the Folder Watch extension in JDownloader and set its path in Settings.")

        copy_text = "\n".join(urls)
        if passwords:
            copy_text += "\n\nArchive password: " + " / ".join(passwords)
        detail = " · ".join(attempts) if attempts else "JDownloader was not reachable."
        return SendResult(True, "clipboard", "Copied links to clipboard", detail, copy_text)
