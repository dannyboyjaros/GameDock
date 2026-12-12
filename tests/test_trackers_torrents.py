from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from gamedock.config import Config
from gamedock.plugins import PluginRegistry
from gamedock.sendresult import SendResult
from gamedock.sendrouter import SendRouter, is_torrent_url
from gamedock.torrents import TorrentManager


class TrackerRegistryTests(unittest.TestCase):
    def test_trackers_are_separate_from_web_plugins(self):
        registry = PluginRegistry()
        report = registry.load()
        self.assertFalse(report.failed, report.failed)
        self.assertGreaterEqual(len(registry.web()), 38, report.failed)
        self.assertGreaterEqual(len(registry.trackers()), 6, report.failed)
        ids = {item.id for item in registry.trackers()}
        self.assertEqual(ids, {"extto", "tpb", "1337x", "rutracker", "torrminatorr", "csrin"})
        self.assertTrue(all(item.kind == "tracker" for item in registry.trackers()))


class _FakeDownloaders:
    label = "JDownloader"

    def __init__(self):
        self.calls = []

    def send(self, package, urls, passwords, source_url="", download_dir=None):
        self.calls.append(urls)
        return SendResult(True, "local", "downloader")

    @property
    def selected_name(self):
        return self.label


class _FakeTorrents:
    label = "qBittorrent"

    def __init__(self):
        self.calls = []

    def send(self, package, urls, passwords=None, source_url="", download_dir=None):
        self.calls.append(urls)
        return SendResult(True, "qbittorrent", "torrent")


class SendRouterTests(unittest.TestCase):
    def test_magnet_routing(self):
        downloaders, torrents = _FakeDownloaders(), _FakeTorrents()
        router = SendRouter(downloaders, torrents)
        result = router.send("Game", ["magnet:?xt=urn:btih:abc"], [])
        self.assertEqual(result.mode, "qbittorrent")
        self.assertEqual(torrents.calls, [["magnet:?xt=urn:btih:abc"]])
        self.assertEqual(downloaders.calls, [])
        self.assertEqual(router.label_for(["magnet:?xt=urn:btih:abc"]), "qBittorrent")

    def test_normal_urls_use_download_manager(self):
        downloaders, torrents = _FakeDownloaders(), _FakeTorrents()
        router = SendRouter(downloaders, torrents)
        result = router.send("Game", ["https://host/file.rar"], [])
        self.assertEqual(result.mode, "local")
        self.assertEqual(downloaders.calls, [["https://host/file.rar"]])
        self.assertEqual(torrents.calls, [])

    def test_torrent_url_detection(self):
        self.assertTrue(is_torrent_url("magnet:?xt=urn:btih:abc"))
        self.assertTrue(is_torrent_url("https://x/file.torrent"))
        self.assertFalse(is_torrent_url("https://x/file.rar"))

    def test_mixed_batch_is_split(self):
        downloaders, torrents = _FakeDownloaders(), _FakeTorrents()
        router = SendRouter(downloaders, torrents)
        result = router.send("Game", ["magnet:?xt=urn:btih:abc", "https://host/file.rar"], [])
        self.assertEqual(result.mode, "mixed")
        self.assertTrue(result.ok)
        self.assertEqual(torrents.calls, [["magnet:?xt=urn:btih:abc"]])
        self.assertEqual(downloaders.calls, [["https://host/file.rar"]])


class TorrentManagerTests(unittest.TestCase):
    def test_short_labels_are_compact(self):
        with tempfile.TemporaryDirectory() as folder:
            config = Config(Path(folder) / "config.json")
            manager = TorrentManager(config, _FakeDownloaders())
            self.assertEqual(manager.short_label, "JDownloader")
            config.set("torrent.mode", "magnet")
            self.assertEqual(manager.short_label, "default torrent app")
            config.set("torrent.mode", "qbittorrent")
            self.assertEqual(manager.short_label, "qBittorrent")

    def test_magnet_mode_opens_urls(self):
        with tempfile.TemporaryDirectory() as folder:
            config = Config(Path(folder) / "config.json")
            config.set("torrent.mode", "magnet")
            manager = TorrentManager(config, _FakeDownloaders())
            opened = []
            import gamedock.torrents as torrents_module
            original = torrents_module._open_external
            torrents_module._open_external = opened.append
            try:
                result = manager.send("Game", ["magnet:?xt=urn:btih:abc"])
            finally:
                torrents_module._open_external = original
            self.assertTrue(result.ok, result)
            self.assertEqual(result.mode, "magnet")
            self.assertEqual(opened, ["magnet:?xt=urn:btih:abc"])

    def test_download_manager_mode_delegates(self):
        with tempfile.TemporaryDirectory() as folder:
            config = Config(Path(folder) / "config.json")
            downloaders = _FakeDownloaders()
            manager = TorrentManager(config, downloaders)
            result = manager.send("Game", ["https://host/file.torrent"])
            self.assertTrue(result.ok)
            self.assertEqual(downloaders.calls, [["https://host/file.torrent"]])


if __name__ == "__main__":
    unittest.main(verbosity=2)
