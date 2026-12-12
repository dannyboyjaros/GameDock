from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from gamedock.config import Config
from gamedock.downloaders.aria2 import Aria2
from gamedock.downloaders.freerapid import FreeRapid
from gamedock.downloaders.idm import IDM
from gamedock.downloaders.manager import DownloaderManager
from gamedock.downloaders.mister import Mister
from gamedock.downloaders.pyload import PyLoad
from gamedock.downloaders.registry import DownloaderRegistry
from gamedock.downloaders.uget import UGet
from gamedock.downloaders.xdm import XDM
from gamedock.jdownloader import JDownloader


class DownloaderRegistryTests(unittest.TestCase):
    def test_builtin_plugins_load(self):
        registry = DownloaderRegistry().load()
        self.assertFalse(registry.failed, registry.failed)
        ids = {plugin.id for plugin in registry.all()}
        self.assertEqual(ids, {
            "aria2", "motrix", "uget", "idm", "xdm", "fdm",
            "pyload", "freerapid", "mister",
        })

    def test_manager_includes_jdownloader(self):
        with tempfile.TemporaryDirectory() as folder:
            config = Config(Path(folder) / "config.json")
            manager = DownloaderManager(config, JDownloader(config))
            ids = [plugin.id for plugin in manager.plugins]
            self.assertEqual(ids[0], "jdownloader")
            self.assertEqual(len(ids), 10)
            self.assertEqual(manager.selected_id, "jdownloader")
            manager.select("aria2")
            self.assertEqual(manager.selected_id, "aria2")
            self.assertEqual(manager.options("aria2")["port"], 6800)

    def test_password_option_is_unprotected(self):
        from gamedock.config import SecretStore
        with tempfile.TemporaryDirectory() as folder:
            config = Config(Path(folder) / "config.json")
            manager = DownloaderManager(config, JDownloader(config))
            config.set("dm.plugin_options.pyload.password", SecretStore.protect("secret"))
            self.assertEqual(manager.options("pyload")["password"], "secret")


class Aria2Tests(unittest.TestCase):
    def test_secret_is_prepended(self):
        payload = Aria2().payload({"secret": "s3cret"}, "aria2.getVersion")
        self.assertEqual(payload["params"][0], "token:s3cret")
        self.assertEqual(payload["method"], "aria2.getVersion")

    def test_send_adds_each_uri(self):
        plugin = Aria2()
        calls = []
        plugin.rpc = lambda options, method, params=None, timeout=8.0: calls.append((method, params))
        result = plugin.send(
            None, {"folder": "D:/Games"}, "Package", ["https://x/a", "https://x/b"], []
        )
        self.assertTrue(result.ok, result)
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0], ("aria2.addUri", [["https://x/a"], {"dir": "D:/Games"}]))

    def test_send_reports_rpc_failure(self):
        plugin = Aria2()
        plugin.rpc = lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("offline"))
        result = plugin.send(None, {}, "P", ["https://x/a"], [])
        self.assertFalse(result.ok)
        self.assertIn("aria2", result.message.lower())


class CliManagerTests(unittest.TestCase):
    def test_idm_arguments(self):
        args = IDM().build_args(Path("IDMan.exe"), "https://x/file", "D:/Games", {"queue": True})
        self.assertIn("/d", args)
        self.assertIn("https://x/file", args)
        self.assertIn("/p", args)
        self.assertIn("/a", args)
        self.assertIn("/n", args)

    def test_mister_uses_idm_switches(self):
        args = Mister().build_args(Path("misterdownloadmanager.exe"), "https://x", "", {})
        self.assertEqual(args[1:3], ["/n", "/d"])
        self.assertIn("https://x", args)

    def test_uget_arguments(self):
        args = UGet().build_args(Path("uget-gtk"), "https://x", "D:/Games", {})
        self.assertIn("--quiet", args)
        self.assertTrue(any(str(arg).startswith("--folder=") for arg in args))
        self.assertIn("https://x", args)

    def test_xdm_uses_headless_mode(self):
        args = XDM().build_args(Path("xdm-app.exe"), "https://x", "D:/Games", {})
        self.assertIn("--headless", args)
        self.assertIn("-o", args)

    def test_cli_send_launches_each_url(self):
        plugin = IDM()
        plugin.executable = lambda options: Path("IDMan.exe")
        with mock.patch("gamedock.downloaders.cli_base.launch_process") as launch:
            result = plugin.send(None, {}, "P", ["https://x/1", "https://x/2"], [])
        self.assertTrue(result.ok, result)
        self.assertEqual(launch.call_count, 2)


class PyLoadTests(unittest.TestCase):
    def test_login_then_add_package(self):
        plugin = PyLoad()
        calls = []

        def fake_request(options, path, data=None, timeout=10.0, cookie=""):
            calls.append((path, data, cookie))
            if path == "/api/login":
                return 200, '"session-id"', "session=session-id; Path=/"
            return 200, "true", ""

        plugin._request = fake_request
        result = plugin.send(
            None,
            {"url": "http://localhost:8000", "username": "u", "password": "p"},
            "My Game",
            ["https://x/1", "https://x/2"],
            ["secret"],
        )
        self.assertTrue(result.ok, result)
        self.assertEqual(calls[0][0], "/api/login")
        self.assertEqual(calls[1][0], "/api/addPackage")
        self.assertEqual(calls[1][1]["name"], "My Game")
        self.assertEqual(calls[1][1]["password"], "secret")
        self.assertEqual(calls[1][2], "session=session-id")


class FreeRapidTests(unittest.TestCase):
    def test_writes_list_and_returns_clipboard(self):
        plugin = FreeRapid()
        with tempfile.TemporaryDirectory() as folder:
            plugin.executable = lambda options: None
            result = plugin.send(
                None,
                {"folder": folder},
                "My Game",
                ["https://x/1"],
                ["pw"],
            )
            self.assertTrue(result.ok)
            self.assertEqual(result.mode, "clipboard")
            self.assertIn("https://x/1", result.copy_text)
            files = list(Path(folder).glob("gamedock_*.txt"))
            self.assertEqual(len(files), 1)
            self.assertIn("pw", files[0].read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
