# GameDock

**Find game downloads across several sites and send the links (plus archive passwords) to JDownloader — from one native desktop app.**

GameDock is a cross-platform Qt application with a plug-in architecture. Every
download site is a small Python plugin, so you can add your own sources without
touching the app.

![GameDock screenshot](docs/screenshot.png)

## Features

- **Unified search** across 38 web sources at once (PS5/PS4/PS3/PS2/PSP/Vita,
  Switch, Xbox, PC and retro ROMs), with a **Web Sources / Torrents** toggle.
- **Six tracker plugins** — EXT Torrent, The Pirate Bay, 1337x, RuTracker,
  Torrminatorr and CS.RIN.RU — in a dedicated **Trackers** view. EXT Torrent,
  The Pirate Bay and 1337x work without an account; the login-only trackers are
  off by default.
- **Platform-aware sources** — selecting PS5/PS4/PC/Retro automatically skips
  (and visually dims) sources that do not host that platform.
- **Game details panel** that extracts host links, file sizes and archive
  passwords and lets you pick exactly what to send.
- **Browser scan** — one click opens the intermediate/mirror page in a real
  Chromium window (bundled with Qt), waits out Cloudflare checks, follows
  JavaScript redirects and captures the final file links. This makes sources
  like DLPSGame or shortener-heavy repack sites usable.
- **JDownloader integration** with four transports, chosen automatically:
  local Click'n'Load API, MyJDownloader (remote), Folder Watch `.crawljob`
  files, or clipboard fallback.
- **10 download-manager plugins** — besides JDownloader: **aria2**, **Motrix**,
  **uGet**, **Internet Download Manager**, **Xtreme Download Manager**,
  **Free Download Manager**, **pyLoad**, **FreeRapid Downloader** and
  **Mister Download Manager**. Choose one in Settings; each has its own
  options form. See [docs/download-managers.md](docs/download-managers.md).
- **Torrent manager** — send magnet/.torrent links through the configured
  download manager, the Windows default torrent app, qBittorrent, Transmission
  or Deluge.
- **Archive passwords** are detected and passed to JDownloader automatically
  (`extractPassword` / `extractPasswords`); pyLoad receives them as well.
- **Queue history** of everything you sent.
- **Infinite scroll / Load more** — each source is paginated, so you can keep
  scrolling through the “All” page without a specific game in mind.
- **Mirror grouping** — when a game is split across several hosts, only one
  host per file is preselected, so “Select all” doesn’t download duplicates.
- **PS4/PS5 firmware & backport badges** — each PS link shows the required
  firmware or the backport target when the site exposes it, so you can pick a
  package that matches your console before downloading. A **firmware filter**
  in the details panel narrows the link list to exactly your firmware/backport.
- **Embedded sign-in browser** for gated mirrors (SuperPSX LinkVault): log in
  once, then scan the rendered page to capture the host links.
- **Cookie import** from Chrome, Edge, Brave, Chromium or Firefox — reuse the
  login from the browser where the site is already open (Settings → Gated
  sites & cookies). Chrome 127+ app-bound cookies are reported and skipped.
- **Sort, search history and retry** — order results by best match/title/source,
  get autocomplete for recent searches, and retry only the failed sources.
- **Windows EXE + installer** — `build.ps1` produces a self-contained folder,
  portable ZIP and an Inno Setup installer (no Python required).
- **Fast cover art** — site images are used first; cards without one are filled
  lazily from Steam / Wikipedia (no API keys) or the page’s own image, then
  cached on disk for 30 days.
- **Native UI** with a dark theme, cover art, platform filters, keyboard
  shortcuts and no web views for the app itself (Qt Widgets).
- **Plugin SDK** with an HTML parser, HTTP client, WordPress helpers and a
  documented API. See [docs/plugin-development.md](docs/plugin-development.md).

## Included sources

| Plugin | Content | Notes |
|---|---|---|
| DLPSGame | PS1–PS5, PSP, Vita, Xbox, Switch, Wii | Mirror pages are Cloudflare-protected; browser scan resolves them |
| SuperPSX | PS2–PS5, Xbox 360, PC | Direct mirrors (Mocha, FileKeeper, VikingFile, 1fichier) |
| NSWpedia | Switch NSP/XCI | Uses share.zip download pages |
| Romslab | Switch NSP/XCI | DataNodes / FileKeeper |
| ROMSFUN | Retro + PS/Xbox/Switch ROMs | Direct signed links, `romsfun.com` archive password |
| Ova Games | PC repacks | Mirror links are shorteners; browser scan helps |
| FitGirl Repacks | PC repacks | FileCrypt containers and magnets |
| DODI Repacks | PC repacks | ZOVO shortener links |
| SteamRIP | PC pre-installed | GoFile, 1fichier, Buzzheavier, FileDitch |
| WorldofPCGames | PC pre-installed | DataNodes and direct mirrors |
| ApunKaGames | PC repacks | AKGLinks download page; archive password |
| RomsPure | PS4/PS5/PS3/PS2/PSP/Switch/Wii/Retro | Final link generated after a countdown; browser scan resolves it |
| IGG Games | PC | Sitemap + search fallback (Cloudflare-safe), AdFly/MixDrop/Drive mirrors |
| GLOAD | PC, PS4/PS5, PS3, Xbox, Switch | FileCrypt containers for every host |
| Romspedia | Retro, Wii, PS2, PSP, Switch, Xbox | Direct signed ROM downloads after a short countdown |
| PlayZip | PC | Signed direct-download API; one download per 2 minutes per IP |
| SteamUnderground | PC | DataNodes and AkiraBox mirrors |
| Reloaded Steam | PC | DataNodes mirrors plus redistributables |
| SteamGG | PC | GoFile, DataNodes, AkiraBox and FileKeeper |
| SteamOra | PC | DataNodes and direct mirrors |
| GamePCFull | PC | Scene releases with FileCrypt containers |
| The Dark Games | PC | Upload.ee installers |
| Gamdie | PC | Indie games via sitemap search; Buzzheavier mirrors |
| GoG Revived | PC | DRM-free GoG-style releases; sealed mirrors use Browser scan |
| AnkerGames | PC | Pre-installed games; download button uses a session challenge |
| AstralGames | PC | Browsable pre-installed catalogue |
| GameBounty | PC | Pre-installed games; part links use Browser scan |
| Kryoto | PC | API-backed Kryo/VikingFile/Mocha mirrors |
| ZeiGames | PC | Pre-installed games; GoFile mirrors |
| GamezDL | PC, Switch | Scene releases and repacks with FileCrypt |
| RexaGames | PC | Versioned pre-installed builds |
| GAMESPACK | PC, PS5, Switch | WordPress search; DataNodes mirrors |
| itch.io | PC | Indie games and prototypes |
| Vimm's Lair | Retro | Classic console ROM vault |
| Axekin / RomHeaven / Ziperto / CG-gamesPC | Retro/PC | Browser-challenge sites; disabled by default, use Browse/Browser scan |

### Trackers

| Tracker | Notes |
|---|---|
| EXT Torrent | Direct magnet search, no account |
| The Pirate Bay | Public APIBay JSON search, no account |
| 1337x | Public search; Cloudflare may require Browser scan |
| RuTracker | Login/Cloudflare; disabled by default |
| Torrminatorr | Account required; disabled by default |
| CS.RIN.RU | Account required; disabled by default |

Sites change often. If a plugin breaks, open **Sources → Reload** and check the
error, or fix the plugin (they are plain Python files).

## Requirements

- **Python 3.10+** (3.11/3.12 recommended)
- Windows 10/11, macOS 12+, or a modern Linux desktop
- JDownloader 2 (optional — the app falls back to the clipboard)

## Install

```bash
cd jdownload-helper
python -m pip install -r requirements.txt
```

Then start the app:

```bash
python -m gamedock
```

On Windows you can double-click `run.bat`; on macOS/Linux use `./run.sh`
(`chmod +x run.sh` once).

> **Note:** `requirements.txt` pins PySide6 6.8.3 because it is the last
> release line that ships Qt WebEngine in the normal wheels. The browser scan
> needs Qt WebEngine; without it the rest of the app still works.
>
> Run GameDock from this folder (or install it in editable mode with
> `pip install -e .`). The built-in plugins live in `plugins/` next to the app;
> a plain wheel install does not include them.

### Portable mode

Set `GAMEDOCK_HOME` to keep config, plugins, cache and logs inside a folder:

```powershell
set GAMEDOCK_HOME=C:\Tools\GameDockData
python -m gamedock
```

### Windows EXE and installer

```powershell
# one-time build tools
python -m pip install pyinstaller
# optional: the installer compiler
winget install JRSoftware.InnoSetup

# build folder + portable ZIP + installer
.\build.ps1

# only the app folder and ZIP
.\build.ps1 -SkipInstaller
```

Output:

- `dist\GameDock\GameDock.exe` — self-contained app folder (no Python needed)
- `dist\GameDock-1.1.0-portable.zip` — unpack anywhere and run
- `dist\installer\GameDock-Setup-1.1.0.exe` — per-user installer with Start
  Menu/desktop shortcuts and an uninstaller

The installer is per-user (`%LOCALAPPDATA%\Programs\GameDock`) so it does not
need an administrator password. Your config, plugins and cache stay in
`%APPDATA%\GameDock` / `%LOCALAPPDATA%\GameDock` and survive upgrades.

## Quick start

1. Start JDownloader (or skip — links will go to the clipboard).
2. Launch GameDock. The first screen loads the newest releases from every
   enabled source.
3. Search for a game (or press `Ctrl+K`). Use the platform pills to filter.
4. Click a card. The right panel shows links, sizes and passwords.
5. Press **Send to JDownloader**. If a source uses mirror or shortener pages,
   press **Browser scan** (it also runs automatically when needed).
6. Check the **Queue** tab for a history of transfers.

## JDownloader setup

The app supports four modes and picks the best available one in **Automatic**
mode:

| Mode | When to use | Setup |
|---|---|---|
| Local API | JD on the same PC | Nothing. GameDock calls `127.0.0.1:9666`; confirm the permission dialog once |
| MyJDownloader | JD on a NAS/server/another PC | Enter your MyJDownloader email/password in Settings, run **Test connection**, pick a device |
| Folder Watch | JD not running yet, or API disabled | Enable the *Folder Watch* extension in JD and paste the folder path in Settings |
| Clipboard | Last resort | Nothing; links and passwords are copied |

Full details (including Linux/macOS paths and password extraction settings) are
in [docs/jdownloader-setup.md](docs/jdownloader-setup.md).

## Writing your own plugin

Plugins are single `.py` files. A minimal one is about 30 lines:

```python
from gamedock.sdk import Plugin, SearchResult, Page, extract_links

class MySite(Plugin):
    id = "mysite"
    name = "My Site"
    base_url = "https://example.com"
    platforms = ("PC",)

    def search(self, ctx, query, platform=None, page=1):
        dom = Page(ctx.http.get(f"{self.base_url}/?s={query}").text).dom
        return [
            SearchResult(plugin_id=self.id, title=a.text,
                         url=self.base_url + a.get("href"))
            for a in dom.select("article h2 a")
        ]

PLUGIN = MySite()
```

- Drop the file into `%APPDATA%\GameDock\plugins` (or use **Sources → New
  plugin**), press **Reload**, and it appears in the sidebar.
- Read the full guide: **[docs/plugin-development.md](docs/plugin-development.md)**.
- Test without the UI:

```bash
python -m gamedock.cli plugins
python -m gamedock.cli search "elden ring" --plugin mysite --details
python -m gamedock.cli details "https://example.com/game" --plugin mysite
python -m gamedock.cli search "elden ring" --page 2
```

## Project layout

```
gamedock/            application package
  app.py             entry point
  ui/                Qt widgets, theme, views
  plugins.py         plugin loader/registry
  sdk.py             public plugin API (HTTP, DOM, helpers, data models)
  net.py             HTTP client (curl_cffi / requests / urllib)
  htmldom.py         dependency-free HTML DOM + CSS selectors
  jdownloader.py     local API, MyJDownloader, .crawljob writer
  browser.py         Qt WebEngine based resolver
  cookies.py         Chrome/Edge/Brave/Firefox cookie import
  downloaders/       download-manager plugins (aria2, IDM, pyLoad, ...)
  torrents.py        qBittorrent / Transmission / Deluge / magnet hand-off
  sendrouter.py      routes normal links vs magnets to the right manager
  sendresult.py      shared send result for every transport
plugins/             built-in site plugins (one file per site)
trackers/            torrent search plugins
docs/                user guide, plugin guide, JDownloader guide
installer/           Inno Setup script
assets/              app icon and version info
build.ps1            PyInstaller + portable ZIP + installer
tests/               unit tests (no network required)
run.bat / run.sh     launchers
```

## Command line

```bash
python -m gamedock                       # start the app
python -m gamedock --query "zelda"       # prefill a search
python -m gamedock.cli plugins           # list plugins
python -m gamedock.cli search "zelda"    # search in the terminal
python -m gamedock.cli jd-test           # check the JDownloader connection
python -m gamedock.cli dm list            # list download-manager plugins
python -m gamedock.cli dm test -m aria2   # test a manager
python -m gamedock.cli dm send -m aria2 "https://example.com/file.zip"
```

## Tests

```bash
python -m unittest discover -s tests -v
```

The tests cover the HTML parser, link/password extraction, plugin loading,
`.crawljob` generation, the clipboard fallback, MyJDownloader crypto, sitemap
search, Chromium cookie decryption, the download-manager plugins and the
tracker/torrent routing. They do not hit the network.

## Troubleshooting

| Problem | Fix |
|---|---|
| “JDownloader not running” | Start JD, or set a Folder Watch folder, or use MyJDownloader. Check `python -m gamedock.cli jd-test` |
| No links found | Press **Browser scan**; some mirrors require a click or a login |
| PlayZip “one download every 2 minutes” | The site rate-limits per IP; wait a minute, then open the game again |
| Site returns 403/Cloudflare | The browser scan handles it. Make sure Qt WebEngine installed (see below) |
| Plugin error in Sources | Open the plugin file, check the error text, use `python -m gamedock.cli` to debug |
| `QtWebEngineWidgets` missing | `pip install "PySide6==6.8.3"` (6.12+ no longer bundles WebEngine) |
| Linux: Qt fails to start | Install the usual Qt runtime libs (libxkbcommon, libgl1, libegl1, fonts) |
| Wrong cover art | Covers are cached in `%LOCALAPPDATA%\GameDock\cache\covers`; delete that folder |

## Data locations

| What | Windows | macOS | Linux |
|---|---|---|---|
| Config, plugins, logs | `%APPDATA%\GameDock` | `~/Library/Application Support/GameDock` | `~/.config/GameDock` |
| Cache, web profile, covers | `%LOCALAPPDATA%\GameDock\cache` | `~/Library/Caches/GameDock` | `~/.cache/GameDock` |

Use **Settings → Open config folder** to jump there.

## Legal

GameDock does not host or distribute any content. It automates your browser:
it reads pages you could open yourself and hands links to your download
manager. Only download material you are legally allowed to download, and
respect the terms of service of the sites you use. The bundled plugins are
configuration examples; you are responsible for how you use them.

## License

MIT — see [LICENSE](LICENSE).
