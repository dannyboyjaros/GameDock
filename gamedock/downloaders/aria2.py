"""aria2 integration through its JSON-RPC interface."""

from __future__ import annotations

import json
import urllib.request
from typing import Any

from ..sendresult import SendResult
from .base import DownloaderField, DownloaderPlugin, DownloaderStatus


class Aria2(DownloaderPlugin):
    id = "aria2"
    name = "aria2"
    description = "aria2c JSON-RPC (HTTP/FTP/BitTorrent)."
    color = "#38bdf8"
    homepage = "https://aria2.github.io/"
    hint = "Start aria2 with the RPC enabled, e.g. aria2c --enable-rpc --rpc-listen-port=6800"
    fields = (
        DownloaderField("host", "RPC host", "127.0.0.1"),
        DownloaderField("port", "RPC port", 6800, kind="int"),
        DownloaderField("secret", "RPC secret", "", kind="password",
                        hint="Optional. Must match --rpc-secret."),
        DownloaderField("folder", "Download folder", "", kind="folder",
                        hint="Empty = aria2's default directory."),
    )

    # ------------------------------------------------------------------ helpers
    def endpoint(self, options: dict) -> str:
        host = str(self.option(options, "host", "127.0.0.1")).strip() or "127.0.0.1"
        port = int(self.option(options, "port", 6800) or 6800)
        return f"http://{host}:{port}/jsonrpc"

    def payload(self, options: dict, method: str, params: list[Any] | None = None,
                request_id: str = "gamedock") -> dict:
        values = list(params or [])
        secret = str(self.option(options, "secret", "") or "").strip()
        if secret:
            values.insert(0, f"token:{secret}")
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "method": method,
            "params": values,
        }

    def rpc(self, options: dict, method: str, params: list[Any] | None = None,
            timeout: float = 8.0) -> Any:
        body = json.dumps(self.payload(options, method, params)).encode("utf-8")
        request = urllib.request.Request(
            self.endpoint(options),
            data=body,
            method="POST",
            headers={"Content-Type": "application/json", "Accept": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8", "replace"))
        if "error" in data:
            raise RuntimeError(data["error"].get("message") or "aria2 RPC error")
        return data.get("result")

    # ------------------------------------------------------------------- status
    def status(self, config, options: dict) -> DownloaderStatus:
        try:
            version = self.rpc(options, "aria2.getVersion", timeout=3.0)
            version_text = (version or {}).get("version") or "running"
            return DownloaderStatus(self.id, True, "aria2 connected", f"version {version_text}")
        except Exception as exc:
            return DownloaderStatus(self.id, False, "aria2 not reachable", str(exc))

    # --------------------------------------------------------------------- send
    def send(self, config, options, package, urls, passwords, source_url="", download_dir=""):
        folder = (download_dir or self.option(options, "folder", "") or "").strip()
        sent = 0
        errors: list[str] = []
        for url in urls:
            try:
                opts = {"dir": folder} if folder else {}
                self.rpc(options, "aria2.addUri", [[url], opts])
                sent += 1
            except Exception as exc:
                errors.append(str(exc))
        if sent:
            detail = f"aria2 · {sent}/{len(urls)} link(s)"
            if errors:
                detail += " · " + "; ".join(errors[:2])
            return SendResult(True, self.id, f"Sent {sent} link(s) to aria2", detail)
        return SendResult(False, self.id, "Could not add links to aria2",
                          "; ".join(errors[:3]) or "RPC unavailable")


PLUGIN = Aria2()
