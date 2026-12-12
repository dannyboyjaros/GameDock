"""Internet Download Manager (Windows) via IDMan.exe command line."""

from __future__ import annotations

from .base import DownloaderField
from .cli_base import CliDownloader


class IDM(CliDownloader):
    id = "idm"
    name = "Internet Download Manager"
    description = "IDM on Windows, using its native command-line switches."
    color = "#ef4444"
    homepage = "https://www.internetdownloadmanager.com/"
    hint = "IDM: IDMan.exe /d URL /p folder /n. Enable silent mode to avoid a dialog per link."
    exe_names = ("IDMan.exe", "idman.exe")
    relative_paths = (
        "Internet Download Manager/IDMan.exe",
        "Internet Download Manager/idman.exe",
    )
    missing_hint = "Install IDM, or set the full path to IDMan.exe."
    supports_queue = True
    fields = (
        DownloaderField("executable", "IDMan.exe", "", kind="file",
                        placeholder="Auto-detect"),
        DownloaderField("folder", "Download folder", "", kind="folder",
                        hint="Passed as IDM /p."),
        DownloaderField("queue", "Add to queue without starting", False, kind="bool",
                        hint="Adds IDM /a."),
    )

    def build_args(self, executable, url, folder, options):
        args = [executable, "/n", "/d", url]
        if folder:
            args += ["/p", folder]
        if bool(self.option(options, "queue", False)):
            args.append("/a")
        return args


PLUGIN = IDM()
