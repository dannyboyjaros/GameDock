"""Regression tests for the "no stray windows" guarantee.

The app must never promote a visible card/skeleton into a temporary native
window.  Qt does that automatically when a visible widget is reparented to
``None``, which used to flash small windows on screen while the results grid
was cleared.
"""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "gamedock" / "ui"


class NoStrayWindowTests(unittest.TestCase):
    def test_ui_modules_do_not_reparent_widgets_to_none(self) -> None:
        offenders = []
        for path in UI.glob("*.py"):
            text = path.read_text(encoding="utf-8")
            # widgets.destroy_widget deliberately reparents, but only after
            # hiding the widget so it can never become a visible window.
            if path.name == "widgets.py":
                continue
            if "setParent(None)" in text:
                offenders.append(path.name)
        self.assertEqual(offenders, [], f"visible widgets reparented in {offenders}")

    def test_destroy_widget_hides_before_reparenting(self) -> None:
        text = (UI / "widgets.py").read_text(encoding="utf-8")
        start = text.index("def destroy_widget(")
        body = text[start:start + 600]
        self.assertIn("widget.hide()", body)
        self.assertLess(body.index("widget.hide()"), body.index("widget.setParent(None)"))

    def test_startup_installs_the_window_guard(self) -> None:
        text = (ROOT / "gamedock" / "app.py").read_text(encoding="utf-8")
        self.assertIn("NoStrayWindowGuard(app)", text)

    def test_guard_blocks_plain_widget_windows(self) -> None:
        text = (UI / "window_guard.py").read_text(encoding="utf-8")
        self.assertIn("QEvent.Show", text)
        self.assertIn("Qt.WindowType_Mask", text)
        self.assertIn("obj.hide()", text)


if __name__ == "__main__":
    unittest.main()
