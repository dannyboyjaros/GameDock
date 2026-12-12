"""Detect PS4/PS5 firmware and backport information.

PS4/PS5 packages often encode the required firmware in the filename
(``...-(5.05)-PS4.pkg``) or in the post text (``Firmware: 9.00``,
``Backport 6.72``).  This module extracts those hints so the UI can show them
before downloading.

Detection is deliberately conservative: a bare number in parentheses is only
treated as firmware when it matches a known firmware version, and page-level
hints ignore casual comment chatter such as "backport 10.1".  Ranges such as
``4.xx`` and ``FW REQUIRED: 4.xx and beyond`` are supported.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import unquote

from .models import DownloadLink

# Common PS4 / PS5 firmware versions.
PS4_FIRMWARES = {
    "1.76", "4.05", "4.50", "4.55", "5.05", "5.55", "6.72", "7.00", "7.02",
    "7.50", "7.55", "8.00", "8.03", "9.00", "9.03", "9.50", "9.60",
    "10.00", "10.01", "10.50", "11.00", "11.02", "12.00", "12.02", "13.00",
}
PS5_FIRMWARES = {
    "1.00", "1.05", "2.00", "2.26", "2.30", "3.00", "3.20", "4.00", "4.03",
    "4.50", "4.51", "5.00", "5.10", "5.50", "6.00", "6.02", "6.50", "7.00",
    "7.20", "7.40", "7.60", "8.00", "8.20", "8.40", "9.00", "9.20", "9.40",
    "9.60", "10.00", "10.01", "10.50", "11.00", "12.00",
}
_ALL_FIRMWARES = PS4_FIRMWARES | PS5_FIRMWARES

_PKG_CONTEXT = re.compile(r"\b(?:ps4|ps5|fpkg|pkg)\b|\.pkg\b", re.I)
# 5.05, 9.00, 4.xx, 10.1
_VERSION = r"(\d{1,2}\.(?:\d{1,2}|xx))"
_SUFFIX = r"\s*(\+|and beyond|or newer|plus)?"
_FW_WORDS = r"(?:\bfirmware\b|\bfw\b|\bofw\b)"
_BP_WORDS = r"\bbackport(?:ed)?\b"


@dataclass
class FirmwareHint:
    firmware: str | None = None
    backport: str | None = None
    note: str | None = None


def _is_ps(platform: str | None, text: str) -> bool:
    value = (platform or "").upper()
    if value in ("PS4", "PS5"):
        return True
    return bool(_PKG_CONTEXT.search(text or ""))


def _known_for(platform: str | None) -> set[str]:
    value = (platform or "").upper()
    if value == "PS4":
        return PS4_FIRMWARES
    if value == "PS5":
        return PS5_FIRMWARES
    return _ALL_FIRMWARES


def _canonical(version: str, platform: str | None, bare: bool = False) -> str | None:
    """Return a display version if plausible, otherwise None."""
    value = version.lower()
    if value.endswith(".xx"):
        base = value[:-3]
        try:
            return value if 1.0 <= float(base) <= 15.0 else None
        except ValueError:
            return None
    try:
        major, frac = value.split(".")
        number = float(value)
    except ValueError:
        return None
    if not 1.0 <= number <= 15.0:
        return None
    known = _known_for(platform)
    if value in known:
        return value
    if len(frac) == 1:
        normalized = f"{major}.{frac}0"
        return normalized if normalized in known else None
    if len(frac) == 2 and not bare:
        # Explicit "Firmware 9.04" can be newer than our list; bare (9.04) is
        # usually a game version and is only accepted when known.
        return value
    return None


def _search_values(text: str, words: str, platform: str | None) -> list[tuple[str, bool]]:
    pattern = re.compile(rf"(?:{words})[^0-9]{{0,24}}{_VERSION}{_SUFFIX}", re.I)
    found: list[tuple[str, bool]] = []
    for match in pattern.finditer(text):
        canonical = _canonical(match.group(1), platform)
        if canonical:
            found.append((canonical, bool(match.group(2))))
    return found


def detect(text: str, platform: str | None = None) -> FirmwareHint:
    text = unquote(text or "")
    if not text.strip():
        return FirmwareHint()
    is_ps = _is_ps(platform, text)
    known = _known_for(platform)

    backports = _search_values(text, _BP_WORDS, platform)
    firmware = _search_values(text, _FW_WORDS, platform)

    backport = backports[0][0] if backports else None

    firmware_version = None
    firmware_plus = False
    if firmware:
        firmware_version, firmware_plus = firmware[0]

    # Bare parenthesized/filename numbers are only firmware when there is no
    # backport hint and no explicit firmware keyword (otherwise "Backport 6.72"
    # would also look like a firmware requirement).
    if is_ps and not firmware_version and not backport:
        for match in re.finditer(rf"[\(\[]\s*(?:fw\s*)?{_VERSION}{_SUFFIX}\s*[\)\]]", text, re.I):
            canonical = _canonical(match.group(1), platform, bare=True)
            if canonical:
                firmware_version, firmware_plus = canonical, bool(match.group(2))
                break
        if not firmware_version:
            # Plain filename tokens such as "-5.05-" / "_9.00_" next to .pkg.
            for match in re.finditer(r"(?:^|[-_ ])(\d{1,2}\.\d{1,2})(?=[-_. ]|$)", text):
                version = match.group(1)
                if version in known:
                    firmware_version = version
                    break

    if firmware_version and firmware_plus and not firmware_version.endswith("+"):
        firmware_version += "+"

    parts = []
    if firmware_version:
        parts.append(f"Requires firmware {firmware_version}")
    if backport:
        parts.append(f"Backported to firmware {backport}")

    return FirmwareHint(
        firmware=firmware_version,
        backport=backport,
        note=" · ".join(parts) if parts else None,
    )


def _page_values(text: str, platform: str | None) -> tuple[set[str], set[str]]:
    text = unquote(text or "")
    firmware = set()
    for version, plus in _search_values(text, _FW_WORDS, platform):
        firmware.add(version + ("+" if plus and not version.endswith("+") else ""))
    backports = {version for version, _plus in _search_values(text, _BP_WORDS, platform)}
    return firmware, backports


def enrich_links(links: list[DownloadLink], page_text: str,
                 platform: str | None) -> str | None:
    """Add firmware/backport hints to PS4/PS5 links.

    Per-link hints (from labels/URLs) win.  A page-level value is applied only
    when the page mentions a single firmware/backport version.  Returns a short
    note for the details panel when the page mentions variants.
    """
    if (platform or "").upper() not in ("PS4", "PS5") and not _PKG_CONTEXT.search(page_text or ""):
        return None

    page_firmware, page_backports = _page_values(page_text or "", platform)
    page_fw = next(iter(page_firmware)) if len(page_firmware) == 1 else None
    page_bp = next(iter(page_backports)) if len(page_backports) == 1 else None

    page_notes = []
    if page_fw:
        page_notes.append(f"Requires firmware {page_fw}")
    if page_bp:
        page_notes.append(f"Backported to firmware {page_bp}")

    for link in links:
        own = detect(f"{link.label or ''} {link.url or ''}", platform)
        if own.firmware:
            link.firmware = own.firmware
        if own.backport:
            link.backport = own.backport
        if own.note:
            link.firmware_note = own.note
        if not link.firmware and page_fw:
            link.firmware = page_fw
        if not link.backport and page_bp:
            link.backport = page_bp
        if not link.firmware_note and page_notes:
            link.firmware_note = " · ".join(page_notes)

    notes = []
    if len(page_firmware) > 1:
        notes.append("Page mentions firmware " + ", ".join(sorted(page_firmware)))
    if len(page_backports) > 1:
        notes.append("Page mentions backports " + ", ".join(sorted(page_backports)))
    return " ".join(notes) if notes else None
