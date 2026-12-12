"""FreeRapid Downloader - clipboard/watch integration.

FreeRapid has no public add-URL API.  It monitors the clipboard and can
import TXT lists, so this plugin writes a list, copies the links and (when
available) launches FreeRapid.  Its status is honest about the limitation.
"""

from __future__ import annotations

import time
from pathlib import Path

from ..paths import CONFIG_DIR
from ..sendresult import SendResult
from .base import DownloaderField, DownloaderPlugin, DownloaderStatus, find_executable, launch_process

_RELATIVE = (
    "FreeRapid/frd.exe",
    "FreeRapid-0.9u4/frd.exe",
    "Programs/FreeRapid/frd.exe",
    "Programs/FreeRapid-0.9u4/frd.exe",
)


class FreeRapid(DownloaderPlugin):
    id = "freerapid"
    name = "FreeRapid Downloader"
    description = "Clipboard/TXT-list integration (FreeRapid has no add-URL API)."
    color = "#f43f5e"
    homepage = "https://wordrider.net/freerapid/"
    hint = "FreeRapid monitors the clipboard. GameDock also writes a .txt list you can import."
    fields = (
        DownloaderField("executable", "frd.exe", "", kind="file",
                        placeholder="Auto-detect"),
        DownloaderField("folder", "Import/export folder", "", kind="folder",
                        hint="Where the generated .txt list is written."),
    )

    def executable(self, options: dict) -> Path | None:
        override = str(self.option(options, "executable", "") or "").strip()
        if override:
            candidate = Path(override).expanduser()
            if candidate.is_file():
                return candidate
        return find_executable(["frd", "frd.exe"], _RELATIVE)

    def status(self, config, options: dict) -> DownloaderStatus:
        executable = self.executable(options)
        if executable:
            return DownloaderStatus(self.id, True, "FreeRapid found", str(executable))
        return DownloaderStatus(
            self.id, True, "FreeRapid clipboard mode",
            "Links are copied and written to a TXT list; install FreeRapid for automatic monitoring.",
        )

    def send(self, config, options, package, urls, passwords, source_url="", download_dir=""):
        text = "\n".join(urls)
        if passwords:
            text += "\n\nArchive password: " + " / ".join(passwords)
        folder = (download_dir or self.option(options, "folder", "") or "").strip()
        target_dir = Path(folder) if folder else (CONFIG_DIR / "freerapid")
        written = ""
        try:
            target_dir.mkdir(parents=True, exist_ok=True)
            path = target_dir / f"gamedock_{time.strftime('%Y%m%d_%H%M%S')}.txt"
            path.write_text(text + "\n", encoding="utf-8")
            written = str(path)
        except Exception:
            pass
        executable = self.executable(options)
        if executable:
            try:
                launch_process([executable])
            except Exception:
                pass
        detail = "FreeRapid monitors the clipboard"
        if written:
            detail += f" · list: {written}"
        return SendResult(
            True,
            "clipboard",
            f"Copied {len(urls)} link(s) for FreeRapid",
            detail,
            copy_text=text,
        )


PLUGIN = FreeRapid()
