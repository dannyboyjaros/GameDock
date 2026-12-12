"""Mister Download Manager (IDM-compatible command line)."""

from __future__ import annotations

from .base import DownloaderField
from .idm import IDM


class Mister(IDM):
    id = "mister"
    name = "Mister Download Manager"
    description = "Open-source IDM alternative; understands IDM's /d /p /f /a /n switches."
    color = "#a78bfa"
    homepage = "https://misterdownloadmanager.com/"
    hint = "MDM uses the same switches as IDM: misterdownloadmanager.exe /d URL /p folder /n."
    exe_names = ("misterdownloadmanager", "misterdownloadmanager.exe")
    relative_paths = (
        "Mister Download Manager/misterdownloadmanager.exe",
        "misterdownloadmanager/misterdownloadmanager.exe",
        "Programs/Mister Download Manager/misterdownloadmanager.exe",
    )
    missing_hint = "Install Mister Download Manager, or set the full path to misterdownloadmanager.exe."
    fields = (
        DownloaderField("executable", "misterdownloadmanager.exe", "", kind="file",
                        placeholder="Auto-detect"),
        DownloaderField("folder", "Download folder", "", kind="folder",
                        hint="Passed as MDM /p."),
        DownloaderField("queue", "Add to queue without starting", False, kind="bool",
                        hint="Adds MDM /a."),
    )


PLUGIN = Mister()
