"""Smoke tests of the GUI itself (headless Qt). Skipped when PySide6 or CALINS are not installed."""
import numpy as np
import pytest

pytest.importorskip("PySide6.QtWidgets")
pytest.importorskip("calins")


@pytest.fixture(scope="session")
def qapp():
    from PySide6 import QtWidgets

    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def test_gui_module_imports(qapp):
    import calins_gui.gui  # noqa: F401


def test_main_window_builds_and_refreshes(qapp):
    from calins_gui.gui import MainWindow

    window = MainWindow()
    window.refresh_all()  # every tab is rebuilt from an empty backend without error
    window.close()


def test_delta_mu_table_splits_the_flat_vector_per_pair():
    from types import SimpleNamespace

    from calins_gui.gui import delta_mu_table

    result = SimpleNamespace(delta_mu=np.arange(8.0).reshape(-1, 1), iso_reac_list=[(92235, 18), (92238, 102)])
    headers, rows = delta_mu_table(result)
    assert headers == ["ISO", "REAC", "DELTA_MU"]
    assert rows[0][:2] == [92235, 18] and list(rows[0][2]) == [0, 1, 2, 3]
    assert list(rows[1][2]) == [4, 5, 6, 7]


def test_delta_mu_table_rejects_inconsistent_sizes():
    from types import SimpleNamespace

    from calins_gui.gui import delta_mu_table

    with pytest.raises(ValueError):
        delta_mu_table(SimpleNamespace(delta_mu=np.arange(5.0), iso_reac_list=[(1, 1), (2, 2)]))


def test_ctrl_c_text_of_a_table_selection(qapp):
    from PySide6 import QtWidgets

    from calins_gui.gui import table_selection_text

    table = QtWidgets.QTableWidget(2, 3)
    table.setHorizontalHeaderLabels(["A", "B", "C"])
    for row in range(2):
        for column in range(3):
            table.setItem(row, column, QtWidgets.QTableWidgetItem(f"{row}{column}"))
    table.setRangeSelected(QtWidgets.QTableWidgetSelectionRange(0, 1, 1, 2), True)
    assert table_selection_text(table) == "01\t02\n11\t12"
    assert table_selection_text(table, headers=True) == "B\tC\n01\t02\n11\t12"
