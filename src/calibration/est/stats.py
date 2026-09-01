"""Statistical tables and scalar statistics.

Student t and Snedecor F critical values, the normal quantile, Blom plotting
positions, correlation, and the robust centre/scale pair.  Pure numerics: no
knowledge of trials, modes or the fit.

Depends on nothing in this package.
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence, Tuple


#: Student-t 97.5th percentile by degrees of freedom, for the 95% interval.
#: Small-sample honesty: with 3 test cases the interval must be wide.
_T_TABLE: Dict[int, float] = {
    1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447,
    7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228, 11: 2.201, 12: 2.179,
    15: 2.131, 20: 2.086, 25: 2.060, 30: 2.042, 40: 2.021, 60: 2.000,
}


def _t_critical(dof: int) -> float:
    """Two-sided 95% t critical value, conservative for unlisted dof."""
    if dof <= 0:
        return float("inf")
    if dof in _T_TABLE:
        return _T_TABLE[dof]
    smaller = [d for d in _T_TABLE if d < dof]
    if not smaller:
        return _T_TABLE[1]
    # The table is consulted BEFORE any large-sample shortcut, which is the whole
    # ordering.  1.96 is the dof -> infinity limit, and t approaches it from ABOVE,
    # so returning it at a finite dof is anti-conservative rather than merely
    # approximate.  Taken first, as it used to be, it made dof 60 return 2.000 and
    # dof 61 return 1.96: one extra round of data bought a 2% narrower interval out
    # of a step in the lookup, not out of the readings.  Above the last tabulated
    # dof the plateau at 2.000 stands, which is conservative by the same ~1% as
    # every other plateau across a table gap (dof 41-59 -> 2.021 against a true
    # t(59) of 2.001), and leaves the function monotonically non-increasing.
    return _T_TABLE[max(smaller)]


def normal_quantile(p: float) -> float:
    """Inverse standard normal CDF, Beasley-Springer-Moro rational approximation.

    Needed for the QQ diagnostic.  Accurate to about 4.5e-4 over the whole range,
    which is far finer than a plotted point on a chart, and it avoids adding a
    numerical library for one curve.
    """
    if p <= 0.0:
        return float("-inf")
    if p >= 1.0:
        return float("inf")

    a = (2.515517, 0.802853, 0.010328)
    b = (1.432788, 0.189269, 0.001308)

    lower = p < 0.5
    q = p if lower else 1.0 - p
    t = math.sqrt(-2.0 * math.log(q))
    numerator = a[0] + t * (a[1] + t * a[2])
    denominator = 1.0 + t * (b[0] + t * (b[1] + t * b[2]))
    z = t - numerator / denominator
    return -z if lower else z


def _blom_positions(count: int) -> List[float]:
    """Blom (1958) plotting positions, (i - 3/8) / (n + 1/4).

    Chosen over the naive i/(n+1) because it is very nearly unbiased for the
    normal order statistics, which matters at the small sample sizes here: with
    five rounds the difference is visible on the plot.
    """
    if count <= 0:
        return []
    return [(index - 0.375) / (count + 0.25) for index in range(1, count + 1)]


def _correlation(xs: Sequence[float], ys: Sequence[float]) -> Optional[float]:
    """Pearson r, or None when either series has no spread to correlate."""
    count = len(xs)
    if count < 3 or count != len(ys):
        return None
    mean_x = sum(xs) / count
    mean_y = sum(ys) / count
    dx = [x - mean_x for x in xs]
    dy = [y - mean_y for y in ys]
    sxx = sum(v * v for v in dx)
    syy = sum(v * v for v in dy)
    if sxx <= 0.0 or syy <= 0.0:
        return None
    return sum(a * b for a, b in zip(dx, dy)) / math.sqrt(sxx * syy)

# --------------------------------------------------------------------------- #
# Validation: can this answer be trusted?
# --------------------------------------------------------------------------- #
#: F critical values at 95%, F(numerator dof, denominator dof), for the small
#: designs this tool sees.  A table beats shipping a distribution.
#:
#: Extended to cover every (numerator, denominator) pair this tool actually builds,
#: because the sparse version it replaced was not merely approximate, it was
#: catastrophically wrong.  The old fallback took max() over every entry with
#: num <= numerator and den <= denominator, and that set always contained (1, 2) =
#: 18.51 -- the largest value in the table.  Enumerated over the shapes
#: `_variance_components` produces (numerator = count - free parameters,
#: denominator = count): N=5 -> 5.79, N=6 -> 4.76, N=7 -> 18.51, N=8 -> 3.69,
#: N=9 through N=13 -> 18.51 every time.  True F(6,9) at 95% is 3.37, so the
#: reproducibility gate ran 5-8x too permissive on most set sizes -- a set whose
#: rounds genuinely disagreed had to clear a bar meant for two degrees of freedom.
#:
#: Only num <= den is tabulated, which is sufficient: the numerator is
#: `count - free parameters` and the denominator is `count`, so the numerator can
#: never exceed the denominator.  The low-numerator columns are kept down to den=2
#: for the degenerate small-set paths.
#:
#: Values are the 95th percentile of the F distribution, the same one-tailed 95%
#: convention the previous table used -- every entry that existed before is
#: reproduced here unchanged, which is how the added ones were checked.
_F_TABLE: Dict[Tuple[int, int], float] = {
    (1, 2): 18.51, (2, 2): 19.00, (3, 2): 19.16, (4, 2): 19.25, (5, 2): 19.30, (6, 2): 19.33,
    (1, 3): 10.13, (2, 3): 9.55, (3, 3): 9.28, (4, 3): 9.12, (5, 3): 9.01, (6, 3): 8.94,
    (1, 4): 7.71, (2, 4): 6.94, (3, 4): 6.59, (4, 4): 6.39, (5, 4): 6.26, (6, 4): 6.16,
    (1, 5): 6.61, (2, 5): 5.79, (3, 5): 5.41, (4, 5): 5.19, (5, 5): 5.05, (6, 5): 4.95,
    (1, 6): 5.99, (2, 6): 5.14, (3, 6): 4.76, (4, 6): 4.53, (5, 6): 4.39, (6, 6): 4.28,
    (1, 7): 5.59, (2, 7): 4.74, (3, 7): 4.35, (4, 7): 4.12, (5, 7): 3.97, (6, 7): 3.87,
    (7, 7): 3.79,
    (1, 8): 5.32, (2, 8): 4.46, (3, 8): 4.07, (4, 8): 3.84, (5, 8): 3.69, (6, 8): 3.58,
    (7, 8): 3.50, (8, 8): 3.44,
    (1, 9): 5.12, (2, 9): 4.26, (3, 9): 3.86, (4, 9): 3.63, (5, 9): 3.48, (6, 9): 3.37,
    (7, 9): 3.29, (8, 9): 3.23, (9, 9): 3.18,
    (1, 10): 4.96, (2, 10): 4.10, (3, 10): 3.71, (4, 10): 3.48, (5, 10): 3.33,
    (6, 10): 3.22, (7, 10): 3.14, (8, 10): 3.07, (9, 10): 3.02, (10, 10): 2.98,
    (1, 11): 4.84, (2, 11): 3.98, (3, 11): 3.59, (4, 11): 3.36, (5, 11): 3.20,
    (6, 11): 3.09, (7, 11): 3.01, (8, 11): 2.95, (9, 11): 2.90, (10, 11): 2.85,
    (11, 11): 2.82,
    (1, 12): 4.75, (2, 12): 3.89, (3, 12): 3.49, (4, 12): 3.26, (5, 12): 3.11,
    (6, 12): 3.00, (7, 12): 2.91, (8, 12): 2.85, (9, 12): 2.80, (10, 12): 2.75,
    (11, 12): 2.72, (12, 12): 2.69,
    (1, 13): 4.67, (2, 13): 3.81, (3, 13): 3.41, (4, 13): 3.18, (5, 13): 3.03,
    (6, 13): 2.92, (7, 13): 2.83, (8, 13): 2.77, (9, 13): 2.71, (10, 13): 2.67,
    (11, 13): 2.63, (12, 13): 2.60, (13, 13): 2.58,
    (1, 14): 4.60, (2, 14): 3.74, (3, 14): 3.34, (4, 14): 3.11, (5, 14): 2.96,
    (6, 14): 2.85, (7, 14): 2.76, (8, 14): 2.70, (9, 14): 2.65, (10, 14): 2.60,
    (11, 14): 2.57, (12, 14): 2.53, (13, 14): 2.51, (14, 14): 2.48,
    (1, 15): 4.54, (2, 15): 3.68, (3, 15): 3.29, (4, 15): 3.06, (5, 15): 2.90,
    (6, 15): 2.79, (7, 15): 2.71, (8, 15): 2.64, (9, 15): 2.59, (10, 15): 2.54,
    (11, 15): 2.51, (12, 15): 2.48, (13, 15): 2.45, (14, 15): 2.42, (15, 15): 2.40,
    (1, 16): 4.49, (2, 16): 3.63, (3, 16): 3.24, (4, 16): 3.01, (5, 16): 2.85,
    (6, 16): 2.74, (7, 16): 2.66, (8, 16): 2.59, (9, 16): 2.54, (10, 16): 2.49,
    (11, 16): 2.46, (12, 16): 2.42, (13, 16): 2.40, (14, 16): 2.37, (15, 16): 2.35,
    (16, 16): 2.33,
    (1, 17): 4.45, (2, 17): 3.59, (3, 17): 3.20, (4, 17): 2.96, (5, 17): 2.81,
    (6, 17): 2.70, (7, 17): 2.61, (8, 17): 2.55, (9, 17): 2.49, (10, 17): 2.45,
    (11, 17): 2.41, (12, 17): 2.38, (13, 17): 2.35, (14, 17): 2.33, (15, 17): 2.31,
    (16, 17): 2.29, (17, 17): 2.27,
    (1, 18): 4.41, (2, 18): 3.55, (3, 18): 3.16, (4, 18): 2.93, (5, 18): 2.77,
    (6, 18): 2.66, (7, 18): 2.58, (8, 18): 2.51, (9, 18): 2.46, (10, 18): 2.41,
    (11, 18): 2.37, (12, 18): 2.34, (13, 18): 2.31, (14, 18): 2.29, (15, 18): 2.27,
    (16, 18): 2.25, (17, 18): 2.23, (18, 18): 2.22,
    (1, 19): 4.38, (2, 19): 3.52, (3, 19): 3.13, (4, 19): 2.90, (5, 19): 2.74,
    (6, 19): 2.63, (7, 19): 2.54, (8, 19): 2.48, (9, 19): 2.42, (10, 19): 2.38,
    (11, 19): 2.34, (12, 19): 2.31, (13, 19): 2.28, (14, 19): 2.26, (15, 19): 2.23,
    (16, 19): 2.21, (17, 19): 2.20, (18, 19): 2.18, (19, 19): 2.17,
    (1, 20): 4.35, (2, 20): 3.49, (3, 20): 3.10, (4, 20): 2.87, (5, 20): 2.71,
    (6, 20): 2.60, (7, 20): 2.51, (8, 20): 2.45, (9, 20): 2.39, (10, 20): 2.35,
    (11, 20): 2.31, (12, 20): 2.28, (13, 20): 2.25, (14, 20): 2.22, (15, 20): 2.20,
    (16, 20): 2.18, (17, 20): 2.17, (18, 20): 2.15, (19, 20): 2.14, (20, 20): 2.12,
    (1, 24): 4.26, (2, 24): 3.40, (3, 24): 3.01, (4, 24): 2.78, (5, 24): 2.62,
    (6, 24): 2.51, (7, 24): 2.42, (8, 24): 2.36, (9, 24): 2.30, (10, 24): 2.25,
    (11, 24): 2.22, (12, 24): 2.18, (13, 24): 2.15, (14, 24): 2.13, (15, 24): 2.11,
    (16, 24): 2.09, (17, 24): 2.07, (18, 24): 2.05, (19, 24): 2.04, (20, 24): 2.03,
    (1, 30): 4.17, (2, 30): 3.32, (3, 30): 2.92, (4, 30): 2.69, (5, 30): 2.53,
    (6, 30): 2.42, (7, 30): 2.33, (8, 30): 2.27, (9, 30): 2.21, (10, 30): 2.16,
    (11, 30): 2.13, (12, 30): 2.09, (13, 30): 2.06, (14, 30): 2.04, (15, 30): 2.01,
    (16, 30): 1.99, (17, 30): 1.98, (18, 30): 1.96, (19, 30): 1.95, (20, 30): 1.93,
}

#: Tabulated denominator dof, ascending, for the clamped neighbour lookup.
_F_DENOMINATORS: Tuple[int, ...] = tuple(
    sorted({den for _, den in _F_TABLE})
)


def _f_critical(numerator: int, denominator: int) -> float:
    """95% F critical value, conservative (larger) when the exact pair is absent.

    Rounding UP the critical value makes the reproducibility test harder to fail,
    so an operator is never told their rounds disagree on the strength of a table
    lookup that had to be approximated.  What that must NOT mean is reaching for
    the largest number in the table: F falls steeply in both arguments, so the
    (1, 2) corner is 5-8x the true value for the shapes this tool builds, and a
    gate that permissive is not conservative, it is switched off.

    So the neighbour is taken on each axis separately, and only ever from the
    bracket the request actually falls in.  F decreases in the denominator, so the
    nearest tabulated column at or below the request is the smallest column that
    is still at or above the true value.  Within that column the numerator is
    bracketed rather than assumed monotone -- it is falling for every column this
    tool reaches, but at denominator 2 it rises (F(1,2) = 18.51 against F(6,2) =
    19.33), and taking the max over the bracket is right either way.  The result is
    conservative by a couple of percent instead of by a factor of five.

    Out-of-range arguments clamp outward: a denominator past the last column (30)
    takes the 30 column and a numerator past the last row takes that column's
    largest, both of which err high.  The columns stop at 2 rather than 1, which
    costs nothing here: the only caller passes the round count as the denominator
    and that is at least MIN_TEST_CASES.
    """
    if numerator <= 0 or denominator <= 0:
        return float("inf")

    exact = _F_TABLE.get((numerator, denominator))
    if exact is not None:
        return exact

    # Nearest tabulated denominator at or below the request; the smallest column
    # if the request is below every one of them.
    columns = [den for den in _F_DENOMINATORS if den <= denominator]
    column = max(columns) if columns else min(_F_DENOMINATORS)

    numerators = sorted(num for (num, den) in _F_TABLE if den == column)
    at_or_below = [num for num in numerators if num <= numerator]
    at_or_above = [num for num in numerators if num >= numerator]
    # The bracket around the request, clamped to the column's own range at each
    # end.  Both neighbours are consulted because the numerator direction is not
    # monotone everywhere; the larger of the two is the conservative answer.
    bracket = [
        max(at_or_below) if at_or_below else min(numerators),
        min(at_or_above) if at_or_above else max(numerators),
    ]
    return max(_F_TABLE[(num, column)] for num in bracket)

def _robust_centre_and_scale(values: Sequence[float]) -> Tuple[float, float]:
    """Return (median, robust sigma) for standardising a residual population.

    Both halves matter, and getting only one of them right was a real bug: the
    first version divided by the scale without subtracting the centre.  When a
    majority of rows share the same residual -- which is exactly what happens
    when one bad row drags the whole fit -- their deviation from the median is
    zero, yet dividing the raw value by the scale made every one of them look
    like a gross outlier.

    The median is used instead of the mean, and the median absolute deviation
    instead of the standard deviation, so that the outlier cannot inflate the
    yardstick it is about to be measured against.

    MAD collapses to zero whenever more than half the values are identical
    (common here: replicate rounds).  Falling back to a constant would make every
    deviation look infinite, so the fallbacks step down through progressively
    weaker but still finite estimates, and finally report "no spread" so nothing
    is flagged.
    """
    if not values:
        return 0.0, 0.0

    centre = _median(sorted(values))
    deviations = [abs(v - centre) for v in values]

    mad = _median(sorted(deviations))
    if mad > 0:
        return centre, mad / 0.6745

    # More than half the values sit exactly on the median.  Use the mean
    # absolute deviation of the ones that do not.
    spread = [d for d in deviations if d > 0]
    if spread:
        return centre, sum(spread) / len(spread) / 0.7979

    # Every value is identical: there is no spread, so nothing can deviate.
    return centre, 0.0


def _median(ordered: Sequence[float]) -> float:
    count = len(ordered)
    if count == 0:
        return 0.0
    middle = count // 2
    if count % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2.0
