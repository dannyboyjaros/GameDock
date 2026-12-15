"""Persistent settings and small secret store.

Settings live in ``%APPDATA%/GameDock/config.json`` (or ``GAMEDOCK_HOME``).
On Windows the MyJDownloader password is encrypted with DPAPI; elsewhere
``keyring`` is used when installed, otherwise it is stored base64-encoded and
the UI clearly warns about it.
"""

from __future__ import annotations

import base64
import copy
import json
import logging
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

from .paths import CONFIG_FILE, QUEUE_FILE

log = logging.getLogger(__name__)

DEFAULTS: dict[str, Any] = {
    "version": 1,
    "jd": {
        "mode": "auto",                 # auto | local | myjd | crawljob | clipboard
        "local_host": "127.0.0.1",
        "local_port": 9666,
        "email": "",
        "password_enc": "",
        "remember_password": False,
        "device": "",
        "appkey": "gamedock",
        "folderwatch": "",
        "download_folder": "",
        "autostart": False,
        "autoextract": True,
    },
    "network": {
        "timeout": 25,
        "max_results": 24,
        "proxy": "",
        "browser_scan": True,
        "fetch_covers": True,
        "cookie_domains": "",
    },
    "ui": {
        "accent": "#7c6cff",
        "last_platform": "All",
        "mode": "web",
        "geometry": None,
        "window_state": None,
        "sort": "relevance",
        "search_history": [],
    },
    "plugins": {
        "enabled": {},
        "order": [],
    },
    "dm": {
        "plugin": "jdownloader",
        "plugin_options": {},
    },
    "torrent": {
        "mode": "download_manager",
        "qbittorrent": {
            "url": "http://127.0.0.1:8080",
            "username": "admin",
            "password_enc": "",
        },
        "transmission": {
            "url": "http://127.0.0.1:9091",
            "username": "",
            "password_enc": "",
        },
        "deluge": {
            "url": "http://127.0.0.1:8112",
            "password_enc": "",
        },
    },
    "plugin_options": {},
}


def _deep_merge(base: dict, overlay: dict) -> dict:
    """Merge saved settings over defaults, rejecting wrong-typed values.

    A damaged or hand-edited config must never crash the UI: known keys with
    an incompatible type fall back to their default, while unknown keys are
    preserved as-is.
    """
    result = copy.deepcopy(base)
    if not isinstance(overlay, dict):
        return result
    for key, value in overlay.items():
        if key not in result:
            result[key] = value
            continue
        default = result[key]
        if isinstance(default, dict):
            if isinstance(value, dict):
                result[key] = _deep_merge(default, value)
        elif default is None:
            result[key] = value
        elif isinstance(default, bool):
            if isinstance(value, bool):
                result[key] = value
        elif isinstance(default, (int, float)):
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                result[key] = value
        elif isinstance(value, type(default)):
            result[key] = value
    return result


# --------------------------------------------------------------------- secrets
class SecretStore:
    """Encrypt/decrypt a single string with the best available mechanism."""

    @staticmethod
    def protect(value: str) -> str:
        if not value:
            return ""
        if sys.platform == "win32":
            encrypted = _dpapi_protect(value.encode("utf-8"))
            if encrypted:
                return "dpapi:" + base64.b64encode(encrypted).decode("ascii")
        try:
            import keyring  # type: ignore
            keyring.set_password("GameDock", "myjd", value)
            return "keyring:"
        except Exception:
            pass
        log.warning("No secure secret storage available; storing password encoded")
        return "plain:" + base64.b64encode(value.encode("utf-8")).decode("ascii")

    @staticmethod
    def unprotect(value: str) -> str:
        if not value:
            return ""
        try:
            if value.startswith("dpapi:"):
                return _dpapi_unprotect(base64.b64decode(value[6:])).decode("utf-8")
            if value.startswith("keyring:"):
                import keyring  # type: ignore
                return keyring.get_password("GameDock", "myjd") or ""
            if value.startswith("plain:"):
                return base64.b64decode(value[6:]).decode("utf-8")
        except Exception as exc:
            log.warning("Could not decrypt saved password: %s", exc)
        return ""


if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    class _DataBlob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    def _dpapi_protect(data: bytes) -> bytes | None:
        try:
            blob_in = _DataBlob(len(data), ctypes.cast(ctypes.create_string_buffer(data), ctypes.POINTER(ctypes.c_char)))
            blob_out = _DataBlob()
            if not ctypes.windll.crypt32.CryptProtectData(
                ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out)
            ):
                return None
            try:
                return ctypes.string_at(blob_out.pbData, blob_out.cbData)
            finally:
                ctypes.windll.kernel32.LocalFree(blob_out.pbData)
        except Exception:
            return None

    def _dpapi_unprotect(data: bytes) -> bytes:
        blob_in = _DataBlob(len(data), ctypes.cast(ctypes.create_string_buffer(data), ctypes.POINTER(ctypes.c_char)))
        blob_out = _DataBlob()
        if not ctypes.windll.crypt32.CryptUnprotectData(
            ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out)
        ):
            raise ValueError("DPAPI decryption failed")
        try:
            return ctypes.string_at(blob_out.pbData, blob_out.cbData)
        finally:
            ctypes.windll.kernel32.LocalFree(blob_out.pbData)

else:  # pragma: no cover - exercised on macOS/Linux
    def _dpapi_protect(data: bytes) -> bytes | None:
        return None

    def _dpapi_unprotect(data: bytes) -> bytes:
        raise ValueError("DPAPI is only available on Windows")


# ---------------------------------------------------------------------- config
class Config:
    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path or CONFIG_FILE)
        self.data: dict[str, Any] = copy.deepcopy(DEFAULTS)
        self.load()

    def load(self) -> None:
        try:
            if self.path.exists():
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                self.data = _deep_merge(DEFAULTS, raw)
                log.info("Loaded config from %s", self.path)
        except Exception as exc:
            log.error("Could not read config: %s", exc)
            self.data = copy.deepcopy(DEFAULTS)

    def save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            payload = json.dumps(self.data, indent=2, ensure_ascii=False)
            fd, tmp_name = tempfile.mkstemp(prefix="config-", suffix=".json", dir=str(self.path.parent))
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(payload)
            os.replace(tmp_name, self.path)
        except Exception as exc:
            log.error("Could not save config: %s", exc)

    # ------------------------------------------------------------- accessors
    def get(self, dotted: str, default=None):
        node: Any = self.data
        for part in dotted.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def set(self, dotted: str, value) -> None:
        parts = dotted.split(".")
        node = self.data
        for part in parts[:-1]:
            child = node.get(part)
            if not isinstance(child, dict):
                child = {}
                node[part] = child
            node = child
        node[parts[-1]] = value

    def update(self, values: dict[str, Any]) -> None:
        self.data = _deep_merge(self.data, values)

    # -------------------------------------------------------------- plugins
    def plugin_enabled(self, plugin_id: str) -> bool:
        enabled = self.get("plugins.enabled", {})
        if not isinstance(enabled, dict):
            return True
        return bool(enabled.get(plugin_id, True))

    def set_plugin_enabled(self, plugin_id: str, enabled: bool) -> None:
        current = self.get("plugins.enabled", {})
        values = dict(current) if isinstance(current, dict) else {}
        values[plugin_id] = bool(enabled)
        self.set("plugins.enabled", values)

    def plugin_options(self, plugin_id: str) -> dict:
        options = self.get("plugin_options", {})
        if not isinstance(options, dict):
            return {}
        item = options.get(plugin_id)
        return dict(item) if isinstance(item, dict) else {}

    # -------------------------------------------------------------- secrets
    def jd_password(self) -> str:
        return SecretStore.unprotect(self.get("jd.password_enc", ""))

    def set_jd_password(self, password: str, remember: bool | None = None) -> None:
        if remember is None:
            remember = bool(self.get("jd.remember_password", False))
        self.set("jd.remember_password", bool(remember))
        self.set("jd.password_enc", SecretStore.protect(password) if remember else "")
        if not remember:
            self._session_password = password
        else:
            self._session_password = password

    @property
    def session_password(self) -> str:
        return getattr(self, "_session_password", "") or self.jd_password()


# ------------------------------------------------------------------------ queue
def load_queue() -> list[dict]:
    try:
        if QUEUE_FILE.exists():
            data = json.loads(QUEUE_FILE.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return [item for item in data if isinstance(item, dict)]
    except Exception as exc:
        log.warning("Could not read queue: %s", exc)
    return []


def save_queue(items: list[dict]) -> None:
    try:
        QUEUE_FILE.parent.mkdir(parents=True, exist_ok=True)
        queue = items[-200:]
        QUEUE_FILE.write_text(json.dumps(queue, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception as exc:
        log.warning("Could not save queue: %s", exc)
