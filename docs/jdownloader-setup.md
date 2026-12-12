# JDownloader setup

GameDock does not download anything itself. It hands links (and archive
passwords) to JDownloader 2.

There are four transports. **Automatic** mode tries them in the order below.

---

## 1. Local API (same PC)

This is the simplest and fastest option.

1. Start JDownloader 2.
2. Open GameDock. The sidebar card should say **Local JDownloader**.
3. The first time GameDock sends something, JDownloader asks whether to allow
   the connection. Click **Allow** (and optionally remember the decision).

GameDock uses the Click'n'Load API on `http://127.0.0.1:9666`:

```
POST /flash/add
urls=<one URL per line>
passwords=<archive password>
package=<game title>
source=<page URL>
dir=<download folder>       (optional)
autostart=1                 (optional)
```

If the port is different (JD → Settings → Advanced Settings →
`RemoteAPI: Local API Port`), set it in GameDock **Settings → Local port**.

### The API is not reachable

- Check that JD is actually running (not just the installer).
- Another application may have bound 9666 — change the port in both apps.
- On macOS/Linux, JD might need to be started with the GUI once so the API
  initializes.
- Use `python -m gamedock.cli jd-test` for a quick check.

> The old Click'n'Load API is enabled by default in JD2. If it was disabled, use
> Folder Watch or MyJDownloader instead.

---

## 2. MyJDownloader (remote)

Use this when JDownloader runs on a NAS, a home server, a Raspberry Pi or
another PC.

1. Create a free account at <https://my.jdownloader.org> and connect your JD
   instance to it (JD → Settings → MyJDownloader).
2. In GameDock open **Settings → MyJDownloader**.
3. Enter the account email and password.
4. Press **Test connection**. GameDock lists your devices in a dropdown.
5. Pick the device (or leave it empty to use the first one).

GameDock talks to the official MyJDownloader API, including AES-CBC encryption
and the request signature. Passwords are stored with Windows DPAPI when
available, otherwise via `keyring`, otherwise base64-encoded (the UI warns you).

Links are added with:

```json
{
  "links": "https://...\nhttps://...",
  "packageName": "Game title",
  "autostart": false,
  "autoExtract": true,
  "extractPassword": "www.ovagames.com",
  "priority": "DEFAULT",
  "overwritePackagizerRules": true
}
```

Additional passwords are added to JD's global extraction password list through
`/extraction/addArchivePassword`.

> MyJDownloader support needs the `cryptography` package. It is listed in
> `requirements.txt`; without it the other modes still work.

---

## 3. Folder Watch (`.crawljob`)

This works without the API and even when JD is not running — the files are
picked up when it starts.

1. In JDownloader: **Settings → Extensions → Folder Watch** → enable it.
2. Note the watched folder. The default is `folderwatch` inside the JD
   installation directory:
   - **Windows:** `%LOCALAPPDATA%\JDownloader 2\folderwatch`
   - **macOS:** `~/JDownloader/folderwatch` or inside the app bundle
   - **Linux:** `~/JDownloader/folderwatch`, `/opt/JDownloader/folderwatch`, …
3. In GameDock: **Settings → Folder Watch directory** → **Browse** or
   **Auto-detect**.
4. Make sure **Check Interval** in JD is not too long (default 10 s).

GameDock writes one `.crawljob` per link with:

```
packageName=Game title
text=https://host/file.part1.rar
enabled=TRUE
autoStart=FALSE
autoConfirm=TRUE
extractAfterDownload=TRUE
deepAnalyseEnabled=TRUE
overwritePackagizerEnabled=TRUE
extractPasswords=["password1", "password2"]
downloadFolder=C:/Games/Game title
comment=Added by GameDock (https://source/page)
```

JD moves processed files into `folderwatch/added`.

> `.crawljob` files can also be added manually via **File → Load
> Linkcontainer** in JD, which is useful for testing.

---

## 4. Clipboard fallback

If none of the above is available, GameDock copies the selected links and the
archive password to the clipboard and shows a warning toast. Paste them into
JD's LinkGrabber and set the password in the package's archive settings.

---

## Archive passwords

Many repack/ROM sites protect archives with a site-wide password.

- GameDock detects common patterns (`RAR password:`, `Password:`,
  `Extract password:`, domain names in parentheses).
- The password is shown in the details panel so you can verify/copy it.
- It is applied automatically to every link you send.
- Make sure JD's **Archive Extractor** is enabled and set to extract after
  download (`extractAfterDownload=TRUE` in `.crawljob` files, `autoExtract` for MyJDownloader).
- Some hosts put the password in the filename
  (`... (DLPSGAME.COM)-PPSA97867-FPKG.rar`). GameDock still passes it in the
  password field; JD's extractor matches it.

## Common JDownloader issues

| Symptom | Fix |
|---|---|
| “JDownloader asked for permission” | Confirm the dialog in JD, then send again |
| Links added but nothing downloads | Check JD is not in “Stop” mode and the links are online |
| Files land in the wrong folder | Clear **Download folder** in GameDock to use JD's defaults, or set the folder explicitly |
| Archive not extracted | Enable Archive Extractor in JD and check the password in the package properties |
| MyJDownloader login fails | Use the account email (not username), verify 2FA/app password support, run Test connection |
| Folder Watch does nothing | Verify the path in JD advanced settings `FolderWatch.folders` and that the extension is enabled |
| Local API unreachable | Check the port, firewall and that JD's GUI is running |
