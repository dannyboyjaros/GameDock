"""Frozen-app entry point (used by PyInstaller)."""

from __future__ import annotations

import multiprocessing
import sys

from gamedock.app import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    raise SystemExit(main(sys.argv[1:]))
