"""
Visual theme of the CALINS GUI: colour tokens, generated icon assets and the Qt style sheet.

Everything visual is driven from here:
  * THEME            colours and corner radii (change a value, the whole application follows)
  * QSS_TEMPLATE     the style sheet, written with $tokens
  * apply_theme()    installs style (Fusion), palette, font and style sheet on the QApplication

The style sheet needs a few small images (check mark, chevrons). They are drawn at start-up with QPainter into a
temporary folder, so nothing has to be shipped or packaged.

Style sheet cheat-sheet (Qt QSS is a limited CSS: no shadows, transitions or gradients on borders):
  * widget variants:  button.setProperty("variant", "primary" | "icon" | "ghost")
  * object names used: sidebar, content, navButton, navSection, pageTitle, pageSubtitle, summary,
                       sectionToggle, covarianceCard, terminalOutput
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from string import Template
from typing import Callable

# =========================================================================================
# TOKENS  (STYLE: edit colours / radii here)
# =========================================================================================
THEME: dict[str, object] = {
    # surfaces
    "bg": "#f3f6fa",  # window / page background (soft blue-grey)
    "surface": "#ffffff",  # cards, tables, inputs
    "surface_alt": "#f8fafc",  # table headers, alternate rows
    "sidebar": "#ffffff",
    "border": "#e3e9f0",  # hairlines around cards
    "border_strong": "#cfd8e3",  # inputs, secondary buttons
    # text
    "text": "#1f2a37",
    "text_muted": "#66758a",
    "text_faint": "#94a3b8",
    # accent (CALINS blue)
    "accent": "#3b8ed0",
    "accent_hover": "#2f7fc0",
    "accent_pressed": "#2670ac",
    "accent_disabled": "#a9cde9",
    "accent_soft": "#e7f2fb",  # selected / checked backgrounds
    "accent_soft_hover": "#d6e9f8",
    "accent_text": "#1c4d72",  # text on soft accent backgrounds, titles
    # neutral interaction states
    "neutral_hover": "#eef2f7",
    "neutral_pressed": "#e2e8f0",
    # scroll bars
    "scroll": "#cdd6e1",
    "scroll_hover": "#a9b6c6",
    # success tint (summary labels)
    "success_bg": "#eaf6ee",
    "success_border": "#bfe0c9",
    "success_text": "#1d5a36",
    # terminal output panel
    "console_bg": "#14202e",
    "console_text": "#d6e1ee",
    "console_selection": "#2f4a68",
    # corner radii in pixels
    "radius_small": 8,
    "radius": 10,
    "radius_large": 14,
}

FONT_FAMILIES = [
    "Inter",
    "Segoe UI Variable Text",
    "Segoe UI",
    "SF Pro Text",
    "Helvetica Neue",
    "Ubuntu",
    "Noto Sans",
    "Arial",
]
FONT_POINT_SIZE = 8.0

# =========================================================================================
# STYLE SHEET
# =========================================================================================
QSS_TEMPLATE = """
/* ============================== Base ============================== */
QWidget { color: $text; }
QMainWindow, QDialog { background: $bg; }
QLabel { background: transparent; }
QToolTip { background: $surface; color: $text; border: 1px solid $border_strong; border-radius: 6px; padding: 5px 8px; }

/* ===================== App shell: sidebar + content ===================== */
QFrame#sidebar { background: $sidebar; border: none; border-right: 1px solid $border; }
QFrame#content { background: $bg; border: none; }
QLabel#brandTitle { font-size: 17px; font-weight: 700; color: $accent_text; }
QLabel#brandSubtitle { font-size: 11px; color: $text_muted; }
QLabel#navSection { font-size: 10px; font-weight: 700; color: $text_faint; padding: 14px 14px 4px 14px; }
QLabel#pageTitle { font-size: 22px; font-weight: 700; color: $text; }
QLabel#pageSubtitle { font-size: 13px; color: $text_muted; }

QPushButton#navButton { text-align: left; padding: 10px 14px; border: none; border-radius: ${radius}px; background: transparent; color: $text_muted; font-size: 13px; font-weight: 500; }
QPushButton#navButton:hover { background: $neutral_hover; color: $text; }
QPushButton#navButton:checked { background: $accent_soft; color: $accent_text; font-weight: 600; }

/* ============================ Cards (group boxes) ============================ */
/* The title sits above the card, in the top margin. (No font-weight/size on QGroupBox: Qt would pass it on to every child.) */
QGroupBox { background: $surface; border: 1px solid $border; border-radius: ${radius_large}px; margin-top: 26px; padding: 8px 7px 6px 7px; }
QGroupBox::title { subcontrol-origin: margin; subcontrol-position: top left; left: 6px; padding: 0 4px; color: $accent_text; }
QFrame#covarianceCard { background: $surface; border: 1px solid $border; border-radius: ${radius_large}px; }
QLabel#summary { padding: 6px 7px; background: $success_bg; border: 1px solid $success_border; border-radius: ${radius}px; color: $success_text; }

/* ================================ Buttons ================================ */
QPushButton { background: $surface; color: $text; border: 1px solid $border_strong; border-radius: ${radius_small}px; padding: 7px 14px; font-weight: 500; }
QPushButton:hover { background: $neutral_hover; }
QPushButton:pressed { background: $neutral_pressed; }
QPushButton:checked { background: $accent_soft; border: 1px solid $accent; color: $accent_text; }
QPushButton:disabled { background: $surface_alt; color: $text_faint; border: 1px solid $border; }

QPushButton[variant="primary"] { background: $accent; color: white; border: 1px solid $accent; font-weight: 600; padding: 8px 18px; }
QPushButton[variant="primary"]:hover { background: $accent_hover; border: 1px solid $accent_hover; }
QPushButton[variant="primary"]:pressed { background: $accent_pressed; border: 1px solid $accent_pressed; }
QPushButton[variant="primary"]:disabled { background: $accent_disabled; border: 1px solid $accent_disabled; color: white; }

QPushButton[variant="icon"] { background: transparent; border: 1px solid transparent; border-radius: ${radius_small}px; padding: 4px 6px; min-width: 22px; }
QPushButton[variant="icon"]:hover { background: $accent_soft; border: 1px solid transparent; }
QPushButton[variant="icon"]:pressed { background: $accent_soft_hover; }

QPushButton[variant="ghost"] { background: transparent; border: none; color: $text_muted; }
QPushButton[variant="ghost"]:hover { background: $neutral_hover; color: $text; }

QToolButton#sectionToggle { background: transparent; border: none; border-radius: ${radius_small}px; padding: 6px 8px; font-weight: 600; color: $text; }
QToolButton#sectionToggle:hover { background: $neutral_hover; }

/* ================================== Inputs ================================== */
QLineEdit, QAbstractSpinBox, QComboBox { background: $surface; border: 1px solid $border_strong; border-radius: ${radius_small}px; padding: 6px 10px; min-height: 18px; selection-background-color: $accent_soft_hover; selection-color: $text; }
QLineEdit:focus, QAbstractSpinBox:focus, QComboBox:focus, QComboBox:on { border: 1px solid $accent; }
QLineEdit:disabled, QAbstractSpinBox:disabled, QComboBox:disabled { background: $surface_alt; color: $text_faint; }

QComboBox { combobox-popup: 0; padding-right: 28px; }
QComboBox::drop-down { subcontrol-origin: padding; subcontrol-position: center right; width: 28px; border: none; }
QComboBox::down-arrow { image: url("$chevron_down"); width: 12px; height: 12px; }
QComboBox QAbstractItemView { background: $surface; border: 1px solid $border; border-radius: ${radius_small}px; padding: 4px; selection-background-color: $accent_soft; selection-color: $accent_text; outline: none; }
QComboBox QAbstractItemView::item { padding: 6px 10px; min-height: 22px; border-radius: 6px; }

QAbstractSpinBox { padding-right: 26px; }
QAbstractSpinBox::up-button { subcontrol-origin: border; subcontrol-position: top right; width: 24px; border: none; background: transparent; }
QAbstractSpinBox::down-button { subcontrol-origin: border; subcontrol-position: bottom right; width: 24px; border: none; background: transparent; }
QAbstractSpinBox::up-button:hover, QAbstractSpinBox::down-button:hover { background: $accent_soft; }
QAbstractSpinBox::up-arrow { image: url("$chevron_up"); width: 10px; height: 10px; }
QAbstractSpinBox::down-arrow { image: url("$chevron_down"); width: 10px; height: 10px; }

QTextEdit, QPlainTextEdit { background: $surface; border: 1px solid $border; border-radius: ${radius_small}px; padding: 8px; selection-background-color: $accent_soft_hover; selection-color: $text; }

/* Check boxes: rounded squares, accent fill with a white tick when checked.
   List / table / group-box indicators are drawn by their own item views, hence the repeated selectors. */
QCheckBox { spacing: 8px; background: transparent; }
QCheckBox::indicator, QListWidget::indicator, QListView::indicator, QTableView::indicator, QGroupBox::indicator { width: 16px; height: 16px; border-radius: 5px; }
QCheckBox::indicator:unchecked, QListWidget::indicator:unchecked, QListView::indicator:unchecked, QTableView::indicator:unchecked, QGroupBox::indicator:unchecked { background: $surface; border: 1px solid $border_strong; }
QCheckBox::indicator:unchecked:hover, QListWidget::indicator:unchecked:hover, QListView::indicator:unchecked:hover, QGroupBox::indicator:unchecked:hover { border: 1px solid $accent; }
QCheckBox::indicator:checked, QListWidget::indicator:checked, QListView::indicator:checked, QTableView::indicator:checked, QGroupBox::indicator:checked { background: $accent; border: 1px solid $accent; image: url("$check"); }

/* ============================ Lists, tables, trees ============================ */
QListWidget, QListView, QTreeWidget, QTreeView { background: $surface; alternate-background-color: $surface; border: 1px solid $border; border-radius: ${radius}px; padding: 4px; outline: none; }
QListWidget::item, QListView::item { padding: 7px 8px; border-radius: 6px; margin: 1px 2px; }
QListWidget::item:hover, QListView::item:hover { background: $neutral_hover; color: $text; }
QListWidget::item:selected, QListView::item:selected { background: $accent_soft; color: $accent_text; }

QTableView { background: $surface; alternate-background-color: $surface_alt; border: 1px solid $border; border-radius: ${radius}px; gridline-color: transparent; selection-background-color: $accent_soft; selection-color: $text; outline: none; }
QTableView::item { padding: 4px 8px; border: none; }
QTableView::item:hover { background: $neutral_hover; }
QTableView::item:selected { background: $accent_soft_hover; color: $text; }
QHeaderView { background: transparent; }
QHeaderView::section { background: $surface_alt; color: $text_muted; padding: 8px 10px; border: none; border-bottom: 1px solid $border; font-size: 12px; font-weight: 600; }
QHeaderView::section:vertical { border-bottom: 1px solid $border; border-right: 1px solid $border; }
QTableCornerButton::section { background: $surface_alt; border: none; }

/* ================================ Tab bars ================================ */
QTabWidget::pane { border: none; border-top: 1px solid $border; top: -1px; background: transparent; }
QTabBar { qproperty-drawBase: 0; background: transparent; }
QTabBar::tab { background: transparent; color: $text_muted; padding: 9px 16px; margin-right: 4px; border: none; border-bottom: 2px solid transparent; font-weight: 500; }
QTabBar::tab:hover { color: $text; }
QTabBar::tab:selected { color: $accent_text; border-bottom: 2px solid $accent; font-weight: 600; }

/* ================================ Scroll ================================ */
QScrollArea { background: transparent; border: none; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical { background: transparent; width: 12px; margin: 2px 0; }
QScrollBar::handle:vertical { background: $scroll; border-radius: 4px; min-height: 28px; margin: 0 2px; }
QScrollBar::handle:vertical:hover { background: $scroll_hover; }
QScrollBar:horizontal { background: transparent; height: 12px; margin: 0 2px; }
QScrollBar::handle:horizontal { background: $scroll; border-radius: 4px; min-width: 28px; margin: 2px 0; }
QScrollBar::handle:horizontal:hover { background: $scroll_hover; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0px; height: 0px; background: none; border: none; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }

/* ============================== Splitter handles ============================== */
/* Invisible until hovered: a slim accent pill shows that the area can be resized. */
QSplitter::handle { background: transparent; }
QSplitter::handle:horizontal { width: 10px; margin: 6px 3px; }
QSplitter::handle:vertical { height: 10px; margin: 3px 6px; }
QSplitter::handle:hover { background: $accent_soft_hover; border-radius: 2px; }

/* ================================ Menus, status bar, dock ================================ */
QMenuBar { background: transparent; padding: 4px 8px; }
QMenuBar::item { background: transparent; padding: 6px 12px; border-radius: 6px; color: $text; }
QMenuBar::item:selected { background: $neutral_hover; }
QMenu { background: $surface; border: 1px solid $border; border-radius: ${radius_small}px; padding: 6px; }
QMenu::item { padding: 7px 28px 7px 14px; border-radius: 6px; }
QMenu::item:selected { background: $accent_soft; color: $accent_text; }
QMenu::separator { height: 1px; background: $border; margin: 5px 8px; }

QStatusBar { background: $surface; border-top: 1px solid $border; color: $text_muted; }
QStatusBar::item { border: none; }

QDockWidget::title { background: $surface; padding: 8px 14px; border-top: 1px solid $border; color: $text_muted; }
QTextEdit#terminalOutput { background: $console_bg; color: $console_text; border: none; border-radius: ${radius}px; padding: 10px; selection-background-color: $console_selection; }

QProgressBar { background: $neutral_hover; border: none; border-radius: 5px; height: 8px; text-align: center; }
QProgressBar::chunk { background: $accent; border-radius: 5px; }
"""


def build_stylesheet(theme: dict[str, object], icons: dict[str, str]) -> str:
    """Fill QSS_TEMPLATE with the colour tokens and the icon file paths (raises KeyError on an unknown token)."""
    return Template(QSS_TEMPLATE).substitute({**theme, **icons})


# =========================================================================================
# ICON ASSETS (drawn with Qt, no files to ship)
# =========================================================================================
ICON_SIZE = (
    12  # logical pixels; a "@2x" file is written next to each icon for high-DPI screens
)


def create_icon_assets(
    directory: Path, theme: dict[str, object] = THEME
) -> dict[str, str]:
    """Draw the small images used by the style sheet. Returns {token: posix path} for build_stylesheet()."""
    from PySide6 import QtCore, QtGui

    directory.mkdir(parents=True, exist_ok=True)

    def render(name: str, draw: Callable[[QtGui.QPainter], None]) -> str:
        for scale, suffix in ((1, ""), (2, "@2x")):
            size = ICON_SIZE * scale
            image = QtGui.QImage(size, size, QtGui.QImage.Format_ARGB32_Premultiplied)
            image.fill(QtCore.Qt.transparent)
            painter = QtGui.QPainter(image)
            painter.setRenderHint(QtGui.QPainter.Antialiasing)
            painter.scale(scale, scale)
            draw(painter)
            painter.end()
            image.save(str(directory / f"{name}{suffix}.png"))
        return (directory / f"{name}.png").as_posix()

    def stroke(
        color: str, width: float, points: list[tuple[float, float]]
    ) -> Callable[[QtGui.QPainter], None]:
        def draw(painter: QtGui.QPainter) -> None:
            pen = QtGui.QPen(QtGui.QColor(color), width)
            pen.setCapStyle(QtCore.Qt.RoundCap)
            pen.setJoinStyle(QtCore.Qt.RoundJoin)
            painter.setPen(pen)
            painter.drawPolyline([QtCore.QPointF(x, y) for x, y in points])

        return draw

    muted = str(theme["text_muted"])
    return {
        "chevron_down": render(
            "chevron_down", stroke(muted, 1.6, [(3, 4.5), (6, 7.5), (9, 4.5)])
        ),
        "chevron_up": render(
            "chevron_up", stroke(muted, 1.6, [(3, 7.5), (6, 4.5), (9, 7.5)])
        ),
        "check": render(
            "check", stroke("#ffffff", 1.9, [(2.6, 6.2), (5.0, 8.5), (9.4, 3.6)])
        ),
    }


# =========================================================================================
# INSTALLATION
# =========================================================================================
def build_font(base):
    """Application font: first installed family of FONT_FAMILIES, falling back along the list."""
    from PySide6 import QtGui

    font = QtGui.QFont(base)
    font.setFamilies(FONT_FAMILIES)
    font.setPointSizeF(FONT_POINT_SIZE)
    font.setStyleHint(QtGui.QFont.SansSerif)
    return font


def build_palette(theme: dict[str, object] = THEME):
    """Light palette matching the style sheet, so widgets the sheet does not cover (native dialogs...) agree."""
    from PySide6 import QtGui

    palette = QtGui.QPalette()
    color = lambda name: QtGui.QColor(str(theme[name]))  # noqa: E731
    mapping = {
        QtGui.QPalette.Window: "bg",
        QtGui.QPalette.WindowText: "text",
        QtGui.QPalette.Base: "surface",
        QtGui.QPalette.AlternateBase: "surface_alt",
        QtGui.QPalette.Text: "text",
        QtGui.QPalette.Button: "surface",
        QtGui.QPalette.ButtonText: "text",
        QtGui.QPalette.ToolTipBase: "surface",
        QtGui.QPalette.ToolTipText: "text",
        QtGui.QPalette.Highlight: "accent",
        QtGui.QPalette.Link: "accent",
        QtGui.QPalette.PlaceholderText: "text_faint",
    }
    for role, name in mapping.items():
        palette.setColor(role, color(name))
    palette.setColor(QtGui.QPalette.HighlightedText, QtGui.QColor("#ffffff"))
    for role in (
        QtGui.QPalette.Text,
        QtGui.QPalette.ButtonText,
        QtGui.QPalette.WindowText,
    ):
        palette.setColor(QtGui.QPalette.Disabled, role, color("text_faint"))
    return palette


def apply_theme(app=None) -> None:
    """Install Fusion style + palette + font + style sheet on the application (once)."""
    from PySide6 import QtWidgets

    app = app or QtWidgets.QApplication.instance()
    if app is None or app.property("calins_theme_applied"):
        return
    app.setStyle(
        "Fusion"
    )  # same base look on Windows / Linux / macOS, which the style sheet then refines
    app.setPalette(build_palette())
    app.setFont(build_font(app.font()))
    icons = create_icon_assets(Path(tempfile.gettempdir()) / "calins_gui_theme")
    app.setStyleSheet(build_stylesheet(THEME, icons))
    app.setProperty("calins_theme_applied", True)
