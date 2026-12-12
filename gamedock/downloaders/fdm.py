"""Free Download Manager (FDM 6) command-line integration."""

from __future__ import annotations

from .base import DownloaderField
from .cli_base import CliDownloader


class FDM(CliDownloader):
    id = "fdm"
    name = "Free Download Manager"
    description = "FDM 6, using fdm.exe --url."
    color = "#0ea5e9"
    homepage = "https://www.freedownloadmanager.org/"
    hint = "FDM 6 supports fdm.exe --url URL. It may show the Add Download dialog for each link."
    exe_names = ("fdm.exe", "fdm")
    relative_paths = (
        "FreeDownloadManager/fdm.exe",
        "Free Download Manager/fdm.exe",
        "Programs/FreeDownloadManager/fdm.exe",
        "Programs/Free Download Manager/fdm.exe",
    )
    missing_hint = "Install FDM 6, or set the full path to fdm.exe."
    supports_folder = False
    fields = (
        DownloaderField("executable", "fdm.exe", "", kind="file",
                        placeholder="Auto-detect"),
    )

    def build_args(self, executable, url, folder, options):
        return [executable, "--url", url]


PLUGIN = FDM()
