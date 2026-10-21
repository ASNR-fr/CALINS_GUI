"""Covariance map: block integrals, ordering and categories (pure numpy/pandas, no Qt)."""

import numpy as np
import pandas as pd
import pytest

from calins_gui.cov_map_data import build_cov_map, category_of

COLUMNS = ["ISO_H", "REAC_H", "ISO_V", "REAC_V", "STD"]
GROUPS = 4


def block(value: float) -> list:
    return (np.ones((GROUPS, GROUPS)) * value).tolist()


class FakeCovariance:
    """Mimics NDCovariances.cov_dataf: one row per sub-matrix."""

    def __init__(self, rows, e_bins):
        self.cov_dataf = pd.DataFrame(rows, columns=COLUMNS)
        self.e_bins = e_bins


@pytest.fixture
def covariance():
    return FakeCovariance(
        [
            (92235, 18, 92235, 18, block(0.01)),
            (92235, 102, 92235, 102, block(0.02)),
            (92238, 102, 92238, 102, block(0.03)),
            (26056, 102, 26056, 102, block(0.04)),
            (54135, 102, 54135, 102, block(0.05)),
            (92235, 18, 92235, 102, block(0.002)),
            (
                92238,
                102,
                92235,
                102,
                block(-0.003),
            ),  # stored once: its transpose must be deduced
            (1001, 2, 1001, 2, np.zeros((GROUPS, GROUPS)).tolist()),  # empty block
        ],
        e_bins=[0, 1, 2, 3, 4],
    )


def test_order_actinides_then_fission_products_then_rest(covariance):
    data = build_cov_map(covariance)
    assert data.pairs == [
        (92235, 18),
        (92235, 102),
        (92238, 102),
        (54135, 102),
        (26056, 102),
    ]
    assert data.categories == [0, 0, 0, 1, 3]


def test_empty_blocks_are_ignored(covariance):
    assert (1001, 2) not in build_cov_map(covariance).pairs


def test_auto_sigma_is_percent_of_sqrt_of_block_sum(covariance):
    sigma = build_cov_map(covariance).auto_sigma_percent()
    assert sigma[0] == pytest.approx(10.0)
    assert sigma[3] == pytest.approx(100 * np.sqrt(0.05))


def test_cross_blocks_appear_under_both_pairs_with_correlation(covariance):
    data = build_cov_map(covariance)
    first, second = 0, 1  # (92235,18) and (92235,102)
    partners_of_first = {cell.partner: cell for cell in data.cross[first]}
    partners_of_second = {cell.partner: cell for cell in data.cross[second]}
    assert second in partners_of_first and first in partners_of_second
    expected = (16 * 0.002) / np.sqrt(16 * 0.01 * 16 * 0.02)
    assert partners_of_first[second].corr == pytest.approx(expected)
    # (92238,102) x (92235,102) was stored in one orientation only, it must show up on both sides
    assert 2 in partners_of_second and 1 in {c.partner for c in data.cross[2]}


def test_categories():
    assert category_of(92235) == 0  # actinide
    assert category_of(1095242) == 0  # metastable id written with a leading 1
    assert category_of(54135) == 1  # fission product
    assert category_of(5010) == 2  # absorber (boron)
    assert category_of(26056) == 3  # structure


def test_unexpected_layout_gives_a_clear_error():
    with pytest.raises(ValueError, match="All arrays must be of the same length"):
        build_cov_map(
            type(
                "Bad",
                (),
                {"cov_dataf": pd.DataFrame({"a": [1], "e_bins": [0, 1, 2, 3, 4]})},
            )()
        )
