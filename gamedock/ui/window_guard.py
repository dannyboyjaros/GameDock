"""Application-wide guard that makes stray top-level windows impossible.

Qt turns a *visible* ``QWidget`` into a temporary native window the moment it
is reparented to ``None``.  Widget code that clears a grid or recycles cards
can therefore flash windows on screen even though it never calls ``show()``.

This guard inspects every Show event on the application and refuses to show
top-level windows that are not deliberately created dialogs, pop-ups or the
main window.  A page script or a layout bug can no longer produce a stray
window.
"""

from __future__ import annotations

import logging

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QDialog, QMainWindow, QWidget

log = logging.getLogger("gamedock.ui.window_guard")

# Window kinds that the app creates on purpose: menus, tooltips, the embedded
# browser dialog, message boxes, file pickers, ...
_ALLOWED_WINDOW_TYPES = {
    int(Qt.Dialog),
    int(Qt.Popup),
    int(Qt.Tool),
    int(Qt.ToolTip),
    int(Qt.SplashScreen),
    int(Qt.Desktop),
}


class NoStrayWindowGuard(QObject):
    """Hide any top-level window the app did not explicitly create.

    Attach it to the ``QApplication`` and every widget that is about to be
    shown as a top-level window is checked first.
    """

    def __init__(self, app, parent: QObject | None = None) -> None:
        super().__init__(parent or app)
        self._app = app
        self._blocked = 0
        app.installEventFilter(self)

    @property
    def blocked_count(self) -> int:
        return self._blocked

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 (Qt API)
        if event.type() != QEvent.Show or not isinstance(obj, QWidget):
            return False
        try:
            if not obj.isWindow():
                return False
            if isinstance(obj, (QMainWindow, QDialog)):
                return False
            if getattr(obj, "_gamedock_allow_top_level", False):
                return False
            window_type = int(obj.windowFlags()) & int(Qt.WindowType_Mask)
            if window_type in _ALLOWED_WINDOW_TYPES:
                return False
            self._blocked += 1
            if self._blocked <= 5:
                log.warning(
                    "Blocked stray top-level window: %s (objectName=%r)",
                    type(obj).__name__,
                    obj.objectName(),
                )
            # Returning True stops the Show event; hiding as well makes sure a
            # window that is already mapped cannot linger for a frame.
            obj.setAttribute(Qt.WA_DontShowOnScreen, True)
            obj.hide()
            return True
        except RuntimeError:
            return False
