# GameDock user guide

GameDock is a desktop app that searches several game-download sites at once and
sends the links it finds to your download manager.

## The window at a glance

- **Sidebar (left)** — navigation and the list of sources. Every source has a
  switch; turn it off to exclude it from searches. On the bottom is the
  download-manager status card; click it to open Settings.
- **Search bar (top)** — press `Ctrl+K` from anywhere to focus it. Type at least
  two characters and results appear automatically after a short pause. Recent
  searches are offered as autocomplete suggestions.
- **Web Sources / Torrents toggle** — above Discover. Web mode searches the 38
  site plugins; Torrents mode searches the six tracker plugins and shows them
  in the sidebar instead.
- **Platform pills** — filter by PS5, PS4, PS3, PS2, PSP, Switch, Xbox, PC or
  Retro. Sources that do not host the selected platform are skipped and dimmed.
- **Sort** — right of the pills: Best match, Title A–Z or Source. **Retry
  failed** appears when one or more sources returned an error.
- **Results grid** — one card per game. Cards show cover art, platform and
  source. Click a card to open its links.
- **Details panel (right)** — links, sizes and archive passwords for the
  selected game. Close with `Esc` or the ✕ button.
- **Queue** — history of everything you sent to your download manager.
- **Sources** — list of installed site plugins, with toggles, reload and a
  starter template for new plugins.
- **Trackers** — torrent search plugins (EXT Torrent, TPB, 1337x, RuTracker,
  Torrminatorr, CS.RIN.RU).
- **Settings** — download manager, torrent manager, JDownloader/MyJDownloader,
  network limits, appearance.

## Finding a game

1. Type a title. All enabled sources are queried in parallel; counts appear
   under the heading.
2. Use the platform pills to narrow the list.
3. Click a card. The panel shows:
   - **Links** with host badges and file sizes. Tick the ones you want.
   - **Archive password** (if the site uses one) — it is applied automatically.
   - **About** — a short description.
4. Press **Send** (the button shows the selected manager, e.g. “Send to aria2”).

GameDock ships with 38 web sources and six tracker plugins. The sidebar shows
the current mode (Web Sources or Torrents); toggle one off to exclude it.
**Sources** and **Trackers** have the full list, reload button and a starter
template for writing your own site plugin.

## Sort, history and retry

- **Sort** (top right) orders the current grid by best match, title or source.
  The choice is remembered.
- The search field remembers your last 12 searches and offers them while typing.
- If a source fails (Cloudflare, timeout, layout change), a **Retry failed**
  button appears next to the result count. It repeats the search; successful
  sources are fetched again too, so it also refreshes the grid.
- Short confirmations and warnings appear in the status bar at the bottom of
  the window. GameDock never opens floating notification or pop-up windows.

## Loading more results

The first page contains up to “Results per page” items from every enabled
source (24 by default). To keep browsing without a specific game in mind:

- scroll near the bottom of the results, or
- press **Load more results** below the grid.

Each load fetches the next page (2, 3, …) from every enabled source and appends
the new cards. When no source has more pages, the button disappears. You can
change the page size in **Settings → Search & network → Results per page**.

## Mirrors and duplicate files

Repack sites often split a game into many parts and mirror each part on several
hosts. GameDock groups links by filename and **preselects one host per file**, so
you do not download the same part three times.

Other mirrors stay visible but unchecked; tick them manually if you prefer a
different host. **Select all** overrides the grouping and selects every mirror
(in that case expect duplicate downloads).

`PAGE` and `SHORTENER` rows are never selected automatically — send them only if
your download manager can handle the page, otherwise use **Browser scan**.

## Firmware and backports (PS4 / PS5)

PS4/PS5 packages are tied to a firmware version. Many sites encode the required
firmware in the filename (`...Game-(5.05)-PS4.pkg`) or mention a backport in the
post text. GameDock extracts those hints and shows them on each link:

- **FW 5.05** — the package requires firmware 5.05 (a `+` means “or newer”).
- **BP 6.72** — the package is backported to 6.72.
- The panel summary also lists unique values, e.g. `FW 5.05`.

![Firmware badges](firmware.png)

The detection is heuristic: it reads labels, filenames and page text. If a site
does not publish the information, no badge is shown. Always double-check before
installing, especially for updates and DLC.

### Firmware filter

When any firmware or backport values were detected, a **firmware filter** appears
next to the links header. Choose `FW 9.00` to show only packages that need
firmware 9.00, or `BP 4.xx` to show only backports for 4.xx. Hidden links are
unchecked automatically, so **Send** only sends matching files.

If no links were found, or only intermediate/shortener links are shown, use
**Browser scan**.

## Gated sites and LinkVault (SuperPSX)

Some SuperPSX mirrors are hidden behind **LinkVault** and a Cloudflare check.
The details panel shows them as `Game mirrors (MultiHost)` and
`Backport mirrors (MultiHost)` links. They are not sent to your download manager
directly — resolve them first:

1. Press **Browse** (or the browser icon on a specific link row).
2. Complete the Cloudflare check / sign in if the site asks.
3. Click a host button on the LinkVault page (FileKeeper, 1fichier, Moka…).
4. Press **Scan this page** in the GameDock browser window.

The captured host links are added to the details panel, with the password
(`SuperPSX`) and firmware/backport tags (e.g. `BP 4.xx`).

The embedded browser keeps cookies between runs, so you only need to sign in
once. If a page is gated by a subscription, log in with your own account.

### Import cookies from your browser

If you are already signed in to the site in Chrome, Edge, Brave or Firefox, you
can copy those cookies instead of typing the password again:

1. Open **Settings → Gated sites & cookies**.
2. Pick a browser profile (for example `Chrome · Default` or `Firefox · ...`).
3. Optional: limit the import to the relevant domains, e.g.
   `superpsx.com, link-vault.org`.
4. Press **Import cookies**. The count and any protected cookies are reported.

Cookies go only into GameDock’s private WebEngine profile. Firefox cookies are
plain; Chromium cookies use the browser’s DPAPI/AES-GCM key. Chrome 127+ may use
**app-bound encryption** for some cookies — those are skipped with a message,
and you can still sign in once in the embedded browser. **Clear GameDock
cookies** resets the embedded browser.

## Browser scan
Many sites protect mirror pages with Cloudflare or hide links behind a
JavaScript button ("Continue", "Get link", "Prepare download"). GameDock can open
those pages in a real, embedded Chromium browser, wait for the challenge, click
the obvious button and capture the real file URLs.

- It runs automatically when the details contain only `PAGE`/`SHORTENER` links
  (disable this in **Settings → Search & network**).
- You can start it manually with the **Browser scan** button.
- It scans at most two pages, with a ~30 second limit per page, and adds links as
  soon as they appear.
- Cookies persist between runs, so a Cloudflare clearance usually survives a
  restart.

If a page needs a login (for example a SuperPSX subscription or a ROMSFUN
account), import cookies from your normal browser (see above) or sign in inside
the embedded browser, then scan again.

## Cover art

Cards use the cover provided by the site when there is one. If a source only
exposes covers on its detail pages, GameDock fills them in lazily — only for
cards that actually become visible — from:

1. Steam’s store search (best for PC games, no account needed)
2. Wikipedia page images (console games, no account needed)
3. the source page’s own `og:image`

The lookup result and the image are cached on disk for 30 days, so the next
search is instant. You can disable the lookup in **Settings → Search & network**
(“Fetch missing cover art”). Clear the cache by deleting
`%LOCALAPPDATA%\GameDock\cache\covers`.

## Torrents and trackers

Click **Torrents** above Discover to switch the sidebar to the tracker plugins.
Search results are torrents; open one and press **Send** to hand the magnet to
the configured **Torrent manager**. The **All**/latest page is limited to each
tracker's **Games** category, so movie, TV and adult categories are excluded.

- **EXT Torrent** returns magnet links directly.
- **The Pirate Bay** uses the public APIBay index.
- **1337x** may occasionally require **Browse → Browser scan**.
- **RuTracker**, **Torrminatorr** and **CS.RIN.RU** require an account and are
  disabled by default. Sign in through the embedded browser, or keep them off.

The **Trackers** nav item lists all six plugins with the same on/off switches
as Sources. Platform filtering applies to trackers too.

## Download manager plugins

**Settings → Download manager** selects where **Send** goes. Every manager is a
separate plugin with its own form and **Test** button:

| Manager | Setup |
|---|---|
| JDownloader | Configure the cards below (local API, MyJDownloader, Folder Watch or clipboard) |
| aria2 | Run `aria2c --enable-rpc --rpc-listen-port=6800`; set host/port/secret |
| Motrix | Enable RPC in Motrix → Settings → Advanced (default port 16800) |
| uGet | Install uGet; the plugin calls `uget-gtk --quiet` |
| Internet Download Manager | Install IDM; the plugin calls `IDMan.exe /d URL /n` |
| Xtreme Download Manager | XDM 9 uses `xdm-app --headless`; XDM 8 opens its dialog |
| Free Download Manager | Install FDM 6; the plugin calls `fdm.exe --url` |
| pyLoad | Enter the web-interface URL, username and password |
| FreeRapid Downloader | Clipboard/TXT-list only (FreeRapid has no add-URL API) |
| Mister Download Manager | Install MDM; it accepts IDM’s command-line switches |

The full setup notes, limitations and the downloader-plugin API are in
[docs/download-managers.md](download-managers.md). The selected manager is shown
on the sidebar card and in the details panel’s send button.

## JDownloader modes

**Automatic** (recommended) picks the first available transport:

1. **Local API** — JDownloader running on the same PC. The first time, JD asks
   for permission; click *Allow*.
2. **MyJDownloader** — JD on a NAS, server or another PC. Enter your
   MyJDownloader email/password in Settings and pick a device.
3. **Folder Watch** — writes `.crawljob` files into JD's watched folder. Works
   when JD is not running yet or the API is disabled.
4. **Clipboard** — links and passwords are copied so you can paste them.

The status card in the sidebar tells you which transport is active.

### Archive passwords

Passwords are detected from the page (for example `www.ovagames.com`,
`DLPSGAME.COM`) and shown in the panel. They are sent along with the links:

- Local API: `passwords` field
- MyJDownloader: `extractPassword`
- Folder Watch: `extractPasswords=["..."]`
- Clipboard: appended to the copied text

JDownloader still has to be allowed to extract archives (it is on by default).
If extraction does not start, check **Settings → Archive Extractor** in JD.

## Queue

Every successful send is recorded with the game title, source, number of links,
transport and time. Double-click a row to open the source page. **Clear history**
removes the local list (it does not touch JDownloader).

## Settings

- **Download manager** — choose JDownloader, aria2, Motrix, uGet, IDM, XDM,
  FDM, pyLoad, FreeRapid or Mister; each plugin has a Test button.
- **Torrent manager** — choose the configured download manager, the Windows
  default torrent app, qBittorrent Web UI, Transmission RPC or Deluge Web UI.
- **JDownloader** — transfer mode, local host/port, Folder Watch path,
  download folder, auto-start and auto-extract.
- **MyJDownloader** — email, password, "remember password" and device name.
  On Windows the password is encrypted with DPAPI; on other platforms GameDock
  uses `keyring` when installed, otherwise it stores it base64-encoded (the UI
  warns you).
- **Search & network** — request timeout, results per source, proxy and the
  automatic browser scan.
- **Gated sites & cookies** — import cookies from Chrome/Edge/Brave/Firefox
  profiles, limit the import to certain domains, and clear the embedded
  browser’s cookies.
- **Appearance & data** — accent colour and shortcuts to the config/cache
  folders.

## Keyboard shortcuts

| Shortcut | Action |
|---|---|
| `Ctrl+K` | Focus/search the search bar |
| `Ctrl+R` | Repeat the current search |
| `Esc` | Close the details panel |
| `Ctrl+1…4` | Discover / Queue / Sources / Settings |

## Updates and plugin changes

- Site changed? Open **Sources** and press **Reload**. If a plugin now fails, the
  error is shown on its card and in the log.
- New plugin: drop a `.py` file into the plugins folder (**Sources → Open
  folder**) and press **Reload**.
- Log file: **Settings → Open config folder → logs/gamedock.log**.

## Windows app and installer

If you use the pre-built version, run `GameDock-Setup-1.2.0.exe`. It installs
per user (no administrator prompt) into `%LOCALAPPDATA%\Programs\GameDock` and
adds Start Menu/desktop shortcuts. The portable ZIP contains the same app folder
and can be unpacked anywhere.

To build it yourself, see **README → Windows EXE and installer**. The installer
does not delete `%APPDATA%\GameDock`, so plugins, settings and the queue survive
uninstall/reinstall.

## Portable mode and data

Set `GAMEDOCK_HOME` before starting the app to keep everything (config, plugins,
cache, logs) in one folder:

```powershell
set GAMEDOCK_HOME=C:\Tools\GameDockData
python -m gamedock
```

Default locations are listed in the README.
