# Writing GameDock plugins

A **plugin** teaches GameDock how to search one website and extract its download
links. Plugins are ordinary Python files — no build step, no registration, no
special tooling.

This guide is the full reference. If you only read one section, read
[Quick start](#quick-start) and [Testing](#testing-and-debugging).

---

## Where plugins live

GameDock loads `*.py` files from:

1. `plugins/` next to the application (built-in plugins)
2. Your user plugin folder:
   - **Windows:** `%APPDATA%\GameDock\plugins`
   - **macOS:** `~/Library/Application Support/GameDock/plugins`
   - **Linux:** `~/.config/GameDock/plugins`
   - Portable mode: `$GAMEDOCK_HOME/plugins`

Drop a file in, open **Sources → Reload**, and it appears instantly. A user
plugin with the same `id` as a built-in plugin overrides it — handy for fixing a
broken site without editing the app.

Files starting with `_` are ignored. Only one plugin per file is loaded: either
the last `Plugin` subclass in the file, or a module-level `PLUGIN` instance.

Tracker plugins use the same API but live in:

- `trackers/` next to the application (built-in)
- `%APPDATA%\GameDock\trackers` (user plugins)

They appear under **Trackers** and are searched when the **Torrents** toggle is
active. Return a normal `SearchResult`; put a direct magnet in
`result.extra["magnet"]` if you already have one, and `details()` can return it
as a `DownloadLink(kind="magnet")`.

---

## Quick start

```python
"""My first plugin."""

from gamedock.sdk import Plugin, SearchResult, GameDetails, Page, extract_links, find_passwords

class MySite(Plugin):
    id = "mysite"                      # lowercase, unique
    name = "My Site"                   # shown in the UI
    base_url = "https://example.com"
    description = "Downloads for PC games."
    platforms = ("PC",)
    color = "#7c6cff"

    def search(self, ctx, query, platform=None, page=1):
        url = f"{self.base_url}/?s={query}" if query else self.base_url
        dom = Page(ctx.http.get(url).text, url).dom

        results = []
        for card in dom.select("article"):
            link = card.find("h2 a") or card.find("a")
            if not link:
                continue
            results.append(SearchResult(
                plugin_id=self.id,
                title=link.text,
                url=self.base_url + link.get("href"),
            ))
        return results

    def details(self, ctx, result):
        page = ctx.page(result.url)
        return GameDetails(
            title=result.title,
            source_url=result.url,
            plugin_id=self.id,
            links=extract_links(page.dom, result.url),
            passwords=find_passwords(page.text),
        )

PLUGIN = MySite()
```

That is a complete, working plugin. Everything else in this guide is optional
polish or site-specific handling.

---

## Plugin anatomy

### Metadata attributes

| Attribute | Required | Meaning |
|---|---|---|
| `id` | yes | Unique id: lowercase letters, digits, `-`, `_` (2–41 chars) |
| `name` | yes | Display name in the sidebar and on cards |
| `base_url` | recommended | Site root, used for relative URLs and "Open page" |
| `description` | no | One sentence shown in **Sources** |
| `platforms` | recommended | Tuple like `("PS5", "PS4", "PC")`; used for filters and tooltips |
| `color` | no | Hex accent colour for the source dot/badge |
| `version` | no | Your plugin version string |
| `author` | no | Your name/handle |
| `homepage` | no | Project/website link |
| `supports_search` | no | Defaults to `True` |
| `options` | no | Default options dict (reserved for future UI) |

Standard platform names: `PS5`, `PS4`, `PS3`, `PS2`, `PSP`, `PS Vita`, `Switch`,
`Xbox`, `Wii`, `Retro`, `PC`.

### Methods

```python
def search(self, ctx, query, platform=None, page=1) -> list[SearchResult]
```

Return the results for a search. **An empty `query` means "latest releases"** —
return the newest posts, or reuse `search` with an empty term. `platform` is the
selected filter (you may ignore it; the UI also filters client-side). `page` is
the 1-based page number used by **Load more**; implement pagination when the
site supports it (see [Pagination](#pagination)).

```python
def latest(self, ctx, platform=None, page=1) -> list[SearchResult]
```

Optional. By default it calls `search(ctx, "", platform, page)`. Override it if
"latest" should hit a different URL (a home page, a "new releases" category).

```python
def details(self, ctx, result: SearchResult) -> GameDetails
```

Open one game page and return all download links, passwords and metadata.

```python
def matches(self, url: str) -> bool
```

Optional; used when resolving a pasted URL. The default checks `base_url`'s
host.

Raise a normal Python exception to signal failure. GameDock catches it, shows a
toast and marks the source with an error chip; the other sources keep working.

---

## Data classes

Import them from `gamedock.sdk`:

```python
from gamedock.sdk import SearchResult, DownloadLink, GameDetails
```

### `SearchResult`

| Field | Type | Notes |
|---|---|---|
| `plugin_id` | str | Set to `self.id` |
| `title` | str | HTML is stripped automatically |
| `url` | str | Absolute URL of the game page |
| `cover` | str? | Cover image URL (portrait art looks best) |
| `platform` | str? | e.g. `"PS5"`; inferred from title/url if omitted |
| `size` | str? | e.g. `"12.4 GB"` |
| `version` | str? | e.g. `"1.0.3"` |
| `tags` | list[str] | Small labels (`"repack"`, `"NSP"`, …) |
| `snippet` | str? | Short description shown in tooltips |
| `source_name` | str? | Filled by GameDock with your `name` |

### `DownloadLink`

| Field | Type | Notes |
|---|---|---|
| `url` | str | The link to send to JDownloader |
| `label` | str? | Human label ("Base game", "Update v1.2") |
| `host` | str? | Host name; inferred from a known-host table if omitted |
| `size` | str? | File size text |
| `kind` | str | See below |
| `password` | str? | Link-specific password (folder password) |
| `note` | str? | Extra hint shown in the tooltip |
| `firmware` | str? | PS4/PS5 required firmware (e.g. `9.00`, `9.00+`) |
| `backport` | str? | PS4/PS5 backport target firmware (e.g. `6.72`) |
| `firmware_note` | str? | Human-readable firmware hint |

`kind` values:

| Kind | Meaning | Sent by default |
|---|---|---|
| `direct` | A downloadable file or host page | yes |
| `container` / `crypt` | FileCrypt / DLC container | yes |
| `torrent` / `magnet` | Torrent file or magnet URI | yes |
| `shortener` | Ad-link redirect (ZOVO, TPI, ShrinkMe…) | yes, browser scan recommended |
| `page` | Intermediate page that needs a browser | yes, browser scan recommended |

When at least one direct/container link exists, GameDock leaves `page` and
`shortener` rows unchecked by default. If only intermediate links exist, they
are checked so you can still send them.

### `GameDetails`

| Field | Type | Notes |
|---|---|---|
| `title` | str | Game title |
| `source_url` | str | The page you resolved (**must** be `result.url`) |
| `plugin_id` | str | `self.id` |
| `cover` | str? | Cover image |
| `description` | str? | Plain text, shown under "About" |
| `platform` | str? | Standard platform name |
| `version` | str? | Game version |
| `size` | str? | Total size text |
| `links` | list[DownloadLink] | Everything you found |
| `passwords` | list[str] | Archive passwords, applied in JDownloader |
| `notes` | str? | Warning/hint shown in a callout box |
| `extra` | dict | Free-form data for your own use |

`source_url` must match the result URL (GameDock uses it to ignore stale
responses when you click quickly). Trailing slashes are ignored.

---

## The plugin context (`ctx`)

Every method receives `ctx` with these attributes:

| Attribute | Description |
|---|---|
| `ctx.http` | Shared HTTP client (cookies, retries, TLS impersonation, cache) |
| `ctx.log` | `logging.Logger` writing to the app log |
| `ctx.option(key, default)` | Per-plugin saved options (reserved) |
| `ctx.page(url)` | `ctx.http.get(url)` + `Page` wrapper |
| `ctx.cache` | Dict that lives for the duration of this context |

### HTTP client

```python
response = ctx.http.get(url, params={"q": query}, headers={"X": "y"},
                        referer=page_url, timeout=20, cache=True)
response.status   # int
response.ok       # 2xx?
response.text     # decoded string (charset detection included)
response.content  # bytes
response.url      # final URL after redirects
response.json()   # parsed JSON

ctx.http.post(url, data={"a": "b"})      # form body
ctx.http.get_json(url, params={...})     # JSON helper
ctx.http.follow("https://short.example/x")   # follow meta/JS redirects
```

- `cache=True` (default for `get`) caches 200 responses for 5 minutes.
- A 403/429/503 triggers one automatic homepage warm-up + retry.
- Cloudflare/bot challenges raise `BlockedError` (`gamedock.net.BlockedError`).
  Catch it if you want to return an intermediate link instead of failing.

---

## HTML parsing

`gamedock.sdk.parse(html)` (or `Page(html, url).dom`) returns a small
dependency-free DOM.

```python
dom = parse(html)
dom.select("article.item h2 a")     # list[Node]
dom.find("h1")                      # first match or None
dom.find_all("div", class_="card")  # tag/class/id/attrs filter
node.text                           # visible text, whitespace collapsed
node.own_text                       # text directly inside this node
node.get("href")                    # attribute (case-insensitive)
node.attrs                          # dict
node.classes                        # set[str]
node.id                             # str
node.parent                         # Node | None
node.elements()                     # child elements only
node.descendants()                  # all descendants
node.closest(".card")               # nearest ancestor matching
```

Supported selectors:

```
tag
.class
#id
tag.class#id[attr]
[attr]  [attr=value]  [attr*=value]  [attr^=value]  [attr$=value]
div a            (descendant)
div > a          (child)
a.one, a.two     (groups)
:first-child  :last-child  :nth-child(2)  :not(.class)
```

Images often use lazy-loading: check `img.get("data-src")` **and**
`img.get("src")`.

---

## Helper functions

```python
from gamedock.sdk import (
    Page, extract_links, find_passwords, find_size, guess_platform,
    guess_host, host_name, absolute_url, unique_links, dedupe_links,
    clean_html, clean_text, unescape, b64_html,
    wp_posts, wp_recent, wp_search,
    sitemap_urls, sitemap_search,
)
```

### `extract_links(source, base_url="", include_unknown=False)`

Scans anchors and `data-url`/`data-href` attributes for known file hosts
(1fichier, MEGA, MediaFire, Google Drive, Pixeldrain, GoFile, Buzzheavier,
FileCrypt, DDownload, VikingFile, AkiraBox, FileKeeper, Rootz, DataNodes,
FuckingFast, Mocha, and the common shorteners). Returns `DownloadLink` objects
with `host` and `kind` filled in.

- `include_unknown=True` also returns other external links (useful when a site
  hides hosts behind an unknown intermediate domain).
- Links pointing to the page's own domain are skipped automatically.

```python
links = extract_links(page.dom, result.url)
```

### `find_passwords(text)`

Looks for patterns like:

```
RAR password: www.example.com
Extract password: my-pass-2025
Password: (SITE.COM)
pass: secret
```

Domain-like values in parentheses are also detected. Common false positives
("password: protected") are filtered out.

```python
passwords = find_passwords(page.text)
```

### `find_size(text)` / `guess_platform(*texts)`

`find_size` returns the first `"12.4 GB"`-style value. `guess_platform` scans
titles and URLs for PS5/PS4/PS3/PS2/PSP/Vita/Switch/Xbox/Wii/PC/retro console
slugs.

### WordPress helpers

Most download sites run WordPress and expose a public REST API. This is much
more stable than scraping search pages:

```python
posts = wp_posts(ctx, "https://site.com", "elden ring", per_page=24)
# [{"link": "...", "title": {"rendered": "..."}, "excerpt": {...},
#   "jetpack_featured_media_url": "..."}]

posts = wp_recent(ctx, "https://site.com")       # newest posts
items = wp_search(ctx, "https://site.com", "zelda")  # all post types
```

### Sitemap helpers

When a site hides its search behind Cloudflare (IGG is a good example), its
public sitemap is often still readable:

```python
urls = sitemap_urls(
    ctx,
    ["https://site.com/wp-sitemap-posts-post-1.xml"],
    "site_posts",                 # disk cache key
    include=r"/[^/]+\.html?$",    # only game pages
    ttl_hours=24,
)

matches = sitemap_search(
    ctx, ["https://site.com/post-sitemap.xml"],
    "site_posts", "elden ring", per_page=24, page=page,
)
```

`sitemap_urls` follows a sitemap index (child `.xml` files) automatically and
caches the result in `%LOCALAPPDATA%\GameDock\cache\sitemaps`. `sitemap_search`
filters and ranks URLs by the query words in the slug.

### WordPress game-site base class

Most PC download sites in this app are WordPress blogs. Instead of copying the
same search/details code, subclass `WordPressGamePlugin`:

```python
from gamedock.wp_plugin import WordPressGamePlugin

class MySite(WordPressGamePlugin):
    id = "mysite"
    name = "My Site"
    base_url = "https://mysite.example"
    description = "Pre-installed PC games."
    platforms = ("PC",)
    color = "#38bdf8"

PLUGIN = MySite()
```

It provides REST-based search/pagination, title cleanup, cover art, size and
password detection, and `extract_links()` for the details page. Override
`search()` only if the site needs a sitemap or a custom endpoint (see
`plugins/gamdie.py` and `plugins/igg.py`).

### `b64_html(payload)`

Decodes base64-encoded HTML fragments (some sites hide their download section in
`data-payload` attributes). Returns `""` on invalid input.

### `enrich_links(links, page_text, platform)`

Detects PS4/PS5 firmware and backport hints and fills `link.firmware`,
`link.backport` and `link.firmware_note`. Per-link hints (label/URL) win; a
page-level value is applied only when the page mentions a single firmware or
backport version. Call it at the end of `details()` for PlayStation sources:

```python
from gamedock.firmware import enrich_links

enrich_links(links, page.text + " " + result.title, platform)
```

The UI then shows `FW 9.00` / `BP 6.72` badges on each row.

---

## Recipes

### 1. WordPress search + details

```python
def search(self, ctx, query, platform=None, page=1):
    posts = (wp_posts(ctx, self.base_url, query, page=page)
             if query.strip() else wp_recent(ctx, self.base_url, page=page))
    return [
        SearchResult(
            plugin_id=self.id,
            title=clean_html(post["title"]["rendered"]),
            url=post["link"],
            cover=post.get("jetpack_featured_media_url"),
            platform="PC",
        )
        for post in posts
    ]

def details(self, ctx, result):
    page = ctx.page(result.url)
    return GameDetails(
        title=result.title,
        source_url=result.url,
        plugin_id=self.id,
        cover=page.cover,
        description=page.meta("og:description") or "",
        platform="PC",
        links=extract_links(page.dom, result.url),
        passwords=find_passwords(page.text),
    )
```

### 2. Cards on an HTML search page

```python
def search(self, ctx, query, platform=None, page=1):
    if page > 1:
        url = f"{self.base_url}/page/{page}/?s={quote_plus(query)}"
    else:
        url = f"{self.base_url}/search?q={quote_plus(query)}"
    dom = Page(ctx.http.get(url).text).dom

    results = []
    for card in dom.select("div.game-card"):
        anchor = card.find("h3 a")
        image = card.find("img")
        results.append(SearchResult(
            plugin_id=self.id,
            title=anchor.text,
            url=absolute_url(self.base_url, anchor.get("href")),
            cover=(image.get("data-src") or image.get("src")) if image else None,
            platform=guess_platform(card.text),
            size=find_size(card.text),
        ))
    return results
```

### 3. Pagination

GameDock calls `search`/`latest` again with `page=2, 3, …` when the user scrolls
near the bottom or presses **Load more**. Return the next slice, and return `[]`
when the site has no more pages. De-duplicate when a site repeats items between
pages.

The WordPress helpers already accept `page`:

```python
posts = wp_posts(ctx, self.base_url, query, page=page)
posts = wp_recent(ctx, self.base_url, page=page)
items = wp_search(ctx, self.base_url, query, page=page)
```

For classic WordPress search pagination the URL is `/page/2/?s=query`. For
custom sites, look for the “next” link or a `?page=` / `?paged=` parameter.

Test a page without the UI:

```bash
python -m gamedock.cli search "elden ring" --plugin mysite --page 2
```

### 4. Cloudflare, JavaScript and shorteners

Some pages cannot be read with plain HTTP. Do **not** try to bypass a challenge
yourself. Return the page/shortener as a `page` or `shortener` link; GameDock's
**browser scan** opens it in a real Chromium page, waits for Cloudflare, clicks
"Continue"/"Download" and captures the final host links automatically.

```python
links = extract_links(page.dom, result.url)          # direct hosts
links.append(DownloadLink(
    url="https://mirror.example/abc123",
    label="Mirror page",
    kind="page",                                     # or "shortener"
))
```

The UI runs the scan automatically when the details contain only intermediate
links (can be disabled in Settings).

If you want a hint in the panel, add a note:

```python
notes="The mirror page is Cloudflare protected - use the browser scan."
```

### 5. Versions, updates and DLC

Return one `DownloadLink` per file with a useful label and size:

```python
DownloadLink(url=url, label="Base game", size="48 GB", kind="direct")
DownloadLink(url=url, label="Update v1.03", size="1.2 GB", kind="direct")
```

Rows are independent checkboxes; users can send only the parts they want.

### 6. Containers and magnets

FileCrypt containers are ideal: JDownloader resolves them and lets the user pick
a mirror.

```python
DownloadLink(url="https://filecrypt.cc/Container/ABC.html", kind="container")
DownloadLink(url="magnet:?xt=urn:btih:...", kind="magnet")
```

### 7. Post-processing links

```python
links = dedupe_links(links)                              # remove duplicates
links = [l for l in links if "/guide" not in l.url]      # drop help pages
for link in links:
    link.label = link.label.replace("Download", "").strip()
```

### 8. Keep links on the right game

Some detail pages list sequels, updates or completely different games. The app
filters search results centrally (`result_matches_query`), but link extraction is
your job. For pages that mix several games, filter by title:

```python
from gamedock.sdk import link_matches_title

links = [link for link in links if link_matches_title(link, result.title)]
```

`link_matches_title` compares the link label and filename with the game title and
rejects extra numerals, so “Kingdom Hearts: Final Mix” does not match
“Kingdom Hearts II: Final Mix”. Use it only when the links contain readable
filenames; opaque host URLs need a different heuristic.

---

## Testing and debugging

The app includes a CLI that runs plugins without the UI:

```bash
# list loaded plugins and errors
python -m gamedock.cli plugins

# search with one plugin, print results
python -m gamedock.cli search "elden ring" --plugin mysite

# page 2 of a search (for plugins that support pagination)
python -m gamedock.cli search "elden ring" --plugin mysite --page 2

# search and immediately resolve details
python -m gamedock.cli search "elden ring" --plugin mysite --details --limit 1

# resolve a single page
python -m gamedock.cli details "https://example.com/game" --plugin mysite

# verbose logging + full traceback
python -m gamedock.cli -v search "test" --plugin mysite
```

Inside the app:

- **Sources → Reload** reloads all files (no restart).
- Errors appear as a red chip and a toast; the full traceback is in the log.
- App log: **Settings → Open config folder** → `logs/gamedock.log`.

Common errors:

| Error | Cause |
|---|---|
| `no Plugin subclass or PLUGIN instance found` | Your class does not inherit `Plugin` |
| `invalid plugin id` | Use lowercase letters, digits, `-`/`_` only |
| `403` / `BlockedError` | Cloudflare; return a `page` link and let browser scan handle it |
| `KeyError` / `AttributeError` | The site changed its markup; inspect the HTML in a browser |
| Empty results | Your selector no longer matches — check `dom.select(...)` in the CLI |

---

## Best practices

- **Be a good citizen.** Cache where sensible, use `ctx.http` (it already
  retries and warms up cookies) and avoid hundreds of parallel requests.
- **Never hardcode your own credentials** in a plugin file.
- **Handle missing data.** Not every game has a cover, size or password. Use
  `None`/empty lists instead of raising.
- **Prefer the WordPress REST API** when available; it is more stable than
  scraping.
- **Return absolute URLs.** `absolute_url(base, href)` helps with relative
  links.
- **Keep `details()` focused.** One or two extra page fetches is fine; five
  versions × ten mirrors is not.
- **Filter noise.** Exclude guides, FAQs, category pages and the site's own
  domain from `links`.
- **Document quirks in `notes`** so the user understands why a browser scan or
  login is required.

---

## Full example: a WordPress site with mirror pages

```python
"""Example plugin: a WordPress site with FileCrypt and a mirror page."""

import re

from gamedock.sdk import (
    DownloadLink, GameDetails, Page, Plugin, SearchResult,
    clean_html, dedupe_links, extract_links, find_passwords, find_size,
    guess_platform, wp_posts, wp_recent,
)


class ExampleSite(Plugin):
    id = "example"
    name = "Example Games"
    base_url = "https://example-games.test"
    description = "Demo plugin showing the main SDK features."
    version = "1.0"
    author = "you"
    color = "#38bdf8"
    platforms = ("PC", "PS5")

    def search(self, ctx, query, platform=None, page=1):
        posts = wp_posts(ctx, self.base_url, query) if query.strip() else wp_recent(ctx, self.base_url)
        results = []
        for post in posts:
            title = clean_html(post["title"]["rendered"])
            results.append(SearchResult(
                plugin_id=self.id,
                title=title,
                url=post["link"],
                cover=post.get("jetpack_featured_media_url"),
                platform=guess_platform(title, post["link"]),
                size=find_size(title),
            ))
        return results

    def details(self, ctx, result):
        page = ctx.page(result.url)

        links = extract_links(page.dom, result.url)

        # The site also links its own mirror page, which needs a browser.
        for anchor in page.dom.select('a[href*="/mirror/"]'):
            href = anchor.get("href")
            if href and not any(link.url == href for link in links):
                links.append(DownloadLink(url=href, label="Mirror page", kind="page"))

        links = dedupe_links([
            link for link in links
            if not re.search(r"/(guide|faq|contact)", link.url, re.I)
        ])

        notes = []
        if any(link.kind == "page" for link in links):
            notes.append("The mirror page needs the browser scan.")

        return GameDetails(
            title=result.title,
            source_url=result.url,
            plugin_id=self.id,
            cover=page.cover or result.cover,
            description=page.meta("og:description") or "",
            platform=result.platform or guess_platform(page.title, result.url),
            size=find_size(page.text) or result.size,
            links=links,
            passwords=find_passwords(page.text),
            notes=" ".join(notes),
        )


PLUGIN = ExampleSite()
```

---

## API cheat sheet

```python
# models
SearchResult(plugin_id, title, url, cover=None, platform=None, size=None,
             version=None, tags=[], snippet=None)
DownloadLink(url, label=None, host=None, size=None, kind="direct",
             password=None, note=None)
GameDetails(title, source_url, plugin_id, cover=None, description=None,
            platform=None, version=None, size=None, links=[], passwords=[],
            notes=None, extra={})

# plugin base
class Plugin:
    id, name, base_url, description, version, author, color, platforms
    def search(self, ctx, query, platform=None, page=1)
    def latest(self, ctx, platform=None, page=1)
    def details(self, ctx, result)
    def matches(self, url)

# context
ctx.http.get/post/get_json/follow
ctx.page(url)
ctx.log
ctx.option(key, default)
ctx.cache

# helpers
parse(html) -> Node
Node.select/find/find_all/text/get/attrs/classes/parent/closest
Page(html, url).dom/.text/.title/.meta(name)/.cover/.links()/.passwords()
extract_links(source, base_url, include_unknown=False)
find_passwords(text), find_size(text), guess_platform(*texts)
result_matches_query(title, url, query)
link_matches_title(link, title), title_tokens(text)
enrich_links(links, page_text, platform)
detect(text, platform) -> FirmwareHint(firmware, backport, note)
guess_host(url) -> Host(key, name, domains, color, kind)
absolute_url(base, url), unique_links(list), dedupe_links(list)
clean_text(value), clean_html(value), unescape(value)
b64_html(payload)
wp_posts(ctx, base, query, per_page=24, page=1)
wp_recent(ctx, base, per_page=24, page=1)
wp_search(ctx, base, query, per_page=24, page=1)
sitemap_urls(ctx, sitemaps, cache_key, include=None, ttl_hours=12)
sitemap_search(ctx, sitemaps, cache_key, query, per_page=24, page=1)
```

If you build something useful, share the `.py` file — other users can drop it
into their plugins folder. Happy hacking!
