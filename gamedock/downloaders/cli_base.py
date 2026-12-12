"""Shared base for download managers that accept command-line URLs."""

from __future__ import annotations

from pathlib import Path

from ..sendresult import SendResult
from .base import (
    DownloaderPlugin,
    DownloaderStatus,
    executable_status,
    find_executable,
    launch_process,
)


class CliDownloader(DownloaderPlugin):
    exe_names: tuple[str, ...] = ()
    relative_paths: tuple[str, ...] = ()
    missing_hint: str = "Install the download manager or set the executable path."
    supports_folder = True
    supports_queue = False

    def executable(self, options: dict) -> Path | None:
        override = str(self.option(options, "executable", "") or "").strip()
        if override:
            candidate = Path(override).expanduser()
            if candidate.is_file():
                return candidate
        return find_executable(list(self.exe_names), self.relative_paths)

    def status(self, config, options: dict) -> DownloaderStatus:
        return executable_status(self, self.executable(options), self.missing_hint)

    def build_args(self, executable: Path, url: str, folder: str, options: dict) -> list:
        raise NotImplementedError

    def send(self, config, options, package, urls, passwords, source_url="", download_dir=""):
        executable = self.executable(options)
        if executable is None:
            return SendResult(False, self.id, f"{self.name} was not found", self.missing_hint)
        folder = (download_dir or self.option(options, "folder", "") or "").strip()
        sent = 0
        errors: list[str] = []
        for url in urls:
            try:
                launch_process(self.build_args(executable, url, folder, options))
                sent += 1
            except Exception as exc:
                errors.append(f"{exc.__class__.__name__}: {exc}")
        if sent:
            detail = f"{self.name} · {sent}/{len(urls)} link(s)"
            if errors:
                detail += " · " + "; ".join(errors[:2])
            return SendResult(True, self.id, f"Sent {sent} link(s) to {self.name}", detail)
        return SendResult(False, self.id, f"Could not start {self.name}",
                          "; ".join(errors[:3]) or str(executable))
