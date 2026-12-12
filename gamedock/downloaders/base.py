"""Base classes for download-manager plugins.

Each manager is a small plugin that knows how to check its status and hand a
list of URLs to the running application.  The app's Settings view builds its
form from :attr:`DownloaderPlugin.fields`, so adding a manager does not need
any UI changes.
"""

from __future__ import annotations

import logging
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..sendresult import SendResult

log = logging.getLogger(__name__)

DEVNULL = subprocess.DEVNULL


@dataclass(frozen=True)
class DownloaderField:
    key: str
    label: str
    default: Any = ""
    placeholder: str = ""
    hint: str = ""
    #: text | password | int | folder | file | bool
    kind: str = "text"
    required: bool = False


@dataclass
class DownloaderStatus:
    manager_id: str
    connected: bool
    label: str
    detail: str = ""


class DownloaderPlugin:
    """Base class for a download-manager integration."""

    id: str = ""
    name: str = ""
    description: str = ""
    color: str = "#7c6cff"
    homepage: str = ""
    #: shown in Settings below the generated form
    hint: str = ""
    fields: tuple[DownloaderField, ...] = ()

    def option(self, options: dict, key: str, default: Any = None) -> Any:
        value = (options or {}).get(key)
        if value not in (None, ""):
            return value
        for field in self.fields:
            if field.key == key:
                return field.default if field.default not in (None, "") else default
        return default

    def status(self, config, options: dict) -> DownloaderStatus:
        raise NotImplementedError

    def test(self, config, options: dict) -> DownloaderStatus:
        return self.status(config, options)

    def send(
        self,
        config,
        options: dict,
        package: str,
        urls: list[str],
        passwords: list[str],
        source_url: str = "",
        download_dir: str = "",
    ) -> SendResult:
        raise NotImplementedError

    def __repr__(self) -> str:
        return f"<Downloader {self.id}>"


# --------------------------------------------------------------------- process
def launch_process(args: list[Any]) -> None:
    """Start a GUI download manager without waiting for it."""
    command = [str(arg) for arg in args]
    kwargs: dict[str, Any] = {
        "stdin": DEVNULL,
        "stdout": DEVNULL,
        "stderr": DEVNULL,
        "close_fds": True,
    }
    if sys.platform == "win32":
        kwargs["creationflags"] = (
            getattr(subprocess, "DETACHED_PROCESS", 0)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        )
    else:
        kwargs["start_new_session"] = True
    log.info("Launching download manager: %s", " ".join(command[:3]))
    subprocess.Popen(command, **kwargs)


def program_roots() -> list[Path]:
    """Common install locations for Windows/macOS/Linux applications."""
    roots: list[Path] = []
    if sys.platform == "win32":
        for variable in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA", "APPDATA"):
            value = os.environ.get(variable)
            if value:
                roots.append(Path(value))
        roots.append(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs")
        roots.append(Path.home() / "AppData" / "Local" / "Programs")
    elif sys.platform == "darwin":
        roots.extend([Path("/Applications"), Path.home() / "Applications"])
    else:
        roots.extend([Path.home() / ".local" / "bin", Path("/usr/bin"), Path("/usr/local/bin"), Path("/opt")])
    seen: set[Path] = set()
    out: list[Path] = []
    for root in roots:
        if root and root not in seen and root.exists():
            seen.add(root)
            out.append(root)
    return out


def find_executable(names: list[str], relative_paths: list[str] | tuple[str, ...] = ()) -> Path | None:
    """Find an executable by PATH or by well-known relative install paths."""
    import shutil

    for name in names:
        found = shutil.which(name)
        if found:
            return Path(found)
    for root in program_roots():
        for relative in relative_paths:
            candidate = root / relative
            if candidate.is_file():
                return candidate
    return None


def executable_status(
    plugin: DownloaderPlugin,
    executable: Path | None,
    missing_detail: str,
) -> DownloaderStatus:
    if executable:
        return DownloaderStatus(plugin.id, True, f"{plugin.name} found", str(executable))
    return DownloaderStatus(plugin.id, False, f"{plugin.name} not found", missing_detail)
