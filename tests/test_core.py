from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from gamedock.config import Config
from gamedock.htmldom import parse
from gamedock.jdownloader import JDownloader, MyJDClient, write_crawljob
from gamedock.models import DownloadLink, GameDetails, SearchResult
from gamedock.net import Response, _Cache
from gamedock.plugins import PluginRegistry
from gamedock.sdk import b64_html, extract_links, find_passwords, find_size, guess_platform


class HtmlDomTests(unittest.TestCase):
    HTML = """
    <div class="grid">
      <article class="item hentry"><h2 class="title"><a href="/game-a">Game A</a></h2>
        <img data-src="a.jpg"><span class="size">1.2 GB</span></article>
      <article class="item hentry"><h2 class="title"><a href="/game-b">Game B</a></h2>
        <img src="b.jpg"></article>
    </div>
    <div id="links"><p>Download<br>Part 1 <a href="https://1fichier.com/?x">1fichier</a>
    <a href="https://filecrypt.cc/Container/ABC.html">filecrypt</a>
    <p>Password: <b>secret123</b></div>
    """

    def test_selectors(self):
        root = parse(self.HTML)
        self.assertEqual(len(root.select("article.item")), 2)
        self.assertEqual(root.select("article.item h2 a")[0].text, "Game A")
        self.assertEqual(root.select("article.item h2 a")[0].get("href"), "/game-a")
        self.assertEqual(root.select("article:first-child a")[0].text, "Game A")
        self.assertEqual(len(root.select('a[href*="filecrypt"]')), 1)
        self.assertEqual(len(root.select("#links a")), 2)

    def test_text_and_attrs(self):
        root = parse('<div id="x"><p>Hello <b>world</b><script>bad()</script></p></div>')
        self.assertEqual(root.select("#x")[0].text, "Hello world")
        self.assertEqual(root.find("b").text, "world")

    def test_malformed_html(self):
        root = parse("<ul><li>One<li>Two<li>Three</ul><p>Text<p>More")
        self.assertEqual([node.text for node in root.select("li")], ["One", "Two", "Three"])
        self.assertEqual([node.text for node in root.select("p")], ["Text", "More"])


class LinkExtractionTests(unittest.TestCase):
    def test_known_hosts_and_kinds(self):
        html = """
        <a href="https://1fichier.com/?abc">1fichier</a>
        <a href="https://filecrypt.cc/Container/123.html">container</a>
        <a href="https://zovo.to/abc">continue</a>
        <a href="https://example.org/unrelated">other</a>
        """
        links = extract_links(html, "https://site.test/page/")
        urls = [link.url for link in links]
        self.assertIn("https://1fichier.com/?abc", urls)
        self.assertIn("https://filecrypt.cc/Container/123.html", urls)
        self.assertIn("https://zovo.to/abc", urls)
        self.assertNotIn("https://example.org/unrelated", urls)
        kinds = {link.url: link.kind for link in links}
        self.assertEqual(kinds["https://filecrypt.cc/Container/123.html"], "container")
        self.assertEqual(kinds["https://zovo.to/abc"], "shortener")

    def test_bluemediafiles_is_recognized_as_page(self):
        links = extract_links(
            '<a href="https://bluemediafiles.com/url-generator.php?url=ABC">Part 1</a>',
            "https://igg-games.com/game.html",
        )
        self.assertEqual(len(links), 1)
        self.assertEqual(links[0].kind, "page")
        self.assertEqual(links[0].host, "BlueMediaFiles")

    def test_page_cover_is_absolute(self):
        from gamedock.sdk import Page
        page = Page('<meta property="og:image" content="/images/cover.jpg">', "https://site.test/game/")
        self.assertEqual(page.cover, "https://site.test/images/cover.jpg")
        page2 = Page('<img src="//cdn.site.test/c.jpg">', "https://site.test/game/")
        self.assertEqual(page2.cover, "https://cdn.site.test/c.jpg")

    def test_passwords(self):
        text = (
            "RAR password: www.ovagames.com "
            "Extract password: oxy-gen_2024 "
            "Password: (DLPSGAME.COM) "
            "password: protected"
        )
        found = find_passwords(text)
        self.assertIn("www.ovagames.com", found)
        self.assertIn("oxy-gen_2024", found)
        self.assertIn("DLPSGAME.COM", found)
        self.assertNotIn("protected", found)

    def test_size_and_platform(self):
        self.assertEqual(find_size("Repack Size: 12.4 GB"), "12.4 GB")
        self.assertEqual(find_size("Download Now (2.73 G)"), "2.73 GB")
        self.assertEqual(guess_platform("God of War PS5"), "PS5")
        self.assertEqual(guess_platform("Some Game", "https://site/roms/nes/game.html"), "Retro")

    def test_largest_size(self):
        from gamedock.sdk import find_largest_size
        text = "Update 16.0 KB · Game size 30 GB · Redist 120 MB"
        self.assertEqual(find_largest_size(text), "30 GB")
        self.assertIsNone(find_largest_size("no sizes here"))

    def test_wordpress_display_title(self):
        from gamedock.wp_plugin import display_title
        self.assertEqual(
            display_title("ELDEN RING NIGHTREIGN Direct Download (v1.1.2 + Co-op)"),
            "ELDEN RING NIGHTREIGN",
        )
        self.assertEqual(
            display_title("ELDEN RING Shadow of the Erdtree Free (v1.13.2)"),
            "ELDEN RING Shadow of the Erdtree",
        )
        self.assertEqual(
            display_title("Elden Ring Deluxe Edition Free Download [All DLCs]"),
            "Elden Ring Deluxe Edition",
        )

    def test_query_relevance(self):
        from gamedock.sdk import result_matches_query
        self.assertTrue(result_matches_query(
            "KINGDOM HEARTS: Melody of Memory", "https://x/kh", "kingdom hearts"))
        self.assertFalse(result_matches_query(
            "LIVE A LIVE – Build 10717762", "https://x/live", "kingdom hearts"))
        self.assertFalse(result_matches_query(
            "Stranger of Paradise: Final Fantasy Origin", "https://x/stranger", "kingdom hearts"))

    def test_link_matches_title(self):
        from gamedock.sdk import link_matches_title
        good = DownloadLink(
            url="https://sto.romsfast.com/PS2/Kingdom%20Hearts%20-%20Final%20Mix%20(Japan).zip",
            label="Download Now (2.73 G)",
        )
        sequel = DownloadLink(
            url="https://sto.romsfast.com/PS2/Kingdom%20Hearts%20II%20-%20Final%20Mix%20(Japan).zip",
            label="Download Now (3.25 G)",
        )
        self.assertTrue(link_matches_title(good, "Kingdom Hearts: Final Mix"))
        self.assertFalse(link_matches_title(sequel, "Kingdom Hearts: Final Mix"))

    def test_numeric_password_ignored(self):
        found = find_passwords("Password: 774")
        self.assertNotIn("774", found)

    def test_magnet_dedupe(self):
        from gamedock.sdk import dedupe_links
        a = DownloadLink(url="magnet:?xt=urn:btih:ABC123&dn=Game", kind="magnet")
        b = DownloadLink(url="magnet:?xt=urn:btih:abc123&dn=Other", kind="magnet")
        self.assertEqual(len(dedupe_links([a, b])), 1)

    def test_sitemap_search_ranking(self):
        from gamedock import sdk

        original = sdk.sitemap_urls
        sdk.sitemap_urls = lambda *args, **kwargs: [
            "https://site.test/elden-ring-nightreign.html",
            "https://site.test/elden-ring.html",
            "https://site.test/another-game.html",
            "https://site.test/unrelated.html",
        ]
        try:
            results = sdk.sitemap_search(
                None, ["https://site.test/sitemap.xml"], "test", "elden ring", per_page=5)
        finally:
            sdk.sitemap_urls = original
        self.assertIn("https://site.test/elden-ring.html", results)
        self.assertIn("https://site.test/elden-ring-nightreign.html", results)
        self.assertNotIn("https://site.test/unrelated.html", results)

    def test_artwork_titles(self):
        from gamedock.artwork import clean_title, thumbnail_url
        self.assertEqual(
            clean_title("977- KINGDOM HEARTS: Melody of Memory (CrackFix + MULTi10) – [DODI Repack]"),
            "KINGDOM HEARTS: Melody of Memory",
        )
        cleaned = clean_title(
            "ELDEN RING: Shadow of the Erdtree Deluxe Edition, v1.12/v1.12.1 + 9 DLCs/Bonuses"
        )
        self.assertEqual(cleaned, "ELDEN RING: Shadow of the Erdtree Deluxe Edition")
        self.assertIn("KINGDOM HEARTS HD 2.8", clean_title("KINGDOM HEARTS HD 2.8 Final Chapter Prologue PS5"))
        self.assertEqual(
            thumbnail_url("https://i0.wp.com/site/image.jpg"),
            "https://i0.wp.com/site/image.jpg?w=420&quality=75",
        )

    def test_firmware_detection(self):
        from gamedock.firmware import detect, enrich_links
        self.assertEqual(detect(
            "[SuperPSX]-Game-CUSA-USA-Game-(5.05)-PS4.pkg", "PS4").firmware, "5.05")
        self.assertEqual(detect(
            "[SuperPSX]-Game-(9.00)-PS4.pkg", "PS4").firmware, "9.00")
        self.assertEqual(detect("Backport 6.72", "PS4").backport, "6.72")
        self.assertIsNone(detect("Backport 6.72", "PS4").firmware)
        self.assertEqual(detect("Firmware: 9.00+", "PS5").firmware, "9.00+")
        self.assertEqual(detect("FW REQUIRED: 4.xx and beyond", "PS5").firmware, "4.xx+")
        self.assertEqual(detect("Add Backport 4.xx+", "PS5").backport, "4.xx")
        self.assertIsNone(detect("backport versiones 10.1", "PS5").backport)
        self.assertIsNone(detect("Game v1.05", "PS4").firmware)
        self.assertIsNone(detect("Game (1.05)", "PS4").firmware)

        links = [
            DownloadLink(url="https://x/a-(9.00)-PS4.pkg"),
            DownloadLink(url="https://x/b-PS4.pkg"),
        ]
        enrich_links(links, "Requires firmware 9.00", "PS4")
        self.assertTrue(all(link.firmware == "9.00" for link in links))

    def test_b64_html(self):
        import base64
        payload = base64.b64encode('<p>Héllo <a href="https://1fichier.com/?x">link</a></p>'.encode()).decode()
        self.assertIn("Héllo", b64_html(payload))


class ModelTests(unittest.TestCase):
    def test_needs_browser(self):
        details = GameDetails(title="X", source_url="u", plugin_id="p")
        self.assertTrue(details.needs_browser)
        details.links = [DownloadLink(url="https://zovo.to/x", kind="shortener")]
        self.assertTrue(details.needs_browser)
        details.links = [DownloadLink(url="https://1fichier.com/x", kind="direct")]
        self.assertFalse(details.needs_browser)

    def test_platform_normalisation(self):
        result = SearchResult(plugin_id="p", title="T", url="u", platform="playstation 5")
        self.assertEqual(result.platform, "PS5")


class CrawljobTests(unittest.TestCase):
    def test_write_crawljob(self):
        with tempfile.TemporaryDirectory() as folder:
            result = write_crawljob(
                Path(folder),
                "My Game",
                ["https://1fichier.com/a", "https://mega.nz/b"],
                ["pass1", "pass2"],
                download_dir="C:/Games/My Game",
                autostart=True,
                autoextract=True,
                source_url="https://site/game",
            )
            self.assertTrue(result.ok)
            files = sorted(Path(folder).glob("*.crawljob"))
            self.assertEqual(len(files), 2)
            text = files[0].read_text(encoding="utf-8")
            self.assertIn("packageName=My Game", text)
            self.assertIn("text=https://1fichier.com/a", text)
            self.assertIn('extractPasswords=["pass1", "pass2"]', text)
            self.assertIn("downloadFolder=C:/Games/My Game", text)
            self.assertIn("autoStart=TRUE", text)
            self.assertIn("extractAfterDownload=TRUE", text)


class MyJDCryptoTests(unittest.TestCase):
    def test_aes_roundtrip(self):
        token = b"0123456789abcdef0123456789abcdef"
        payload = b'{"url":"/linkgrabberv2/addLinks","params":[]}'
        encrypted = MyJDClient._encrypt(token, payload)
        self.assertNotEqual(encrypted, payload)
        self.assertEqual(MyJDClient._decrypt(token, encrypted), payload)


class JDownloaderFallbackTests(unittest.TestCase):
    def test_clipboard_fallback(self):
        with tempfile.TemporaryDirectory() as folder:
            config = Config(Path(folder) / "config.json")
            config.set("jd.mode", "clipboard")
            jd = JDownloader(config)
            result = jd.send("Game", ["https://1fichier.com/x"], ["pw"], "https://site/game")
            self.assertTrue(result.ok)
            self.assertEqual(result.mode, "clipboard")
            self.assertIn("https://1fichier.com/x", result.copy_text)
            self.assertIn("pw", result.copy_text)

    def test_local_api_request(self):
        import threading
        from http.server import BaseHTTPRequestHandler, HTTPServer
        from urllib.parse import parse_qs

        captured = {}

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                if self.path.startswith("/jdcheck"):
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b"JDownloader")
                else:
                    self.send_response(404)
                    self.end_headers()

            def do_POST(self):
                length = int(self.headers.get("Content-Length", 0))
                captured.update(parse_qs(self.rfile.read(length).decode()))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"success\r\n")

        server = HTTPServer(("127.0.0.1", 0), Handler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            from gamedock.jdownloader import local_alive, send_local
            self.assertTrue(local_alive("127.0.0.1", port))
            result = send_local("127.0.0.1", port, "My Game",
                                ["https://a/1", "https://a/2"], ["secret"], "https://src")
            self.assertTrue(result.ok, result)
            self.assertEqual(captured["urls"][0], "https://a/1\nhttps://a/2")
            self.assertEqual(captured["passwords"][0], "secret")
            self.assertEqual(captured["package"][0], "My Game")
            self.assertEqual(captured["source"][0], "https://src")
        finally:
            server.shutdown()
            server.server_close()


class ConfigTests(unittest.TestCase):
    def test_wrong_types_fall_back_to_defaults(self):
        import json
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "config.json"
            path.write_text(json.dumps({
                "network": {"timeout": "oops", "max_results": "many", "browser_scan": 1},
                "ui": {"search_history": "not-a-list", "mode": 123, "last_platform": 99},
                "plugins": {"enabled": [1, 2]},
                "plugin_options": ["bad"],
                "unknown_section": {"keep": True},
            }), encoding="utf-8")
            config = Config(path)
            self.assertEqual(config.get("network.timeout"), 25)
            self.assertEqual(config.get("network.max_results"), 24)
            self.assertIs(config.get("network.browser_scan"), True)
            self.assertEqual(config.get("ui.search_history"), [])
            self.assertEqual(config.get("ui.mode"), "web")
            self.assertEqual(config.get("ui.last_platform"), "All")
            self.assertIs(config.get("unknown_section.keep"), True)
            self.assertIs(config.plugin_enabled("anything"), True)
            self.assertEqual(config.plugin_options("anything"), {})
            config.set_plugin_enabled("anything", False)
            self.assertIs(config.plugin_enabled("anything"), False)

    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "config.json"
            config = Config(path)
            config.set("jd.mode", "local")
            config.set_plugin_enabled("demo", False)
            config.save()
            loaded = Config(path)
            self.assertEqual(loaded.get("jd.mode"), "local")
            self.assertFalse(loaded.plugin_enabled("demo"))
            self.assertTrue(loaded.plugin_enabled("other"))

    def test_secret_roundtrip(self):
        with tempfile.TemporaryDirectory() as folder:
            config = Config(Path(folder) / "config.json")
            config.set_jd_password("s3cret", remember=True)
            self.assertEqual(config.jd_password(), "s3cret")


class PluginLoaderTests(unittest.TestCase):
    def test_builtin_plugins_load(self):
        registry = PluginRegistry()
        report = registry.load()
        self.assertGreaterEqual(len(report.loaded), 23, report.failed)
        self.assertFalse(report.failed, report.failed)
        for item in registry.all():
            self.assertTrue(item.plugin.id)
            self.assertTrue(item.plugin.name)
            self.assertTrue(item.plugin.platforms)
            self.assertTrue(callable(item.plugin.search))
            self.assertTrue(callable(item.plugin.details))


class CookieImportTests(unittest.TestCase):
    def test_decrypt_chrome_v10(self):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from gamedock.cookies import _decrypt_cookie
        key = bytes(range(32))
        nonce = b"123456789012"
        encrypted = b"v10" + nonce + AESGCM(key).encrypt(nonce, b"session-token", None)
        self.assertEqual(_decrypt_cookie(encrypted, key), "session-token")

    def test_app_bound_cookie_reports_cleanly(self):
        from gamedock.cookies import _decrypt_cookie
        with self.assertRaises(ValueError) as context:
            _decrypt_cookie(b"v20" + b"x" * 40, b"0" * 32)
        self.assertIn("app-bound", str(context.exception))

    def test_expiry_conversion(self):
        from gamedock.cookies import _expires_to_unix
        # Chromium stores microseconds since 1601-01-01.
        self.assertEqual(_expires_to_unix(13_344_000_000_000_000), 1_699_526_400)
        self.assertEqual(_expires_to_unix(1_700_000_000), 1_700_000_000)
        self.assertEqual(_expires_to_unix(0), 0)

    def test_firefox_cookie_database(self):
        import sqlite3
        from gamedock.cookies import BrowserProfile, read_cookies
        with tempfile.TemporaryDirectory() as folder:
            database = Path(folder) / "cookies.sqlite"
            connection = sqlite3.connect(database)
            connection.execute(
                "CREATE TABLE moz_cookies (host TEXT, name TEXT, value TEXT, path TEXT, "
                "expiry INTEGER, isSecure INTEGER, isHttpOnly INTEGER, sameSite INTEGER)"
            )
            connection.execute(
                "INSERT INTO moz_cookies VALUES ('superpsx.com', 'sid', 'abc123', '/', 0, 1, 1, 0)"
            )
            connection.commit()
            connection.close()
            profile = BrowserProfile("Firefox", "test", Path(folder), database, "firefox")
            cookies, stats = read_cookies(profile, domains=["superpsx.com"])
            self.assertEqual(len(cookies), 1)
            self.assertEqual(cookies[0]["value"], "abc123")
            self.assertTrue(cookies[0]["http_only"])
            self.assertEqual(stats["total"], 1)


class HttpCacheTests(unittest.TestCase):
    @staticmethod
    def _response(size: int, url: str = "https://x/"):
        return Response(200, url, {}, b"x" * size)

    def test_evicts_by_entry_count_without_error(self):
        cache = _Cache(ttl=60, size=3, max_bytes=10_000_000)
        for index in range(5):
            cache.put(f"k{index}", self._response(10, f"https://x/{index}"))
        self.assertIsNone(cache.get("k0"))
        self.assertIsNone(cache.get("k1"))
        self.assertIsNotNone(cache.get("k2"))
        self.assertIsNotNone(cache.get("k4"))

    def test_evicts_by_byte_budget_without_error(self):
        cache = _Cache(ttl=60, size=50, max_bytes=400)
        for index in range(12):
            cache.put(f"k{index}", self._response(40, f"https://x/{index}"))
        self.assertIsNone(cache.get("k0"))
        self.assertIsNotNone(cache.get("k11"))
        self.assertLessEqual(cache._bytes, 400)

    def test_replacing_key_updates_byte_accounting(self):
        cache = _Cache(ttl=60, size=10, max_bytes=400)
        cache.put("same", self._response(60))
        cache.put("same", self._response(60))
        self.assertIsNotNone(cache.get("same"))
        self.assertEqual(cache._bytes, 60)

    def test_oversized_response_is_not_stored(self):
        cache = _Cache(ttl=60, size=10, max_bytes=100)
        cache.put("huge", self._response(50))
        self.assertIsNone(cache.get("huge"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
