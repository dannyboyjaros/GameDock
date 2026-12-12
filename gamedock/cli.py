"""Command line helper for plugin development and quick searches.

Examples::

    python -m gamedock.cli plugins
    python -m gamedock.cli search "god of war" --platform PS5
    python -m gamedock.cli search "elden ring" --plugin ovagames --details
    python -m gamedock.cli details https://example.com/game --plugin mysite
    python -m gamedock.cli jd-test
    python -m gamedock.cli dm list
    python -m gamedock.cli dm test -m aria2
"""

from __future__ import annotations

import argparse
import logging
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed

from . import __version__
from .config import Config
from .jdownloader import JDownloader
from .net import HttpClient
from .plugins import PluginRegistry


def _setup_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(levelname)-7s %(name)s: %(message)s",
    )


def _print_result(index: int, result) -> None:
    tags = " ".join(f"[{tag}]" for tag in result.tags[:3])
    print(f"{index:>2}. {result.title}")
    print(f"    {result.platform or '?':<8} {result.plugin_id:<14} {result.size or '':<10} {tags}")
    print(f"    {result.url}")


def _print_details(details) -> None:
    print(f"\n{details.title}  ({details.platform or '?'})")
    print(f"source: {details.source_url}")
    if details.size:
        print(f"size:   {details.size}")
    if details.version:
        print(f"version:{details.version}")
    if details.passwords:
        print(f"passwords: {', '.join(details.passwords)}")
    print(f"links ({len(details.links)}):")
    for link in details.links:
        extra = f"  [{link.kind}]"
        if link.size:
            extra += f" {link.size}"
        if link.firmware:
            extra += f"  FW {link.firmware}"
        if link.backport:
            extra += f"  BP {link.backport}"
        print(f"  - {link.host or '?':<14} {link.label or ''}{extra}")
        print(f"    {link.url}")
    if details.notes:
        print(f"notes: {details.notes}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="gamedock", description="GameDock CLI")
    parser.add_argument("--version", action="version", version=f"GameDock {__version__}")
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("plugins", help="list installed plugins")

    search_p = sub.add_parser("search", help="search all enabled plugins")
    search_p.add_argument("query", nargs="?", default="")
    search_p.add_argument("--plugin", "-p", action="append", help="only this plugin (repeatable)")
    search_p.add_argument("--platform", default=None)
    search_p.add_argument("--limit", type=int, default=8)
    search_p.add_argument("--page", type=int, default=1)
    search_p.add_argument("--details", action="store_true", help="resolve details for each result")

    details_p = sub.add_parser("details", help="resolve a game page")
    details_p.add_argument("url")
    details_p.add_argument("--plugin", "-p", required=True)
    details_p.add_argument("--title", default="", help="game title for link filtering")

    sub.add_parser("jd-test", help="check the JDownloader connection")

    dm_p = sub.add_parser("dm", help="download-manager plugins")
    dm_sub = dm_p.add_subparsers(dest="dm_command", required=True)
    dm_sub.add_parser("list", help="list installed download managers")
    dm_test_p = dm_sub.add_parser("test", help="test a download manager")
    dm_test_p.add_argument("--manager", "-m", default=None)
    dm_send_p = dm_sub.add_parser("send", help="send URLs through a download manager")
    dm_send_p.add_argument("urls", nargs="+")
    dm_send_p.add_argument("--manager", "-m", default=None)
    dm_send_p.add_argument("--package", default="GameDock")
    dm_send_p.add_argument("--password", action="append", default=[])

    args = parser.parse_args(argv)
    _setup_logging(args.verbose)

    config = Config()
    http = HttpClient(
        timeout=config.get("network.timeout", 25),
        proxy=config.get("network.proxy") or None,
    )
    registry = PluginRegistry()
    registry.load()

    if args.command == "plugins":
        print(f"{'id':<16} {'name':<24} {'platforms':<28} path")
        print("-" * 100)
        for item in registry.all():
            plugin = item.plugin
            print(f"{plugin.id:<16} {plugin.name:<24} {','.join(plugin.platforms) or '-':<28} {item.path}")
        if registry.failed:
            print("\nfailed:")
            for path, error in registry.failed:
                print(f"  {path}: {error.splitlines()[-1]}")
        return 0

    if args.command == "jd-test":
        status = JDownloader(config).test()
        print(f"mode:      {status.mode}")
        print(f"connected: {status.connected}")
        print(f"label:     {status.label}")
        print(f"detail:    {status.detail}")
        for device in status.devices:
            print(f"  device: {device.get('name')} ({device.get('id')})")
        return 0 if status.connected else 1

    if args.command == "dm":
        from .downloaders.manager import DownloaderManager
        from .downloaders.registry import DownloaderRegistry

        registry_dm = DownloaderRegistry().load()
        manager = DownloaderManager(config, JDownloader(config), registry_dm)
        if args.dm_command == "list":
            print(f"{'id':<14} {'name':<30} status")
            print("-" * 78)
            for plugin in manager.plugins:
                print(f"{plugin.id:<14} {plugin.name:<30} {plugin.description}")
            if registry_dm.failed:
                print("\nfailed:")
                for name, error in registry_dm.failed:
                    print(f"  {name}: {error.splitlines()[-1]}")
            return 0
        if args.dm_command == "test":
            plugin_id = args.manager or manager.selected_id
            status = manager.test(plugin_id)
            print(f"manager:   {plugin_id}")
            print(f"connected: {status.connected}")
            print(f"label:     {status.label}")
            print(f"detail:    {status.detail}")
            return 0 if status.connected else 1
        if args.dm_command == "send":
            if args.manager:
                manager.select(args.manager)
            result = manager.send(args.package, args.urls, args.password)
            print(f"ok:      {result.ok}")
            print(f"mode:    {result.mode}")
            print(f"message: {result.message}")
            if result.detail:
                print(f"detail:  {result.detail}")
            return 0 if result.ok else 1

    if args.command == "details":
        plugin = registry.get(args.plugin)
        if not plugin:
            print(f"Unknown plugin '{args.plugin}'", file=sys.stderr)
            return 2
        from .sdk import SearchResult
        result = SearchResult(plugin_id=plugin.id, title=args.title or args.url, url=args.url)
        ctx = registry.make_context(plugin.id, http, config.data)
        details = plugin.details(ctx, result)
        _print_details(details)
        return 0

    if args.command == "search":
        selected = [item for item in registry.all() if config.plugin_enabled(item.id)]
        if args.plugin:
            selected = [item for item in selected if item.id in args.plugin]
        if not selected:
            print("No plugins selected.", file=sys.stderr)
            return 2

        def run(item):
            ctx = registry.make_context(item.id, http, config.data)
            if args.query.strip():
                return item.plugin.search(ctx, args.query, args.platform, args.page)
            return item.plugin.latest(ctx, args.platform, args.page)

        counter = 0
        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = {pool.submit(run, item): item for item in selected}
            for future in as_completed(futures):
                item = futures[future]
                try:
                    results = future.result() or []
                except Exception as exc:
                    print(f"[{item.id}] ERROR: {exc}", file=sys.stderr)
                    if args.verbose:
                        import traceback
                        traceback.print_exc()
                    continue
                for result in results[: args.limit]:
                    if args.query.strip():
                        from .sdk import result_matches_query
                        if not result_matches_query(result.title, result.url, args.query):
                            continue
                    counter += 1
                    _print_result(counter, result)
                    if args.details:
                        try:
                            ctx = registry.make_context(item.id, http, config.data)
                            _print_details(item.plugin.details(ctx, result))
                        except Exception as exc:
                            print(f"    details failed: {exc}")
        print(f"\n{counter} result(s)")
        return 0

    return 1


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    raise SystemExit(main())
