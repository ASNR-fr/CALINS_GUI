"""
Professional PySide6 interface for CALINS sensitivity and uncertainty workflows.

FILE ORGANIZATION & NAVIGATION:
===============================
  1. GLOBAL STYLING AND THEME CONFIGURATION (line ~50-100)
     - THEME (theme.py) constant: CSS/stylesheet for all UI elements
     - Colors, fonts, widget styles defined here
     - Search "# STYLE:" or "# COLOR:" to find customizable values

  2. UTILITY FUNCTIONS (line ~100-150)
     - display_value(), configure_case_list(), double_spinbox(), pair_label()
     - Helper factories for creating common UI patterns

  3. UTILITY CLASSES (line ~150-400)
     - StatusBarSpinner: animated loading indicator
     - TerminalOutputDock: dockable output panel
     - HtmlViewer: embedded HTML report viewer with Plotly support
     - PngViewer: image/plot viewer
     - OutputCapture: context manager for capturing stdout/stderr

  4. LIST & SELECTION WIDGETS (line ~400-700)
     - CheckableList: searchable, filterable list with advanced selection
     - CheckableListWidget: internal QListWidget subclass
     - NuclearDataSelector: tabbed interface for iso/reac/pair filtering

  5. DIALOG CLASSES (line ~700-1200)
     - DataFrameDialog: generic table viewer
     - SdfImportDialog: configure SDF file import options
     - ExportHtmlOptionsDialog: configure HTML report export
     - PlotOptionsDialog: comprehensive plot customization
     - PlotSpecificOptionsDialog: covariance block selection

  6. MAIN APPLICATION WINDOW (line ~1200-2500+)
     - MainWindow: central coordinator of entire application
     - Tab setup methods: _setup_cases(), _setup_similarity(), etc.
     - Event handlers and action methods
     - Project state management

ARCHITECTURE OVERVIEW:
======================
The GUI is organized into:
  1. App Styling (THEME (theme.py)) — global CSS/stylesheet applied to all widgets
  2. Utility helpers — reusable functions for UI component creation
  3. Viewer & output classes — HtmlViewer, PngViewer, output capture
  4. Selection & filtering — CheckableList, NuclearDataSelector for nuclear data
  5. Data import/export — SdfImportDialog, PlotOptionsDialog, export dialogs
  6. Main window — orchestrates tabs (Cases, Similarity, Uncertainty, Assimilation)

STYLING & THEME CUSTOMIZATION:
==============================
To change the look & feel of the application:
  1. Search for "# STYLE:" or "# COLOR:" comments throughout the file
  2. Modify the THEME (theme.py) constant (top of file) for CSS changes
  3. Look for setStyleSheet(), setMaximumHeight(), resize() calls for size changes

Key customizable elements:
  - THEME (theme.py) (line ~50-120): Main stylesheet with colors, fonts, spacing
  - Window sizes: Search for self.resize() or .setMaximumWidth()
  - Icons/emoji: Buttons like "💾 Save Report" can be customized
  - Fonts: Search for QFont("Courier", 9) or similar
  - Colors: Primary blue #4297c8, Dark #1c4d72, Light bg #f4f7fa, etc.

NAMING CONVENTIONS:
===================
  - Dialog classes: *Dialog, *OptionsDialog
    Example: SdfImportDialog, PlotOptionsDialog, ExportHtmlOptionsDialog

  - List/selection widgets: *List, *Selector, CheckableList
    Example: CheckableList, CheckableListWidget, NuclearDataSelector

  - Viewers: *Viewer
    Example: HtmlViewer, PngViewer, DataListViewer

  - Internal methods (private): prefixed with _
    Example: _pick_color(), _rebuild_styles(), _save_report()

  - Public API methods: get_options(), get_values(), filters()
    Called by MainWindow to retrieve user input from dialogs/widgets

ADDING NEW FEATURES:
====================
To add a new tab or feature:
  1. Create a setup method: _setup_new_tab() in MainWindow
  2. Create necessary dialogs: class NewTabDialog(QtWidgets.QDialog)
  3. Add tab to QTabWidget: self.tabs.addTab(new_widget, "New Tab")
  4. Implement handlers: _on_new_tab_action()
  5. Save/load state: add to _load_project() and _save_project()
  6. Add to THEME (theme.py) if custom styling needed

COMMON TASKS:
=============
  - Change primary button color: Search for "background: #4297c8"
  - Change window size: Search for self.resize()
  - Add a new dialog option: Add QLineEdit, QComboBox, etc. in __init__
  - Change table styling: Look for setAlternatingRowColors()
  - Customize fonts: Search for QFont("Courier", 9)
  - Add tooltips: Use setToolTip("text") on widgets
"""

from __future__ import annotations

import sys, os
import traceback
import webbrowser
import io
import contextlib
import tempfile
import shutil
import re
from pathlib import Path
from threading import Thread
from typing import Callable, Any

from PySide6 import QtCore, QtWidgets, QtGui
from PySide6.QtGui import QPainter
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QMovie, QPixmap
from PySide6.QtWebEngineWidgets import QWebEngineView

import numpy as np

import calins.src.classes as cl_classes
from calins.src import methods as cl_methods
from .backend import CalinsBackend
from .cov_map import CovarianceMapSection
from .cov_map_data import build_cov_map
from .theme import THEME, apply_theme

# =========================================================================================
# GLOBAL STYLING AND THEME
# =========================================================================================
# Colours, corner radii, fonts and the whole Qt style sheet live in theme.py (THEME dict + QSS_TEMPLATE); they are
# installed once by apply_theme(). In this file only:
#   * widget variants are chosen:  primary_button(), icon_button(), modernize_table()
#   * the app shell (sidebar + pages) is built:  SideNavigation
# =========================================================================================


# =========================================================================================
# UTILITY FUNCTIONS
# =========================================================================================
# These are helper functions used throughout the GUI to create common UI patterns.
# =========================================================================================


def display_value(value: object) -> str:
    """Format a value for display, showing 'Not available' if None."""
    return "Not available" if value is None else str(value)


# _______________________
# STYLE: Background color of a checked row in checkable lists
CHECKED_ROW_COLOR = str(THEME["accent_soft"])


class CheckedRowDelegate(QtWidgets.QStyledItemDelegate):
    """Item delegate that paints checked rows with CHECKED_ROW_COLOR."""

    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        if index.data(Qt.CheckStateRole) in (Qt.Checked, 2):
            option.backgroundBrush = QtGui.QBrush(QtGui.QColor(CHECKED_ROW_COLOR))


class NoFocusDelegate(QtWidgets.QStyledItemDelegate):
    """Item delegate that removes the focus rectangle from items."""

    def paint(
        self,
        painter: QPainter,
        option: QtWidgets.QStyleOptionViewItem,
        index: QtCore.QModelIndex,
    ) -> None:
        itemOption = QtWidgets.QStyleOptionViewItem(option)
        if option.state & QtWidgets.QStyle.State_HasFocus:
            itemOption.state = itemOption.state ^ QtWidgets.QStyle.State_HasFocus
        super().paint(painter, itemOption, index)


def configure_case_list(widget: QtWidgets.QListWidget) -> None:
    """Apply standard case list styling: no selection, alternating rows, highlighted checked rows."""
    widget.setSelectionMode(QtWidgets.QAbstractItemView.NoSelection)
    widget.setAlternatingRowColors(True)
    widget.setItemDelegate(CheckedRowDelegate(widget))
    # Apply NoFocusDelegate on top of CheckedRowDelegate
    widget.setItemDelegate(NoFocusDelegate())


# _______________________
def double_spinbox(
    minimum: float, maximum: float, decimals: int, value: float = 0.0
) -> QtWidgets.QDoubleSpinBox:
    """Factory to create a preconfigured double spinbox for numeric input."""
    spinbox = QtWidgets.QDoubleSpinBox()
    spinbox.setRange(minimum, maximum)
    spinbox.setDecimals(decimals)
    spinbox.setValue(value)
    return spinbox


def pair_label(iso: int, reac: int) -> str:
    """Format an (isotope, reaction) pair as a human-readable string."""
    return f"{cl_methods.convert_iso_id_to_string(iso)} — {cl_methods.reac_trad.get(str(reac), f'MT {reac}')}"


def delta_mu_table(result) -> tuple[list[str], list[list]]:
    """
    Per-pair view of an assimilation ``delta_mu`` vector: (headers, rows) with columns ISO, REAC, DELTA_MU.

    ``result.delta_mu`` is one flat vector covering every pair of ``result.iso_reac_list`` (energy-group values of
    the pairs concatenated, in list order). Each row's DELTA_MU is the sub-vector of that pair (one value per group).
    """
    vector = np.asarray(result.delta_mu, dtype=float).ravel()
    pairs = list(result.iso_reac_list)
    if not pairs or len(vector) % len(pairs):
        raise ValueError(
            f"delta_mu has {len(vector)} values, which cannot be split evenly over {len(pairs)} iso-reac pairs."
        )
    size = len(vector) // len(pairs)
    rows = [
        [iso, reac, vector[i * size : (i + 1) * size]]
        for i, (iso, reac) in enumerate(pairs)
    ]  # views, no copy
    return ["ISO", "REAC", "DELTA_MU"], rows


def make_splitter(
    orientation, widgets: list, stretches: list[int] | None = None
) -> QtWidgets.QSplitter:
    """Splitter whose parts can be resized by dragging the handle between them (parts cannot be collapsed to zero)."""
    splitter = QtWidgets.QSplitter(orientation)
    splitter.setChildrenCollapsible(False)
    for position, widget in enumerate(widgets):
        splitter.addWidget(widget)
        if stretches:
            splitter.setStretchFactor(position, stretches[position])
    return splitter


# _______________________
def table_selection_text(
    view: QtWidgets.QAbstractItemView, headers: bool | None = None
) -> str:
    """
    Selected cells of a table as tab-separated text (pastes cleanly into Excel, LibreOffice or any text editor).

    ``headers`` decides whether the header names travel with the values:
      * None (default): automatic, like in a spreadsheet. Selecting whole columns (click on a column header, Ctrl+A)
        copies the column names, selecting whole rows copies the row names.
      * True: always include column names and row names (when the table shows meaningful ones).
      * False: values only.
    """
    model, selection = view.model(), view.selectionModel()
    if model is None or selection is None or not selection.hasSelection():
        return ""
    chosen = {(index.row(), index.column()) for index in selection.selectedIndexes()}
    rows = sorted({r for r, _ in chosen})
    columns = sorted({c for _, c in chosen})

    def clean(value: object) -> str:
        return (
            ""
            if value is None
            else str(value).replace("\t", " ").replace("\r", " ").replace("\n", " ")
        )

    def cell(row: int, column: int) -> str:
        return (
            clean(model.index(row, column).data(QtCore.Qt.DisplayRole))
            if (row, column) in chosen
            else ""
        )

    grid = [[cell(r, c) for c in columns] for r in rows]
    while columns and all(
        not line[-1] for line in grid
    ):  # drop trailing columns holding only cell widgets (buttons)
        grid = [line[:-1] for line in grid]
        columns = columns[:-1]
    if not columns:
        return ""

    whole_columns = all(
        (r, c) in chosen for c in columns for r in range(model.rowCount())
    )
    whole_rows = all((r, c) in chosen for r in rows for c in range(model.columnCount()))
    has_column_names = (
        hasattr(view, "horizontalHeader") and not view.horizontalHeader().isHidden()
    )
    # row numbers (1, 2, 3...) are not names: only text labels count
    has_row_names = (
        hasattr(view, "verticalHeader")
        and not view.verticalHeader().isHidden()
        and isinstance(
            model.headerData(rows[0], QtCore.Qt.Vertical, QtCore.Qt.DisplayRole), str
        )
    )
    with_columns = has_column_names and (whole_columns if headers is None else headers)
    with_rows = has_row_names and (whole_rows if headers is None else headers)

    if with_rows:
        grid = [
            [clean(model.headerData(r, QtCore.Qt.Vertical, QtCore.Qt.DisplayRole))]
            + line
            for r, line in zip(rows, grid)
        ]
    if with_columns:
        names = [
            clean(model.headerData(c, QtCore.Qt.Horizontal, QtCore.Qt.DisplayRole))
            for c in columns
        ]
        grid.insert(
            0, ([""] if with_rows else []) + names
        )  # blank top-left corner, as in a spreadsheet
    return "\n".join("\t".join(line) for line in grid)


class TableCopyFilter(QtCore.QObject):
    """
    Application-wide event filter for tables:
      Ctrl+C          copies the selected cells (with the column / row names when whole columns / rows are selected)
      Ctrl+Shift+C    copies the selection with the column and row names
      Ctrl+V          pastes the clipboard into the focused table (editable tables only)
    and for scrolling pages: the mouse wheel over a combo box / spin box that does not have the keyboard focus
    scrolls the page instead of silently changing the value.
    """

    def eventFilter(self, obj, event) -> bool:
        if (
            event.type() == QtCore.QEvent.Wheel
            and isinstance(obj, (QtWidgets.QComboBox, QtWidgets.QAbstractSpinBox))
            and not obj.hasFocus()
        ):
            area = obj.parentWidget()
            while area is not None and not isinstance(
                area, QtWidgets.QAbstractScrollArea
            ):
                area = area.parentWidget()
            if area is not None:
                QtWidgets.QApplication.sendEvent(
                    area.viewport(), event
                )  # let the page scroll
                return True
        if event.type() == QtCore.QEvent.KeyPress and isinstance(
            obj, QtWidgets.QTableView
        ):
            ctrl_shift = QtCore.Qt.ControlModifier | QtCore.Qt.ShiftModifier
            with_headers = (
                event.key() == QtCore.Qt.Key_C
                and (event.modifiers() & ctrl_shift) == ctrl_shift
            )
            if with_headers or event.matches(QtGui.QKeySequence.Copy):
                text = table_selection_text(obj, headers=True if with_headers else None)
                if text:
                    QtWidgets.QApplication.clipboard().setText(text)
                    return True
            editable = obj.editTriggers() != QtWidgets.QAbstractItemView.NoEditTriggers
            if event.matches(QtGui.QKeySequence.Paste) and editable:
                text = QtWidgets.QApplication.clipboard().text()
                if text:
                    model = obj.model()
                    selection = obj.selectionModel().selectedIndexes()
                    if selection:
                        start_row = selection[0].row()
                        start_col = selection[0].column()
                        for r, line in enumerate(text.splitlines()):
                            for c, cell in enumerate(line.split("\t")):
                                model.setData(
                                    model.index(start_row + r, start_col + c), cell
                                )
                    return True
        return False


# =========================================================================================
# UTILITY CLASSES
# =========================================================================================
# General-purpose helper classes for UI functionality.
# =========================================================================================


class StatusBarSpinner:
    """
    Simple animated spinner indicator in the status bar.

    Displays a spinning animation with a message during long-running operations.
    Automatically changes cursor to busy and back.

    Attributes:
        status_bar: The QStatusBar to display the spinner in.
        spinner_frames: List of characters for the spinner animation.
        spinner_index: Current frame in the animation sequence.
        timer: QTimer for updating the spinner animation.

    Example:
        spinner = StatusBarSpinner(main_window.statusBar())
        spinner.start("Loading data...")
        # ... do work ...
        spinner.stop()
    """

    def __init__(self, status_bar: QtWidgets.QStatusBar):
        """Initialize the spinner with a reference to the status bar."""
        self.status_bar = status_bar
        self.spinner_label = QtWidgets.QLabel()
        # STYLE: Spinner text color and weight (change #4297c8 for different color)
        self.spinner_label.setStyleSheet(f"color: {THEME['accent']}; font-weight: 600;")
        self.spinner_frames = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]
        self.spinner_index = 0
        self.timer = QtCore.QTimer()
        self.timer.timeout.connect(self._update)

    def start(self, message: str = "") -> None:
        """Start the spinner animation with an optional message."""
        QtWidgets.QApplication.setOverrideCursor(Qt.CursorShape.BusyCursor)

        if self.timer.isActive():
            return
        self.spinner_index = 0
        if message:
            self.status_bar.showMessage(message)
        self.timer.start(100)

    def stop(self) -> None:
        """Stop the spinner animation and restore the cursor."""
        QtWidgets.QApplication.restoreOverrideCursor()
        self.timer.stop()
        self.spinner_label.clear()

    def _update(self) -> None:
        msg = self.status_bar.currentMessage()
        frame = self.spinner_frames[self.spinner_index]
        self.status_bar.showMessage(
            f"{frame} {msg.split(' ', 1)[-1]}" if " " in msg else f"{frame} Working…"
        )
        self.spinner_index = (self.spinner_index + 1) % len(self.spinner_frames)


# =========================================================================================
# OUTPUT AND VIEWER CLASSES
# =========================================================================================
# Classes for displaying HTML reports, static plots, and terminal output.
# =========================================================================================


class TerminalOutputDock(QtWidgets.QDockWidget):
    """
    Dockable terminal output panel for displaying CALINS library messages.

    This panel captures and displays output from CALINS operations (imports, calculations).
    It is always visible at the bottom of the main window and has a Clear button.

    Attributes:
        output_text: QTextEdit displaying the captured output in monospace font.

    Example:
        dock = TerminalOutputDock()
        main_window.addDockWidget(QtCore.Qt.BottomDockWidgetArea, dock)
        dock.append_output("SDF file loaded successfully.")
    """

    def __init__(self, parent=None):
        super().__init__("CALINS Terminal Output", parent)
        self.setObjectName("TerminalOutputDock")

        widget = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)

        # Output text area: read-only, monospace font
        # STYLE: Change "Courier" for different font, 9 for different size
        self.output_text = QtWidgets.QTextEdit()
        self.output_text.setReadOnly(True)
        self.output_text.setObjectName("terminalOutput")  # dark console look (theme.py)
        self.output_text.setFont(QtGui.QFont("Inter", 9))
        layout.addWidget(self.output_text)

        # Clear button: empties output
        clear_button = QtWidgets.QPushButton("Clear")
        clear_button.setMaximumWidth(80)
        clear_button.setProperty("variant", "ghost")
        clear_button.clicked.connect(self.output_text.clear)
        layout.addWidget(clear_button, alignment=QtCore.Qt.AlignRight)

        self.setWidget(widget)
        # STYLE: Maximum dock height in pixels (200 is default)
        self.setMaximumHeight(200)

    def append_output(self, text: str) -> None:
        """Append text to the output panel and scroll to the end."""
        self.output_text.append(text.strip())
        scrollbar = self.output_text.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())


# _______________________
class HtmlViewer(QtWidgets.QMainWindow):
    """
    Integrated HTML report viewer using QWebEngineView.

    Displays interactive HTML reports (sensitivity/uncertainty analyses) with embedded
    Plotly figures and styling. Supports saving the report to a user-selected location.

    The viewer sets OFFLINE_EXPORT = True to embed Plotly.js directly in the HTML,
    ensuring figures display without internet access.

    Attributes:
        case_name: Name of the case (shown in title bar).
        html_path: Full path to the HTML file to display.
        browser: QWebEngineView widget for rendering HTML.

    Example:
        viewer = HtmlViewer("Case_1", "/path/to/report.html")
        viewer.show()
    """

    def __init__(self, case_name: str, html_path: str, parent=None):
        """Initialize the HTML viewer with a case name and file path."""
        super().__init__(parent)
        self.setWindowTitle(f"Interactive S/U Report — {case_name}")
        # STYLE: Window size in pixels (width x height)
        self.resize(1400, 900)
        self.html_path = str(Path(html_path).resolve())
        self.case_name = case_name

        # Enable offline mode: Plotly.js will be embedded in HTML
        cl_classes.OFFLINE_EXPORT = True

        # Central widget with toolbar
        central = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)

        # Save button: allows user to save the report
        toolbar = QtWidgets.QHBoxLayout()
        save_btn = QtWidgets.QPushButton("💾 Save Report")
        save_btn.setMaximumWidth(150)
        save_btn.clicked.connect(self._save_report)
        toolbar.addWidget(save_btn)
        toolbar.addStretch()
        layout.addLayout(toolbar)

        # Web engine browser: renders HTML with Plotly figures
        self.browser = QWebEngineView()
        layout.addWidget(self.browser)

        central.setLayout(layout)
        self.setCentralWidget(central)

        # Load HTML file as a file:// URI
        html_file = Path(self.html_path).resolve()
        self.browser.load(html_file.as_uri())

    def _save_report(self):
        """Save the HTML report to a user-selected location."""
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self,
            "Save interactive report",
            f"{self.case_name}_report.html",
            "HTML files (*.html)",
        )
        if path:
            try:
                import shutil

                shutil.copy(self.html_path, path)
                QtWidgets.QMessageBox.information(
                    self, "Success", f"Report saved:\n{path}"
                )
            except Exception as e:
                QtWidgets.QMessageBox.critical(self, "Error", f"Failed to save:\n{e}")


# _______________________
class ElidedLabel(QtWidgets.QLabel):
    """Single-line label that elides the middle of its text instead of enlarging the layout."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self._full_text = text
        self.setSizePolicy(
            QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Preferred
        )
        self.setMinimumWidth(20)

    def paintEvent(self, _event) -> None:
        painter = QtGui.QPainter(self)
        painter.setPen(self.palette().color(QtGui.QPalette.WindowText))
        elided = self.fontMetrics().elidedText(
            self._full_text, QtCore.Qt.ElideMiddle, self.width()
        )
        painter.drawText(
            self.rect(), QtCore.Qt.AlignVCenter | QtCore.Qt.AlignLeft, elided
        )


# _______________________
class FitImageLabel(QtWidgets.QLabel):
    """Label showing an image scaled down to fit its current size (follows window resizing)."""

    def __init__(self, pixmap: QPixmap, parent=None):
        super().__init__(parent)
        self._pixmap = pixmap
        self.setAlignment(QtCore.Qt.AlignCenter)
        # Ignored policy: the label takes whatever space the window gives, instead of imposing the image size
        self.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Ignored)
        self.setMinimumSize(1, 1)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        # Work in *physical* pixels: on scaled displays (125 %, 150 %, Retina) scaling to logical pixels
        # and letting the OS enlarge the result is what makes images blurry.
        ratio = self.devicePixelRatioF()
        target = QtCore.QSize(
            max(1, round(self.width() * ratio)), max(1, round(self.height() * ratio))
        )
        target = target.boundedTo(
            self._pixmap.size()
        )  # never enlarge beyond the native resolution
        scaled = self._pixmap.scaled(
            target, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation
        )
        scaled.setDevicePixelRatio(ratio)  # 1 image pixel = 1 screen pixel
        self.setPixmap(scaled)


class PngViewer(QtWidgets.QMainWindow):
    """
    Integrated viewer for static plots and images (PNG, PDF, JPG).

    Displays plots generated by CALINS (e.g., sensitivity profiles, integrals) with
    scrollable zoom and a Save button. For PDF and other non-image formats, a
    "No preview" message is shown, but saving is still supported.

    Attributes:
        case_name: Name of the case (shown in title bar).
        image_path: Full path to the image file to display.

    Example:
        viewer = PngViewer("Case_1", "/path/to/plot.png")
        viewer.show()
    """

    def __init__(self, case_name: str, image_path: str, parent=None):
        """Initialize the image viewer with a case name and file path."""
        super().__init__(parent)
        self.setWindowTitle(f"Static Plot — {case_name}")
        # STYLE: Window size in pixels (width x height)
        self.resize(1000, 800)
        self.image_path = str(Path(image_path).resolve())
        self.case_name = case_name

        central = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)

        # Save button: allows user to save the plot with chosen format
        toolbar = QtWidgets.QHBoxLayout()
        save_btn = QtWidgets.QPushButton("💾 Save Plot")
        save_btn.setMaximumWidth(150)
        save_btn.clicked.connect(self._save_plot)
        toolbar.addWidget(save_btn)
        toolbar.addStretch()
        layout.addLayout(toolbar)

        # Image display: label that always fits the window (aspect ratio kept, never upscaled)
        pixmap = QPixmap(self.image_path)
        if not pixmap.isNull():
            label = FitImageLabel(pixmap)
        else:
            # Non-image format: show message instead of failing
            label = QtWidgets.QLabel(
                f"No preview for {Path(self.image_path).suffix} files — use Save Plot."
            )
            label.setAlignment(QtCore.Qt.AlignCenter)
        layout.addWidget(label, 1)

        central.setLayout(layout)
        self.setCentralWidget(central)

    def _save_plot(self):
        """Save the plot to a user-selected location with its original format."""
        # Use actual file suffix to preserve format (png, jpg, pdf, etc.)
        default_name = f"{self.case_name}_plot{Path(self.image_path).suffix}"
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self,
            "Save plot",
            default_name,
            "PNG files (*.png);;PDF files (*.pdf);;JPG files (*.jpg)",
        )
        if path:
            try:
                import shutil

                shutil.copy(self.image_path, path)
                QtWidgets.QMessageBox.information(
                    self, "Success", f"Plot saved:\n{path}"
                )
            except Exception as e:
                QtWidgets.QMessageBox.critical(self, "Error", f"Failed to save:\n{e}")


# _______________________
class OutputCapture:
    """
    Context manager to capture stdout and stderr during long operations.

    Redirects print() and exception output to a callback function for display
    in the terminal output dock.

    Example:
        def on_output(text): print(text)
        with OutputCapture(on_output):
            some_operation()
    """

    def __init__(self, callback: Callable[[str], None]):
        """Initialize with a callback function that receives captured text."""
        self.callback = callback
        self.old_stdout = None
        self.old_stderr = None

    def __enter__(self):
        """Capture stdout and stderr."""
        self.old_stdout = sys.stdout
        self.old_stderr = sys.stderr
        sys.stdout = io.StringIO()
        sys.stderr = io.StringIO()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Restore stdout/stderr and call callback with captured content."""
        stdout_text = sys.stdout.getvalue()
        stderr_text = sys.stderr.getvalue()
        sys.stdout = self.old_stdout
        sys.stderr = self.old_stderr

        if stdout_text:
            self.callback(stdout_text)
        if stderr_text:
            self.callback(f"[ERROR] {stderr_text}")

        return False


# =========================================================================================
# LIST AND SELECTION WIDGETS
# =========================================================================================
# Widgets for filtering and selecting nuclear data (isotopes, reactions, pairs).
# =========================================================================================


class CheckableList(QtWidgets.QWidget):
    """
    A searchable, checkable list widget with advanced selection (Shift+click, Ctrl+click).

    Used for filtering isotopes, reaction channels, and iso-reac pairs in the NuclearDataSelector.
    Provides:
      - Live search/filter by text
      - Single-click toggle
      - Shift+click range select
      - Ctrl+click toggle individual items
      - Get currently checked values

    Attributes:
        search_field: QLineEdit for filtering items.
        list_widget: CheckableListWidget for displaying items.
        _items: List of (display_label, data_value) tuples.

    Example:
        cl = CheckableList("Search isotopes...")
        cl.set_items([("U-235 [ISO 922350]", 922350), ("U-238 [ISO 922380]", 922380)])
        selected = cl.checked_values()  # Returns [922350] if only U-235 is checked
    """

    def __init__(self, placeholder: str, parent=None):
        super().__init__(parent)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.search = QtWidgets.QLineEdit()
        self.search.setPlaceholderText(placeholder)
        layout.addWidget(self.search)
        actions = QtWidgets.QHBoxLayout()
        all_button = QtWidgets.QPushButton("Select visible")
        clear_button = QtWidgets.QPushButton("Clear visible")
        actions.addWidget(all_button)
        actions.addWidget(clear_button)
        actions.addStretch()
        layout.addLayout(actions)
        self.list = CheckableListWidget()
        configure_case_list(self.list)
        layout.addWidget(self.list)
        self.search.textChanged.connect(self.filter_items)
        all_button.clicked.connect(lambda: self.set_visible(True))
        clear_button.clicked.connect(lambda: self.set_visible(False))

    def set_items(
        self, values: list[tuple[str, object]], selected: set[object] | None = None
    ) -> None:
        selected = selected or set()
        self.list.clear()
        for label, data in values:
            item = QtWidgets.QListWidgetItem(label)
            item.setData(QtCore.Qt.UserRole, data)
            item.setFlags(item.flags() | QtCore.Qt.ItemIsUserCheckable)
            item.setCheckState(
                QtCore.Qt.Checked if data in selected else QtCore.Qt.Unchecked
            )
            self.list.addItem(item)

    def checked_values(self) -> list[object]:
        return [
            self.list.item(row).data(QtCore.Qt.UserRole)
            for row in range(self.list.count())
            if self.list.item(row).checkState() == QtCore.Qt.Checked
        ]

    def filter_items(self, query: str) -> None:
        query = query.strip().lower()
        for row in range(self.list.count()):
            item = self.list.item(row)
            item.setHidden(bool(query) and query not in item.text().lower())

    def set_visible(self, checked: bool) -> None:
        state = QtCore.Qt.Checked if checked else QtCore.Qt.Unchecked
        for row in range(self.list.count()):
            item = self.list.item(row)
            if not item.isHidden():
                item.setCheckState(state)


def primary_button(text: str) -> QtWidgets.QPushButton:
    """Push button for the main action of a page (filled accent colour)."""
    button = QtWidgets.QPushButton(text)
    button.setProperty("variant", "primary")
    return button


def icon_button(glyph: str) -> QtWidgets.QPushButton:
    """Compact flat button holding an emoji / icon, used in table rows."""
    button = QtWidgets.QPushButton(glyph)
    button.setProperty("variant", "icon")
    button.setCursor(Qt.PointingHandCursor)
    return button


def modernize_table(
    table: QtWidgets.QTableWidget,
    row_numbers: bool = False,
    row_height: int = 34,
    fit_height: bool = False,
) -> None:
    """
    Airy table look: no grid, taller rows, row numbers only when they mean something.

    fit_height=True makes the table always as tall as its rows (no inner vertical scroll bar): use it for tables that
    live in a scrolling page, see fit_table_height().
    """
    table.setShowGrid(False)
    # table.setVerticalScrollMode(QtWidgets.QAbstractItemView.ScrollPerPixel)
    table.setHorizontalScrollMode(QtWidgets.QAbstractItemView.ScrollPerPixel)
    table.verticalHeader().setDefaultSectionSize(row_height)
    table.verticalHeader().setVisible(
        row_numbers
    )  # similarity tables keep it: it holds the case names
    table.horizontalHeader().setHighlightSections(False)
    if fit_height:
        fit_table_height(table)


# =========================================================================================
# CONTENT-SIZED WIDGETS AND RESIZABLE PANES
# =========================================================================================
# Why this exists (Qt sizing rules, short version):
#   * A layout never makes a widget scroll: it squeezes children down to their *minimum* size and no further.
#   * A QScrollArea (widgetResizable=True) sizes its page to max(viewport, page minimum size): the page only grows
#     (and the scroll bar only appears) when the sum of the children's MINIMUM heights exceeds the viewport.
#   * Tables / lists have a tiny minimum height and their own scroll bars, so they are squeezed first.
# => To make a widget "take the room its content needs", give it a minimum height equal to its content.
#    fit_table_height() does it for tables and keeps it up to date; ResizableStack lets the user resize the other
#    areas without squeezing their neighbours (the page scrolls instead).
# =========================================================================================
class _FitHeight(QtCore.QObject):
    """Keeps a table exactly as tall as its content, so the page's scroll area scrolls instead of the table."""

    def __init__(self, table: QtWidgets.QTableView, max_height: int | None = None):
        super().__init__(table)  # child of the table: same lifetime
        self.table, self.max_height, self._pending = table, max_height, False
        table.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        table.setSizePolicy(
            QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed
        )
        model = table.model()
        for signal in (
            model.rowsInserted,
            model.rowsRemoved,
            model.columnsInserted,
            model.columnsRemoved,
            model.modelReset,
            model.layoutChanged,
        ):
            signal.connect(self.schedule)
        table.verticalHeader().sectionResized.connect(
            self.schedule
        )  # row heights changed
        table.horizontalHeader().sectionResized.connect(
            self.schedule
        )  # column widths decide the horizontal scroll bar
        table.installEventFilter(
            self
        )  # the table width decides whether a horizontal scroll bar is needed
        self.schedule()

    def schedule(self, *_args) -> None:
        """Recompute once, after the current burst of changes (hundreds of setItem calls = one recomputation)."""
        if not self._pending:
            self._pending = True
            QtCore.QTimer.singleShot(0, self.apply)

    def eventFilter(self, obj, event) -> bool:
        if event.type() in (QtCore.QEvent.Resize, QtCore.QEvent.Show):
            self.schedule()
        return False

    def apply(self) -> None:
        self._pending = False
        table = self.table
        header = table.horizontalHeader()
        height = 0 if header.isHidden() else header.sizeHint().height()
        height += table.verticalHeader().length()  # sum of all row heights
        height += 2 * table.frameWidth() + 2
        if (
            table.horizontalScrollBarPolicy() != Qt.ScrollBarAlwaysOff
            and header.length() > table.viewport().width()
        ):
            height += table.horizontalScrollBar().sizeHint().height()
        if table.model().rowCount() == 0:
            height += 40  # a little room so that an empty table does not look broken
        if self.max_height is not None:
            height = min(height, self.max_height)
        if table.minimumHeight() != height or table.maximumHeight() != height:
            table.setFixedHeight(
                height
            )  # min = max = content: neither squeezed nor stretched by any layout


def fit_table_height(
    table: QtWidgets.QTableView, max_height: int | None = None
) -> None:
    """
    Make ``table`` always as tall as its rows (its own vertical scroll bar is switched off).

    Installed once, then automatic: rows added / removed, row heights, column widths and width changes all update the
    height. ``max_height`` (pixels) optionally caps it: beyond that the table scrolls internally again.
    """
    controller = table.findChild(_FitHeight)
    if controller is None:
        _FitHeight(table, max_height)
    else:
        controller.max_height = max_height
        controller.schedule()


class ResizeGrip(QtWidgets.QWidget):
    """
    Handle under a pane. Dragging it resizes THAT pane only: the panes below simply move down (the page scrolls),
    unlike a QSplitter where growing one area shrinks its neighbour. Double-click restores the initial height.
    """

    HEIGHT = 12  # STYLE: height of the handle in pixels

    def __init__(
        self,
        pane: QtWidgets.QWidget,
        initial_height: int,
        minimum_height: int = 80,
        parent=None,
    ):
        super().__init__(parent)
        self.pane, self.initial_height, self.minimum_height = (
            pane,
            initial_height,
            minimum_height,
        )
        self._start: tuple[float, int] | None = None
        self._hover = False
        self.setFixedHeight(self.HEIGHT)
        self.setCursor(Qt.SizeVerCursor)
        self.setToolTip(
            "Drag to resize this area (the content below moves down). Double-click: default height."
        )
        self.set_height(initial_height)

    def set_height(self, height: int) -> None:
        # never below the pane's own minimum, otherwise its content would overlap
        self.pane.setFixedHeight(
            max(int(height), self.minimum_height, self.pane.minimumSizeHint().height())
        )

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self._start = (event.globalPosition().y(), self.pane.height())
            self.update()

    def mouseMoveEvent(self, event) -> None:
        if self._start is not None:
            start_y, start_height = self._start
            self.set_height(round(start_height + event.globalPosition().y() - start_y))

    def mouseReleaseEvent(self, _event) -> None:
        self._start = None
        self.update()

    def mouseDoubleClickEvent(self, _event) -> None:
        self.set_height(self.initial_height)

    def enterEvent(self, _event) -> None:
        self._hover = True
        self.update()

    def leaveEvent(self, _event) -> None:
        self._hover = False
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        active = self._hover or self._start is not None
        centre = QtCore.QPointF(self.width() / 2, self.height() / 2)
        painter.setPen(
            QtGui.QPen(QtGui.QColor(THEME["border"]), 1)
        )  # hairline either side of the dots
        painter.drawLine(
            QtCore.QPointF(0, centre.y()), QtCore.QPointF(centre.x() - 20, centre.y())
        )
        painter.drawLine(
            QtCore.QPointF(centre.x() + 20, centre.y()),
            QtCore.QPointF(self.width(), centre.y()),
        )
        painter.setPen(Qt.NoPen)
        painter.setBrush(
            QtGui.QColor(THEME["accent"] if active else THEME["scroll_hover"])
        )
        for offset in (-9, 0, 9):
            painter.drawEllipse(QtCore.QPointF(centre.x() + offset, centre.y()), 2, 2)


class ResizableStack(QtWidgets.QWidget):
    """
    Vertical stack of panes for a page that lives in a scroll area.

    * ``addPane(widget)``              natural height: as tall as its content needs, never squeezed.
    * ``addPane(widget, height=380)``  starts at 380 px and gets a handle: the user drags it to make the pane taller or
                                       shorter. Panes below move; the page's scroll bar absorbs the difference.

    Example:
        stack = ResizableStack()
        stack.addPane(selection_box, height=420)
        stack.addPane(results_box)
        page_layout.addWidget(stack, 1)
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._layout = QtWidgets.QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(8)  # STYLE: gap between panes
        self._layout.addStretch(
            1
        )  # absorbs spare viewport height, so that panes keep their own height

    def addPane(
        self,
        widget: QtWidgets.QWidget,
        height: int | None = None,
        minimum_height: int = 80,
    ) -> QtWidgets.QWidget:
        position = self._layout.count() - 1  # before the trailing stretch
        self._layout.insertWidget(position, widget)
        if height is None:
            policy = widget.sizePolicy()
            # Minimum: never smaller than its content (sizeHint); spare height goes to the stretch at the bottom
            policy.setVerticalPolicy(QtWidgets.QSizePolicy.Minimum)
            widget.setSizePolicy(policy)
        else:
            self._layout.insertWidget(
                position + 1, ResizeGrip(widget, height, minimum_height)
            )
        return widget


class SideNavigation(QtWidgets.QWidget):
    """
    Application shell: a sidebar with the navigation on the left, the selected page (with its title) on the right.

    Drop-in replacement for the part of QTabWidget used by the main window: addTab(), setCurrentIndex(),
    currentIndex(), count() and the currentChanged signal.

    Example:
        nav = SideNavigation(logo_path="Logo.PNG")
        nav.addTab(page, "Assimilation", "🧪", "GLLSM adjustment of nuclear data", section="Analysis")
    """

    currentChanged = QtCore.Signal(int)

    def __init__(self, logo_path: str | None = None, parent=None):
        super().__init__(parent)
        outer = QtWidgets.QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # ---- sidebar: brand + navigation buttons
        sidebar = QtWidgets.QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(240)  # STYLE: sidebar width in pixels
        side = QtWidgets.QVBoxLayout(sidebar)
        side.setContentsMargins(7, 10, 7, 7)
        side.setSpacing(2)

        brand = QtWidgets.QHBoxLayout()
        brand.setContentsMargins(6, 0, 6, 10)
        brand.setSpacing(10)
        pixmap = QPixmap(logo_path) if logo_path else QPixmap()
        if not pixmap.isNull():
            ratio = self.devicePixelRatioF()
            size = round(38 * ratio)
            scaled = pixmap.scaled(
                size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
            scaled.setDevicePixelRatio(ratio)
            logo = QtWidgets.QLabel()
            logo.setPixmap(scaled)
            logo.setFixedSize(38, 38)
            brand.addWidget(logo)
        texts = QtWidgets.QVBoxLayout()
        texts.setSpacing(0)
        title = QtWidgets.QLabel("CALINS")
        title.setObjectName("brandTitle")
        subtitle = QtWidgets.QLabel("Sensitivity · Uncertainty · Assimilation")
        subtitle.setObjectName("brandSubtitle")
        subtitle.setWordWrap(True)
        texts.addWidget(title)
        texts.addWidget(subtitle)
        brand.addLayout(texts, 1)
        side.addLayout(brand)

        self._nav = QtWidgets.QVBoxLayout()
        self._nav.setSpacing(3)
        side.addLayout(self._nav)
        side.addStretch(1)
        hint = QtWidgets.QLabel(
            "Tip: Ctrl+C copies selected table cells\n(Ctrl+Shift+C with headers)"
        )
        hint.setObjectName("brandSubtitle")
        hint.setWordWrap(True)
        hint.setContentsMargins(6, 0, 0, 0)
        side.addWidget(hint)

        # ---- content: page title + stacked pages
        content = QtWidgets.QFrame()
        content.setObjectName("content")
        body = QtWidgets.QVBoxLayout(content)
        body.setContentsMargins(
            7, 5, 7, 6
        )  # STYLE: page margins (left, top, right, bottom)
        body.setSpacing(7)
        header = QtWidgets.QVBoxLayout()
        header.setSpacing(2)
        self._title = QtWidgets.QLabel()
        self._title.setObjectName("pageTitle")
        self._subtitle = QtWidgets.QLabel()
        self._subtitle.setObjectName("pageSubtitle")
        self._subtitle.setWordWrap(True)
        header.addWidget(self._title)
        header.addWidget(self._subtitle)
        self._stack = QtWidgets.QStackedWidget()
        body.addLayout(header)
        body.addWidget(self._stack, 1)

        outer.addWidget(sidebar)
        outer.addWidget(content, 1)

        self._group = QtWidgets.QButtonGroup(
            self
        )  # exclusive: exactly one page button is checked
        self._titles: list[tuple[str, str]] = []
        self._last_section: str | None = None

    def addTab(
        self,
        widget: QtWidgets.QWidget,
        text: str,
        icon: QIcon,
        subtitle: str = "",
        section: str | None = None,
    ) -> int:
        """Add a page. ``section`` starts a new heading in the sidebar when it differs from the previous page's."""
        if section is not None and section != self._last_section:
            heading = QtWidgets.QLabel(section.upper())
            heading.setObjectName("navSection")
            self._nav.addWidget(heading)
            self._last_section = section
        index = self._stack.count()
        if icon:
            button = QtWidgets.QPushButton(icon, text)
        else:
            button = QtWidgets.QPushButton(text)

        button.setObjectName("navButton")
        button.setCheckable(True)
        button.setCursor(Qt.PointingHandCursor)
        button.setFocusPolicy(Qt.NoFocus)
        button.clicked.connect(lambda _checked=False, i=index: self.setCurrentIndex(i))
        self._group.addButton(button, index)
        self._nav.addWidget(button)
        if widget.layout() is not None:
            widget.layout().setContentsMargins(
                0, 0, 0, 0
            )  # the shell provides the page margins
        self._stack.addWidget(widget)
        self._titles.append((text, subtitle))
        if index == 0:
            self.setCurrentIndex(0)
        return index

    def setCurrentIndex(self, index: int) -> None:
        if not 0 <= index < self._stack.count():
            return
        changed = index != self._stack.currentIndex()
        self._stack.setCurrentIndex(index)
        self._group.button(index).setChecked(True)
        title, subtitle = self._titles[index]
        self._title.setText(title)
        self._subtitle.setText(subtitle)
        self._subtitle.setVisible(bool(subtitle))
        if changed:
            self.currentChanged.emit(index)

    def currentIndex(self) -> int:
        return self._stack.currentIndex()

    def widget(self, index: int) -> QtWidgets.QWidget:
        return self._stack.widget(index)

    def count(self) -> int:
        return self._stack.count()


class CheckableListWidget(QtWidgets.QListWidget):
    """
    QListWidget subclass with enhanced multi-select support.

    Supports the following selection modes:
      - Single click: toggles the item's check state
      - Shift+click: selects all items from last selected to current (range select)
      - Ctrl+click: toggles the current item while preserving other selections

    Used internally by CheckableList.

    Attributes:
        last_selected_row: Tracks the last clicked row for range selection.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        # Tracks the last clicked row for Shift+click range selection
        self.last_selected_row = -1

    def mousePressEvent(self, event):
        """Handle mouse clicks for advanced selection (Shift, Ctrl modifiers)."""
        if event.button() != Qt.LeftButton:
            super().mousePressEvent(event)
            return

        item = self.itemAt(event.pos())
        if not item:
            super().mousePressEvent(event)
            return

        row = self.row(item)
        modifiers = event.modifiers()

        if modifiers == Qt.ShiftModifier:
            # Shift+click: Select range from last selected to current
            if self.last_selected_row >= 0:
                start = min(self.last_selected_row, row)
                end = max(self.last_selected_row, row)
                for r in range(start, end + 1):
                    if not self.item(r).isHidden():
                        self.item(r).setCheckState(Qt.Checked)
            else:
                item.setCheckState(Qt.Checked)
            self.last_selected_row = row
        elif modifiers == Qt.ControlModifier:
            # Ctrl+click: Toggle current item (preserve other selections)
            new_state = Qt.Unchecked if item.checkState() == Qt.Checked else Qt.Checked
            item.setCheckState(new_state)
            self.last_selected_row = row
        else:
            # Normal click: Single toggle
            new_state = Qt.Unchecked if item.checkState() == Qt.Checked else Qt.Checked
            item.setCheckState(new_state)
            self.last_selected_row = row


# _______________________
class DataListViewer(QtWidgets.QDialog):
    """Dialog to view and explore isotope/reaction lists from cases or covariances."""

    def __init__(self, title: str, iso_list: list, reac_list: list, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(600, 400)

        layout = QtWidgets.QVBoxLayout(self)
        tabs = QtWidgets.QTabWidget()

        # Isotopes tab
        iso_widget = QtWidgets.QWidget()
        iso_layout = QtWidgets.QVBoxLayout(iso_widget)
        try:
            from calins.src import methods

            isotope_name = methods.convert_iso_id_to_string
        except ImportError:
            isotope_name = str

        iso_table = QtWidgets.QTableWidget(len(iso_list), 2)
        modernize_table(iso_table)
        iso_table.setHorizontalHeaderLabels(["Isotope name", "ISO ID"])
        iso_table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        iso_table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectItems)
        iso_table.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        iso_table.setAlternatingRowColors(True)

        for row, iso_id in enumerate(sorted(iso_list)):
            name_item = QtWidgets.QTableWidgetItem(isotope_name(iso_id))
            id_item = QtWidgets.QTableWidgetItem(str(iso_id))
            iso_table.setItem(row, 0, name_item)
            iso_table.setItem(row, 1, id_item)

        iso_table.resizeColumnsToContents()
        iso_layout.addWidget(iso_table)
        tabs.addTab(iso_widget, f"Isotopes ({len(iso_list)})")

        # Reactions tab
        reac_widget = QtWidgets.QWidget()
        reac_layout = QtWidgets.QVBoxLayout(reac_widget)
        try:
            from calins.src import methods

            reaction_name = lambda reaction: methods.reac_trad.get(
                str(reaction), f"MT {reaction}"
            )
        except ImportError:
            reaction_name = lambda reaction: f"MT {reaction}"

        reac_table = QtWidgets.QTableWidget(len(reac_list), 2)
        modernize_table(reac_table)
        reac_table.setHorizontalHeaderLabels(["Reaction name", "MT ID"])
        reac_table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        reac_table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectItems)
        reac_table.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        reac_table.setAlternatingRowColors(True)

        for row, mt_id in enumerate(sorted(reac_list)):
            name_item = QtWidgets.QTableWidgetItem(reaction_name(mt_id))
            id_item = QtWidgets.QTableWidgetItem(str(mt_id))
            reac_table.setItem(row, 0, name_item)
            reac_table.setItem(row, 1, id_item)

        reac_table.resizeColumnsToContents()
        reac_layout.addWidget(reac_table)
        tabs.addTab(reac_widget, f"Reactions ({len(reac_list)})")

        layout.addWidget(tabs)

        # Close button
        close_btn = QtWidgets.QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn)


# _______________________
class NuclearDataSelector(QtWidgets.QWidget):
    """
    Build CALINS filter arguments: ``iso_list``, ``reac_list``, ``iso_reac_list``, and optional exclusions.

    This widget provides tabbed interfaces for filtering nuclear data:
      1. Isotopes (iso_list): Select which isotopes to include
      2. Reaction channels (reac_list): Select which reactions (MT) to include
      3. Explicit pairs (iso_reac_list): Select specific (isotope, reaction) pairs
      4. (Optional) Exclude isotopes and reactions

    Multiple selection modes can be active at once; CALINS applies their intersection.
    No selection means all available data is used.

    Attributes:
        isotopes: CheckableList for filtering by isotope ID.
        reactions: CheckableList for filtering by reaction (MT) ID.
        pairs: CheckableList for selecting explicit (iso, reac) pairs.
        exclude_isotopes: Optional CheckableList for exclusion by isotope.
        exclude_reactions: Optional CheckableList for exclusion by reaction.

    Example:
        selector = NuclearDataSelector(exclusions=True)
        selector.set_pairs([(922350, 2), (922350, 16), (922380, 2)])  # U-235 and U-238 reactions
        filters = selector.filters()  # Returns dict with checked iso_list, reac_list, etc.
    """

    def __init__(self, parent=None, exclusions: bool = False):
        super().__init__(parent)
        layout = QtWidgets.QVBoxLayout(self)

        # Instruction label
        note = QtWidgets.QLabel(
            "Choose isotopes, reaction channels, explicit isotope–reaction pairs, or combine filters. With no checked item, all available nuclear data are used."
        )
        note.setWordWrap(True)
        layout.addWidget(note)

        # Tabs for different filter modes
        tabs = QtWidgets.QTabWidget()
        self.isotopes = CheckableList("Filter isotopes…")
        self.reactions = CheckableList("Filter reactions…")
        self.pairs = CheckableList("Search isotope, reaction name, ISO or MT…")
        tabs.addTab(self.isotopes, "Isotopes")
        tabs.addTab(self.reactions, "Reaction channels")
        tabs.addTab(self.pairs, "Explicit pairs")

        # Optional exclusion tabs (used by uncertainty, similarity, assimilation)
        self.exclude_isotopes = self.exclude_reactions = None
        if exclusions:
            self.exclude_isotopes = CheckableList("Filter isotopes…")
            self.exclude_reactions = CheckableList("Filter reactions…")
            tabs.addTab(self.exclude_isotopes, "Exclude isotopes")
            tabs.addTab(self.exclude_reactions, "Exclude reactions")

        layout.addWidget(tabs)

    def set_pairs(self, pairs: list[tuple[int, int]]) -> None:
        """
        Populate the selector tabs with available (isotope, reaction) pairs.

        Args:
            pairs: List of (iso_id, mt_id) tuples from a CALINS Case or other source.
        """
        try:
            from calins.src import methods

            isotope_name = methods.convert_iso_id_to_string
            reaction_name = lambda reaction: methods.reac_trad.get(
                str(reaction), f"MT {reaction}"
            )
        except ImportError:
            isotope_name = str
            reaction_name = lambda reaction: f"MT {reaction}"

        # Extract unique isotopes and reactions from pairs
        unique_pairs = sorted(set(pairs))
        isotope_values = [
            (f"{isotope_name(iso)}  [ISO {iso}]", iso)
            for iso in sorted({iso for iso, _ in unique_pairs})
        ]
        reaction_values = [
            (f"{reaction_name(reaction)}  [MT {reaction}]", reaction)
            for reaction in sorted({reaction for _, reaction in unique_pairs})
        ]
        pair_values = [
            (
                f"{isotope_name(iso)} — {reaction_name(reaction)}  [ISO {iso}, MT {reaction}]",
                (iso, reaction),
            )
            for iso, reaction in unique_pairs
        ]

        # Update each tab, preserving user's current selections
        lists = [
            (self.isotopes, isotope_values),
            (self.reactions, reaction_values),
            (self.pairs, pair_values),
        ]
        if self.exclude_isotopes is not None:
            lists += [
                (self.exclude_isotopes, isotope_values),
                (self.exclude_reactions, reaction_values),
            ]
        for widget, values in lists:
            widget.set_items(values, set(widget.checked_values()))

    def filters(self) -> dict[str, list]:
        """
        Get the active filters as a dictionary of CALINS filter arguments.

        Returns:
            Dict with keys like 'iso_list', 'reac_list', 'iso_reac_list', 'exclude_iso', 'exclude_reac'
            only for tabs that have checked items. Empty dict if no selections.
        """
        filters: dict[str, list] = {}
        for key, widget in (
            ("iso_list", self.isotopes),
            ("reac_list", self.reactions),
            ("iso_reac_list", self.pairs),
            ("exclude_iso", self.exclude_isotopes),
            ("exclude_reac", self.exclude_reactions),
        ):
            if widget is not None and (values := widget.checked_values()):
                filters[key] = values
        return filters


# =========================================================================================
# DIALOG CLASSES FOR OPTIONS AND CONFIGURATION
# =========================================================================================
# Dialogs that allow users to configure and customize CALINS operations before execution.
# =========================================================================================

COPY_ROLE = (
    QtCore.Qt.UserRole + 100
)  # full-precision text used by Ctrl+C instead of the (shortened) displayed text


class TableDialog(QtWidgets.QDialog):
    """
    Generic read-only dialog for displaying tabular data from plain rows (no DataFrame needed).

    Non-editable table with column headers and an "Export CSV" button. Cells may hold numbers, text or
    1D numpy arrays (shown on one line, copied/exported at full precision).

    Example:
        TableDialog("Delta mu", ["ISO", "REAC", "DELTA_MU"], [[92235, 18, np.array([0.1, 0.2])]], parent).exec()
    """

    def __init__(
        self,
        title: str,
        headers: list[str],
        rows: list[list],
        parent=None,
        export_name: str = "table.csv",
    ):
        super().__init__(parent)
        self.setWindowTitle(title)
        # STYLE: Dialog window size in pixels (width x height)
        self.resize(1100, 650)
        self.headers, self.rows, self.export_name = headers, rows, export_name

        layout = QtWidgets.QVBoxLayout(self)
        table = QtWidgets.QTableWidget(len(rows), len(headers))
        modernize_table(table)
        table.setHorizontalHeaderLabels([str(header) for header in headers])
        for row, values in enumerate(rows):
            for column, value in enumerate(values):
                table.setItem(row, column, QtWidgets.QTableWidgetItem(str(value)))

        # Style table: no editing, alternating rows, stretch last column
        table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        table.setAlternatingRowColors(True)
        table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(table)

        export = QtWidgets.QPushButton("Export CSV…")
        export.clicked.connect(self.export_csv)
        layout.addWidget(export, alignment=QtCore.Qt.AlignRight)

    def export_csv(self) -> None:
        """Save the table to a CSV file (1D arrays are written as "[a, b, c]")."""
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Export table", self.export_name, "CSV files (*.csv)"
        )
        if not path:
            return
        import csv

        def cell(value: object) -> object:
            array = (
                np.asarray(value)
                if isinstance(value, (np.ndarray, list, tuple))
                else None
            )
            if array is not None and array.ndim == 1 and array.dtype.kind in "fiu":
                return "[" + ", ".join(repr(float(x)) for x in array) + "]"
            return value

        with open(path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(self.headers)
            # writer.writerows([cell(value) for value in row] for row in self.rows)
            writer.writerows(self.rows)


class DataFrameDialog(TableDialog):
    """
    Read-only dialog displaying a pandas DataFrame (decomposition, sensitivities...), same look as TableDialog.

    Example:
        df = pd.DataFrame({"Reaction": ["n,2n", "n,α"], "Value": [0.5, 0.2]})
        DataFrameDialog("Decomposition", df).exec()
    """

    def __init__(self, title: str, dataframe, parent=None):
        super().__init__(
            title,
            [str(column) for column in dataframe.columns],
            [list(row) for row in dataframe.itertuples(index=False)],
            parent,
        )
        self.dataframe = dataframe

    def export_csv(self) -> None:
        """Save the DataFrame to a CSV file."""
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Export decomposition", "decomposition.csv", "CSV files (*.csv)"
        )
        if path:
            self.dataframe.to_csv(path, index=False)


# _______________________
class SdfImportDialog(QtWidgets.QDialog):
    """
    Dialog for configuring SDF file import options.

    Allows users to set all CALINS ``Case()`` keyword arguments:
      - occurrences_rule: How repeated iso-reac pairs are handled (sum, first, last)
      - mcnp: Whether the SDF was written by MCNP
      - std: Whether to parse sensitivity standard deviations
      - filter_min_ratio_sensi_abs: Minimum sensitivity ratio for filtering
      - Optional sigma overrides for computed and experimental responses

    These settings are remembered in the project and restored when reopening.

    Example:
        dialog = SdfImportDialog(5)  # 5 files to import
        if dialog.exec():
            options = dialog.get_options()  # Returns dict of options
            backend.add_sdf(filepath, **options)
    """

    def __init__(self, count: int, parent=None):
        """Initialize with count of SDF files to be imported."""
        super().__init__(parent)
        self.setWindowTitle(f"Import {count} SDF file(s)")
        layout = QtWidgets.QVBoxLayout(self)
        form = QtWidgets.QFormLayout()

        # Repeated pairs handling
        self.occurrences_rule = QtWidgets.QComboBox()
        self.occurrences_rule.addItems(["sum", "first", "last"])
        self.occurrences_rule.setToolTip(
            "How an isotope-reaction pair repeated in one SDF file is handled."
        )
        form.addRow("Repeated ISO–MT (occurrences_rule):", self.occurrences_rule)

        # MCNP format and sensitivity parsing
        self.mcnp = QtWidgets.QCheckBox("SDF written by MCNP (mcnp=True)")
        self.std = QtWidgets.QCheckBox(
            "Parse sensitivity standard deviations (std=True)"
        )
        form.addRow("", self.mcnp)
        form.addRow("", self.std)

        # Minimum sensitivity ratio filter
        self.min_ratio = double_spinbox(0, 1, 6)
        self.min_ratio.setSingleStep(0.001)
        self.min_ratio.setToolTip(
            "Drop ISO–MT pairs whose |integral sensitivity| is below this fraction of the sum of all |integral sensitivities|."
        )
        form.addRow(
            "Min. sensitivity ratio (filter_min_ratio_sensi_abs):", self.min_ratio
        )
        layout.addLayout(form)
        layout.addWidget(
            QtWidgets.QLabel(
                "Response overrides apply to every selected file. Unchecked: values are read from the SDF."
            )
        )
        self.calc_group, self.resp_calc, self.sigma_resp_calc = self._response_group(
            "Override calculated response (resp_calc, sigma_resp_calc)"
        )
        self.expe_group, self.resp_expe, self.sigma_resp_expe = self._response_group(
            "Override experimental response (resp_expe, sigma_resp_expe)"
        )
        layout.addWidget(self.calc_group)
        layout.addWidget(self.expe_group)
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    @staticmethod
    def _response_group(title: str):
        group = QtWidgets.QGroupBox(title)
        group.setCheckable(True)
        group.setChecked(False)
        form = QtWidgets.QFormLayout(group)
        value, sigma = double_spinbox(-1e6, 1e6, 10), double_spinbox(0, 1e6, 10)
        form.addRow("Response:", value)
        form.addRow("Uncertainty:", sigma)
        return group, value, sigma

    def get_options(self) -> dict[str, object]:
        options: dict[str, object] = {
            "occurrences_rule": self.occurrences_rule.currentText(),
            "mcnp": self.mcnp.isChecked(),
            "std": self.std.isChecked(),
            "filter_min_ratio_sensi_abs": self.min_ratio.value(),
        }
        if self.calc_group.isChecked():
            options.update(
                resp_calc=self.resp_calc.value(),
                sigma_resp_calc=self.sigma_resp_calc.value(),
            )
        if self.expe_group.isChecked():
            options.update(
                resp_expe=self.resp_expe.value(),
                sigma_resp_expe=self.sigma_resp_expe.value(),
            )
        return options


# _______________________
class PlotOptionsDialog(QtWidgets.QDialog):
    """Options of the static plot methods (``plot_profiles`` / ``plot_integrals`` and the delta_mu variants).

    ``get_options()`` returns the plot kind (``"profiles"`` or ``"integrals"``) and the keyword arguments to pass to the CALINS method.
    """

    def __init__(
        self,
        title: str,
        pairs: list[tuple[int, int]],
        units: bool = True,
        lethargy: bool = False,
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(780, 780)
        self.pairs = sorted(set(pairs))
        self.units, self.lethargy = units, lethargy
        self.styles: dict[tuple[int, int], list] = {}  # pair -> [color or None, dashed]
        layout = QtWidgets.QVBoxLayout(self)

        self.tabs = QtWidgets.QTabWidget()
        self.selector = NuclearDataSelector()
        self.selector.set_pairs(self.pairs)
        self.tabs.addTab(self.selector, "Nuclear data")
        style_page = QtWidgets.QWidget()
        style_layout = QtWidgets.QVBoxLayout(style_page)
        note = QtWidgets.QLabel(
            "One row per plotted trace (the ones selected in 'Nuclear data'). Auto = default Plotly color."
        )
        note.setWordWrap(True)
        self.style_table = QtWidgets.QTableWidget(0, 3)
        self.style_table.setHorizontalHeaderLabels(["Trace", "Color", "Dashed"])
        self.style_table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.style_table.setSelectionMode(QtWidgets.QAbstractItemView.NoSelection)
        self.style_table.horizontalHeader().setStretchLastSection(True)
        reset = QtWidgets.QPushButton("Reset styles")
        reset.clicked.connect(self._reset_styles)
        style_layout.addWidget(note)
        style_layout.addWidget(self.style_table)
        style_layout.addWidget(reset, alignment=QtCore.Qt.AlignRight)
        self.tabs.addTab(style_page, "Trace styles")
        self.tabs.currentChanged.connect(
            lambda index: self._rebuild_styles() if index == 1 else None
        )
        layout.addWidget(self.tabs, 1)

        self.form = QtWidgets.QFormLayout()
        self.kind = QtWidgets.QComboBox()
        self.kind.addItem("Energy profiles", "profiles")
        self.kind.addItem("Group-wise integrals (top contributors)", "integrals")
        self.form.addRow("Plot type:", self.kind)
        self.plotting_unit = QtWidgets.QComboBox()
        self.plotting_unit.addItems(["relative", "pcm"])
        self.form.addRow("Plotting unit:", self.plotting_unit)
        self.per_lethargy = QtWidgets.QCheckBox("Per unit lethargy (per_unit_lethargy)")
        self.per_lethargy.setChecked(True)
        self.form.addRow("", self.per_lethargy)
        self.top_n = QtWidgets.QSpinBox()
        self.top_n.setRange(0, 1000)
        self.top_n.setValue(20)
        self.top_n.setSpecialValueText("All")
        self.top_n.setToolTip(
            "nb_top_iso_reac: only used when no explicit selection is made in 'Nuclear data'."
        )
        self.form.addRow("Top contributors (nb_top_iso_reac):", self.top_n)
        self.format_combo = QtWidgets.QComboBox()
        self.format_combo.addItems(["png", "jpg", "jpeg"])  # "pdf",
        self.form.addRow("Format:", self.format_combo)
        self.title_edits = {}
        for key, label in (
            ("title", "Title:"),
            ("yaxis_title", "Y-axis title:"),
            ("xaxis_title", "X-axis title:"),
        ):
            edit = QtWidgets.QLineEdit()
            edit.setPlaceholderText("(auto-generated if empty)")
            self.title_edits[key] = edit
            self.form.addRow(label, edit)
        size = QtWidgets.QHBoxLayout()
        self.width, self.height = QtWidgets.QSpinBox(), QtWidgets.QSpinBox()
        for spin, maximum, value, name in (
            (self.width, 4000, 1100, "Width:"),
            (self.height, 3000, 600, "Height:"),
        ):
            spin.setRange(200, maximum)
            spin.setValue(value)
            size.addWidget(QtWidgets.QLabel(name))
            size.addWidget(spin)
        self.form.addRow("Dimensions (px):", size)
        layout.addLayout(self.form)

        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        buttons.button(QtWidgets.QDialogButtonBox.Ok).setText("Generate plot")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self.kind.currentIndexChanged.connect(self._kind_changed)
        self._kind_changed()

    def _kind_changed(self) -> None:
        profiles = self.kind.currentData() == "profiles"
        self.form.setRowVisible(self.plotting_unit, self.units)
        self.form.setRowVisible(self.per_lethargy, profiles and self.lethargy)
        self.form.setRowVisible(self.top_n, not profiles)
        self.tabs.setTabVisible(1, profiles)

    def _selected_pairs(self) -> list[tuple[int, int]]:
        filters = self.selector.filters()
        if not filters:
            return []
        return [
            pair
            for pair in self.pairs
            if pair[0] in filters.get("iso_list", [pair[0]])
            and pair[1] in filters.get("reac_list", [pair[1]])
            and pair in filters.get("iso_reac_list", [pair])
        ]

    def _style(self, pair: tuple[int, int]) -> list:
        return self.styles.setdefault(pair, [None, False])

    def _set_dashed(self, pair: tuple[int, int], value: bool) -> None:
        self._style(pair)[1] = value

    def _pick_color(self, pair: tuple[int, int], button: QtWidgets.QPushButton) -> None:
        color = QtWidgets.QColorDialog.getColor(
            QtGui.QColor(self._style(pair)[0] or "white"), self, "Trace color"
        )
        if color.isValid():
            self._style(pair)[0] = color.name()
            self._paint(button, color.name())

    @staticmethod
    def _paint(button: QtWidgets.QPushButton, color: str | None) -> None:
        button.setText(color or "Auto")
        if color:
            text = "white" if QtGui.QColor(color).lightness() < 128 else "black"
            button.setStyleSheet(f"background-color: {color}; color: {text};")
        else:
            button.setStyleSheet("")

    def _rebuild_styles(self) -> None:
        pairs = self._selected_pairs()
        self.style_table.setRowCount(len(pairs))
        for row, pair in enumerate(pairs):
            color, dashed = self._style(pair)
            self.style_table.setItem(
                row, 0, QtWidgets.QTableWidgetItem(pair_label(*pair))
            )
            button = QtWidgets.QPushButton()
            self._paint(button, color)
            button.clicked.connect(
                lambda _=False, p=pair, b=button: self._pick_color(p, b)
            )
            self.style_table.setCellWidget(row, 1, button)
            check = QtWidgets.QCheckBox()
            check.setChecked(dashed)
            check.toggled.connect(lambda value, p=pair: self._set_dashed(p, value))
            self.style_table.setCellWidget(row, 2, check)
        self.style_table.resizeColumnsToContents()

    def _reset_styles(self) -> None:
        self.styles.clear()
        self._rebuild_styles()

    def accept(self) -> None:
        if self.kind.currentData() == "profiles" and not self.selector.filters():
            QtWidgets.QMessageBox.warning(
                self,
                "Energy profiles",
                "Select at least one isotope, reaction or pair in 'Nuclear data' to plot profiles.",
            )
            return
        super().accept()

    def get_options(self) -> tuple[str, dict[str, object]]:
        kind = self.kind.currentData()
        options: dict[str, object] = {
            "format": self.format_combo.currentText(),
            "width": self.width.value(),
            "height": self.height.value(),
        }
        if self.units:
            options["plotting_unit"] = self.plotting_unit.currentText()
        options.update(
            {
                key: edit.text().strip()
                for key, edit in self.title_edits.items()
                if edit.text().strip()
            }
        )
        if kind == "profiles":
            if self.lethargy:
                options["per_unit_lethargy"] = self.per_lethargy.isChecked()
            pairs = self._selected_pairs()
            options["iso_reac_list"] = pairs
            colors, dashed = [self._style(pair)[0] for pair in pairs], [
                self._style(pair)[1] for pair in pairs
            ]
            if any(colors):
                options["traces_colors"] = colors
            if any(dashed):
                options["dashed_traces"] = dashed
        else:
            options.update(self.selector.filters())
            options["nb_top_iso_reac"] = self.top_n.value() or None
        return kind, options


# _______________________
class ExportHtmlOptionsDialog(QtWidgets.QDialog):
    """Dialog to configure export_to_html() options."""

    def __init__(self, title_text: str, parent=None, isotopes: list[int] | None = None):
        super().__init__(parent)
        self.setWindowTitle(title_text)
        self.resize(500, 480 if isotopes else 160)
        layout = QtWidgets.QVBoxLayout(self)
        form = QtWidgets.QFormLayout()
        self.plotting_unit = QtWidgets.QComboBox()
        self.plotting_unit.addItems(["pcm", "relative"])
        form.addRow("Plotting unit:", self.plotting_unit)
        layout.addLayout(form)
        self.isotopes = None
        if isotopes:
            box = QtWidgets.QGroupBox(
                "Isotopes to detail (isotopes_to_detail): variance-covariance interactive heatmaps"
            )
            box_layout = QtWidgets.QVBoxLayout(box)
            self.isotopes = CheckableList("Filter isotopes…")
            self.isotopes.set_items(
                [
                    (f"{cl_methods.convert_iso_id_to_string(iso)}  [ISO {iso}]", iso)
                    for iso in sorted(set(isotopes))
                ]
            )
            box_layout.addWidget(self.isotopes)
            layout.addWidget(box, 1)
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        buttons.button(QtWidgets.QDialogButtonBox.Ok).setText("Show")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def get_options(self) -> dict[str, object]:
        """Return export options."""
        options: dict[str, object] = {"plotting_unit": self.plotting_unit.currentText()}
        if self.isotopes is not None and (checked := self.isotopes.checked_values()):
            options["isotopes_to_detail"] = checked
        return options


# _______________________
class PlotSpecificOptionsDialog(QtWidgets.QDialog):
    """Dialog to select iso_reac pairs and configure plot_specific() options."""

    def __init__(self, covariance, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Select covariance blocks")
        self.resize(800, 600)
        self.covariance = covariance

        layout = QtWidgets.QVBoxLayout(self)

        # Pair selection
        pairs_group = QtWidgets.QGroupBox(
            "Select horizontal and vertical iso_reac pairs"
        )
        pairs_layout = QtWidgets.QFormLayout(pairs_group)

        pairs_list = sorted(list(covariance.iso_reac_list))
        pair_labels = self._format_pairs(pairs_list)

        self.horizontal_combo = QtWidgets.QComboBox()
        for label, pair in zip(pair_labels, pairs_list):
            self.horizontal_combo.addItem(label, pair)
        pairs_layout.addRow("Horizontal (X):", self.horizontal_combo)

        self.vertical_combo = QtWidgets.QComboBox()
        for label, pair in zip(pair_labels, pairs_list):
            self.vertical_combo.addItem(label, pair)
        if len(pairs_list) > 0:
            self.vertical_combo.setCurrentIndex(0)
        pairs_layout.addRow("Vertical (Y):", self.vertical_combo)

        layout.addWidget(pairs_group)

        # Options panel
        options_group = QtWidgets.QGroupBox("Plot options")
        options_layout = QtWidgets.QFormLayout(options_group)

        self.format_combo = QtWidgets.QComboBox()
        self.format_combo.addItems(["png", "jpg", "jpeg"])  # "pdf"
        self.format_combo.setCurrentText("png")
        options_layout.addRow("Format:", self.format_combo)

        self.dpi = QtWidgets.QSpinBox()
        self.dpi.setRange(50, 600)
        self.dpi.setValue(300)
        options_layout.addRow("DPI:", self.dpi)

        self.title = QtWidgets.QLineEdit()
        self.title.setPlaceholderText("(auto-generated if empty)")
        options_layout.addRow("Title:", self.title)

        layout.addWidget(options_group)

        # Buttons
        buttons = QtWidgets.QHBoxLayout()
        self.ok_button = primary_button("Generate plot")
        self.cancel_button = QtWidgets.QPushButton("Cancel")
        buttons.addWidget(self.ok_button)
        buttons.addWidget(self.cancel_button)
        layout.addLayout(buttons)

        self.ok_button.clicked.connect(self.accept)
        self.cancel_button.clicked.connect(self.reject)

    @staticmethod
    def _format_pairs(pairs_list: list) -> list[str]:
        """Format iso_reac pairs for display."""
        try:
            from calins.src import methods

            isotope_name = methods.convert_iso_id_to_string
            reaction_name = lambda reaction: methods.reac_trad.get(
                str(reaction), f"MT {reaction}"
            )
        except ImportError:
            isotope_name = str
            reaction_name = lambda reaction: f"MT {reaction}"

        return [
            f"{isotope_name(iso)} — {reaction_name(reaction)}  [ISO {iso}, MT {reaction}]"
            for iso, reaction in pairs_list
        ]

    def get_options(self) -> tuple[tuple[int, int], tuple[int, int], dict[str, object]]:
        """Return selected pairs and plot options."""
        h_pair = self.horizontal_combo.currentData()
        v_pair = self.vertical_combo.currentData()
        options = {
            "format": self.format_combo.currentText(),
            "dpi": self.dpi.value(),
        }
        if self.title.text():
            options["title"] = self.title.text()
        return h_pair, v_pair, options


# =========================================================================================
# MAIN APPLICATION WINDOW
# =========================================================================================
# The central orchestrator of the entire GUI application. Contains all tabs, manages
# the backend, handles user interactions, and coordinates dialog launches.
# =========================================================================================


class MainWindow(QtWidgets.QMainWindow):
    """
    Main application window for the CALINS GUI.

    This is the entry point for the entire GUI application. It creates and manages:

    STRUCTURE:
      1. Menu bar: File, View, Tools, Documentation
      2. Central widget: QTabWidget with multiple tabs
         - Cases: Browse loaded SDF cases, view details and plots
         - Similarity: Compare sensitivity profiles between cases
         - Uncertainty: Perform uncertainty analysis
         - Assimilation: Run data assimilation
         - Covariance: Manage covariance data
      3. Dockable output panel: Terminal output from CALINS operations

    BACKEND:
      - Connected to CalinsBackend instance for data management
      - Handles SDF/covariance file loading and CALINS operation execution
      - Project state saved to ~/.calins_gui_project.json on exit

    THREADING:
      - Long operations (imports, calculations) run on worker threads
      - run_with_loading(title, message, task) launches operations with status bar spinner
      - Output is captured and displayed in the terminal output dock

    KEY ATTRIBUTES:
      - backend: CalinsBackend instance managing data
      - output_dock: TerminalOutputDock for showing messages
      - [tab_name]_widget: Individual tab widgets (cases_widget, similarity_widget, etc.)
      - Various sub-tabs and controls defined in individual tab setup methods

    CONFIGURATION:
      - Window size: 1550×980 pixels (STYLE: modify in __init__)
      - Color scheme: THEME (theme.py) (at top of module)
      - Project file location: ~/.calins_gui_project.json

    Example of extending:
      To add a new analysis tab:
        1. Create a tab setup method: self._setup_your_tab()
        2. Add tab to QTabWidget in __init__
        3. Implement handlers (e.g., your_tab_handler)
        4. Save/load state in _load_project() and _save_project()
    """

    def __init__(self):
        """Initialize the main window and all UI components."""
        apply_theme()  # style, palette, font and style sheet for the whole application (idempotent, see theme.py)
        super().__init__()
        self.setWindowTitle(
            "CALINS — Nuclear Data Sensitivity, Uncertainty and Assimilation"
        )
        logo_path = os.path.join(os.path.dirname(__file__), "icons", "Logo.PNG")
        self.setWindowIcon(QIcon(logo_path))
        # STYLE: Main window size in pixels (width x height)
        self.resize(1550, 980)
        # Ctrl+C on any table copies the selected cells as tab-separated text (Ctrl+Shift+C: with headers)
        self._table_copy_filter = TableCopyFilter(self)
        QtWidgets.QApplication.instance().installEventFilter(self._table_copy_filter)
        self.backend = CalinsBackend()

        # Enable Plotly offline mode for all HTML exports
        cl_classes.OFFLINE_EXPORT = True

        self.similarity_results: dict[tuple[int, int], dict[str, object]] = {}
        self.similarity_tables: dict[str, QtWidgets.QTableWidget] = {}
        self.html_viewers: list[HtmlViewer] = []
        self.png_viewers: list[PngViewer] = []
        self._cov_map_cache: dict[int, tuple[object, object]] = (
            {}
        )  # id(covariance) -> (covariance, CovMapData)
        self.detail_windows: list[QtWidgets.QMainWindow] = []

        # Cache directory for temporary visualizations
        self.cache_dir = Path(tempfile.gettempdir()) / "calins_gui_cache"
        self.cache_dir.mkdir(exist_ok=True)

        # Add terminal output dock
        self.terminal_dock = TerminalOutputDock(self)
        self.addDockWidget(QtCore.Qt.BottomDockWidgetArea, self.terminal_dock)

        # Status bar spinner
        self.status_spinner = StatusBarSpinner(self.statusBar())

        self._build_menu()
        self.tabs = SideNavigation(logo_path)
        self.setCentralWidget(self.tabs)
        icons_path = os.path.join(os.path.dirname(__file__), "icons")
        self.tabs.addTab(
            self._build_cases_tab(False),
            "Application cases",
            QIcon(os.path.join(icons_path, "Application_cases.png")),
            "Systems whose uncertainty/bias you want to evaluate",
            section="Data",
        )
        self.tabs.addTab(
            self._build_cases_tab(True),
            "Benchmark cases",
            QIcon(os.path.join(icons_path, "Benchmark_cases.png")),
            "Experiments with a known response, used for similarity and assimilation",
        )
        self.tabs.addTab(
            self._build_covariances_tab(),
            "ND covariances",
            QIcon(os.path.join(icons_path, "ND_covariances.png")),
            "Nuclear-data covariance sets and their covariance maps",
        )
        self.tabs.addTab(
            self._build_similarity_tab(),
            "Similarity indices",
            QIcon(os.path.join(icons_path, "Similarity_indices.png")),
            "How close the cases are to each other",
            section="Analysis",
        )
        self.tabs.addTab(
            self._build_uncertainty_tab(),
            "Uncertainty propagation",
            QIcon(os.path.join(icons_path, "Uncertainty_propagation.png")),
            "Propagate nuclear-data covariances to the response uncertainty",
        )
        self.tabs.addTab(
            self._build_assimilation_tab(),
            "Assimilation and Validation",
            QIcon(os.path.join(icons_path, "Assimilation_and_validation.png")),
            "GLLSM adjustment of nuclear data with benchmark experiments",
        )
        for page_index in range(self.tabs.count()):
            self._polish_layouts(
                self.tabs.widget(page_index)
            )  # pages only: the sidebar keeps its compact spacing
        self.statusBar().showMessage("Ready")
        self.refresh_all()

    @staticmethod
    def _polish_layouts(root: QtWidgets.QWidget) -> None:
        """Card-based look: card (group box) content hugs the card padding, and layouts get a little more air."""
        for box in root.findChildren(QtWidgets.QGroupBox):
            if box.layout() is not None:
                box.layout().setContentsMargins(
                    0, 0, 0, 0
                )  # the padding comes from the style sheet
        for layout in root.findChildren(QtWidgets.QLayout):
            if (
                isinstance(
                    layout,
                    (
                        QtWidgets.QVBoxLayout,
                        QtWidgets.QHBoxLayout,
                        QtWidgets.QGridLayout,
                    ),
                )
                and layout.spacing() < 10
            ):
                layout.setSpacing(10)  # STYLE: default spacing between widgets (pixels)

    def _build_menu(self) -> None:
        project = self.menuBar().addMenu("Project")
        project.addAction("Save project…", self.save_project)
        project.addAction("Open project…", self.load_project)

        view = self.menuBar().addMenu("View")
        view.addAction("Toggle terminal output", self.toggle_terminal_output)

    def toggle_terminal_output(self) -> None:
        self.terminal_dock.setVisible(not self.terminal_dock.isVisible())

    def capture_output(self, callback: Callable[[str], None]):
        """Context manager for capturing CALINS output."""
        return OutputCapture(callback)

    def log_output(self, text: str) -> None:
        """Log output to terminal dock (always visible or can be toggled)."""
        self.terminal_dock.append_output(text)

    def run_with_loading(
        self, title: str, message: str, task: Callable, *args, **kwargs
    ) -> Any:
        """Run a long-running task with status bar spinner and output capture (non-blocking)."""
        result_container = [None]
        exception_container = [None]

        def worker():
            try:
                with self.capture_output(self.log_output):
                    result_container[0] = task(*args, **kwargs)
            except Exception as e:
                exception_container[0] = e

        # Show spinner in status bar
        self.status_spinner.start(message)

        # Run task in background thread
        thread = Thread(target=worker, daemon=False)
        thread.start()
        thread.join()  # Wait for thread to complete

        # Hide spinner AFTER thread finishes
        self._hide_status_spinner()

        if exception_container[0]:
            raise exception_container[0]
        return result_container[0]

    def _hide_status_spinner(self) -> None:
        """Hide the status bar spinner."""
        self.status_spinner.stop()
        self.statusBar().showMessage("Ready", 3000)

    def _build_cases_tab(self, benchmark: bool) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        controls = QtWidgets.QHBoxLayout()
        add = primary_button("Add SDF files…")
        remove = QtWidgets.QPushButton("Remove selected")
        controls.addWidget(add)
        controls.addWidget(remove)
        controls.addStretch()
        layout.addLayout(controls)

        headers = [
            "Case",
            "SDF path",
            "Calculated response",
            "Calculated uncertainty",
            "Energy groups",
            "ISO–MT pairs",
        ]
        if benchmark:
            headers.insert(6, "Experimental response")
            headers.insert(7, "Experimental uncertainty")

        table = QtWidgets.QTableWidget(0, len(headers) + 1)
        modernize_table(table)
        table.setHorizontalHeaderLabels(headers + [""])
        table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        table.setAlternatingRowColors(True)
        table.setColumnWidth(len(headers), 120)
        table.horizontalHeader().setStretchLastSection(True)

        layout.addWidget(table)

        if benchmark:
            box = QtWidgets.QGroupBox("Experimental benchmark data")
            form = QtWidgets.QHBoxLayout(box)
            self.benchmark_response = self._double_spinbox(-1e6, 1e6, 10)
            self.benchmark_sigma = self._double_spinbox(0, 1e6, 10)
            apply = QtWidgets.QPushButton("Apply to selected benchmark")
            form.addWidget(QtWidgets.QLabel("Experimental response:"))
            form.addWidget(self.benchmark_response)
            form.addWidget(QtWidgets.QLabel("Experimental uncertainty:"))
            form.addWidget(self.benchmark_sigma)
            form.addWidget(apply)
            form.addStretch()
            layout.addWidget(box)
            self.benchmark_table = table
            table.itemSelectionChanged.connect(self.populate_benchmark_response)
            apply.clicked.connect(self.set_benchmark_response)
            add.clicked.connect(lambda: self.add_cases(True))
            remove.clicked.connect(lambda: self.remove_role(True))
        else:
            self.application_table = table
            add.clicked.connect(lambda: self.add_cases(False))
            remove.clicked.connect(lambda: self.remove_role(False))

        return page

    def _build_covariances_tab(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        controls = QtWidgets.QHBoxLayout()
        add = primary_button("Load ND covariance data…")
        controls.addWidget(add)
        controls.addStretch()
        layout.addLayout(controls)

        # One card per ND covariance (header = basic info + plot buttons, drop-down = covariance map)
        self._covariance_sections: list[CovarianceMapSection] = []
        self._covariance_objects: list[object] = []
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        container = QtWidgets.QWidget()
        self.covariance_cards_layout = QtWidgets.QVBoxLayout(container)
        self.covariance_cards_layout.setContentsMargins(0, 0, 0, 0)
        self.covariance_cards_layout.setSpacing(8)
        scroll.setWidget(container)
        layout.addWidget(scroll, 1)
        add.clicked.connect(self.add_covariance)
        return page

    def _build_similarity_tab(self) -> QtWidgets.QWidget:
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        scroll.setWidget(page)

        configuration = QtWidgets.QGroupBox("Case sets and nuclear-data filter")
        config_layout = QtWidgets.QHBoxLayout(configuration)
        first_box = QtWidgets.QGroupBox("Case set 1 — rows")
        first_layout = QtWidgets.QVBoxLayout(first_box)
        self.similarity_first = CheckableListWidget()
        configure_case_list(self.similarity_first)
        self.similarity_first.itemChanged.connect(
            lambda _: self.refresh_similarity_selector()
        )
        first_layout.addWidget(self.similarity_first)
        second_box = QtWidgets.QGroupBox("Case set 2 — columns")
        second_layout = QtWidgets.QVBoxLayout(second_box)
        self.similarity_second = CheckableListWidget()
        configure_case_list(self.similarity_second)
        self.similarity_second.itemChanged.connect(
            lambda _: self.refresh_similarity_selector()
        )
        second_layout.addWidget(self.similarity_second)
        selector_box = QtWidgets.QGroupBox("Nuclear-data selection")
        selector_layout = QtWidgets.QVBoxLayout(selector_box)
        self.similarity_selector = NuclearDataSelector(exclusions=True)
        selector_layout.addWidget(self.similarity_selector)
        config_layout.addWidget(
            make_splitter(
                QtCore.Qt.Horizontal, [first_box, second_box, selector_box], [1, 1, 3]
            )
        )
        cov_row = QtWidgets.QHBoxLayout()
        cov_row.addWidget(QtWidgets.QLabel("ND covariance data (required for Ck):"))
        self.similarity_cov = QtWidgets.QComboBox()
        cov_row.addWidget(self.similarity_cov, 1)
        compute = primary_button("Calculate similarity matrices")
        cov_row.addWidget(compute)
        bottom = (
            QtWidgets.QWidget()
        )  # everything below the configuration: resizable against it
        bottom_layout = QtWidgets.QVBoxLayout(bottom)
        bottom_layout.setContentsMargins(0, 0, 0, 0)
        bottom_layout.addLayout(cov_row)
        self.similarity_matrix_tabs = QtWidgets.QTabWidget()
        for metric in ("E", "Ck", "SSR", "G"):
            table = QtWidgets.QTableWidget()
            modernize_table(
                table, row_numbers=True, fit_height=True
            )  # row headers hold the case names
            table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
            table.setAlternatingRowColors(True)
            table.cellClicked.connect(self.show_similarity_decomposition)
            self.similarity_tables[metric] = table
            self.similarity_matrix_tabs.addTab(table, metric)
        bottom_layout.addWidget(self.similarity_matrix_tabs, 1)
        self.similarity_detail = QtWidgets.QLabel(
            "Select a calculated matrix cell to inspect its exact coefficient and decomposition."
        )
        self.similarity_detail.setObjectName("summary")
        bottom_layout.addWidget(self.similarity_detail)
        stack = ResizableStack()
        stack.addPane(
            configuration, height=330
        )  # STYLE: initial height (px) of the case-set / selection area; drag its handle to change
        stack.addPane(bottom)  # matrices: as tall as their rows
        layout.addWidget(stack, 1)
        compute.clicked.connect(self.compute_similarity)
        self.similarity_cov.currentIndexChanged.connect(
            self.refresh_similarity_selector
        )
        return scroll

    def _build_uncertainty_tab(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        form = QtWidgets.QGridLayout()  # Use grid for 2-column layout
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        scroll.setWidget(page)

        # Configuration panel
        self.uncertainty_application = QtWidgets.QComboBox()
        self.uncertainty_cov = QtWidgets.QComboBox()
        form.addWidget(QtWidgets.QLabel("Application case:"), 0, 0)
        form.addWidget(self.uncertainty_application, 0, 1)
        form.addWidget(QtWidgets.QLabel("ND covariance data:"), 1, 0)
        form.addWidget(self.uncertainty_cov, 1, 1)

        # Nuclear-data selector
        group = QtWidgets.QGroupBox("Nuclear-data selection")
        group_layout = QtWidgets.QVBoxLayout(group)
        self.uncertainty_selector = NuclearDataSelector(exclusions=True)
        group_layout.addWidget(self.uncertainty_selector)
        form.addWidget(group, 0, 2, 5, 2)
        top = (
            QtWidgets.QWidget()
        )  # configuration + nuclear-data selection: can be enlarged against the results
        top_layout = QtWidgets.QVBoxLayout(top)
        top_layout.setContentsMargins(0, 0, 0, 0)
        top_layout.addLayout(form, 1)
        # layout.addWidget(group, 1)  # Removed because it's already added to the form layout

        # Calculation button
        run = primary_button("Calculate uncertainty")
        run.clicked.connect(self.compute_uncertainty)
        top_layout.addWidget(run)

        # Results list
        results_box = QtWidgets.QGroupBox("Uncertainty calculations")
        results_layout = QtWidgets.QVBoxLayout(results_box)
        self.uncertainty_results_table = QtWidgets.QTableWidget(0, 5)
        modernize_table(self.uncertainty_results_table, fit_height=True)
        self.uncertainty_results_table.setHorizontalHeaderLabels(
            ["Application", "ND Data", "Uncertainty (pcm)", "Pairs", ""]
        )
        self.uncertainty_results_table.setSelectionBehavior(
            QtWidgets.QAbstractItemView.SelectItems
        )  # individual values, Ctrl+C to copy
        self.uncertainty_results_table.setSelectionMode(
            QtWidgets.QAbstractItemView.ExtendedSelection
        )
        self.uncertainty_results_table.setEditTriggers(
            QtWidgets.QAbstractItemView.NoEditTriggers
        )
        self.uncertainty_results_table.setAlternatingRowColors(True)
        self.uncertainty_results_table.setColumnWidth(4, 120)
        self.uncertainty_results_table.horizontalHeader().setStretchLastSection(True)
        results_layout.addWidget(self.uncertainty_results_table)
        stack = ResizableStack()
        stack.addPane(
            top, height=400
        )  # STYLE: initial height (px) of the configuration / selection area
        stack.addPane(results_box)  # results table: as tall as its rows
        layout.addWidget(stack, 1)

        self.uncertainty_application.currentIndexChanged.connect(
            self.refresh_uncertainty_selector
        )
        self.uncertainty_cov.currentIndexChanged.connect(
            self.refresh_uncertainty_selector
        )

        return scroll

    def _build_assimilation_tab(self) -> QtWidgets.QWidget:
        # Make an adaptable page with scroll area
        page = QtWidgets.QWidget()
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(page)
        layout = QtWidgets.QVBoxLayout(page)
        form = QtWidgets.QGridLayout()  # Use grid for 2-column layout

        self.assimilation_application = QtWidgets.QComboBox()
        self.assimilation_cov = QtWidgets.QComboBox()
        self.assimilation_ck = self._double_spinbox(0, 1, 4)
        self.assimilation_chi2 = self._double_spinbox(0, 1000, 4)
        self.assimilation_mos = self._double_spinbox(0, 1, 4, 0.05)

        # Left column (col 0)
        form.addWidget(
            QtWidgets.QLabel("Application case:"), 0, 0, alignment=QtCore.Qt.AlignRight
        )
        form.addWidget(self.assimilation_application, 0, 1)
        form.addWidget(
            QtWidgets.QLabel("Ck threshold (0 disables filtering):"),
            1,
            0,
            alignment=QtCore.Qt.AlignRight,
        )
        form.addWidget(self.assimilation_ck, 1, 1)
        form.addWidget(
            QtWidgets.QLabel("Margin of subcriticality (MOS):"),
            2,
            0,
            alignment=QtCore.Qt.AlignRight,
        )
        form.addWidget(self.assimilation_mos, 2, 1)

        # Right column (col 2-3)
        form.addWidget(
            QtWidgets.QLabel("ND covariance data:"),
            0,
            2,
            alignment=QtCore.Qt.AlignRight,
        )
        form.addWidget(self.assimilation_cov, 0, 3)
        form.addWidget(
            QtWidgets.QLabel("Target chi-squared (0 disables filtering):"),
            1,
            2,
            alignment=QtCore.Qt.AlignRight,
        )
        form.addWidget(self.assimilation_chi2, 1, 3)

        self.assimilation_chi2_method = QtWidgets.QComboBox()
        self.assimilation_chi2_method.addItems(["delta", "diagonal"])
        form.addWidget(
            QtWidgets.QLabel("Chi-squared filtering method:"),
            2,
            2,
            alignment=QtCore.Qt.AlignRight,
        )
        form.addWidget(self.assimilation_chi2_method, 2, 3)

        # Experimental correlations (full width at bottom)
        """self.assimilation_expe_corr = None
        corr_row = QtWidgets.QHBoxLayout()
        self.assimilation_corr_label = QtWidgets.QLabel("None (uncorrelated experiments)")
        corr_load = QtWidgets.QPushButton("Load matrix…")
        corr_load.setToolTip("Symmetric N×N CSV/text matrix, same order as the checked benchmarks; off-diagonal values in [0, 1].")
        corr_clear = QtWidgets.QPushButton("Clear")
        for widget, stretch in ((self.assimilation_corr_label, 1), (corr_load, 0), (corr_clear, 0)):
            corr_row.addWidget(widget, stretch)
        form.addWidget(QtWidgets.QLabel("Experimental correlations:"), 3, 0)
        form.addLayout(corr_row, 3, 1, 1, 3)  # Span 3 columns"""

        # corr_load.clicked.connect(self.load_expe_correlations)
        # corr_clear.clicked.connect(self.clear_expe_correlations)

        top = (
            QtWidgets.QWidget()
        )  # parameters + benchmarks + nuclear-data selection: can be enlarged against the results
        top_layout = QtWidgets.QVBoxLayout(top)
        top_layout.setContentsMargins(0, 0, 0, 0)
        top_layout.addLayout(form)
        split = QtWidgets.QSplitter()
        split.setChildrenCollapsible(False)
        benches = QtWidgets.QGroupBox("Benchmarks to assimilate")
        bench_layout = QtWidgets.QVBoxLayout(benches)
        self.assimilation_benchmarks = CheckableListWidget()
        self.assimilation_benchmarks.itemChanged.connect(self.refresh_expe_correlations)
        configure_case_list(self.assimilation_benchmarks)
        bench_layout.addWidget(self.assimilation_benchmarks)
        selector_group = QtWidgets.QGroupBox("Nuclear-data selection")
        selector_layout = QtWidgets.QVBoxLayout(selector_group)
        self.assimilation_selector = NuclearDataSelector(exclusions=True)
        selector_layout.addWidget(self.assimilation_selector)
        split.addWidget(benches)
        split.addWidget(selector_group)
        split.setSizes([380, 980])
        top_layout.addWidget(split, 1)

        self.assimilation_expe_corr = None
        self.toggle_expe_corr = QtWidgets.QToolButton()
        self.toggle_expe_corr.setCheckable(True)
        self.toggle_expe_corr.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.toggle_expe_corr.setArrowType(Qt.RightArrow)
        self.toggle_expe_corr.setText(" Experimental correlations")
        self.toggle_expe_corr.setToolTip(
            "Show/hide a compact map of where the experimental correlation data lives and how large it is"
        )
        self.toggle_expe_corr.setObjectName("sectionToggle")
        self.toggle_expe_corr.toggled.connect(self._on_toggled_corr)
        corr_container = (
            QtWidgets.QWidget()
        )  # toggle + matrix: natural height, grows when the matrix is shown
        corr_container_layout = QtWidgets.QVBoxLayout(corr_container)
        corr_container_layout.setContentsMargins(0, 0, 0, 0)
        corr_container_layout.addWidget(self.toggle_expe_corr)
        self.expe_corr_table = QtWidgets.QTableWidget()
        modernize_table(
            self.expe_corr_table, row_numbers=True, fit_height=True
        )  # row headers hold the benchmark names
        expe_corr_table = self.expe_corr_table
        # expe_corr_table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        expe_corr_table.setAlternatingRowColors(True)
        expe_corr_table.cellChanged.connect(self.populate_expe_correlations)

        self.assimilation_expe_corr_body = QtWidgets.QWidget()
        corr_row = QtWidgets.QVBoxLayout(self.assimilation_expe_corr_body)
        corr_row.addWidget(self.expe_corr_table)
        corr_container_layout.addWidget(self.assimilation_expe_corr_body)
        corr_row.setContentsMargins(0, 0, 0, 0)
        corr_row.setSpacing(3)
        self.assimilation_expe_corr_body.setVisible(False)

        run = primary_button(
            "Run GLLSM assimilation and Criticality Validation methods"
        )
        run.clicked.connect(self.compute_assimilation)

        # Results table
        results_box = QtWidgets.QGroupBox("Assimilation calculations")
        results_layout = QtWidgets.QVBoxLayout(results_box)
        self.assimilation_results_table = QtWidgets.QTableWidget(
            0, 12
        )  # 11 values + action buttons
        modernize_table(self.assimilation_results_table, fit_height=True)
        self.assimilation_results_table.setHorizontalHeaderLabels(
            [
                "Application",
                "Benchmarks",
                "ND Data",
                "Prior χ²",
                "Appl. Prior. Unc.",
                "Appl. Post. Unc.",
                "Appl. GLLSM Bias",
                "USL GLLSM",
                "USL Param.",
                "USL Nonparam.",
                "USL Trending",
                "",
            ]
        )

        self.assimilation_results_table.horizontalHeaderItem(3).setToolTip(
            "Prior chi-squared value"
        )
        self.assimilation_results_table.horizontalHeaderItem(4).setToolTip(
            "Application prior uncertainty (pcm)"
        )
        self.assimilation_results_table.horizontalHeaderItem(5).setToolTip(
            "Application posterior uncertainty (pcm)"
        )
        self.assimilation_results_table.horizontalHeaderItem(6).setToolTip(
            "Application GLLSM bias (pcm)"
        )
        self.assimilation_results_table.horizontalHeaderItem(7).setToolTip(
            "USL GLLSM result"
        )
        self.assimilation_results_table.horizontalHeaderItem(8).setToolTip(
            "USL parametric result"
        )
        self.assimilation_results_table.horizontalHeaderItem(9).setToolTip(
            "USL nonparametric result"
        )
        self.assimilation_results_table.horizontalHeaderItem(9).setToolTip(
            "USL Whisper result"
        )
        self.assimilation_results_table.horizontalHeaderItem(10).setToolTip(
            "USL trending result"
        )

        self.assimilation_results_table.setSelectionBehavior(
            QtWidgets.QAbstractItemView.SelectItems
        )  # individual values, Ctrl+C to copy
        self.assimilation_results_table.setSelectionMode(
            QtWidgets.QAbstractItemView.ExtendedSelection
        )
        self.assimilation_results_table.setEditTriggers(
            QtWidgets.QAbstractItemView.NoEditTriggers
        )
        self.assimilation_results_table.setAlternatingRowColors(True)
        self.assimilation_results_table.setColumnWidth(4, 120)
        results_layout.addWidget(self.assimilation_results_table)
        stack = ResizableStack()
        stack.addPane(
            top, height=440
        )  # STYLE: parameters + benchmarks + nuclear-data selection; drag its handle to enlarge
        stack.addPane(corr_container)
        stack.addPane(run)
        stack.addPane(results_box)
        layout.addWidget(stack, 1)

        self.assimilation_application.currentIndexChanged.connect(
            self.refresh_assimilation_selector
        )
        self.assimilation_cov.currentIndexChanged.connect(
            self.refresh_assimilation_selector
        )
        return scroll

    _double_spinbox = staticmethod(double_spinbox)

    def _on_toggled_corr(self, checked: bool) -> None:
        self.toggle_expe_corr.setArrowType(Qt.DownArrow if checked else Qt.RightArrow)
        self.assimilation_expe_corr_body.setVisible(checked)

    def role_indices(self, benchmark: bool) -> list[int]:
        return (
            self.backend.benchmark_indices
            if benchmark
            else self.backend.application_indices
        )

    def selected_role_index(self, benchmark: bool) -> int | None:
        table = self.benchmark_table if benchmark else self.application_table
        rows = table.selectionModel().selectedRows()
        return int(rows[0].data(QtCore.Qt.UserRole)) if rows else None

    def refresh_all(self) -> None:
        self.refresh_case_tables()
        self.refresh_covariance_cards()
        self.refresh_case_selection_lists()
        self.refresh_combos()
        self.refresh_similarity_selector()
        self.refresh_uncertainty_selector()
        self.refresh_assimilation_selector()
        self.refresh_uncertainty_results_table()
        self.refresh_assimilation_results_table()

    def refresh_case_tables(self) -> None:
        for benchmark, table in (
            (False, self.application_table),
            (True, self.benchmark_table),
        ):
            indices = self.role_indices(benchmark)
            table.setRowCount(0)

            for row, index in enumerate(indices):
                case = self.backend.cases[index]
                values = [
                    case.casename,
                    case.sdf_path,
                    display_value(case.resp_calc),
                    display_value(case.sigma_resp_calc),
                    str(case.group_nb),
                    str(len(case.iso_reac_list)),
                ]
                if benchmark:
                    values.insert(6, display_value(case.resp_expe))
                    values.insert(7, display_value(case.sigma_resp_expe))

                # Action buttons: Interactive report, Static plot, and View data (small icon buttons with tooltips)
                widget = QtWidgets.QWidget()
                layout = QtWidgets.QHBoxLayout(widget)
                layout.setContentsMargins(0, 0, 0, 0)
                layout.setSpacing(
                    4
                )  # STYLE: Space between buttons in pixels (4 is compact)

                for icon, tip, slot, is_bench in (
                    (
                        "👁",
                        "Interactive report: view S/U HTML with embedded Plotly figures",
                        self.show_case_report,
                        True,
                    ),
                    (
                        "📈",
                        "Static plot: view sensitivity profiles or group-wise integrals",
                        self.show_case_plot,
                        True,
                    ),
                    ("📊", "Sensitivity raw data (CSV)", self.show_case_data, False),
                    (
                        "📋",
                        "View case info: isotopes, reactions",
                        self.show_case_info,
                        False,
                    ),
                ):
                    button = icon_button(icon)
                    # button.setFixedSize(32, 28)
                    button.setToolTip(tip)
                    if is_bench:
                        button.clicked.connect(
                            lambda checked=False, idx=row, bench=benchmark, fn=slot: fn(
                                idx, bench
                            )
                        )
                    else:
                        button.clicked.connect(
                            lambda checked=False, idx=row, fn=slot: fn(idx)
                        )
                    layout.addWidget(button)
                layout.addStretch()

                # Add row to table
                row = table.rowCount()
                table.insertRow(row)
                for col, value in enumerate(values):
                    table.setItem(row, col, QtWidgets.QTableWidgetItem(str(value)))
                table.setRowHeight(row, 32)
                widget.setMinimumHeight(32)
                widget.setMaximumHeight(32)
                table.setCellWidget(row, len(values), widget)

            # Resize columns to fit content
            table.resizeColumnsToContents()
            table.setColumnWidth(1, 150)  # STYLE: Limit SDF path column width

    def refresh_covariance_cards(self) -> None:
        """Rebuild the covariance cards (kept under the historical name used by refresh_all)."""
        expanded = {
            id(cov)
            for cov, section in zip(self._covariance_objects, self._covariance_sections)
            if section.is_expanded()
        }
        layout = self.covariance_cards_layout
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        self._covariance_sections, self._covariance_objects = [], []

        if not self.backend.covariances:
            empty = QtWidgets.QLabel(
                "No ND covariance data loaded. Use “Load ND covariance data…”."
            )
            empty.setStyleSheet("color:#777; padding:12px;")
            layout.addWidget(empty)
        for row, covariance in enumerate(self.backend.covariances):
            card, section = self._make_covariance_card(row, covariance)
            layout.addWidget(card)
            self._covariance_objects.append(covariance)
            self._covariance_sections.append(section)
            if (
                id(covariance) in expanded
            ):  # keep drop-downs open across refreshes (map comes from the cache)
                section.set_expanded(True)
        layout.addStretch()

    def _make_covariance_card(
        self, row: int, covariance
    ) -> tuple[QtWidgets.QFrame, CovarianceMapSection]:
        """Card = header (name, format, groups, pairs, path, plot buttons) + collapsible covariance map."""
        card = QtWidgets.QFrame()
        card.setObjectName("covarianceCard")
        outer = QtWidgets.QVBoxLayout(
            card
        )  # card look comes from theme.py (QFrame#covarianceCard)
        outer.setContentsMargins(14, 10, 14, 10)
        outer.setSpacing(6)

        section = CovarianceMapSection(
            iso_name=cl_methods.convert_iso_id_to_string,
            reac_name=lambda reac: cl_methods.reac_trad.get(str(reac), f"MT {reac}"),
            external_toggle=True,
        )
        name = Path(covariance.input_path).name
        toggle = (
            section.toggle_btn
        )  # arrow + name: clicking the name drops the map down
        toggle.setText(f" {name}")
        toggle.setToolTip(
            f"{covariance.input_path}\nClick to show/hide the covariance map"
        )
        toggle.setObjectName("sectionToggle")

        header = QtWidgets.QHBoxLayout()
        header.setSpacing(10)
        header.addWidget(toggle)
        meta = QtWidgets.QLabel(
            f"{covariance.format} · {covariance.group_nb} groups · {len(covariance.iso_reac_list)} ISO–MT pairs"
        )
        meta.setStyleSheet(f"color: {THEME['text_muted']};")
        header.addWidget(meta)
        path_label = ElidedLabel(str(covariance.input_path))
        path_label.setStyleSheet(f"color: {THEME['text_faint']};")
        path_label.setToolTip(str(covariance.input_path))
        header.addWidget(path_label, 1)

        for icon, tip, slot in (
            (
                "📈",
                "Static plot: view covariance matrix or block heatmap",
                self.show_covariance_plot,
            ),
            ("📊", "View covariance data (CSV)", self.show_covariance_data),
            ("📋", "View info: isotopes, reactions", self.show_covariance_info),
        ):
            button = icon_button(icon)
            button.setToolTip(tip)
            button.clicked.connect(lambda checked=False, idx=row, fn=slot: fn(idx))
            header.addWidget(button)
        header.addWidget(ElidedLabel(""), 1)
        outer.addLayout(header)
        outer.addWidget(section)

        section.toggled.connect(
            lambda _checked, idx=row: self.refresh_covariance_map(idx)
        )
        section.blockActivated.connect(
            lambda h, v, idx=row: self.show_covariance_block(idx, h, v)
        )
        section.ebinsDefined.connect(
            lambda ebins, idx=row: self.define_covariance_ebins(idx, ebins)
        )
        return card, section

    def refresh_case_selection_lists(self) -> None:
        selected_first = (
            set(self.checked_case_indices(self.similarity_first))
            if self.similarity_first.count()
            else set()
        )
        selected_second = (
            set(self.checked_case_indices(self.similarity_second))
            if self.similarity_second.count()
            else set()
        )
        for widget, selected in (
            (self.similarity_first, selected_first),
            (self.similarity_second, selected_second),
        ):
            widget.clear()
            for index, case in enumerate(self.backend.cases):
                role = (
                    "Appl."
                    if index in self.backend.application_indices
                    else (
                        "Bench."
                        if index in self.backend.benchmark_indices
                        else "Unassigned"
                    )
                )
                item = QtWidgets.QListWidgetItem(f"[{role}] {case.casename}")
                item.setData(QtCore.Qt.UserRole, index)
                item.setFlags(item.flags() | QtCore.Qt.ItemIsUserCheckable)
                item.setCheckState(
                    QtCore.Qt.Checked if index in selected else QtCore.Qt.Unchecked
                )
                widget.addItem(item)

    def _set_combo_cases(self, combo: QtWidgets.QComboBox, indices: list[int]) -> None:
        previous = combo.currentData()
        combo.blockSignals(True)
        combo.clear()
        for index in indices:
            combo.addItem(self.backend.cases[index].casename, index)
        restore_index = combo.findData(previous)
        if restore_index >= 0:
            combo.setCurrentIndex(restore_index)
        combo.blockSignals(False)

    def _set_combo_covariances(self, combo: QtWidgets.QComboBox) -> None:
        previous = combo.currentData()
        combo.blockSignals(True)
        combo.clear()
        for index, path in enumerate(self.backend.cov_paths):
            combo.addItem(Path(path).name, index)
        restore_index = combo.findData(previous)
        if restore_index >= 0:
            combo.setCurrentIndex(restore_index)
        combo.blockSignals(False)

    def refresh_uncertainty_results_table(self) -> None:
        self.uncertainty_results_table.setRowCount(0)

        for row, result_entry in enumerate(self.backend.uncertainty_results):
            result = result_entry["result"]
            appl_name = self.backend.cases[result_entry["application_index"]].casename
            cov_name = Path(
                self.backend.cov_paths[result_entry["covariance_index"]]
            ).name
            values = [
                appl_name,
                cov_name,
                f"{result.value:.2f}",
                str(len(result.iso_reac_list)),
            ]

            # Action buttons: View and Decomposition
            widget = QtWidgets.QWidget()
            layout = QtWidgets.QHBoxLayout(widget)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(4)  # STYLE: Space between buttons

            view_btn = icon_button("👁")
            # view_btn.setFixedSize(32, 28)
            view_btn.setToolTip(
                "Interactive report: view uncertainty propagation HTML report"
            )
            view_btn.clicked.connect(
                lambda checked, idx=row: self.show_uncertainty_report(idx)
            )

            decomp_btn = icon_button("📊")
            # decomp_btn.setFixedSize(32, 28)
            decomp_btn.setToolTip(
                "Decomposition (CSV): export component-wise uncertainty contributions"
            )
            decomp_btn.clicked.connect(
                lambda checked, idx=row: self.show_uncertainty_decomposition(idx)
            )

            layout.addWidget(view_btn)
            layout.addWidget(decomp_btn)
            layout.addStretch()

            # Add row to table
            self.uncertainty_results_table.insertRow(row)
            for col, value in enumerate(values):
                self.uncertainty_results_table.setItem(
                    row, col, QtWidgets.QTableWidgetItem(str(value))
                )
            self.uncertainty_results_table.setRowHeight(row, 32)
            widget.setMinimumHeight(32)
            widget.setMaximumHeight(32)
            self.uncertainty_results_table.setCellWidget(row, len(values), widget)

        self.uncertainty_results_table.resizeColumnsToContents()

    def refresh_assimilation_results_table(self) -> None:
        self.assimilation_results_table.setRowCount(0)

        for row, result_entry in enumerate(self.backend.assimilation_results):
            result = result_entry["result"]
            appl_name = self.backend.cases[result_entry["application_index"]].casename
            bench_count = len(result_entry["benchmark_indices"])
            cov_name = Path(
                self.backend.cov_paths[result_entry["covariance_index"]]
            ).name
            chi2_prior = f"{result.prior_chi2:.0f}"
            unc_prior = f"{result.prior_uncertainty.value:.0f}"
            unc_post = f"{result.post_uncertainty.value:.0f}"
            bias = f"{result.bias.value:.0f}"
            USL_gllsm = f"{result.USL_gllsm['USL']:.5f}"
            USL_param = (
                f"{result.USL_parametric['USL']:.5f}"
                if result.USL_parametric["USL"]
                else "None"
            )
            USL_nonparam = (
                f"{result.USL_nonparametric['USL']:.5f}"
                if result.USL_nonparametric["USL"]
                else "None"
            )
            USL_whisper = (
                f"{result.USL_whisper['USL']:.5f}"
                if result.USL_whisper["USL"]
                else "None"
            )
            USL_trending = (
                f"{result.USL_trending['USL']:.5f}"
                if result.USL_trending["USL"]
                else "None"
            )

            values = [
                appl_name,
                str(bench_count),
                cov_name,
                chi2_prior,
                unc_prior,
                unc_post,
                bias,
                USL_gllsm,
                USL_param,
                USL_nonparam,
                USL_whisper,
                USL_trending,
            ]

            # Action buttons: Interactive report, Static plot, Details panel, Delta mu table
            widget = QtWidgets.QWidget()
            layout = QtWidgets.QHBoxLayout(widget)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(4)  # STYLE: Space between buttons

            for icon, tip, slot in (
                (
                    "👁",
                    "Interactive report: view assimilation results HTML with Plotly figures",
                    self.show_assimilation_report,
                ),
                (
                    "📈",
                    "Static plot: view nuclear data adjustments from GLLSM assimilation",
                    self.show_assimilation_plot,
                ),
                (
                    "📊",
                    "Nuclear-data adjustment (CSV): export vector split per (isotope, reaction) pair",
                    self.show_assimilation_delta_mu,
                ),
                (
                    "📋",
                    "Details: view main assimilation results",
                    self.show_assimilation_details,
                ),
            ):
                button = icon_button(icon)
                button.setToolTip(tip)
                button.clicked.connect(lambda checked, idx=row, fn=slot: fn(idx))
                layout.addWidget(button)
            layout.addStretch()

            # Add row to table
            self.assimilation_results_table.insertRow(row)
            for col, value in enumerate(values):
                self.assimilation_results_table.setItem(
                    row, col, QtWidgets.QTableWidgetItem(str(value))
                )
            self.assimilation_results_table.setRowHeight(row, 32)
            # widget.setMinimumHeight(32)
            # widget.setMaximumHeight(32)
            self.assimilation_results_table.setCellWidget(row, len(values), widget)

        self.assimilation_results_table.resizeColumnsToContents()
        self.assimilation_results_table.setColumnWidth(11, 170)  # action buttons column

    def refresh_combos(self) -> None:
        self._set_combo_covariances(self.similarity_cov)
        self._set_combo_cases(
            self.uncertainty_application, self.backend.application_indices
        )
        self._set_combo_cases(
            self.assimilation_application, self.backend.application_indices
        )
        for combo in (self.uncertainty_cov, self.assimilation_cov):
            self._set_combo_covariances(combo)
        self.assimilation_benchmarks.clear()
        for index in self.backend.benchmark_indices:
            case = self.backend.cases[index]
            item = QtWidgets.QListWidgetItem(
                f"{case.casename} — experimental: {display_value(case.resp_expe)} ± {display_value(case.sigma_resp_expe)}"
            )
            item.setData(QtCore.Qt.UserRole, index)
            item.setFlags(item.flags() | QtCore.Qt.ItemIsUserCheckable)
            item.setCheckState(QtCore.Qt.Checked)
            self.assimilation_benchmarks.addItem(item)
        self.refresh_expe_correlations()

    def refresh_expe_correlations(self) -> None:
        expe_corr_table = self.expe_corr_table
        expe_corr_table.clear()
        bench_indices = self.checked_case_indices(self.assimilation_benchmarks)
        expe_corr_table.setRowCount(len(bench_indices))
        expe_corr_table.setColumnCount(len(bench_indices))
        expe_corr_table.setVerticalHeaderLabels(
            [self.backend.cases[index].casename for index in bench_indices]
        )
        expe_corr_table.setHorizontalHeaderLabels(
            [self.backend.cases[index].casename for index in bench_indices]
        )
        for row, first in enumerate(bench_indices):
            for column, second in enumerate(bench_indices):
                value = 1 if first == second else 0
                item = QtWidgets.QTableWidgetItem(f"{value:.2E}")
                item.setTextAlignment(QtCore.Qt.AlignCenter)
                expe_corr_table.setItem(row, column, item)
        expe_corr_table.resizeColumnsToContents()

    @staticmethod
    def checked_case_indices(widget: QtWidgets.QListWidget) -> list[int]:
        return [
            widget.item(row).data(QtCore.Qt.UserRole)
            for row in range(widget.count())
            if widget.item(row).checkState() == QtCore.Qt.Checked
        ]

    def show_case_report(self, case_index: int, benchmark: bool) -> None:
        """View S/U report in temp file (cached)."""
        case = self.backend.cases[case_index]
        cache_path = self.cache_dir / f"{Path(case.casename).stem}_report.html"

        # Show options dialog
        dialog = ExportHtmlOptionsDialog(f"Export options for {case.casename}", self)
        if dialog.exec() != QtWidgets.QDialog.Accepted:
            return

        options = dialog.get_options()

        try:

            def task():
                case.export_to_html(str(cache_path), **options)
                return str(cache_path)

            result_path = self.run_with_loading(
                "Creating report", f"Generating S/U report for {case.casename}...", task
            )
            viewer = HtmlViewer(case.casename, result_path, self)
            viewer.show()
            self.html_viewers.append(viewer)
        except Exception as error:
            self.show_error("View S/U report", error)

    def show_case_plot(self, case_index: int, benchmark: bool) -> None:
        """Static plot (profiles or integrals) of a case — with options dialog."""
        case = self.backend.cases[case_index]
        self._show_static_plot(
            case.casename,
            case.iso_reac_list,
            {"profiles": case.plot_profiles, "integrals": case.plot_integrals},
            Path(case.casename).stem,
            lethargy=True,
        )

    def _show_static_plot(
        self,
        owner: str,
        pairs: list,
        plot_methods: dict[str, Callable],
        cache_stem: str,
        **dialog_options,
    ) -> None:
        """Ask for the plot options, call the CALINS plot method of the chosen kind and display the image."""
        dialog = PlotOptionsDialog(
            f"Static plot — {owner}", pairs, parent=self, **dialog_options
        )
        if dialog.exec() != QtWidgets.QDialog.Accepted:
            return
        kind, options = dialog.get_options()
        cache_path = self.cache_dir / f"{cache_stem}_{kind}.{options['format']}"
        try:
            self.run_with_loading(
                "Creating plot",
                f"Generating {kind} plot for {owner}...",
                lambda: plot_methods[kind](str(cache_path), **options),
            )
            viewer = PngViewer(f"{owner} — {kind}", str(cache_path), self)
            viewer.show()
            self.png_viewers.append(viewer)
        except Exception as error:
            self.show_error("Static plot", error)

    def show_case_info(self, case_index: int) -> None:
        """View isotope and reaction lists for a case."""
        case = self.backend.cases[case_index]
        dialog = DataListViewer(
            f"ISO–MT pairs for {case.casename}", case.iso_list, case.reac_list, self
        )
        dialog.exec()

    def show_case_data(self, case_index: int) -> None:
        """View sensitivity dataframe for a case."""
        case = self.backend.cases[case_index]
        DataFrameDialog(
            f"Sensitivity Data for {case.casename}", case.sensitivities, self
        ).exec()

    def show_covariance_plot(self, cov_index: int) -> None:
        """View covariance plot in temp file (cached)."""
        covariance = self.backend.covariances[cov_index]
        cov_name = Path(covariance.input_path).stem
        cache_path = self.cache_dir / f"{cov_name}_block.png"

        # Show options dialog
        dialog = PlotSpecificOptionsDialog(covariance, self)
        if dialog.exec() != QtWidgets.QDialog.Accepted:
            return

        h_pair, v_pair, options = dialog.get_options()

        try:

            def task():
                covariance.plot_specific(h_pair, v_pair, str(cache_path), **options)
                return str(cache_path)

            result_path = self.run_with_loading(
                "Creating plot", "Generating covariance plot...", task
            )
            if result_path:
                viewer = PngViewer(f"{cov_name} — Covariance", result_path, self)
                viewer.show()
                self.png_viewers.append(viewer)
        except Exception as error:
            self.show_error("View covariance plot", error)

    def show_covariance_info(self, cov_index: int) -> None:
        """View ISO and reaction lists for covariance data."""
        covariance = self.backend.covariances[cov_index]
        cov_name = Path(covariance.input_path).stem
        dialog = DataListViewer(
            f"ISO–MT pairs for {cov_name}",
            covariance.iso_list,
            covariance.reac_list,
            self,
        )
        dialog.exec()

    def show_covariance_data(self, cov_index: int) -> None:
        """View covariance dataframe for a covariance entry."""
        covariance = self.backend.covariances[cov_index]
        DataFrameDialog(
            f"Covariance Data for {Path(covariance.input_path).stem}",
            covariance.cov_dataf,
            self,
        ).exec()

    def refresh_covariance_map(self, cov_index: int) -> None:
        """(Re)build the map of one covariance card (lazy: only computed while its drop-down is open)."""
        if cov_index >= len(self._covariance_sections):
            return
        section = self._covariance_sections[cov_index]
        if not section.is_expanded():
            return
        covariance = self.backend.covariances[cov_index]
        cached = self._cov_map_cache.get(id(covariance))
        if cached is None or cached[0] is not covariance:
            try:
                data = self.run_with_loading(
                    "Covariance map",
                    "Integrating covariance sub-matrices…",
                    lambda: build_cov_map(covariance),
                )
            except Exception as error:
                section.clear()
                self.show_error("Covariance map", error)
                return
            self._cov_map_cache[id(covariance)] = (covariance, data)
        else:
            data = cached[1]
        section.set_data(data, Path(covariance.input_path).name)

    def show_covariance_block(
        self, cov_index: int, h_pair: tuple[int, int], v_pair: tuple[int, int]
    ) -> None:
        """Plot one covariance sub-matrix (clicked cell of a covariance map) in a PNG viewer."""
        covariance = self.backend.covariances[cov_index]
        stem = Path(covariance.input_path).stem
        cache_path = (
            self.cache_dir
            / f"{stem}_block_{h_pair[0]}_{h_pair[1]}_{v_pair[0]}_{v_pair[1]}.png"
        )

        def task():
            try:
                covariance.plot_specific(
                    h_pair, v_pair, str(cache_path), format="png", dpi=200
                )
            except Exception as first_error:
                try:  # the block may only be stored in the transposed orientation
                    covariance.plot_specific(
                        v_pair, h_pair, str(cache_path), format="png", dpi=200
                    )
                except Exception:
                    raise first_error
            return str(cache_path)

        try:
            path = self.run_with_loading(
                "Creating plot", "Generating covariance block plot...", task
            )
            title = (
                pair_label(*h_pair)
                if h_pair == v_pair
                else f"{pair_label(*h_pair)} × {pair_label(*v_pair)}"
            )
            viewer = PngViewer(f"{stem} — {title}", path, self)
            viewer.show()
            self.png_viewers.append(viewer)
        except Exception as error:
            self.show_error("Covariance block plot", error)

    def define_covariance_ebins(self, cov_index: int, ebins: list[float]) -> None:
        covariance = self.backend.covariances[cov_index]
        covariance._e_bins = ebins

    def add_cases(self, benchmark: bool) -> None:
        paths, _ = QtWidgets.QFileDialog.getOpenFileNames(
            self,
            "Select SDF files",
            str(Path.cwd()),
            "SDF files (*.sdf);;All files (*)",
        )
        if not paths:
            return
        dialog = SdfImportDialog(len(paths), self)
        if dialog.exec() != QtWidgets.QDialog.Accepted:
            return
        options = dialog.get_options()
        try:

            def task():
                indices = self.role_indices(benchmark)[:]
                for path in paths:
                    self.backend.add_sdf(path, **options)
                    index = self.backend.case_index_for_path(path)
                    if index is not None and index not in indices:
                        indices.append(index)
                (
                    self.backend.set_benchmark_cases
                    if benchmark
                    else self.backend.set_application_cases
                )(indices)

            self.run_with_loading(
                "Loading SDF files", f"Loading {len(paths)} case(s)…", task
            )
            self.refresh_all()
            self.statusBar().showMessage(f"Added {len(paths)} case(s).", 5000)
        except Exception as error:
            self.show_error("Load SDF cases", error)

    def remove_role(self, benchmark: bool) -> None:
        table = self.benchmark_table if benchmark else self.application_table
        selected = {
            int(row.data(QtCore.Qt.UserRole))
            for row in table.selectionModel().selectedRows()
        }
        if selected:
            indices = [
                index for index in self.role_indices(benchmark) if index not in selected
            ]
            (
                self.backend.set_benchmark_cases
                if benchmark
                else self.backend.set_application_cases
            )(indices)
            self.refresh_all()

    def populate_benchmark_response(self) -> None:
        if (index := self.selected_role_index(True)) is not None:
            case = self.backend.cases[index]
            self.benchmark_response.setValue(case.resp_expe or 0.0)
            self.benchmark_sigma.setValue(case.sigma_resp_expe or 0.0)

    def set_benchmark_response(self) -> None:
        if (index := self.selected_role_index(True)) is None:
            QtWidgets.QMessageBox.information(
                self, "Benchmark data", "Select one benchmark case first."
            )
            return
        self.backend.update_benchmark_response(
            index, self.benchmark_response.value(), self.benchmark_sigma.value()
        )
        self.refresh_all()

    def add_covariance(self) -> None:
        """Load ND covariance data from a file or from a folder."""
        formats = [
            "auto",
            "coverx",
            "coverx_old",
            "coverx_text",
            "comac",
            "gendf",
            "xlsx",
        ]
        fmt, accepted = QtWidgets.QInputDialog.getItem(
            self,
            "Covariance format",
            "Format of the covariance data\n(comac = folder of files, coverx_old = big-endian binary):",
            formats,
            0,
            False,
        )
        if not accepted:
            return
        if fmt == "comac":
            use_folder = True
        elif fmt == "auto":
            box = QtWidgets.QMessageBox(self)
            box.setWindowTitle("Covariance source")
            box.setText("Load a single file or a folder of files?")
            file_button = box.addButton("File…", QtWidgets.QMessageBox.AcceptRole)
            folder_button = box.addButton("Folder…", QtWidgets.QMessageBox.AcceptRole)
            box.addButton(QtWidgets.QMessageBox.Cancel)
            box.exec()
            if box.clickedButton() not in (file_button, folder_button):
                return
            use_folder = box.clickedButton() is folder_button
        else:
            use_folder = False

        if use_folder:
            path = QtWidgets.QFileDialog.getExistingDirectory(
                self, "Load ND covariance data (folder)", str(Path.cwd())
            )
            if path and fmt == "auto":
                fmt = "comac"  # COMAC is the only folder-based format
        else:
            path, _ = QtWidgets.QFileDialog.getOpenFileName(
                self, "Load ND covariance data", str(Path.cwd())
            )
        if not path:
            return
        try:

            def task():
                self.backend.add_cov(path, fmt)

            self.run_with_loading(
                "Loading covariance", "Loading covariance data…", task
            )
            self.refresh_all()
            self.statusBar().showMessage(f"Covariance loaded: {Path(path).name}", 5000)
        except Exception as error:
            self.show_error("Load covariance data", error)

    def load_expe_correlations(self) -> None:
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self,
            "Load experimental correlation matrix",
            str(Path.cwd()),
            "Text/CSV files (*.csv *.txt *.dat);;All files (*)",
        )
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as matrix_file:
                rows = [
                    [
                        float(value)
                        for value in re.split(r"[,;\s]+", line.strip())
                        if value
                    ]
                    for line in matrix_file
                    if line.strip()
                ]
            self.assimilation_expe_corr = np.array(rows)
            self.assimilation_corr_label.setText(
                f"{Path(path).name} ({len(rows)}×{len(rows)})"
            )
        except Exception as error:
            self.show_error("Load experimental correlations", error)

    def populate_expe_correlations(self) -> None:
        """Get the experimental correlations matrix from self.expe_corr_table as a 2-D array for assimilation."""
        rows = self.expe_corr_table.rowCount()
        cols = self.expe_corr_table.columnCount()
        matrix = np.zeros((rows, cols))
        for i in range(rows):
            for j in range(cols):
                item = self.expe_corr_table.item(i, j)
                matrix[i, j] = float(item.text()) if item and item.text() else 0.0
        self.assimilation_expe_corr = matrix

    def clear_expe_correlations(self) -> None:
        self.assimilation_expe_corr = None
        self.assimilation_corr_label.setText("None (uncorrelated experiments)")

    def refresh_similarity_selector(self) -> None:
        indices = self.checked_case_indices(
            self.similarity_first
        ) + self.checked_case_indices(self.similarity_second)
        cov = self.similarity_cov.currentData()
        self.similarity_selector.set_pairs(
            self.backend.get_selection_pairs(indices, cov) if indices else []
        )

    def compute_similarity(self) -> None:
        first_indices = self.checked_case_indices(self.similarity_first)
        second_indices = self.checked_case_indices(self.similarity_second)
        covariance_index = self.similarity_cov.currentData()
        if not first_indices or not second_indices or covariance_index is None:
            QtWidgets.QMessageBox.warning(
                self,
                "Similarity indices",
                "Select at least one case in each set and one ND covariance dataset.",
            )
            return
        try:
            filters = self.similarity_selector.filters()
            self.similarity_results.clear()
            for first in first_indices:
                for second in second_indices:
                    self.similarity_results[(first, second)] = (
                        self.backend.compute_comparison(
                            first, second, covariance_index, **filters
                        )
                    )
            for metric, table in self.similarity_tables.items():
                table.clear()
                table.setRowCount(len(first_indices))
                table.setColumnCount(len(second_indices))
                table.setVerticalHeaderLabels(
                    [self.backend.cases[index].casename for index in first_indices]
                )
                table.setHorizontalHeaderLabels(
                    [self.backend.cases[index].casename for index in second_indices]
                )
                for row, first in enumerate(first_indices):
                    for column, second in enumerate(second_indices):
                        value = self.similarity_results[(first, second)][metric][
                            "total_value"
                        ]
                        item = QtWidgets.QTableWidgetItem(f"{value:.2E}")
                        item.setTextAlignment(QtCore.Qt.AlignCenter)
                        item.setData(QtCore.Qt.UserRole, (first, second, metric))
                        table.setItem(row, column, item)
                table.resizeColumnsToContents()
            self.similarity_detail.setText(
                f"Calculated {len(self.similarity_results)} case pair(s). Click any matrix cell to view its precise coefficient and decomposition."
            )
        except Exception as error:
            self.show_error("Calculate similarity matrices", error)

    def show_similarity_decomposition(self, row: int, column: int) -> None:
        metric = self.similarity_matrix_tabs.tabText(
            self.similarity_matrix_tabs.currentIndex()
        )
        item = self.similarity_tables[metric].item(row, column)
        if item is None:
            return
        first, second, metric = item.data(QtCore.Qt.UserRole)
        result = self.similarity_results[(first, second)][metric]
        exact = result["total_value"]
        first_name, second_name = (
            self.backend.cases[first].casename,
            self.backend.cases[second].casename,
        )
        dataframe = result.get("partial")
        if dataframe is None:
            dataframe = result.get("decomposition")
        self.similarity_detail.setText(
            f"{metric}({first_name}, {second_name}) = <b>{exact:.12g}</b>. Opening its decomposition."
        )
        DataFrameDialog(
            f"{metric} decomposition — {first_name} vs {second_name}", dataframe, self
        ).exec()

    def refresh_uncertainty_selector(self) -> None:
        application, covariance = (
            self.uncertainty_application.currentData(),
            self.uncertainty_cov.currentData(),
        )
        self.uncertainty_selector.set_pairs(
            self.backend.get_selection_pairs([application], covariance)
            if application is not None
            else []
        )

    def compute_uncertainty(self) -> None:
        application, covariance = (
            self.uncertainty_application.currentData(),
            self.uncertainty_cov.currentData(),
        )
        if application is None or covariance is None:
            QtWidgets.QMessageBox.warning(
                self,
                "Uncertainty propagation",
                "Select one application case and one ND covariance dataset.",
            )
            return
        try:

            def task():
                return self.backend.compute_uncertainty(
                    application, covariance, **self.uncertainty_selector.filters()
                )

            result = self.run_with_loading(
                "Computing uncertainty", "Calculating uncertainty propagation…", task
            )
            self.refresh_uncertainty_results_table()
            self.statusBar().showMessage(
                f"Uncertainty calculated: {result.value:.2f} pcm", 5000
            )
        except Exception as error:
            self.show_error("Uncertainty propagation", error)

    def show_uncertainty_report(self, result_index: int) -> None:
        """View uncertainty result in temp file (cached)."""
        if result_index >= len(self.backend.uncertainty_results):
            return
        result_entry = self.backend.uncertainty_results[result_index]
        result = result_entry["result"]
        appl_name = self.backend.cases[result_entry["application_index"]].casename
        cache_path = self.cache_dir / f"uncertainty_{result_index}.html"

        # Show options dialog
        dialog = ExportHtmlOptionsDialog(
            f"Plotting options for {appl_name}",
            self,
            isotopes=[iso for iso, _ in result.iso_reac_list],
        )
        if dialog.exec() != QtWidgets.QDialog.Accepted:
            return

        options = dialog.get_options()

        try:

            def task():
                result.export_to_html(str(cache_path), **options)
                return str(cache_path)

            result_path = self.run_with_loading(
                "Creating report", "Generating uncertainty report...", task
            )
            viewer = HtmlViewer(f"Uncertainty — {appl_name}", result_path, self)
            viewer.show()
            self.html_viewers.append(viewer)
        except Exception as error:
            self.show_error("View uncertainty result", error)

    def show_uncertainty_decomposition(self, result_index: int) -> None:
        if result_index >= len(self.backend.uncertainty_results):
            return
        result = self.backend.uncertainty_results[result_index]["result"]
        if result.decomposition is not None:
            DataFrameDialog(
                "Uncertainty decomposition", result.decomposition, self
            ).exec()
        else:
            QtWidgets.QMessageBox.information(
                self,
                "Uncertainty decomposition",
                "No decomposition available for this result.",
            )

    def refresh_assimilation_selector(self) -> None:
        application, covariance = (
            self.assimilation_application.currentData(),
            self.assimilation_cov.currentData(),
        )
        indices = (
            [application] if application is not None else []
        ) + self.backend.benchmark_indices
        self.assimilation_selector.set_pairs(
            self.backend.get_selection_pairs(indices, covariance) if indices else []
        )

    def compute_assimilation(self) -> None:
        application, covariance = (
            self.assimilation_application.currentData(),
            self.assimilation_cov.currentData(),
        )
        benchmark_indices = self.checked_case_indices(self.assimilation_benchmarks)
        if application is None or covariance is None or not benchmark_indices:
            QtWidgets.QMessageBox.warning(
                self,
                "GLLSM assimilation",
                "Select an application case, ND covariance data and at least one benchmark.",
            )
            return
        incomplete = [
            self.backend.cases[index].casename
            for index in benchmark_indices
            if self.backend.cases[index].resp_expe is None
            or self.backend.cases[index].sigma_resp_expe is None
        ]
        if incomplete:
            QtWidgets.QMessageBox.warning(
                self,
                "GLLSM assimilation",
                "Experimental response data are required for: " + ", ".join(incomplete),
            )
            return
        try:

            def task():
                filters = self.assimilation_selector.filters()
                return self.backend.compute_assimilation(
                    application,
                    benchmark_indices,
                    covariance,
                    Ck_threshold=self.assimilation_ck.value() or None,
                    targetted_chi2=self.assimilation_chi2.value() or None,
                    MOS=self.assimilation_mos.value(),
                    filtering_chi2_method=self.assimilation_chi2_method.currentText(),
                    expe_correlations=self.assimilation_expe_corr,
                    **filters,
                )

            result = self.run_with_loading(
                "Running assimilation", "Computing GLLSM assimilation…", task
            )
            self.refresh_assimilation_results_table()

            case_name = self.backend.cases[application].casename
            self.statusBar().showMessage(
                f"✓ Assimilation complete for {case_name} — Use table buttons to view report or plot",
                5000,
            )
        except Exception as error:
            self.show_error("GLLSM assimilation", error)

    def show_assimilation_report(self, result_index: int) -> None:
        """View assimilation report in temp file (cached)."""
        if result_index >= len(self.backend.assimilation_results):
            return
        result_entry = self.backend.assimilation_results[result_index]
        result = result_entry["result"]
        appl_name = self.backend.cases[result_entry["application_index"]].casename
        cache_path = self.cache_dir / f"assimilation_{result_index}.html"

        dialog = ExportHtmlOptionsDialog(
            f"Report options for {appl_name}",
            self,
            isotopes=[iso for iso, _ in result.iso_reac_list],
        )
        if dialog.exec() != QtWidgets.QDialog.Accepted:
            return
        options = dialog.get_options()

        try:

            def task():
                result.export_to_html(str(cache_path), **options)
                return str(cache_path)

            result_path = self.run_with_loading(
                "Creating report", "Generating assimilation report...", task
            )
            viewer = HtmlViewer(f"GLLSM Assimilation — {appl_name}", result_path, self)
            viewer.show()
            self.html_viewers.append(viewer)
        except Exception as error:
            self.show_error("View assimilation report", error)

    def show_assimilation_plot(self, result_index: int) -> None:
        """Generate and show static plot of delta_mu (ND adjustment profiles)."""
        if result_index >= len(self.backend.assimilation_results):
            return
        result_entry = self.backend.assimilation_results[result_index]
        result = result_entry["result"]
        appl_name = self.backend.cases[result_entry["application_index"]].casename
        self._show_static_plot(
            appl_name,
            result.iso_reac_list,
            {
                "profiles": result.plot_delta_mu_profiles,
                "integrals": result.plot_delta_mu_integrals,
            },
            f"assimilation_{result_index}",
            units=False,
        )

    def show_assimilation_delta_mu(self, result_index: int) -> None:
        """Show delta_mu as a table: one row per iso-reac pair, DELTA_MU = that pair's sub-vector."""
        if result_index >= len(self.backend.assimilation_results):
            return
        result_entry = self.backend.assimilation_results[result_index]
        appl_name = self.backend.cases[result_entry["application_index"]].casename
        try:
            headers, rows = delta_mu_table(result_entry["result"])
        except Exception as error:
            self.show_error("Delta μ table", error)
            return
        TableDialog(
            f"Nuclear data adjustment from GLLSM — {appl_name}",
            headers,
            rows,
            self,
            export_name="delta_mu.csv",
        ).exec()

    def show_assimilation_details(self, result_index: int) -> None:
        """Show detailed panel for assimilation with data exploration and export options."""
        if result_index >= len(self.backend.assimilation_results):
            return
        result_entry = self.backend.assimilation_results[result_index]
        result = result_entry["result"]
        appl_name = self.backend.cases[result_entry["application_index"]].casename

        # Create details window
        details_window = QtWidgets.QMainWindow()
        details_window.setWindowTitle(f"Assimilation Details — {appl_name}")
        details_window.resize(1000, 700)

        central = QtWidgets.QWidget()
        details_window.setCentralWidget(central)
        layout = QtWidgets.QVBoxLayout(central)

        # Create tabs for different data
        tabs = QtWidgets.QTabWidget()

        # Tab 1: Summary
        summary_widget = QtWidgets.QWidget()
        summary_layout = QtWidgets.QVBoxLayout(summary_widget)
        summary_text = QtWidgets.QTextEdit()
        summary_text.setReadOnly(True)
        summary_text.setFont(QtGui.QFont("Courier", 9))

        summary_content = f"""
ASSIMILATION SUMMARY
{"="*60}
Application case: {appl_name}
Number of benchmarks: {len(result_entry["benchmark_indices"])}
ND covariance: {Path(self.backend.cov_paths[result_entry["covariance_index"]]).name}

RESULTS:
  Prior χ²: {result.prior_chi2:.6f}
  Posterior χ²: {result.post_chi2:.6f}
  
  Prior uncertainty: {result.prior_uncertainty.value:.2f} pcm
  Posterior uncertainty: {result.post_uncertainty.value:.2f} pcm
  
  Bias: {result.bias.value:.2f} pcm
  Bias std: {result.bias_std:.6f}
  
USL RESULTS:
  GLLSM calc. margin: {result.USL_gllsm.get('calculational_margin', 'N/A')}
  Parametric calc. margin: {result.USL_parametric.get('calculational_margin', 'N/A')}
  Nonparametric calc. margin: {result.USL_nonparametric.get('calculational_margin', 'N/A')}
  Whisper calc. margin: {result.USL_whisper.get('calculational_margin', 'N/A')}
  Trending calc. margin: {result.USL_trending.get('calculational_margin', 'N/A')}

FILTERS APPLIED:
  Isotopes: {result.iso_list if result.iso_list else 'All'}
  Reactions: {result.reac_list if result.reac_list else 'All'}
  Iso-Reaction pairs: {len(result.iso_reac_list)} pairs
"""
        summary_text.setText(summary_content)
        summary_layout.addWidget(summary_text)
        tabs.addTab(summary_widget, "Summary")

        # Tab 2: Bench list (DataFrame)
        bench_widget = QtWidgets.QWidget()
        bench_layout = QtWidgets.QVBoxLayout(bench_widget)
        bench_table = QtWidgets.QTableWidget()
        modernize_table(bench_table)

        bench_df = result.bench_list
        bench_table.setRowCount(len(bench_df))
        bench_table.setColumnCount(len(bench_df.columns))
        bench_table.setHorizontalHeaderLabels(bench_df.columns.tolist())

        for row, (_, row_data) in enumerate(bench_df.iterrows()):
            for col, value in enumerate(row_data):
                item = QtWidgets.QTableWidgetItem(str(value))
                bench_table.setItem(row, col, item)

        bench_table.resizeColumnsToContents()
        bench_layout.addWidget(bench_table)
        tabs.addTab(bench_widget, "Benchmark List")

        # Tab 3: Iso-Reac list
        iso_reac_widget = QtWidgets.QWidget()
        iso_reac_layout = QtWidgets.QVBoxLayout(iso_reac_widget)
        iso_reac_text = QtWidgets.QTextEdit()
        iso_reac_text.setReadOnly(True)
        iso_reac_text.setFont(QtGui.QFont("Courier", 9))

        iso_reac_content = "Isotope-Reaction Pairs:\n" + "-" * 60 + "\n"
        for iso, reac in result.iso_reac_list:
            iso_reac_content += f"  ({iso}, {reac})\n"
        iso_reac_text.setText(iso_reac_content)
        iso_reac_layout.addWidget(iso_reac_text)
        tabs.addTab(iso_reac_widget, "Iso-Reac Pairs")

        # Tab 4: Vector/Matrix info
        info_widget = QtWidgets.QWidget()
        info_layout = QtWidgets.QVBoxLayout(info_widget)
        info_text = QtWidgets.QTextEdit()
        info_text.setReadOnly(True)
        info_text.setFont(QtGui.QFont("Courier", 9))

        import numpy as np

        info_content = f"""
DATA STRUCTURES:
{"="*60}
delta_mu (adjustment vector):
  Shape: {result.delta_mu.shape}
  Min: {np.min(result.delta_mu):.6e}
  Max: {np.max(result.delta_mu):.6e}
  Mean: {np.mean(result.delta_mu):.6e}
  Std: {np.std(result.delta_mu):.6e}

cov_mat_delta (covariance of adjustment):
  Shape: {result.cov_mat_delta.shape}
  Type: {"sparse" if hasattr(result.cov_mat_delta, "toarray") else "dense"}
  Min: {np.min(result.cov_mat_delta.toarray() if hasattr(result.cov_mat_delta, "toarray") else result.cov_mat_delta):.6e}
  Max: {np.max(result.cov_mat_delta.toarray() if hasattr(result.cov_mat_delta, "toarray") else result.cov_mat_delta):.6e}

Prior covariance:
  Shape: {result.cov_mat.shape}

Benchmark sensitivity matrix:
  Shape: {result.bench_sensi_mat.shape}
"""
        info_text.setText(info_content)
        info_layout.addWidget(info_text)
        tabs.addTab(info_widget, "Data Info")

        layout.addWidget(tabs, 1)

        # Export buttons
        export_group = QtWidgets.QGroupBox("Export data")
        export_layout = QtWidgets.QHBoxLayout(export_group)

        def export_delta_mu():
            path, _ = QtWidgets.QFileDialog.getSaveFileName(
                self, "Export delta_mu", "delta_mu.csv", "CSV files (*.csv)"
            )
            if path:
                try:
                    self.backend.export_assimilation_delta_mu(result_index, path)
                    self.statusBar().showMessage(f"delta_mu exported: {path}", 5000)
                except Exception as error:
                    self.show_error("Export delta_mu", error)

        def export_cov_mat():
            path, _ = QtWidgets.QFileDialog.getSaveFileName(
                self, "Export cov_mat_delta", "cov_mat_delta.csv", "CSV files (*.csv)"
            )
            if path:
                try:
                    self.backend.export_assimilation_cov_mat_delta(result_index, path)
                    self.statusBar().showMessage(
                        f"cov_mat_delta exported: {path}", 5000
                    )
                except Exception as error:
                    self.show_error("Export cov_mat_delta", error)

        def export_bench_list():
            path, _ = QtWidgets.QFileDialog.getSaveFileName(
                self, "Export bench_list", "bench_list.csv", "CSV files (*.csv)"
            )
            if path:
                try:
                    self.backend.export_assimilation_bench_list(result_index, path)
                    self.statusBar().showMessage(f"bench_list exported: {path}", 5000)
                except Exception as error:
                    self.show_error("Export bench_list", error)

        def export_iso_reac():
            path, _ = QtWidgets.QFileDialog.getSaveFileName(
                self,
                "Export iso_reac_list",
                "iso_reac_list.json",
                "JSON files (*.json)",
            )
            if path:
                try:
                    self.backend.export_assimilation_iso_reac_list(result_index, path)
                    self.statusBar().showMessage(
                        f"iso_reac_list exported: {path}", 5000
                    )
                except Exception as error:
                    self.show_error("Export iso_reac_list", error)

        delta_mu_btn = QtWidgets.QPushButton("Export delta_mu (CSV)")
        delta_mu_btn.clicked.connect(export_delta_mu)
        export_layout.addWidget(delta_mu_btn)

        cov_mat_btn = QtWidgets.QPushButton("Export cov_mat_delta (CSV)")
        cov_mat_btn.clicked.connect(export_cov_mat)
        export_layout.addWidget(cov_mat_btn)

        bench_btn = QtWidgets.QPushButton("Export bench_list (CSV)")
        bench_btn.clicked.connect(export_bench_list)
        export_layout.addWidget(bench_btn)

        iso_reac_btn = QtWidgets.QPushButton("Export iso_reac_list (JSON)")
        iso_reac_btn.clicked.connect(export_iso_reac)
        export_layout.addWidget(iso_reac_btn)

        export_layout.addStretch()
        layout.addWidget(export_group)

        details_window.show()
        self.detail_windows.append(details_window)

    def save_project(self) -> None:
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Save project", "calins_project.json", "JSON files (*.json)"
        )
        if path:
            try:
                self.backend.save_state(path)
                self.statusBar().showMessage(f"Project saved: {path}", 5000)
            except Exception as error:
                self.show_error("Save project", error)

    def load_project(self) -> None:
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "Open project", str(Path.cwd()), "JSON files (*.json)"
        )
        if path:
            try:

                def task():
                    self.backend.load_state(path)

                self.run_with_loading("Loading project", "Loading project data…", task)
                self.refresh_all()
                self.statusBar().showMessage(f"Project loaded: {path}", 5000)
            except Exception as error:
                self.show_error("Open project", error)
                self.show_error("Open project", error)

    def show_error(self, title: str, error: Exception) -> None:
        QtWidgets.QMessageBox.critical(
            self, title, f"{error}\n\n{traceback.format_exc()}"
        )


def run() -> None:
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
    apply_theme(app)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    run()
