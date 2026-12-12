# Download manager plugins

GameDock can hand links to **10 download managers**. Each one is a separate
plugin, so you can add your own in `%APPDATA%\GameDock\downloaders` without
touching the app.

Open **Settings → Download manager**, choose a manager, fill in its fields and
press **Test**. The selected manager is used by the **Send** button in the
details panel.

Archive passwords are applied automatically by **JDownloader** and **pyLoad**.
The other managers receive the URLs only (FreeRapid also copies the password to
the clipboard alongside the links).

## Torrent manager

Magnet links and `.torrent` URLs are routed separately from normal file links.
Choose the behaviour in **Settings → Torrent manager**:

| Mode | What it does |
|---|---|
| Use configured download manager | Sends magnets to the manager selected above (aria2, Motrix, JDownloader, …) |
| Open magnet with default app | Lets Windows open the magnet with the default torrent program |
| qBittorrent Web UI | Logs in to qBittorrent and calls `/api/v2/torrents/add` |
| Transmission RPC | Calls `torrent-add` on the Transmission RPC endpoint |
| Deluge Web UI | Logs in and calls `core.add_torrent_magnet` |

qBittorrent defaults to `http://127.0.0.1:8080`, Transmission to
`http://127.0.0.1:9091` and Deluge to `http://127.0.0.1:8112`. Passwords are
stored with DPAPI/keyring protection. The **Test** button checks the selected
mode.

![Download manager settings](download-managers.png)

| Manager | Transport | What you need |
|---|---|---|
| JDownloader | Local API, MyJDownloader, Folder Watch, clipboard | Existing JDownloader settings below the card |
| aria2 | JSON-RPC | `aria2c --enable-rpc --rpc-listen-port=6800` |
| Motrix | aria2 JSON-RPC | Motrix running; RPC enabled in Settings → Advanced |
| uGet | `uget-gtk` CLI | uGet installed, or set `uget-gtk` path |
| Internet Download Manager | `IDMan.exe` CLI | IDM installed on Windows |
| Xtreme Download Manager | `xdm-app --headless` | XDM 9; XDM 8 opens its Add URL dialog |
| Free Download Manager | `fdm.exe --url` | FDM 6 installed |
| pyLoad | HTTP API | pyLoad web interface URL, username, password |
| FreeRapid Downloader | Clipboard + TXT list | FreeRapid running with clipboard monitoring |
| Mister Download Manager | IDM-compatible CLI | MDM installed, or set its executable |

## aria2

Start aria2 with the RPC enabled:

```bash
aria2c --enable-rpc --rpc-listen-port=6800
```

If you use `--rpc-secret=...`, put the same secret in the plugin. The host,
port, secret and optional download folder are all configurable. aria2 accepts
HTTP/FTP and magnet links through `aria2.addUri`.

## Motrix

Motrix uses aria2 internally. In **Motrix → Settings → Advanced → RPC**, enable
the RPC, keep the port (default 16800) and copy the secret. GameDock then sends
links exactly as it does to aria2.

## uGet

uGet’s command line is `uget-gtk --quiet URL` (plus `--folder` when a folder is
set). GameDock auto-detects common Windows install paths; if it cannot find
uGet, set the full path to `uget-gtk.exe`.

## Internet Download Manager

IDM is driven with its native switches:

```text
IDMan.exe /d URL /p folder /n
```

Enable **Add to queue without starting** to append `/a`. The executable is
auto-detected in `Program Files` and `Program Files (x86)`; override it if IDM
is installed elsewhere.

## Xtreme Download Manager

XDM 9 has a headless mode:

```bash
xdm-app --headless -o "D:\Downloads" "https://example.com/file.zip"
```

GameDock starts one headless process per link. XDM 8 has no headless mode, so
GameDock falls back to opening the URL in the app (the Add URL dialog).

## Free Download Manager

FDM 6 accepts:

```bash
fdm.exe --url "https://example.com/file.zip"
```

FDM may show its Add Download dialog for each link; there is no silent folder /
filename option in FDM 6’s CLI.

## pyLoad

Enable the pyLoad web interface and enter its URL (for example
`http://127.0.0.1:8000`), username and password. GameDock logs in through
`/api/login` and adds the package through `/api/addPackage`, including the
archive password and an optional destination folder.

## FreeRapid Downloader

FreeRapid has no public “add URL” API. GameDock therefore:

1. copies the links and password to the clipboard (FreeRapid’s clipboard monitor),
2. writes a `gamedock_*.txt` list in the configured folder or
   `%APPDATA%\GameDock\freerapid`,
3. starts `frd.exe` if it is installed.

Use **File → Add URL(s)** or import the generated TXT if clipboard monitoring is
disabled.

## Mister Download Manager

MDM is an open-source IDM alternative and understands the same switches:

```bash
misterdownloadmanager.exe /d URL /p folder /n
```

The executable is auto-detected from the usual install folders, or you can set
it manually. Enable **Add to queue without starting** to append `/a`.

## Adding your own download manager

Create a `.py` file in `%APPDATA%\GameDock\downloaders`:

```python
from gamedock.downloaders.base import DownloaderField, DownloaderPlugin

class MyManager(DownloaderPlugin):
    id = "mymanager"
    name = "My Manager"
    description = "Hand links to My Manager."
    fields = (
        DownloaderField("executable", "Executable", "", kind="file"),
        DownloaderField("folder", "Download folder", "", kind="folder"),
    )

    def status(self, config, options):
        from gamedock.downloaders.base import DownloaderStatus
        return DownloaderStatus(self.id, True, "Ready", options.get("executable", ""))

    def send(self, config, options, package, urls, passwords, source_url="", download_dir=""):
        from gamedock.sendresult import SendResult
        # start your manager here
        return SendResult(True, self.id, f"Sent {len(urls)} link(s)")

PLUGIN = MyManager()
```

Subclass `CliDownloader` from `gamedock.downloaders.cli_base` if your manager
accepts URLs on the command line; it handles executable detection, argument
construction and spawning for you.

Fields support `text`, `password`, `int`, `folder`, `file` and `bool`. Password
fields are stored with the same DPAPI/keyring protection as the
MyJDownloader password.
