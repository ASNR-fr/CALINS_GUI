"""
Covariance map viewer (PySide6).

A thin, horizontally scrollable strip:
  * header : category band / isotope band / MT-number band
  * row 0  : integral of each (isotope, reaction) auto-covariance block  -> relative std dev (%)
  * rows 1+: integrals of the cross-covariance blocks of that pair with other pairs,
             compressed towards row 0 (strongest first). The y axis has no meaning
             other than "this is a co-variance".

Hover a cell -> tooltip naming the pair(s). Click a cell -> ``blockActivated(pair_h, pair_v)``.

Usage (see gui.py):
    section = CovarianceMapSection(iso_name=..., reac_name=...)
    section.blockActivated.connect(lambda h, v: ...)
    section.set_data(cov_map_data, title="ENDF_B8.cov")
"""

from __future__ import annotations

import html
from typing import Callable

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt, Signal

from .cov_map_data import CATEGORY_NAMES, CovMapData

# STYLE: category band colors, empty cell color, geometry (pixels)
CATEGORY_COLORS = ["#c9dff0", "#d6ead2", "#f3e0c2", "#e2e2e2"]
EMPTY_CELL = QtGui.QColor("#e6eaee")
CAT_H, ISO_H, MT_H, GAP, TAIL = 16, 50, 30, 6, 10
AUTO_CMAP, CROSS_CMAP = "YlOrRd", "RdBu_r"


def _lut(name: str) -> list[QtGui.QColor]:
    from matplotlib import colormaps

    rgba = (colormaps[name](np.linspace(0, 1, 256)) * 255).astype(int)
    return [QtGui.QColor(int(r), int(g), int(b)) for r, g, b, _ in rgba]


class _Legend(QtWidgets.QWidget):
    """Tiny colour-bar legend."""

    def __init__(self, lut: list[QtGui.QColor], parent=None):
        super().__init__(parent)
        self.lut, self.title, self.lo, self.hi = lut, "", "", ""
        self.setFixedSize(150, 30)

    def set_scale(self, title: str, lo: str, hi: str) -> None:
        self.title, self.lo, self.hi = title, lo, hi
        self.update()

    def paintEvent(self, _event) -> None:
        p = QtGui.QPainter(self)
        f = p.font()
        f.setPointSize(7)
        p.setFont(f)
        p.setPen(QtGui.QColor("#1c4d72"))
        p.drawText(0, 9, self.title)
        bar = QtCore.QRect(0, 12, self.width() - 1, 7)
        grad = QtGui.QLinearGradient(bar.left(), 0, bar.right(), 0)
        for i in range(0, 256, 15):
            grad.setColorAt(i / 255, self.lut[i])
        grad.setColorAt(1, self.lut[255])
        p.fillRect(bar, grad)
        p.setPen(QtGui.QColor("#444"))
        p.drawText(0, 29, self.lo)
        p.drawText(
            QtCore.QRect(0, 20, self.width(), 10),
            Qt.AlignRight | Qt.AlignVCenter,
            self.hi,
        )


class _HScrollArea(QtWidgets.QScrollArea):
    """Scroll area whose mouse wheel scrolls horizontally."""

    def wheelEvent(self, event) -> None:
        d = event.angleDelta()
        bar = self.horizontalScrollBar()
        bar.setValue(bar.value() - (d.x() or d.y()))
        event.accept()


class _RowLabels(QtWidgets.QWidget):
    """Fixed left column naming the rows of the canvas."""

    def __init__(self, canvas: "CovarianceMapCanvas", parent=None):
        super().__init__(parent)
        self.canvas = canvas
        self.setFixedWidth(78)

    def paintEvent(self, _event) -> None:
        c = self.canvas
        p = QtGui.QPainter(self)
        f = p.font()
        f.setPointSize(7)
        p.setFont(f)
        p.setPen(QtGui.QColor("#1c4d72"))
        flags = Qt.AlignRight | Qt.AlignVCenter
        w = self.width() - 4
        p.drawText(QtCore.QRect(0, 0, w, CAT_H), flags, "Category")
        p.drawText(QtCore.QRect(0, CAT_H, w, ISO_H), flags, "Isotope")
        p.drawText(QtCore.QRect(0, CAT_H + ISO_H, w, MT_H), flags, "MT")
        y0 = c.row0_y()
        p.drawText(QtCore.QRect(0, y0, w, c.cell_h), flags, "Auto-variance")
        if c.visible_rows():
            p.drawText(
                QtCore.QRect(0, c.cross_y(), w, c.cell_h * c.visible_rows()),
                flags,
                "Cross-variances",
            )


class CovarianceMapCanvas(QtWidgets.QWidget):
    """Custom-painted strip. Only the exposed part is painted, so thousands of columns stay fast."""

    blockActivated = Signal(tuple, tuple)  # (pair_h, pair_v)

    def __init__(
        self,
        iso_name: Callable[[int], str],
        reac_name: Callable[[int], str],
        parent=None,
    ):
        super().__init__(parent)
        self.iso_name, self.reac_name = iso_name, reac_name
        self.data: CovMapData | None = None
        self.ebins: list[float] = []
        self.cell_w = self.cell_h = 12
        self.max_rows = 6
        self.cross_mode = "corr"  # "corr" | "cov"
        self.log_scale = True
        self.scroll_x = 0
        self._hover: tuple[int, int] | None = None
        self._auto_lut, self._cross_lut = _lut(AUTO_CMAP), _lut(CROSS_CMAP)
        self._auto_idx = np.zeros(0, dtype=int)
        self._cross_vis: list[list[tuple]] = []
        self._cat_spans: list[tuple[int, int, int]] = []
        self._iso_spans: list[tuple[int, int, int]] = []
        self.scales = {"auto": (0.0, 1.0), "cross": (0.0, 1.0)}
        self.setMouseTracking(True)
        self.setAutoFillBackground(True)
        self.setBackgroundRole(QtGui.QPalette.Base)

    # ------------------------------------------------------------------ geometry helpers
    def row0_y(self) -> int:
        return CAT_H + ISO_H + MT_H + 2

    def cross_y(self) -> int:
        return self.row0_y() + self.cell_h + GAP

    def visible_rows(self) -> int:
        if not self._cross_vis:
            return 0
        return max((len(c) for c in self._cross_vis), default=0)

    # ------------------------------------------------------------------ data / settings
    def set_data(self, data: CovMapData | None) -> None:
        self.data = data
        self.ebins = data.ebins if data is not None else []
        self._hover = None
        self._cat_spans, self._iso_spans = [], []
        if data is not None:
            self._cat_spans = self._spans([c for c in data.categories])
            self._iso_spans = self._spans([p[0] for p in data.pairs])
        self.recolor()

    @staticmethod
    def _spans(keys: list) -> list[tuple]:
        spans, start = [], 0
        for i in range(1, len(keys) + 1):
            if i == len(keys) or keys[i] != keys[start]:
                spans.append((keys[start], start, i - 1))
                start = i
        return spans

    def recolor(self) -> None:
        """Recompute colour indices and canvas size after any setting change."""
        d = self.data
        if d is None or not len(d.pairs):
            self._auto_idx, self._cross_vis = np.zeros(0, dtype=int), []
            self.setFixedSize(10, CAT_H + ISO_H + MT_H + 40)
            self.update()
            return
        # Compute auto sigma percentiles and set color scales
        sigma = d.auto_sigma_percent()
        finite = sigma[np.isfinite(sigma) & (sigma > 0)]
        hi = (
            float(np.percentile(finite, 99.5))
            if len(finite) > 200
            else (float(finite.max()) if len(finite) else 1.0)
        )
        lo = max(hi * 1e-3, float(finite.min())) if len(finite) else 1e-3
        self.scales["auto"] = (lo, hi)

        # Function to map auto sigma values to color indices
        def auto_t(v: float) -> float:
            if not np.isfinite(v):
                return -1.0
            if self.log_scale:
                v = max(v, lo)
                return float(
                    np.clip(
                        (np.log10(v) - np.log10(lo))
                        / max(np.log10(hi) - np.log10(lo), 1e-12),
                        0,
                        1,
                    )
                )
            return float(np.clip(v / hi, 0, 1))

        # Map auto sigma values to color indices for all pairs
        self._auto_idx = np.array(
            [-1 if (t := auto_t(v)) < 0 else int(round(t * 255)) for v in sigma]
        )

        # Compute cross covariance values and set color scales
        cross_pc = d.auto_cov_percent()
        all_cov = [abs(c.cov_sum) for cells in cross_pc for c in cells]
        cov_hi = max(all_cov) if all_cov and max(all_cov) > 0 else 1.0
        self.scales["cross"] = (
            (-1.0, 1.0) if self.cross_mode == "corr" else (-cov_hi, cov_hi)
        )

        # Function to map cross covariance values to color indices
        def cross_t(c) -> float:
            if self.cross_mode == "corr":
                if not np.isfinite(c.corr):
                    return 0.5
                return float(np.clip((c.corr + 1) / 2, 0, 1))
            v = c.cov_sum
            if self.log_scale:
                low = cov_hi * 1e-3
                s = np.sign(v) * np.log10(1 + abs(v) / low) / np.log10(1 + cov_hi / low)
            else:
                s = v / cov_hi
            return float(np.clip((s + 1) / 2, 0, 1))

        # Map cross covariance values to color indices for all cross cells
        self._cross_vis = []
        for cells in cross_pc:
            ordered = (
                cells
                if self.cross_mode == "corr"
                else sorted(cells, key=lambda c: -abs(c.cov_sum))
            )
            self._cross_vis.append(
                [(c, int(round(cross_t(c) * 255))) for c in ordered[: self.max_rows]]
            )

        # Set the fixed size of the widget based on the number of pairs and cross cells
        width = len(d.pairs) * self.cell_w + 2
        height = self.cross_y() + max(self.visible_rows(), 1) * self.cell_h + TAIL
        self.setFixedSize(width, height)
        self.updateGeometry()
        self.update()
        self.parent_geometry_changed()

    def parent_geometry_changed(self) -> None:
        """Hook: the section resizes its scroll area / label column when the canvas size changes."""

    def column_x(self, col: int) -> int:
        return col * self.cell_w

    # ------------------------------------------------------------------ painting
    def paintEvent(self, event) -> None:
        # Paint the covariance map, including category, isotope, MT bands, and cells
        d = self.data
        if d is None or not len(d.pairs):
            return
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.TextAntialiasing)
        small = QtGui.QFont(self.font())
        small.setPointSize(7)
        p.setFont(small)
        fm = QtGui.QFontMetrics(small)

        # Determine the visible range of columns based on the event rectangle
        cw, ch = self.cell_w, self.cell_h
        rect = event.rect()
        c0 = max(0, rect.left() // cw - 1)
        c1 = min(len(d.pairs) - 1, rect.right() // cw + 1)

        # --- category band (label sticks to the left edge of the viewport)
        for cat, a, b in self._cat_spans:
            # Skip category spans that are outside the visible range
            if b < c0 or a > c1:
                continue
            # Compute the x coordinates for the category span
            x0, x1 = a * cw, (b + 1) * cw
            p.fillRect(
                QtCore.QRect(x0, 0, x1 - x0, CAT_H - 1),
                QtGui.QColor(CATEGORY_COLORS[cat]),
            )
            text = fm.elidedText(
                CATEGORY_NAMES[cat], Qt.ElideRight, max(x1 - x0 - 8, 10)
            )
            tx = min(max(x0, self.scroll_x) + 4, x1 - fm.horizontalAdvance(text) - 4)
            p.setPen(QtGui.QColor("#1c4d72"))
            p.drawText(max(tx, x0 + 2), CAT_H - 5, text)

        # --- isotope band
        for k, (iso, a, b) in enumerate(self._iso_spans):
            if b < c0 or a > c1:
                continue
            x0, x1 = a * cw, (b + 1) * cw
            band = QtCore.QRect(x0, CAT_H, x1 - x0, ISO_H - 1)
            p.fillRect(band, QtGui.QColor("#f1f5f9" if k % 2 == 0 else "#e4ebf2"))
            p.setPen(QtGui.QColor("#222"))
            name = self.iso_name(iso)
            if fm.horizontalAdvance(name) + 4 <= x1 - x0:
                p.drawText(band, Qt.AlignHCenter | Qt.AlignBottom, name)
            else:
                p.save()
                p.translate(
                    (x0 + x1) / 2 + fm.height() / 2 - fm.descent(), CAT_H + ISO_H - 4
                )
                p.rotate(-90)
                p.drawText(0, 0, fm.elidedText(name, Qt.ElideRight, ISO_H - 6))
                p.restore()
            p.setPen(QtGui.QPen(QtGui.QColor("#c6d2dc"), 1))
            p.drawLine(x0, CAT_H, x0, self.height() - TAIL)  # group separator

        # --- MT band + cells
        y0, yc = self.row0_y(), self.cross_y()
        for col in range(c0, c1 + 1):
            x = col * cw
            # Draw the MT band text if the cell width is sufficient4
            if cw >= 8:
                p.setPen(QtGui.QColor("#444"))
                p.save()
                p.translate(
                    x + cw / 2 + fm.height() / 2 - fm.descent(),
                    CAT_H + ISO_H + MT_H - 2,
                )
                p.rotate(-90)
                p.drawText(0, 0, str(d.pairs[col][1]))
                p.restore()
            # Fill the auto-covariance cell with the appropriate color
            idx = self._auto_idx[col]
            p.fillRect(
                QtCore.QRect(x, y0, cw - 1, ch - 1),
                self._auto_lut[idx] if idx >= 0 else EMPTY_CELL,
            )
            # Fill the cross-covariance cells with the appropriate colors
            vis = self._cross_vis[col]
            for r, (cell, lut_i) in enumerate(vis):
                p.fillRect(
                    QtCore.QRect(x, yc + r * ch, cw - 1, ch - 1), self._cross_lut[lut_i]
                )
            hidden = len(d.cross[col]) - len(vis)
            if hidden > 0 and vis:  # marker: more co-variances than visible rows
                p.fillRect(
                    QtCore.QRect(x + 1, yc + len(vis) * ch, cw - 3, 3),
                    QtGui.QColor("#1c4d72"),
                )

        # --- hover highlight
        if self._hover is not None:
            col, row = self._hover
            if 0 <= col < len(d.pairs):
                x = col * cw
                p.fillRect(
                    QtCore.QRect(x, CAT_H, cw - 1, ISO_H + MT_H),
                    QtGui.QColor(66, 151, 200, 70),
                )
                y = y0 if row == 0 else yc + (row - 1) * ch
                p.setPen(QtGui.QPen(QtGui.QColor("#1c4d72"), 2))
                p.setBrush(Qt.NoBrush)
                p.drawRect(QtCore.QRect(x, y, cw - 2, ch - 2))

    # ------------------------------------------------------------------ interaction
    def _hit(self, pos: QtCore.QPoint) -> tuple[int, int] | None:
        d = self.data
        if d is None or not len(d.pairs):
            return None
        col = pos.x() // self.cell_w
        if not 0 <= col < len(d.pairs):
            return None
        y0, yc = self.row0_y(), self.cross_y()
        if CAT_H <= pos.y() < y0:
            return col, -1  # header
        if y0 <= pos.y() < y0 + self.cell_h:
            return col, 0
        if pos.y() >= yc:
            row = (pos.y() - yc) // self.cell_h
            if row < len(self._cross_vis[col]):
                return col, row + 1
        return None

    def _label(self, pair: tuple[int, int]) -> str:
        return f"<b>{html.escape(self.iso_name(pair[0]))} — {html.escape(self.reac_name(pair[1]))}</b> <span style='color:#666'>[ISO {pair[0]}, MT {pair[1]}]</span>"

    def _tooltip(self, col: int, row: int) -> str:
        d = self.data
        pair = d.pairs[col]
        if row == -1:
            n = len(d.cross[col])
            return f"{self._label(pair)}<br>{n} cross-covariance block(s)"
        if row == 0:
            s = d.auto_sum[col]
            if not np.isfinite(s):
                return f"{self._label(pair)}<br>no auto-covariance block"
            return (
                f"{self._label(pair)}<br>Average σ over energy bins<br>"
                f"σ avg. = {100 * np.sqrt(max(s, 0)):.3g} %<br><i>Click: plot the block</i>"
            )
        cell, _ = self._cross_vis[col][row - 1]
        other = d.pairs[cell.partner]
        corr = f"{cell.corr:.3f}" if np.isfinite(cell.corr) else "n/a"
        more = len(d.cross[col]) - len(self._cross_vis[col])
        tail = (
            f"<br><span style='color:#666'>+{more} more hidden — raise “Rows”</span>"
            if more > 0 and row == len(self._cross_vis[col])
            else ""
        )
        return (
            f"{self._label(pair)}<br>× {self._label(other)}<br>"
            f"Avg. correlation: {corr}<br>Avg. σ (%): {cell.cov_sum:.3g}<br><i>Click: plot the block</i>{tail}"
        )

    def mouseMoveEvent(self, event) -> None:
        hit = self._hit(event.position().toPoint())
        if hit != self._hover:
            self._hover = hit
            self.update()
        if hit is None:
            QtWidgets.QToolTip.hideText()
            self.unsetCursor()
            return
        self.setCursor(Qt.PointingHandCursor if hit[1] >= 0 else Qt.ArrowCursor)
        QtWidgets.QToolTip.showText(
            event.globalPosition().toPoint(), self._tooltip(*hit), self
        )

    def leaveEvent(self, _event) -> None:
        self._hover = None
        self.update()

    def mousePressEvent(self, event) -> None:
        if event.button() != Qt.LeftButton or self.data is None:
            return
        hit = self._hit(event.position().toPoint())
        if hit is None or hit[1] < 0:
            return
        col, row = hit
        pair = self.data.pairs[col]
        if row == 0:
            self.blockActivated.emit(pair, pair)
        else:
            cell, _ = self._cross_vis[col][row - 1]
            self.blockActivated.emit(
                pair, self.data.pairs[cell.partner]
            )  # h = column pair, v = partner


class CovarianceMapSection(QtWidgets.QWidget):
    """Collapsible section ("dropdown") hosting the controls + the scrollable canvas."""

    blockActivated = Signal(tuple, tuple)
    ebinsDefined = Signal(list)
    toggled = Signal(bool)

    def __init__(
        self,
        iso_name: Callable[[int], str] | None = None,
        reac_name: Callable[[int], str] | None = None,
        parent=None,
        external_toggle: bool = False,
    ):
        """external_toggle=True: ``toggle_btn`` is NOT laid out here; the owner places it (e.g. in a card header)."""
        super().__init__(parent)
        iso_name = iso_name or str
        reac_name = reac_name or (lambda r: f"MT {r}")
        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(2)

        self.toggle_btn = QtWidgets.QToolButton()
        self.toggle_btn.setCheckable(True)
        self.toggle_btn.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.toggle_btn.setArrowType(Qt.RightArrow)
        self.toggle_btn.setText(" Covariance map (integral of each sub-matrix)")
        self.toggle_btn.setToolTip(
            "Show/hide a compact map of where the covariance data lives and how large it is"
        )
        self.toggle_btn.toggled.connect(self._on_toggled)
        if not external_toggle:
            outer.addWidget(self.toggle_btn, 0, Qt.AlignLeft)

        self.body = QtWidgets.QWidget()
        body = QtWidgets.QVBoxLayout(self.body)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(3)

        # --- controls
        bar = QtWidgets.QHBoxLayout()
        self.mode_combo = QtWidgets.QComboBox()
        self.mode_combo.addItem("Correlation", "corr")
        self.mode_combo.addItem("Covariance", "cov")
        self.log_check = QtWidgets.QCheckBox("Log colours")
        self.log_check.setLayoutDirection(Qt.RightToLeft)
        self.log_check.setChecked(True)
        self.rows_spin = QtWidgets.QSpinBox()
        self.rows_spin.setRange(1, 40)
        self.rows_spin.setValue(6)
        self.size_spin = QtWidgets.QSpinBox()
        self.size_spin.setRange(5, 40)
        self.size_spin.setValue(12)
        self.goto_combo = QtWidgets.QComboBox()
        self.goto_combo.setMinimumWidth(110)
        self.goto_combo.setToolTip("Jump to an isotope")
        self.info_label = QtWidgets.QLabel("")
        self.info_label.setStyleSheet("color:#555;")
        self.legend_auto = _Legend(_lut(AUTO_CMAP))
        self.legend_cross = _Legend(_lut(CROSS_CMAP))
        for label, widget in (
            ("Co-variance cells:", self.mode_combo),
            (None, self.log_check),
            ("Max rows:", self.rows_spin),
            ("Cell size:", self.size_spin),
            ("Go to:", self.goto_combo),
        ):
            if label:
                bar.addWidget(QtWidgets.QLabel(label))
            bar.addWidget(widget)
        bar.addSpacing(10)
        bar.addWidget(self.legend_auto)
        bar.addWidget(self.legend_cross)
        bar.addWidget(self.info_label, 1)
        body.addLayout(bar)

        bar_ebins = QtWidgets.QHBoxLayout()
        bar_ebins.addWidget(QtWidgets.QLabel("Energy bins:"))
        self.ebins = QtWidgets.QTextEdit()
        # Scrollable QLineEdit for energy bins
        # self.ebins.setInputMask("")
        self.ebins.setToolTip(
            "Define the energy bins (in eV) for the covariance map, separated by commas."
        )
        bar_ebins.addWidget(self.ebins)
        # bar_ebins.addStretch()
        # self.ebins.setDragEnabled(True)
        # Stretch QLineEdit to fit text
        # self.ebins.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        body.addLayout(bar_ebins)

        # --- canvas
        self.canvas = CovarianceMapCanvas(iso_name, reac_name)
        self.canvas.parent_geometry_changed = self._sync_heights
        self.labels = _RowLabels(self.canvas)
        self.scroll = _HScrollArea()
        self.scroll.setWidget(self.canvas)
        self.scroll.setWidgetResizable(False)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        self.scroll.horizontalScrollBar().valueChanged.connect(self._on_scroll)
        row = QtWidgets.QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        row.addWidget(self.labels, 0, Qt.AlignTop)
        row.addWidget(self.scroll, 1)
        body.addLayout(row)

        self.placeholder = QtWidgets.QLabel("No covariance data selected.")
        self.placeholder.setStyleSheet("color:#777; padding:6px;")
        body.addWidget(self.placeholder)
        outer.addWidget(self.body)
        self.body.setVisible(False)

        self.canvas.blockActivated.connect(self.blockActivated)
        self.mode_combo.currentIndexChanged.connect(self._settings_changed)
        self.log_check.toggled.connect(self._settings_changed)
        self.rows_spin.valueChanged.connect(self._settings_changed)
        self.size_spin.valueChanged.connect(self._settings_changed)
        self.goto_combo.activated.connect(self._goto)
        self.ebins.textChanged.connect(self._settings_changed)
        self._set_content_visible(False)

    # ------------------------------------------------------------------ public API

    def is_expanded(self) -> bool:
        return self.toggle_btn.isChecked()

    def set_expanded(self, expanded: bool = True) -> None:
        self.toggle_btn.setChecked(expanded)

    def set_data(self, data: CovMapData | None, title: str = "") -> None:
        self.canvas.set_data(data)
        has = data is not None and len(data.pairs) > 0
        self._set_content_visible(has)
        self.placeholder.setText(
            "No covariance data selected."
            if data is None
            else "This covariance object has no (isotope, reaction) pair."
        )
        self.goto_combo.clear()
        if has:
            seen = []
            for k, (iso, a, _b) in enumerate(self.canvas._iso_spans):
                self.goto_combo.addItem(self.canvas.iso_name(iso), a)
                seen.append(iso)
            self.info_label.setText(
                f" {len(data.pairs)} pairs, {data.n_blocks} non-empty blocks"
            )
        else:
            self.info_label.setText("")

        self.ebins.setText(", ".join(str(e) for e in self.canvas.ebins))
        doc_height = (
            self.ebins.document().lineCount() + 2
        ) * self.ebins.fontMetrics().height()
        self.ebins.setMaximumHeight(doc_height + 4)

        self._update_legends()
        self._sync_heights()

    def clear(self) -> None:
        self.set_data(None)

    # ------------------------------------------------------------------ internals
    def _set_content_visible(self, has: bool) -> None:
        for w in (self.labels, self.scroll):
            w.setVisible(has)
        self.placeholder.setVisible(not has)

    def _on_toggled(self, checked: bool) -> None:
        self.toggle_btn.setArrowType(Qt.DownArrow if checked else Qt.RightArrow)
        self.body.setVisible(checked)
        self.toggled.emit(checked)

    def _on_scroll(self, value: int) -> None:
        self.canvas.scroll_x = value
        self.canvas.update()

    def _settings_changed(self) -> None:
        self.canvas.cross_mode = self.mode_combo.currentData()
        self.canvas.log_scale = self.log_check.isChecked()
        self.canvas.max_rows = self.rows_spin.value()
        self.canvas.cell_w = self.canvas.cell_h = self.size_spin.value()
        try:
            self.canvas.ebins = [float(x) for x in self.ebins.toPlainText().split(",")]
            self.ebinsDefined.emit(self.canvas.ebins)
            doc_height = (
                self.ebins.document().lineCount() + 2
            ) * self.ebins.fontMetrics().height()
            self.ebins.setMaximumHeight(doc_height + 4)
        except ValueError:
            print("Invalid ebins input, setting to empty list.")
            self.canvas.ebins = []
        self.canvas.recolor()
        self._update_legends()
        self._sync_heights()

    def _goto(self, index: int) -> None:
        col = self.goto_combo.itemData(index)
        if col is not None:
            self.scroll.horizontalScrollBar().setValue(
                max(0, self.canvas.column_x(col) - 20)
            )

    def _sync_heights(self) -> None:
        h = self.canvas.height()
        self.labels.setFixedHeight(h)
        self.scroll.setFixedHeight(
            h + self.scroll.horizontalScrollBar().sizeHint().height() + 4
        )
        self.labels.update()

    def _update_legends(self) -> None:
        lo, hi = self.canvas.scales["auto"]
        self.legend_auto.set_scale(
            "σ auto avg. (%)" + (" log" if self.canvas.log_scale else ""),
            f"{lo:0.0f}",
            f"{hi:0.0f}",
        )
        if self.canvas.cross_mode == "corr":
            self.legend_cross.set_scale("correlation avg.", "-1", "+1")
        else:
            _, chi = self.canvas.scales["cross"]
            self.legend_cross.set_scale(
                "σ cross avg. (%)"+ (" log" if self.canvas.log_scale else ""), f"-{chi:0.0f}", f"+{chi:0.0f}"
            )
