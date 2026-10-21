"""
Data layer of the covariance "map" viewer (no Qt dependency, unit-testable).

From an ``NDCovariances`` object, compute for every (isotope, reaction) pair:
  * the integral of its auto-covariance sub-matrix  (-> relative std deviation),
  * the integrals of its cross-covariance sub-matrices with the other pairs
    (-> covariance integral and "integral correlation").

"Integral" of a sub-matrix = sum of all its elements. Since CALINS covariances are
relative, this is the relative variance of the quantity obtained by perturbing the
whole energy range of the pair(s) by the same relative amount.

Expected layout of ``NDCovariances.cov_dataf`` (long format, one row per sub-matrix):
    ISO_H | REAC_H | ISO_V | REAC_V | STD
where STD is a 2D list/array (energy groups decreasing). A block (A,B) stands for (B,A)
transposed, so both have the same integral. Adapt ``build_cov_map`` if the layout changes.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

# =========================================================================================
# ORDERING / CATEGORIES  (edit these constants to taste)
# =========================================================================================
CATEGORY_NAMES = ["Actinides", "Fission products", "Absorbers", "Other"]

# Actinides: Z order of appearance (anything >= 89 not listed goes after, by Z)
ACTINIDE_Z_ORDER = [92, 94, 95, 93, 96, 90, 91]
# Isotopes put first inside their element
KEY_ISOTOPES = [
    92235,
    92238,
    92233,
    92234,
    92236,
    94239,
    94240,
    94241,
    94242,
    94238,
    95241,
    95242,
    95243,
    93237,
    96244,
    96245,
]
# Neutron absorbers / poisons (Z): Li B Ag Cd In Eu Gd Dy Er Hf
ABSORBER_Z = {3, 5, 47, 48, 49, 63, 64, 66, 68, 72}
# Fission-product range (Z)
FP_Z_RANGE = (30, 68)
# Reactions: priority order (MT numbers); others follow by increasing MT
REAC_PRIORITY = [18, 102, 452, 456, 455, 2, 4, 16, 17, 103, 107, 251, 1018]


def z_of(iso: int) -> int:
    """Atomic number from a ZAID-like id (92235 -> 92; 1095242 -> 95)."""
    z = int(iso) // 1000
    return z % 1000 if z > 200 else z


def category_of(iso: int) -> int:
    z = z_of(iso)
    if z >= 89:
        return 0
    if z in ABSORBER_Z:
        return 2
    if FP_Z_RANGE[0] <= z <= FP_Z_RANGE[1]:
        return 1
    return 3


def _iso_key(iso: int) -> tuple:
    z, a = z_of(iso), int(iso) % 1000
    if category_of(iso) == 0:
        z_rank = ACTINIDE_Z_ORDER.index(z) if z in ACTINIDE_Z_ORDER else 100 + z
        key_rank = KEY_ISOTOPES.index(iso) if iso in KEY_ISOTOPES else 999
        return (z_rank, key_rank, a, int(iso))
    return (z, a, int(iso))


def _reac_key(reac: int) -> tuple:
    return (REAC_PRIORITY.index(reac) if reac in REAC_PRIORITY else 1000, int(reac))


def pair_sort_key(pair: tuple[int, int]) -> tuple:
    iso, reac = pair
    return (category_of(iso), _iso_key(iso), _reac_key(reac))


# =========================================================================================
# RESULT STRUCTURES
# =========================================================================================
@dataclass
class CrossCell:
    partner: int  # display column of the other pair
    cov_sum: float  # integral of the cross sub-matrix
    corr: float  # integral correlation (nan if undefined)


@dataclass
class CovMapData:
    pairs: list[tuple[int, int]]  # display order = x axis
    categories: list[int]  # category index per column
    ebins: list[float]  # energy bins from NDCovariances object
    auto_sum: np.ndarray  # integral of auto block (nan = no diagonal block)
    cross: list[list[CrossCell]] = field(
        default_factory=list
    )  # per column, sorted by |strength|

    @property
    def n_blocks(self) -> int:
        return (
            int(np.isfinite(self.auto_sum).sum()) + sum(len(c) for c in self.cross) // 2
        )

    def auto_sigma_percent(self) -> np.ndarray:
        """Relative standard deviation (%) of the integrated pair; nan where undefined."""
        with np.errstate(invalid="ignore"):
            return 100.0 * np.sqrt(np.clip(self.auto_sum, 0.0, None))

    def auto_cov_percent(self) -> np.ndarray:
        """Relative cross standard deviation (%) of the integrated pair; nan where undefined."""
        cells_pc = []
        for cells in self.cross:
            cross_pc = []
            for c in cells:
                cross_pc.append(
                    CrossCell(
                        c.partner,
                        100.0 * np.sign(c.cov_sum) * np.sqrt(abs(c.cov_sum)),
                        c.corr,
                    )
                )
            cells_pc.append(cross_pc)

        return cells_pc


# =========================================================================================
# EXTRACTION
# =========================================================================================
def build_cov_map(covariance) -> CovMapData:
    """Compute block integrals of ``covariance.cov_dataf`` and order them for display."""
    df = covariance.cov_dataf
    ebins = covariance.e_bins
    missing = [
        c for c in ("ISO_H", "REAC_H", "ISO_V", "REAC_V", "STD") if c not in df.columns
    ]
    if missing:
        raise ValueError(
            f"cov_dataf has no column(s) {missing}; expected ISO_H, REAC_H, ISO_V, REAC_V, STD. "
            "Adapt `build_cov_map` in cov_map_data.py."
        )

    # (A, B) -> integral of the sub-matrix; (B, A) is its transpose, hence the same integral
    blocks: dict[tuple[tuple[int, int], tuple[int, int]], float] = {}
    for iso_h, reac_h, iso_v, reac_v, std in zip(
        df["ISO_H"], df["REAC_H"], df["ISO_V"], df["REAC_V"], df["STD"]
    ):
        block = np.nan_to_num(np.asarray(std, dtype=float))
        if not block.size or not np.any(block) or len(block) == 0:
            continue  # empty sub-matrix
        a, b = (int(iso_h), int(reac_h)), (int(iso_v), int(reac_v))
        total = float(block.sum()) / len(block) ** 2
        print(f"LENGTH BLOCK : {len(block)}")
        blocks[(a, b)] = total
        blocks.setdefault((b, a), total)

    pairs = sorted({p for key in blocks for p in key}, key=pair_sort_key)
    position = {pair: i for i, pair in enumerate(pairs)}

    auto = np.full(len(pairs), np.nan)
    for (a, b), total in blocks.items():
        if a == b:
            auto[position[a]] = total

    cross: list[list[CrossCell]] = [[] for _ in pairs]
    for (a, b), total in blocks.items():
        if a == b:
            continue
        col, partner = position[b], position[a]  # column = pair B, partner = pair A
        da, db = auto[partner], auto[col]
        corr = (
            total / np.sqrt(da * db)
            if (np.isfinite(da) and np.isfinite(db) and da > 0 and db > 0)
            else np.nan
        )
        cross[col].append(
            CrossCell(
                int(partner),
                float(total),
                float(corr),
            )
        )
    for cells in cross:  # strongest first -> compressed towards the first row
        cells.sort(
            key=lambda c: (
                -(abs(c.corr) if np.isfinite(c.corr) else 0.0),
                -abs(c.cov_sum),
                c.partner,
            )
        )

    return CovMapData(
        pairs=pairs,
        categories=[category_of(p[0]) for p in pairs],
        auto_sum=auto,
        cross=cross,
        ebins=ebins,
    )
