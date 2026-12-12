"""Import cookies from a local Chromium browser (Chrome, Edge, Brave, ...).

Some download sites keep their real mirrors behind a login (SuperPSX,
LinkVault, IGG accounts, ...).  Instead of retyping the login inside
GameDock's embedded browser you can copy the cookies from the browser that is
already signed in.

Only the cookie database is read.  Nothing is uploaded anywhere; imported
cookies are written into GameDock's private Qt WebEngine profile.

Windows support covers Chrome/Edge/Brave/Chromium (v10/v11 AES-GCM and the
older DPAPI format).  Chrome 127+ may use "app-bound" (v20) encryption for
some cookies; those are reported as skipped instead of failing the import.
"""

from __future__ import annotations

import base64
import logging
import os
import shutil
import sqlite3
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)

_CHROMIUM_ROOTS = (
    ("Chrome", "Google/Chrome/User Data"),
    ("Edge", "Microsoft/Edge/User Data"),
    ("Brave", "BraveSoftware/Brave-Browser/User Data"),
    ("Chromium", "Chromium/User Data"),
    ("Vivaldi", "Vivaldi/User Data"),
    ("Opera", "Opera Software/Opera Stable"),
)


@dataclass(frozen=True)
class BrowserProfile:
    browser: str
    profile: str
    root: Path
    cookies: Path
    kind: str = "chromium"

    @property
    def label(self) -> str:
        return f"{self.browser} · {self.profile}"


def _user_data_roots() -> list[tuple[str, Path]]:
    candidates: list[tuple[str, Path]] = []
    if sys.platform == "win32":
        bases = [
            Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local"),
            Path(os.environ.get("APPDATA") or Path.home() / "AppData/Roaming"),
        ]
    elif sys.platform == "darwin":
        bases = [Path.home() / "Library/Application Support"]
    else:
        bases = [
            Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"),
            Path.home() / ".var/app",
        ]
    seen: set[Path] = set()
    for browser, relative in _CHROMIUM_ROOTS:
        for base in bases:
            root = base / relative
            if root.exists() and root not in seen:
                seen.add(root)
                candidates.append((browser, root))
    return candidates


def detect_profiles() -> list[BrowserProfile]:
    """Return every browser profile with a readable cookie database."""
    profiles: list[BrowserProfile] = []
    for browser, root in _user_data_roots():
        names: list[str] = []
        local_state = root / "Local State"
        if local_state.exists():
            try:
                import json
                data = json.loads(local_state.read_text(encoding="utf-8"))
                names.extend((data.get("profile") or {}).get("info_cache", {}).keys())
            except Exception:
                pass
        for candidate in ("Default", "Profile 1", "Profile 2", "Profile 3", "Profile 4", "Profile 5"):
            if (root / candidate).is_dir():
                names.append(candidate)
        for name in dict.fromkeys(names):
            profile_dir = root / name
            if not profile_dir.is_dir():
                continue
            cookie_file = profile_dir / "Network" / "Cookies"
            if not cookie_file.exists():
                cookie_file = profile_dir / "Cookies"
            if cookie_file.exists():
                profiles.append(BrowserProfile(
                    browser=browser,
                    profile=name,
                    root=root,
                    cookies=cookie_file,
                ))
    profiles.extend(_firefox_profiles())
    return profiles


def _firefox_profiles() -> list[BrowserProfile]:
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData/Roaming")
        roots = [base / "Mozilla/Firefox", base / "Thunderbird"]
    elif sys.platform == "darwin":
        roots = [Path.home() / "Library/Application Support/Firefox"]
    else:
        roots = [Path.home() / ".mozilla/firefox"]
    profiles: list[BrowserProfile] = []
    for root in roots:
        if not root.exists():
            continue
        for cookie_file in sorted(root.glob("Profiles/*/cookies.sqlite")):
            profiles.append(BrowserProfile(
                browser="Firefox",
                profile=cookie_file.parent.name,
                root=cookie_file.parent,
                cookies=cookie_file,
                kind="firefox",
            ))
    return profiles


def _dpapi_unprotect(data: bytes) -> bytes:
    if sys.platform != "win32":
        raise ValueError("DPAPI is only available on Windows")
    import ctypes
    from ctypes import wintypes

    class DataBlob(ctypes.Structure):
        _fields_ = [
            ("cbData", wintypes.DWORD),
            ("pbData", ctypes.POINTER(ctypes.c_char)),
        ]

    blob_in = DataBlob(
        len(data),
        ctypes.cast(ctypes.create_string_buffer(data), ctypes.POINTER(ctypes.c_char)),
    )
    blob_out = DataBlob()
    if not ctypes.windll.crypt32.CryptUnprotectData(
        ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out)
    ):
        raise ValueError("DPAPI decryption failed")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(blob_out.pbData)


def _local_state_key(root: Path) -> bytes | None:
    """Read and decrypt the AES key stored in Chromium's Local State file."""
    local_state = root / "Local State"
    if not local_state.exists():
        return None
    try:
        import json
        payload = json.loads(local_state.read_text(encoding="utf-8"))
        encoded = (payload.get("os_crypt") or {}).get("encrypted_key")
        if not encoded:
            return None
        raw = base64.b64decode(encoded)
        if raw.startswith(b"DPAPI"):
            raw = raw[5:]
        return _dpapi_unprotect(raw)
    except Exception as exc:
        log.debug("Could not read Chromium cookie key: %s", exc)
        return None


def _decrypt_cookie(encrypted: bytes, key: bytes | None) -> str:
    if not encrypted:
        return ""
    version = encrypted[:3]
    if version in (b"v10", b"v11"):
        if not key:
            raise ValueError("no Chromium key available")
        try:
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        except Exception as exc:  # pragma: no cover - dependency is optional at runtime
            raise ValueError("cryptography is not installed") from exc
        nonce = encrypted[3:15]
        ciphertext = encrypted[15:]
        return AESGCM(key).decrypt(nonce, ciphertext, None).decode("utf-8", "replace")
    if version == b"v20":
        raise ValueError("app-bound encryption (Chrome 127+); sign in with Edge or use the embedded browser")
    # Very old Chromium stored the value DPAPI-encrypted without a version tag.
    return _dpapi_unprotect(encrypted).decode("utf-8", "replace")


def _copy_database(source: Path) -> Path:
    temp_dir = Path(tempfile.mkdtemp(prefix="gamedock-cookies-"))
    target = temp_dir / "Cookies"
    shutil.copy2(source, target)
    for suffix in ("-wal", "-shm"):
        extra = source.with_name(source.name + suffix)
        if extra.exists():
            try:
                shutil.copy2(extra, target.with_name(target.name + suffix))
            except Exception:
                pass
    return target


def _expires_to_unix(value: int | None) -> int:
    if not value:
        return 0
    number = int(value)
    if number > 10_000_000_000_000:      # microseconds since 1601-01-01
        return int(number / 1_000_000 - 11_644_473_600)
    if number > 10_000_000_000:          # milliseconds since 1970
        return int(number / 1000)
    return number


def read_cookies(profile: BrowserProfile, domains: list[str] | None = None) -> tuple[list[dict], dict]:
    """Read and decrypt cookies from ``profile``.

    Returns ``(cookies, stats)`` where each cookie is a plain dict with
    ``domain``, ``name``, ``value``, ``path``, ``expires``, ``secure`` and
    ``http_only`` keys.
    """
    if profile.kind == "firefox":
        return _read_firefox(profile, domains)
    stats = {"total": 0, "decrypted": 0, "skipped": 0, "failed": 0}
    key = _local_state_key(profile.root)
    database = _copy_database(profile.cookies)
    cookies: list[dict] = []
    now = time.time()
    wanted = [d.lower().lstrip(".") for d in (domains or []) if d]
    try:
        connection = sqlite3.connect(f"file:{database}?mode=ro", uri=True)
        connection.row_factory = sqlite3.Row
        connection.text_factory = bytes
        rows = connection.execute(
            "SELECT host_key, name, value, encrypted_value, path, expires_utc, "
            "is_secure, is_httponly, samesite FROM cookies"
        ).fetchall()

        def text(value) -> str:
            if isinstance(value, bytes):
                return value.decode("utf-8", "replace")
            return str(value or "")

        def blob(value) -> bytes:
            if isinstance(value, bytes):
                return value
            return (value or "").encode("utf-8", "replace")

        for row in rows:
            stats["total"] += 1
            domain = text(row["host_key"])
            bare = domain.lower().lstrip(".")
            if wanted and not any(bare == item or bare.endswith("." + item) for item in wanted):
                continue
            expires = _expires_to_unix(row["expires_utc"])
            if expires and expires < now:
                continue
            value = text(row["value"])
            if not value:
                try:
                    value = _decrypt_cookie(blob(row["encrypted_value"]), key)
                    stats["decrypted"] += 1
                except Exception as exc:
                    stats["failed"] += 1
                    log.debug("Skipped cookie %s%s: %s", domain, text(row["name"]), exc)
                    continue
            if not value:
                stats["skipped"] += 1
                continue
            cookies.append({
                "domain": domain,
                "name": text(row["name"]),
                "value": value,
                "path": text(row["path"]) or "/",
                "expires": expires,
                "secure": bool(row["is_secure"]),
                "http_only": bool(row["is_httponly"]),
                "samesite": int(row["samesite"] or 0),
            })
        connection.close()
    finally:
        try:
            shutil.rmtree(database.parent, ignore_errors=True)
        except Exception:
            pass
    return cookies, stats


def import_cookies(profile: BrowserProfile, domains: list[str] | None = None) -> tuple[list[dict], dict]:
    """Convenience wrapper used by the settings view."""
    return read_cookies(profile, domains=domains)


def _read_firefox(profile: BrowserProfile, domains: list[str] | None) -> tuple[list[dict], dict]:
    stats = {"total": 0, "decrypted": 0, "skipped": 0, "failed": 0}
    database = _copy_database(profile.cookies)
    cookies: list[dict] = []
    now = time.time()
    wanted = [d.lower().lstrip(".") for d in (domains or []) if d]
    try:
        connection = sqlite3.connect(f"file:{database}?mode=ro", uri=True)
        connection.row_factory = sqlite3.Row
        connection.text_factory = bytes
        rows = connection.execute(
            "SELECT host, name, value, path, expiry, isSecure, isHttpOnly, sameSite "
            "FROM moz_cookies"
        ).fetchall()

        def text(value) -> str:
            if isinstance(value, bytes):
                return value.decode("utf-8", "replace")
            return str(value or "")

        for row in rows:
            stats["total"] += 1
            domain = text(row["host"])
            bare = domain.lower().lstrip(".")
            if wanted and not any(bare == item or bare.endswith("." + item) for item in wanted):
                continue
            expires = int(row["expiry"] or 0)
            if expires and expires < now:
                continue
            value = text(row["value"])
            if not value:
                stats["skipped"] += 1
                continue
            cookies.append({
                "domain": domain,
                "name": text(row["name"]),
                "value": value,
                "path": text(row["path"]) or "/",
                "expires": expires,
                "secure": bool(row["isSecure"]),
                "http_only": bool(row["isHttpOnly"]),
                "samesite": int(row["sameSite"] or 0),
            })
        connection.close()
    finally:
        shutil.rmtree(database.parent, ignore_errors=True)
    return cookies, stats
