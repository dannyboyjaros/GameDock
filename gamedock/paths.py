"""Cross-platform application paths.

Set the ``GAMEDOCK_HOME`` environment variable to run in portable mode:
all configuration, plugins and caches will live inside that directory.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_DIR_NAME = "GameDock"


def _is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def bundle_root() -> Path:
    """Directory that contains the application bundle / source checkout."""
    if _is_frozen():
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent.parent


def _portable_root() -> Path | None:
    raw = os.environ.get("GAMEDOCK_HOME", "").strip()
    return Path(raw).expanduser().resolve() if raw else None


def _config_root() -> Path:
    portable = _portable_root()
    if portable:
        return portable
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(base) / APP_DIR_NAME
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_DIR_NAME
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / APP_DIR_NAME


def _cache_root() -> Path:
    portable = _portable_root()
    if portable:
        return portable / "cache"
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / APP_DIR_NAME / "cache"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Caches" / APP_DIR_NAME
    base = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(base) / APP_DIR_NAME


CONFIG_DIR: Path = _config_root()
CACHE_DIR: Path = _cache_root()
LOG_DIR: Path = CONFIG_DIR / "logs"
PLUGIN_DIR: Path = CONFIG_DIR / "plugins"
TRACKER_DIR: Path = CONFIG_DIR / "trackers"
DOWNLOADER_PLUGIN_DIR: Path = CONFIG_DIR / "downloaders"
COVER_CACHE_DIR: Path = CACHE_DIR / "covers"
WEB_PROFILE_DIR: Path = CACHE_DIR / "webprofile"
CONFIG_FILE: Path = CONFIG_DIR / "config.json"
QUEUE_FILE: Path = CONFIG_DIR / "queue.json"

# Plugins shipped with the app.  In a frozen build they are extracted to the
# bundle root, next to the executable's resources.
_PLUGIN_CANDIDATES = [
    bundle_root() / "plugins",
    Path(__file__).resolve().parent / "plugins",
]
BUILTIN_PLUGIN_DIR: Path = next((path for path in _PLUGIN_CANDIDATES if path.exists()), _PLUGIN_CANDIDATES[0])
_TRACKER_CANDIDATES = [
    bundle_root() / "trackers",
    Path(__file__).resolve().parent / "trackers",
]
BUILTIN_TRACKER_DIR: Path = next((path for path in _TRACKER_CANDIDATES if path.exists()), _TRACKER_CANDIDATES[0])
RESOURCE_DIR: Path = Path(__file__).resolve().parent / "resources"


def ensure_dirs() -> None:
    for folder in (CONFIG_DIR, CACHE_DIR, LOG_DIR, PLUGIN_DIR, TRACKER_DIR, DOWNLOADER_PLUGIN_DIR, COVER_CACHE_DIR, WEB_PROFILE_DIR):
        folder.mkdir(parents=True, exist_ok=True)


def open_in_file_manager(path: Path) -> None:
    """Reveal a folder in the platform file manager (best effort)."""
    import subprocess

    path = Path(path)
    try:
        if sys.platform == "win32":
            os.startfile(str(path))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
    except Exception:
        pass
