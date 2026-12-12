"""Motrix integration (aria2 JSON-RPC on port 16800 by default)."""

from __future__ import annotations

from .aria2 import Aria2
from .base import DownloaderField


class Motrix(Aria2):
    id = "motrix"
    name = "Motrix"
    description = "Motrix uses aria2 internally; add downloads through its RPC."
    color = "#22c55e"
    homepage = "https://motrix.app/"
    hint = "Motrix Settings → Advanced → RPC: enable it, then copy the port and secret here."
    fields = (
        DownloaderField("host", "RPC host", "127.0.0.1"),
        DownloaderField("port", "RPC port", 16800, kind="int"),
        DownloaderField("secret", "RPC secret", "", kind="password",
                        hint="Motrix Settings → Advanced → RPC secret."),
        DownloaderField("folder", "Download folder", "", kind="folder",
                        hint="Empty = Motrix's default directory."),
    )


PLUGIN = Motrix()
