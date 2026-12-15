"""Colour palette, fonts and the Qt stylesheet."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication


@dataclass(frozen=True)
class Palette:
    bg: str = "#080B12"
    sidebar: str = "#0B101A"
    surface: str = "#0F1624"
    surface_2: str = "#141D2D"
    surface_3: str = "#1A2436"
    border: str = "#202B3E"
    border_strong: str = "#2B3850"
    text: str = "#E9EEF7"
    muted: str = "#8B98AE"
    faint: str = "#5C6A80"
    accent: str = "#7C6CFF"
    accent_2: str = "#22D3A6"
    danger: str = "#FF5D73"
    warning: str = "#FFB454"
    success: str = "#2DD4A7"


COLORS = Palette()


def accent_colors(hex_color: str) -> tuple[str, str, str, str]:
    """Return (base, hover, pressed, soft)."""
    color = QColor(hex_color)
    if not color.isValid():
        color = QColor(COLORS.accent)
    hover = color.lighter(118).name()
    pressed = color.darker(112).name()
    soft = f"rgba({color.red()}, {color.green()}, {color.blue()}, 34)"
    return color.name(), hover, pressed, soft


def pick_font_family() -> str:
    families = set(QFontDatabase.families())
    for candidate in (
        "Segoe UI",
        "Inter",
        "SF Pro Text",
        "Helvetica Neue",
        "Ubuntu",
        "Noto Sans",
        "DejaVu Sans",
        "Arial",
        "Segoe UI Variable Text",
        "Segoe UI Variable Display",
    ):
        if candidate in families:
            return candidate
    return QApplication.font().family()


def apply_theme(app: QApplication, accent: str = COLORS.accent) -> None:
    family = pick_font_family()
    font = QFont(family, 10)
    font.setHintingPreference(QFont.PreferFullHinting)
    app.setFont(font)

    palette = app.palette()
    palette.setColor(QPalette.Window, QColor(COLORS.bg))
    palette.setColor(QPalette.WindowText, QColor(COLORS.text))
    palette.setColor(QPalette.Base, QColor(COLORS.surface))
    palette.setColor(QPalette.AlternateBase, QColor(COLORS.surface_2))
    palette.setColor(QPalette.Text, QColor(COLORS.text))
    palette.setColor(QPalette.PlaceholderText, QColor(COLORS.faint))
    palette.setColor(QPalette.Button, QColor(COLORS.surface_2))
    palette.setColor(QPalette.ButtonText, QColor(COLORS.text))
    palette.setColor(QPalette.Highlight, QColor(accent))
    palette.setColor(QPalette.HighlightedText, QColor("#FFFFFF"))
    palette.setColor(QPalette.ToolTipBase, QColor(COLORS.surface_3))
    palette.setColor(QPalette.ToolTipText, QColor(COLORS.text))
    palette.setColor(QPalette.Disabled, QPalette.Text, QColor(COLORS.faint))
    app.setPalette(palette)

    assets = _write_arrow_assets()
    app.setStyleSheet(build_stylesheet(accent, family, assets))


def _write_arrow_assets() -> str:
    from ..paths import CACHE_DIR
    from .icons import pixmap

    folder = CACHE_DIR / "ui"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        for name in ("chevron_down", "chevron_up"):
            target = folder / f"{name}.png"
            if not target.exists():
                pixmap(name, COLORS.muted, 24).save(str(target), "PNG")
        return folder.as_posix()
    except Exception:
        return ""


def build_stylesheet(accent: str, family: str, assets_dir: str = "") -> str:
    base, hover, pressed, soft = accent_colors(accent)
    c = COLORS
    down = f"url(\"{assets_dir}/chevron_down.png\")" if assets_dir else "none"
    up = f"url(\"{assets_dir}/chevron_up.png\")" if assets_dir else "none"
    return f"""
    * {{
        outline: none;
    }}
    QWidget {{
        color: {c.text};
        font-family: "{family}";
        font-size: 13px;
    }}
    QMainWindow, QDialog {{
        background: {c.bg};
    }}
    QToolTip {{
        background: {c.surface_3};
        color: {c.text};
        border: 1px solid {c.border_strong};
        border-radius: 6px;
        padding: 6px 8px;
    }}

    /* ---------------------------------------------------------------- cards */
    QFrame#Card {{
        background: {c.surface};
        border: 1px solid {c.border};
        border-radius: 14px;
    }}
    QFrame#GameCard {{
        background: {c.surface};
        border: 1px solid {c.border};
        border-radius: 14px;
    }}
    QFrame#GameCard[hover="true"] {{
        background: {c.surface_2};
        border: 1px solid {c.border_strong};
    }}
    QFrame#GameCard[selected="true"] {{
        border: 1px solid {base};
        background: {c.surface_2};
    }}
    QFrame#Panel {{
        background: {c.sidebar};
        border-left: 1px solid {c.border};
    }}
    QFrame#Sidebar {{
        background: {c.sidebar};
        border-right: 1px solid {c.border};
    }}
    QFrame#TopBar {{
        background: {c.bg};
        border-bottom: 1px solid {c.border};
    }}
    QFrame#Separator {{
        background: {c.border};
        max-height: 1px;
        border: none;
    }}

    /* --------------------------------------------------------------- labels */
    QLabel[role="h1"] {{ font-size: 24px; font-weight: 700; color: {c.text}; }}
    QLabel[role="h2"] {{ font-size: 17px; font-weight: 700; color: {c.text}; }}
    QLabel[role="h3"] {{ font-size: 14px; font-weight: 600; color: {c.text}; }}
    QLabel[role="muted"] {{ color: {c.muted}; }}
    QLabel[role="faint"] {{ color: {c.faint}; }}
    QLabel[role="small"] {{ font-size: 11px; }}
    QLabel[role="accent"] {{ color: {base}; font-weight: 600; }}

    /* -------------------------------------------------------------- buttons */
    QPushButton {{
        background: {c.surface_2};
        color: {c.text};
        border: 1px solid {c.border};
        border-radius: 9px;
        padding: 7px 13px;
        font-weight: 500;
    }}
    QPushButton:hover {{ background: {c.surface_3}; border-color: {c.border_strong}; }}
    QPushButton:pressed {{ background: {c.surface}; }}
    QPushButton:disabled {{ color: {c.faint}; background: {c.surface}; border-color: {c.border}; }}
    QPushButton[variant="primary"] {{
        background: {base};
        color: #FFFFFF;
        border: 1px solid {base};
        font-weight: 600;
    }}
    QPushButton[variant="primary"]:hover {{ background: {hover}; border-color: {hover}; }}
    QPushButton[variant="primary"]:pressed {{ background: {pressed}; }}
    QPushButton[variant="primary"]:disabled {{ background: {c.surface_3}; color: {c.faint}; border-color: {c.border}; }}
    QPushButton[variant="ghost"] {{
        background: transparent;
        border: 1px solid transparent;
        color: {c.muted};
    }}
    QPushButton[variant="ghost"]:hover {{ background: {c.surface_2}; color: {c.text}; }}
    QPushButton[variant="danger"] {{ background: transparent; border: 1px solid {c.border}; color: {c.danger}; }}
    QPushButton[variant="danger"]:hover {{ background: rgba(255, 93, 115, 28); border-color: {c.danger}; }}
    QPushButton[variant="nav"] {{
        background: transparent;
        border: none;
        border-left: 3px solid transparent;
        border-radius: 0px;
        text-align: left;
        padding: 10px 14px 10px 17px;
        color: {c.muted};
        font-weight: 500;
    }}
    QPushButton[variant="nav"]:hover {{ background: {c.surface}; color: {c.text}; }}
    QPushButton[variant="nav"]:checked {{
        background: {soft};
        border-left: 3px solid {base};
        color: {c.text};
    }}
    QPushButton[variant="pill"] {{
        background: {c.surface};
        border: 1px solid {c.border};
        border-radius: 15px;
        padding: 6px 13px;
        color: {c.muted};
        font-size: 12px;
    }}
    QPushButton[variant="pill"]:hover {{ color: {c.text}; border-color: {c.border_strong}; }}
    QPushButton[variant="pill"]:checked {{
        background: {soft};
        color: {base};
        border: 1px solid {base};
        font-weight: 600;
    }}

    /* ------------------------------------------------------------- text input */
    QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QDoubleSpinBox {{
        background: {c.surface};
        border: 1px solid {c.border};
        border-radius: 9px;
        padding: 8px 11px;
        selection-background-color: {base};
        selection-color: #FFFFFF;
    }}
    QLineEdit:hover, QSpinBox:hover {{ border-color: {c.border_strong}; }}
    QLineEdit:focus, QPlainTextEdit:focus, QSpinBox:focus {{
        border: 1px solid {base};
        background: {c.surface_2};
    }}
    QLineEdit#SearchField {{
        background: {c.surface};
        border: 1px solid {c.border};
        border-radius: 12px;
        padding: 11px 14px;
        font-size: 14px;
    }}
    QLineEdit#SearchField:focus {{ border: 1px solid {base}; background: {c.surface_2}; }}

    QSpinBox::up-button, QSpinBox::down-button {{ width: 18px; border: none; background: transparent; }}
    QSpinBox::up-arrow {{ image: {up}; width: 8px; height: 8px; }}
    QSpinBox::down-arrow {{ image: {down}; width: 8px; height: 8px; }}

    /* ---------------------------------------------------------------- combo */
    QComboBox {{
        background: {c.surface};
        border: 1px solid {c.border};
        border-radius: 9px;
        padding: 7px 30px 7px 11px;
    }}
    QComboBox:hover {{ border-color: {c.border_strong}; }}
    QComboBox:focus {{ border-color: {base}; }}
    QComboBox::drop-down {{ border: none; width: 26px; }}
    QComboBox::down-arrow {{ image: {down}; width: 10px; height: 10px; margin-right: 9px; }}
    QComboBox QAbstractItemView {{
        background: {c.surface_2};
        border: 1px solid {c.border_strong};
        border-radius: 8px;
        padding: 5px;
        selection-background-color: {soft};
        selection-color: {c.text};
        outline: none;
    }}

    /* ------------------------------------------------------------- checkbox */
    QCheckBox {{ spacing: 8px; color: {c.text}; }}
    QCheckBox::indicator {{
        width: 18px;
        height: 18px;
        border-radius: 5px;
        border: 1px solid {c.border_strong};
        background: {c.surface};
    }}
    QCheckBox::indicator:hover {{ border-color: {base}; }}
    QCheckBox::indicator:checked {{
        background: {base};
        border: 1px solid {base};
        image: none;
    }}

    /* --------------------------------------------------------------- scroll */
    QScrollArea {{ background: transparent; border: none; }}
    QScrollArea > QWidget > QWidget {{ background: transparent; }}
    QScrollBar:vertical {{
        background: transparent;
        width: 10px;
        margin: 4px 2px 4px 2px;
    }}
    QScrollBar::handle:vertical {{
        background: {c.surface_3};
        border-radius: 4px;
        min-height: 32px;
    }}
    QScrollBar::handle:vertical:hover {{ background: {c.border_strong}; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
    QScrollBar:horizontal {{ background: transparent; height: 0px; margin: 0; }}
    QScrollBar::handle:horizontal {{ background: transparent; min-width: 0px; }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0px; height: 0px; }}
    QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{ background: transparent; }}

    /* --------------------------------------------------------------- tables */
    QTableWidget {{
        background: {c.surface};
        alternate-background-color: {c.surface_2};
        border: 1px solid {c.border};
        border-radius: 12px;
        gridline-color: transparent;
        selection-background-color: {soft};
        selection-color: {c.text};
    }}
    QHeaderView::section {{
        background: {c.surface_2};
        color: {c.muted};
        border: none;
        border-bottom: 1px solid {c.border};
        padding: 9px 10px;
        font-size: 11px;
        font-weight: 600;
    }}
    QTableWidget::item {{ padding: 9px 10px; border-bottom: 1px solid {c.border}; }}

    /* --------------------------------------------------------------- misc */
    QProgressBar {{
        background: {c.surface_3};
        border: none;
        border-radius: 3px;
        height: 6px;
        text-align: center;
        color: transparent;
    }}
    QProgressBar::chunk {{ background: {base}; border-radius: 3px; }}
    QSplitter::handle {{ background: {c.border}; width: 1px; }}
    QMenu {{
        background: {c.surface_2};
        border: 1px solid {c.border_strong};
        border-radius: 9px;
        padding: 6px;
    }}
    QMenu::item {{ padding: 7px 22px 7px 12px; border-radius: 6px; }}
    QMenu::item:selected {{ background: {soft}; }}
    QFrame#Toast {{
        background: {c.surface_2};
        border: 1px solid {c.border_strong};
        border-radius: 11px;
    }}
    QFrame#PasswordChip {{
        background: {c.surface_2};
        border: 1px dashed {c.border_strong};
        border-radius: 8px;
    }}
    QFrame#LinkRow {{
        background: {c.surface_2};
        border: 1px solid {c.border};
        border-radius: 9px;
    }}
    QFrame#LinkRow:hover {{ border-color: {c.border_strong}; background: {c.surface_3}; }}
    QLabel#GameCardTitle {{ font-size: 12.5px; font-weight: 600; color: #E9EEF7; }}
    QLabel#GameCardSource {{ color: {c.muted}; font-size: 10.5px; }}
    QLabel#GameCardSize, QLabel#LinkSize {{ color: {c.faint}; font-size: 10.5px; }}
    QLabel#LinkHost {{ color: {c.text}; font-size: 12px; font-weight: 600; }}
    QLabel#LinkLabel {{ color: {c.text}; font-size: 10.5px; }}
    QLabel#LinkUrl {{ color: {c.faint}; font-size: 10px; }}
    QFrame#NoteBox {{
        background: rgba(255, 180, 84, 18);
        border: 1px solid rgba(255, 180, 84, 55);
        border-radius: 9px;
    }}
    """
