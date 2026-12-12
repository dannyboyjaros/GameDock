"""uGet integration through its uget-gtk command line."""

from __future__ import annotations

from .base import DownloaderField
from .cli_base import CliDownloader


class UGet(CliDownloader):
    id = "uget"
    name = "uGet"
    description = "uGet download manager (curl/aria2 backend)."
    color = "#eab308"
    homepage = "https://ugetdm.com/"
    hint = "uGet's command line is uget-gtk --quiet URL. Set the executable if it is not on PATH."
    exe_names = ("uget-gtk", "uget-gtk.exe", "uget", "uget.exe")
    relative_paths = (
        "uGet/uget-gtk.exe",
        "uGet/uget.exe",
        "Programs/uGet/uget-gtk.exe",
        "Programs/uGet/uget.exe",
    )
    missing_hint = "Install uGet from ugetdm.com, or set the uget-gtk executable path."
    fields = (
        DownloaderField("executable", "uget-gtk executable", "", kind="file",
                        placeholder="Auto-detect"),
        DownloaderField("folder", "Download folder", "", kind="folder",
                        hint="Passed as uget-gtk --folder."),
    )

    def build_args(self, executable, url, folder, options):
        args = [executable, "--quiet"]
        if folder:
            args.append(f"--folder={folder}")
        args.append(url)
        return args


PLUGIN = UGet()
