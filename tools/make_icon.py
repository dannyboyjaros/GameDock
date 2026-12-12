"""Build the Windows application icon from the Qt-drawn GameDock logo."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

QApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
app = QApplication([])

from gamedock.ui.icons import _app_pixmap  # noqa: E402

assets = Path(__file__).resolve().parent.parent / "assets"
assets.mkdir(parents=True, exist_ok=True)
png = assets / "gamedock-256.png"
pixmap = _app_pixmap(256)
if not pixmap.save(str(png), "PNG"):
    raise SystemExit("Could not save the PNG icon")

try:
    from PIL import Image
except Exception as exc:  # pragma: no cover
    raise SystemExit(f"Pillow is required to create the .ico: {exc}")

image = Image.open(png).convert("RGBA").resize((256, 256), Image.LANCZOS)
image.save(
    assets / "gamedock.ico",
    sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
)
print(f"Wrote {assets / 'gamedock.ico'}")
