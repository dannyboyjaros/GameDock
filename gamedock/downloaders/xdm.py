"""Xtreme Download Manager (XDM 9 headless CLI, XDM 8 fallback)."""

from __future__ import annotations

from pathlib import Path

from .base import DownloaderField
from .cli_base import CliDownloader


class XDM(CliDownloader):
    id = "xdm"
    name = "Xtreme Download Manager"
    description = "XDM 9 headless command line; XDM 8 opens the Add URL dialog."
    color = "#f97316"
    homepage = "https://xtremedownloadmanager.com/"
    hint = "XDM 9: xdm-app --headless -o folder URL. XDM 8 has no headless mode; it opens the URL dialog."
    exe_names = ("xdm-app", "xdm-app.exe", "xdman", "xdman.exe")
    relative_paths = (
        "XDM/xdm-app.exe",
        "XDM/xdman.exe",
        "xdm-app/xdm-app.exe",
        "Programs/xdm-app/xdm-app.exe",
        "Programs/XDM/xdm-app.exe",
        "Programs/XDM/xdman.exe",
    )
    missing_hint = "Install XDM 9, or set the full path to xdm-app.exe."
    fields = (
        DownloaderField("executable", "XDM executable", "", kind="file",
                        placeholder="Auto-detect (xdm-app or xdman)"),
        DownloaderField("folder", "Download folder", "", kind="folder",
                        hint="Passed to XDM 9 as -o."),
    )

    def build_args(self, executable: Path, url: str, folder: str, options):
        name = executable.name.lower()
        if "xdm-app" in name:
            target = folder or str(Path.home() / "Downloads")
            return [executable, "--headless", "-o", target, url]
        return [executable, url]


PLUGIN = XDM()
