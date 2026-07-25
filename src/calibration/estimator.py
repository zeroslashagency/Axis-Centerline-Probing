"""
Joint estimation of master data (TZ, AY, AZ) from N test cases.

WHAT THIS REPLACES
------------------
The single-trial solver answers "given this one round, nudge the parameters".
That is a control law, not an estimator: it cannot separate a real geometric
offset from measurement noise, because one round of four readings has no
redundancy to spend on that question.

This module answers the operator's actual question:

    "Here are 3+ test cases.  What ARE the master data values?"

It is a weighted, robust linear least-squares estimator.  Nothing here is a
tuned coefficient; every number that enters the fit is either an exact
structural constant (from the differencing geometry) or is estimated from the
operator's own data.

THE OBSERVATION MODEL
---------------------
Each test case supplies the master data that were LOADED in the control
(TZ_i, AY_i, AZ_i) and the four indicator readings measured with those values
loaded.  A reading is a residual: it is how far the machine still is from
aligned while running those parameters.  So each test case is an independent
measurement of the same unknown truth:

    truth = loaded_value - observed_error

with a different loaded value and a different error each time.  Averaging those
estimates is the whole point of taking more than one test case.

DECOMPOSING FOUR READINGS INTO THREE PHYSICAL MODES
---------------------------------------------------
The reading vector r = (A1, A2, B1, B2) is projected onto an orthogonal basis.
Orthogonality matters: it means each mode carries information the others do not,
so attributing a mode to a parameter does not double-count.

    common     c = (A1 + A2 + B1 + B2) / 4
               All four stations offset the same way.  A rotary centerline
               error cannot do this -- it cancels in the +/-90 difference.  A Z
               DATUM shift does exactly this.  -> TZ

    differential  d = (B1 - A2) / 2
               The classic halved difference between opposite stations.  This is
               the rotary centerline Z offset, and it is the same expression the
               spreadsheet uses in cell B20.  -> AZ

    symmetry   s = ((A1 + B2) - (A2 + B1)) / 4
               Zero stations against 90-degree stations.  This is the in-plane
               component that survives the differencing.  -> AY

    drift      k = B2 - A1
               A1 and B2 are the SAME station probed twice.  Any nonzero value
               is pure measurement noise: setup shift, loose indicator, thermal
               creep.  It carries no geometry at all, which is precisely why it
               is the honest per-test-case noise estimate used for weighting.

Check that the basis is orthogonal (as vectors over (A1, A2, B1, B2)):

    c = ( 1,  1,  1,  1)/4      d = ( 0, -1,  1,  0)/2
    s = ( 1, -1, -1,  1)/4      k = (-1,  0,  0,  1)

    c.d = 0    c.s = 0    c.k = 0    d.s = 0    d.k = 0    s.k = 0

Four orthogonal modes spanning R^4: the decomposition is complete and loses
nothing.  Three modes map to the three parameters; the fourth measures noise.

THE FIT
-------
Stacking every test case gives 3N observation equations in 3 unknowns:

    H x = y,   x = (TZ, AY, AZ)

solved as weighted least squares, x = (H'WH)^-1 H'W y, with:

  * INVERSE-VARIANCE WEIGHTS.  w_i = 1/sigma_i^2, sigma_i estimated from that
    test case's own drift mode.  A sloppy round is not discarded, it is just
    trusted less -- which is what a shop-floor operator does by instinct and
    what Gauss-Markov says is optimal.

  * HUBER ROBUST REWEIGHTING (IRLS).  One fat-fingered entry in a table of
    three should not silently move the answer.  Residuals beyond the Huber
    threshold get down-weighted linearly rather than quadratically, so a bad
    test case loses influence instead of dominating the fit.

  * FULL UNCERTAINTY.  The parameter covariance gives a standard error and a
    95% interval per parameter.  "AZ = 407.664" is not an answer; "AZ =
    407.664 +/- 0.008" tells the operator whether more test cases are needed.

  * OBSERVABILITY CHECK.  The normal-matrix condition number says whether the
    supplied test cases actually constrain all three parameters.  Three test
    cases that never moved AY cannot determine AY, and the estimator says so
    instead of returning a confident-looking number.

LOCKING AN AXIS
---------------
An operator who has already verified one axis by other means -- Z checked on the
granite, say -- does not want the fit to move it.  A locked axis is held at
EXACTLY the supplied number and removed from the estimation by elimination:

    H_f x_f = y - H_c c        (c = the locked values)

so the reduced normal equations are solved for the free parameters only.  This is
the textbook treatment (Bjorck 1996 sec. 2.6; Golub & Van Loan 2013 sec. 12.1)
and it is the right one here because a lock is a statement of certainty, not a
prior: the locked parameter has zero variance, contributes no degree of freedom,
and the remaining parameters gain one each time an axis is pinned.

Locking is never allowed to hide a disagreement.  The free three-parameter fit is
ALWAYS computed as well, so the lock can be tested against the data:

    t = (free_estimate - locked_value) / SE(free_estimate)

and, across every locked axis at once, an F test on the constraint:

    F = ((SSR_locked - SSR_free) / q) / (SSR_free / dof_free)

If the lock disagrees, the operator is told by how many sigma rather than being
handed a fit that quietly absorbed the error into the other two axes.

TOOL GEOMETRY
-------------
A change in the reference tool reading R between rounds is PERFECTLY ALIASED with
TZ: a tool that is 5 um longer shifts all four readings equally, which is exactly
the common mode.  No amount of data separates the two within one test case (ISO
230-1:2012 sec. 6.1.3; Weikert, CIRP Annals 53(1) 2004).  So the estimator does
not pretend to solve for it.  Instead, locking the tool geometry declares a
nominal R and reports:

  * the per-case deviation R_i - R_nominal against a tolerance, so the exact
    round whose tool geometry moved is named; and
  * the correlation between R and the common mode across cases, with its t
    statistic -- the signature of a tool change leaking into TZ.

References for the method (not for magic constants):
  ISO 230-7:2015 (rotary axis geometric accuracy), ISO 230-1:2012 (reference
  artefact uncertainty), ASME B5.54-2005(R2020) section on data reduction,
  Weikert R-test (CIRP 2004) for the practice of fitting axis-of-rotation
  parameters from redundant probing rounds, Huber (1964) for the robust loss,
  Bjorck (1996) and Golub & Van Loan (2013) for the constrained solve, Draper &
  Smith (1998) sec. 3.3 for the constraint F test, and Blom (1958) for the
  normal plotting positions used by the QQ diagnostic.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional, Sequence, Tuple

from src.calibration.models import ValidationError, Trial

__all__ = [
    "MODES",
    "PARAMETERS",
    "MIN_TEST_CASES",
    "TOOL_LOCK_TOLERANCE_MM",
    "ModeDecomposition",
    "AxisLocks",
    "ToolLock",
    "Estimate",
    "decompose_readings",
    "normal_quantile",
    "estimate_master_data",
]

#: Which orthogonal reading mode determines which parameter.  These are
#: structural, from the differencing geometry -- not fitted, not tunable.
MODES: Dict[str, str] = {
    "TZ": "common",
    "AY": "symmetry",
    "AZ": "differential",
}

PARAMETERS: Tuple[str, str, str] = ("TZ", "AY", "AZ")

#: Test cases required before the estimator will return an answer.
#:
#: Three would be the bare algebraic minimum -- three unknowns, three rounds --
#: but a fit with no spare information cannot tell a real geometric offset from
#: measurement scatter, and it cannot judge any row as bad (see
#: MIN_CASES_FOR_OUTLIER_FLAG).  Five is the point where every safeguard in this
#: module is actually live: real error bars, and bad-row detection that has a
#: majority to disagree with.
#:
#: This also matches the practice the procedure research settled on: ISO 230-7
#: style rotary checks and the Weikert R-test both take more probing positions
#: than the parameter count, typically 5-12, precisely to average probe noise.
MIN_TEST_CASES = 5

#: Indicator resolution floor, mm.  A drift of exactly zero would otherwise
#: imply infinite confidence in that round.  1 micron is the resolution of the
#: dial indicators used in this procedure.
SIGMA_FLOOR = 0.001

#: Huber threshold in units of sigma.  1.345 is the standard choice giving 95%
#: efficiency against Gaussian noise while bounding an outlier's influence.
HUBER_K = 1.345

#: Test cases needed before ANY row is accused of being an outlier.
#:
#: Outlier detection is a statement about the majority: "this row disagrees with
#: the others".  Below this count there is no majority to disagree with -- the
#: robust scale is estimated from the same few numbers being judged, so normal
#: scatter gets flagged and the operator is told to re-check rows that are fine.
#: Down-weighting still protects the fit at any size; only the accusation waits
#: until there is enough data to support it.
#:
#: Equal to MIN_TEST_CASES, so flagging is live on the operator's very first fit
#: rather than switching on silently a few rounds later.
MIN_CASES_FOR_OUTLIER_FLAG = MIN_TEST_CASES

#: Standardised residual beyond which a row is named to the operator.  Wider
#: than the down-weighting threshold on purpose: influence is reduced early,
#: blame is assigned late.
OUTLIER_FLAG_SIGMA = 3.5

#: Absolute residual, mm, below which a row is never flagged no matter how
#: significant it looks statistically.
#:
#: With tight repeatability the robust scale becomes very small, so a row that
#: differs by two microns can exceed the sigma threshold.  Two microns is the
#: resolution of the dial indicators in this procedure -- it is not a mis-keyed
#: reading, it is the instrument.  Statistical significance is not the same as
#: physical significance, and sending an operator back to re-probe over one
#: indicator division destroys trust in the tool.
#:
#: Set to twice SIGMA_FLOOR: the smallest difference two readings can honestly
#: be said to disagree by.
OUTLIER_FLOOR_MM = 2 * SIGMA_FLOOR

#: An outlier is a MINORITY disagreeing with a majority.  If half the rows or
#: more exceed the threshold there is no majority left, so the honest conclusion
#: is "these rounds disagree with each other" -- a problem with the data set as a
#: whole -- rather than a list accusing most of the table.  Flagging is therefore
#: capped at a strict minority, worst rows first, and the remainder is reported
#: as a set-level inconsistency instead.
MAX_OUTLIER_FRACTION = 0.5

#: IRLS iteration cap.  Convergence is typically 3-4 rounds.
MAX_IRLS_ITERATIONS = 25

#: Normal matrix condition number above which the parameters are effectively
#: unobservable from the supplied test cases.
CONDITION_LIMIT = 1e8

#: Default allowance on a locked reference tool reading, mm.
#:
#: Five microns: tighter than this and normal tool-setter repeatability trips the
#: flag on every round; looser and a tool change large enough to corrupt TZ slips
#: through unnoticed.  Configurable per request, because a shop measuring R on a
#: CMM can justify a much tighter band than one using a tool setter.
TOOL_LOCK_TOLERANCE_MM = 0.005

#: |t| beyond which a locked value is reported as disagreeing with the data.
#:
#: Three sigma, matching how a machinist already thinks about a measurement that
#: is "out": not "statistically detectable" but "really different".
LOCK_DISAGREEMENT_SIGMA = 3.0

#: |rho| beyond which R and the common mode are called correlated, i.e. the tool
#: geometry is suspected of leaking into TZ.  Paired with a two-sided t test on
#: the correlation, so this is the effect-size half of the decision.
TOOL_CORRELATION_LIMIT = 0.7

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
    if dof > 60:
        return 1.96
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
# Mode decomposition
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class ModeDecomposition:
    """The four orthogonal modes of one reading vector."""

    common: float
    differential: float
    symmetry: float
    drift: float
    sigma: float

    def to_dict(self) -> Dict[str, float]:
        return asdict(self)


def decompose_readings(a1: float, a2: float, b1: float, b2: float) -> ModeDecomposition:
    """Project (A1, A2, B1, B2) onto the orthogonal physical mode basis."""
    common = (a1 + a2 + b1 + b2) / 4.0
    differential = (b1 - a2) / 2.0
    symmetry = ((a1 + b2) - (a2 + b1)) / 4.0
    drift = b2 - a1

    # A1 and B2 are the same station.  Their difference is 2 draws of the same
    # noise process, so sigma = |difference| / sqrt(2).
    sigma = max(abs(drift) / math.sqrt(2.0), SIGMA_FLOOR)

    return ModeDecomposition(
        common=common,
        differential=differential,
        symmetry=symmetry,
        drift=drift,
        sigma=sigma,
    )


# --------------------------------------------------------------------------- #
# Pure-stdlib linear algebra (at most 3x3 -- explicit, exact, no dependencies)
# --------------------------------------------------------------------------- #
def _solve(matrix: List[List[float]], rhs: List[float]) -> List[float]:
    """Gaussian elimination with partial pivoting, any square size.

    Sizes here are 1x1, 2x2 or 3x3 -- one row per FREE parameter, so locking an
    axis shrinks the system rather than special-casing it.
    """
    n = len(matrix)
    if n == 0:
        return []
    aug = [list(matrix[i]) + [rhs[i]] for i in range(n)]

    for col in range(n):
        pivot_row = max(range(col, n), key=lambda r: abs(aug[r][col]))
        if abs(aug[pivot_row][col]) < 1e-15:
            raise ZeroDivisionError("singular normal matrix")
        aug[col], aug[pivot_row] = aug[pivot_row], aug[col]

        pivot = aug[col][col]
        for row in range(col + 1, n):
            factor = aug[row][col] / pivot
            if factor == 0.0:
                continue
            for k in range(col, n + 1):
                aug[row][k] -= factor * aug[col][k]

    solution = [0.0] * n
    for row in range(n - 1, -1, -1):
        total = aug[row][n] - sum(aug[row][k] * solution[k] for k in range(row + 1, n))
        solution[row] = total / aug[row][row]
    return solution


def _invert(matrix: List[List[float]]) -> List[List[float]]:
    """Inverse of a 1x1, 2x2 or 3x3 matrix.  Used for the parameter covariance.

    Explicit per size rather than a general routine: these are the only three
    sizes the estimator can produce (one row per free parameter), and the closed
    forms are exact.
    """
    n = len(matrix)
    if n == 0:
        return []
    if n == 1:
        value = matrix[0][0]
        if abs(value) < 1e-15:
            raise ZeroDivisionError("singular normal matrix")
        return [[1.0 / value]]
    if n == 2:
        (a, b), (c, d) = matrix[0], matrix[1]
        det = a * d - b * c
        if abs(det) < 1e-15:
            raise ZeroDivisionError("singular normal matrix")
        return [[d / det, -b / det], [-c / det, a / det]]
    return _invert_3x3(matrix)


def _invert_3x3(matrix: List[List[float]]) -> List[List[float]]:
    """Explicit cofactor inverse of a 3x3."""
    m = matrix
    det = (
        m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1])
        - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
        + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0])
    )
    if abs(det) < 1e-15:
        raise ZeroDivisionError("singular normal matrix")

    cof = [
        [
            (m[1][1] * m[2][2] - m[1][2] * m[2][1]) / det,
            -(m[0][1] * m[2][2] - m[0][2] * m[2][1]) / det,
            (m[0][1] * m[1][2] - m[0][2] * m[1][1]) / det,
        ],
        [
            -(m[1][0] * m[2][2] - m[1][2] * m[2][0]) / det,
            (m[0][0] * m[2][2] - m[0][2] * m[2][0]) / det,
            -(m[0][0] * m[1][2] - m[0][2] * m[1][0]) / det,
        ],
        [
            (m[1][0] * m[2][1] - m[1][1] * m[2][0]) / det,
            -(m[0][0] * m[2][1] - m[0][1] * m[2][0]) / det,
            (m[0][0] * m[1][1] - m[0][1] * m[1][0]) / det,
        ],
    ]
    return cof


def _condition_estimate(matrix: List[List[float]]) -> float:
    """Ratio of largest to smallest row-sum norm: a cheap conditioning proxy."""
    norms = [sum(abs(v) for v in row) for row in matrix]
    smallest = min(norms)
    if smallest < 1e-15:
        return float("inf")
    return max(norms) / smallest


# --------------------------------------------------------------------------- #
# Locks
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class AxisLocks:
    """Which axes are pinned, and to what.

    `None` means free.  A number means the axis is held at EXACTLY that value and
    eliminated from the fit -- not nudged towards it, not weighted against it.
    """

    TZ: Optional[float] = None
    AY: Optional[float] = None
    AZ: Optional[float] = None

    @property
    def locked_names(self) -> Tuple[str, ...]:
        return tuple(name for name in PARAMETERS if getattr(self, name) is not None)

    @property
    def free_names(self) -> Tuple[str, ...]:
        return tuple(name for name in PARAMETERS if getattr(self, name) is None)

    def value(self, name: str) -> Optional[float]:
        return getattr(self, name)

    def to_dict(self) -> Dict[str, Optional[float]]:
        return {name: getattr(self, name) for name in PARAMETERS}


@dataclass(frozen=True)
class ToolLock:
    """A declared nominal for the reference tool reading R.

    Not a fitted parameter: R is perfectly aliased with TZ inside a single test
    case, so the only honest thing to do is check consistency between cases and
    say which round moved.
    """

    nominal: Optional[float] = None
    tolerance: float = TOOL_LOCK_TOLERANCE_MM

    @property
    def enabled(self) -> bool:
        return self.nominal is not None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "enabled": self.enabled,
            "nominal": self.nominal,
            "tolerance": self.tolerance,
        }


NO_LOCKS = AxisLocks()
NO_TOOL_LOCK = ToolLock()


# --------------------------------------------------------------------------- #
# The estimate
# --------------------------------------------------------------------------- #
@dataclass
class Estimate:
    """Estimated master data plus everything needed to judge whether to trust it."""

    master: Dict[str, float]
    delta: Dict[str, float]
    standard_error: Dict[str, float]
    interval95: Dict[str, List[float]]
    observable: Dict[str, bool]
    test_cases_used: int
    observations: int
    degrees_of_freedom: int
    rmse: float
    max_abs_residual: float
    condition_number: float
    irls_iterations: int
    converged: bool
    per_case: List[Dict[str, Any]] = field(default_factory=list)
    outliers: List[int] = field(default_factory=list)
    #: True when most rows disagree with each other, so no single row can be
    #: blamed.  Distinct from "outliers is empty", which means the data is clean.
    inconsistent: bool = False
    notes: List[str] = field(default_factory=list)
    method: str = "weighted robust least squares (Huber IRLS) on orthogonal reading modes"
    #: Which axes were held, and to what.  Empty dict values mean nothing was locked.
    locks: Dict[str, Optional[float]] = field(default_factory=dict)
    locked: List[str] = field(default_factory=list)
    free: List[str] = field(default_factory=lambda: list(PARAMETERS))
    #: Per locked axis: the unconstrained estimate, its SE, and the t statistic
    #: of the disagreement, so a wrong lock is visible instead of absorbed.
    lock_diagnostics: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    #: F test on all locks at once, or None when nothing is locked.
    lock_f_test: Optional[Dict[str, Any]] = None
    tool_lock: Dict[str, Any] = field(default_factory=dict)
    tool_diagnostics: Dict[str, Any] = field(default_factory=dict)
    #: Everything the charts need, precomputed server-side so the browser draws
    #: rather than derives.
    diagnostics: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _loaded_master(trial: Trial) -> Optional[Dict[str, float]]:
    """The fully-populated loaded master data, or None if any value is absent.

    MasterData carries three OPTIONAL fields, so "present" is not the same as
    "usable".  An absolute estimate needs all three anchors: a round that loaded
    only TZ tells us nothing about where AY actually is.
    """
    if trial.master is None:
        return None
    loaded = {name: getattr(trial.master, name) for name in PARAMETERS}
    if any(value is None for value in loaded.values()):
        return None
    return {name: float(value) for name, value in loaded.items()}


def _reference_master(trials: Sequence[Trial]) -> Dict[str, float]:
    """The loaded master data to report deltas against: the most recent round."""
    for trial in reversed(list(trials)):
        loaded = _loaded_master(trial)
        if loaded is not None:
            return loaded
    return {name: 0.0 for name in PARAMETERS}


@dataclass
class _Fit:
    """One solve, free or constrained.  Internal: everything is in fit order."""

    values: Dict[str, float]
    standard_error: Dict[str, float]
    normal: List[List[float]]
    covariance: List[List[float]]
    condition_number: float
    #: Residual per observation row, aligned with `labels`.
    residuals: List[float]
    #: Huber factor per row (1.0 = fully trusted).
    huber: List[float]
    #: Inverse-variance weighted SSR over EVERY row, including constraint rows.
    #: This is the quantity the constraint F test compares between fits.
    weighted_ssr_all: float
    variance_scale: float
    dof: int
    iterations: int
    converged: bool
    free_names: Tuple[str, ...]


def _fit_modes(
    rows: Sequence[List[float]],
    targets: Sequence[float],
    sigmas: Sequence[float],
    labels: Sequence[Tuple[int, str]],
    locked: Dict[str, float],
) -> _Fit:
    """Weighted robust least squares over the mode rows, with axes eliminated.

    A locked axis is removed from the unknowns by elimination: its column leaves
    the design, and its contribution moves to the right-hand side.  Its rows STAY
    in the residual vector -- they measure how far the data sits from the value
    the operator pinned, which is exactly what the constraint test needs.

    The free parameters are estimated from the free rows only.  In this model
    that is not an approximation: the design is block-diagonal (one mode per
    parameter, orthogonal by construction), so a constraint row carries no
    information about any other axis.  The uncertainty reported for a free axis
    therefore stays honest whether or not another axis is locked.
    """
    free_names = tuple(name for name in PARAMETERS if name not in locked)
    n_free = len(free_names)
    column_of = {name: index for index, name in enumerate(free_names)}

    # Move the locked contribution to the right-hand side.
    adjusted = [
        target - locked.get(name, 0.0) if name in locked else target
        for target, (_, name) in zip(targets, labels)
    ]

    free_rows = [index for index, (_, name) in enumerate(labels) if name not in locked]
    base_weights = [1.0 / (s * s) for s in sigmas]
    huber = [1.0] * len(rows)

    values = {name: 0.0 for name in PARAMETERS}
    values.update(locked)
    normal: List[List[float]] = [[0.0] * n_free for _ in range(n_free)]
    solution = [0.0] * n_free
    iterations = 0
    converged = n_free == 0

    def residual_of(index: int) -> float:
        _, name = labels[index]
        if name in locked:
            # Nothing to fit: the row measures the constraint itself.
            return adjusted[index]
        return adjusted[index] - solution[column_of[name]]

    if n_free:
        for iterations in range(1, MAX_IRLS_ITERATIONS + 1):
            normal = [[0.0] * n_free for _ in range(n_free)]
            moment = [0.0] * n_free
            for index in free_rows:
                _, name = labels[index]
                column = column_of[name]
                weight = base_weights[index] * huber[index]
                moment[column] += weight * adjusted[index]
                normal[column][column] += weight

            try:
                candidate = _solve(normal, moment)
            except ZeroDivisionError:
                raise ValidationError(
                    "the supplied test cases do not constrain "
                    + (
                        "the free parameters"
                        if locked
                        else "all three parameters"
                    )
                    + "; vary the loaded master data between rounds",
                    {"test_cases": "rank deficient"},
                )

            shift = max(
                (abs(candidate[i] - solution[i]) for i in range(n_free)), default=0.0
            )
            solution = candidate
            if shift < 1e-12:
                converged = True
                break

            # Huber reweight against the current fit, in units of that row's
            # sigma.  Residuals are standardised about their own robust CENTRE,
            # not about zero: a fit dragged off by one bad row leaves the good
            # rows sharing a common nonzero residual, and judging them against
            # zero would penalise the majority for the minority's error.
            #
            # Only free rows take part.  A constraint row's residual is a
            # statement about the lock, not about data quality, and letting it
            # set the robust scale would let a wrong lock silence the very rows
            # that disagree with it.
            scaled = [residual_of(index) / sigmas[index] for index in free_rows]
            centre, scale = _robust_centre_and_scale(scaled)
            for position, index in enumerate(free_rows):
                magnitude = (
                    abs(scaled[position] - centre) / scale if scale > 0 else 0.0
                )
                huber[index] = 1.0 if magnitude <= HUBER_K else HUBER_K / magnitude

        for name in free_names:
            values[name] = solution[column_of[name]]

    residuals = [residual_of(index) for index in range(len(rows))]

    # Free rows only: these are the observations the free parameters were fitted
    # from, so they are the ones that set the free parameters' uncertainty.
    dof = len(free_rows) - n_free
    weighted_ssr_free = sum(
        base_weights[index] * huber[index] * residuals[index] ** 2
        for index in free_rows
    )
    variance_scale = (weighted_ssr_free / dof) if dof > 0 else 0.0

    # Every row, at the plain inverse-variance weight: the comparable number
    # across a free and a constrained fit.
    weighted_ssr_all = sum(
        base_weights[index] * residuals[index] ** 2 for index in range(len(rows))
    )

    if n_free:
        try:
            covariance = _invert(normal)
        except ZeroDivisionError:
            raise ValidationError(
                "cannot quantify uncertainty from these test cases; the normal "
                "matrix is singular",
                {"test_cases": "rank deficient"},
            )
    else:
        covariance = []

    standard_error: Dict[str, float] = {}
    for name in PARAMETERS:
        if name in locked:
            # A lock is a statement of certainty, so it carries no uncertainty
            # of its own.  The disagreement with the data is reported separately.
            standard_error[name] = 0.0
        else:
            column = column_of[name]
            standard_error[name] = math.sqrt(
                max(covariance[column][column] * variance_scale, 0.0)
            )

    return _Fit(
        values=values,
        standard_error=standard_error,
        normal=normal,
        covariance=covariance,
        condition_number=_condition_estimate(normal) if n_free else 1.0,
        residuals=residuals,
        huber=huber,
        weighted_ssr_all=weighted_ssr_all,
        variance_scale=variance_scale,
        dof=dof,
        iterations=iterations,
        converged=converged,
        free_names=free_names,
    )


def estimate_master_data(
    trials: Sequence[Trial],
    min_cases: int = MIN_TEST_CASES,
    locks: AxisLocks = NO_LOCKS,
    tool_lock: ToolLock = NO_TOOL_LOCK,
) -> Estimate:
    """Fit (TZ, AY, AZ) jointly across every supplied test case.

    Each test case contributes three observation equations, one per orthogonal
    reading mode.  A test case without loaded master data cannot say what the
    truth is (only what changed), so it is skipped with a note rather than
    silently treated as zero.

    `locks` pins any subset of the three axes at exact values; the pinned axes are
    eliminated from the fit and tested against the data afterwards.  `tool_lock`
    declares a nominal reference tool reading R and reports which rounds drifted
    from it -- R itself is never fitted, because it is perfectly aliased with TZ.
    """
    usable: List[Tuple[int, Trial, ModeDecomposition, Dict[str, float]]] = []
    notes: List[str] = []

    for position, trial in enumerate(trials, start=1):
        loaded = _loaded_master(trial)
        if loaded is None:
            notes.append(
                f"Test case {position} does not carry all three loaded values "
                f"(TZ, AY, AZ), so it cannot anchor an absolute estimate; it is "
                f"excluded from the fit."
            )
            continue
        readings = trial.readings
        usable.append(
            (
                position,
                trial,
                decompose_readings(readings.A1, readings.A2, readings.B1, readings.B2),
                loaded,
            )
        )

    if len(usable) < min_cases:
        raise ValidationError(
            f"need at least {min_cases} test cases with loaded master data to "
            f"estimate three parameters; got {len(usable)}",
            {"test_cases": f"at least {min_cases} required, {len(usable)} usable"},
        )

    # ---- build the design matrix ----------------------------------------- #
    # Row per (test case, mode).  Each row reads: parameter_j = loaded - mode.
    rows: List[List[float]] = []
    targets: List[float] = []
    sigmas: List[float] = []
    labels: List[Tuple[int, str]] = []

    for position, trial, modes, loaded in usable:
        mode_values = modes.to_dict()
        for index, name in enumerate(PARAMETERS):
            row = [0.0, 0.0, 0.0]
            row[index] = 1.0
            rows.append(row)
            targets.append(loaded[name] - mode_values[MODES[name]])
            sigmas.append(modes.sigma)
            labels.append((position, name))

    n_obs = len(rows)
    locked_values = {
        name: float(locks.value(name))  # type: ignore[arg-type]
        for name in locks.locked_names
    }

    # ---- the fits --------------------------------------------------------- #
    # The unconstrained fit is ALWAYS computed, even when axes are locked: it is
    # what makes a lock testable.  Without it a wrong lock would just quietly
    # inflate the residuals of the other two axes.
    free_fit = _fit_modes(rows, targets, sigmas, labels, {})
    fit = free_fit if not locked_values else _fit_modes(
        rows, targets, sigmas, labels, locked_values
    )

    base_weights = [1.0 / (s * s) for s in sigmas]
    weights = [b * h for b, h in zip(base_weights, fit.huber)]
    residuals = fit.residuals
    dof = fit.dof
    solution = [fit.values[name] for name in PARAMETERS]
    iterations = fit.iterations
    converged = fit.converged
    normal = fit.normal
    covariance = fit.covariance
    variance_scale = fit.variance_scale
    condition_number = fit.condition_number

    rmse = math.sqrt(sum(r * r for r in residuals) / n_obs) if n_obs else 0.0
    max_abs_residual = max((abs(r) for r in residuals), default=0.0)

    t_crit = _t_critical(dof)

    master: Dict[str, float] = {}
    standard_error: Dict[str, float] = {}
    interval95: Dict[str, List[float]] = {}
    observable: Dict[str, bool] = {}

    free_column = {name: index for index, name in enumerate(fit.free_names)}

    for name in PARAMETERS:
        value = fit.values[name]
        err = fit.standard_error[name]
        master[name] = value
        standard_error[name] = err
        if name in locked_values:
            # Held exactly: the interval is the point itself, and the axis is
            # "observable" by fiat because it was not estimated at all.
            interval95[name] = [value, value]
            observable[name] = True
        elif math.isfinite(t_crit):
            half = t_crit * err
            interval95[name] = [value - half, value + half]
            observable[name] = normal[free_column[name]][free_column[name]] > 1e-9
        else:
            interval95[name] = [float("-inf"), float("inf")]
            observable[name] = normal[free_column[name]][free_column[name]] > 1e-9

    reference = _reference_master([trial for _, trial, _, _ in usable])
    delta = {name: master[name] - reference.get(name, 0.0) for name in PARAMETERS}

    # ---- per-test-case report and outlier flags -------------------------- #
    per_case: List[Dict[str, Any]] = []
    scaled_residuals = [r / s for r, s in zip(residuals, sigmas)]
    # The robust scale comes from the FREE rows only.  A locked axis whose value
    # is a little off gives every row in that mode the same large residual, which
    # would inflate the yardstick and hide a genuinely bad round.
    centre, scale = _robust_centre_and_scale(
        [
            scaled_residuals[index]
            for index, (_, name) in enumerate(labels)
            if name not in locked_values
        ]
    )

    def standardise(index: int) -> float:
        """How far this observation sits from the population's own centre."""
        if scale <= 0:
            return 0.0
        return (scaled_residuals[index] - centre) / scale

    worst_by_position: Dict[int, float] = {}
    case_details: Dict[int, Dict[str, Any]] = {}

    for position, trial, modes, loaded in usable:
        case_rows = [i for i, (pos, _) in enumerate(labels) if pos == position]
        case_residuals = {labels[i][1]: residuals[i] for i in case_rows}
        standardised = {labels[i][1]: standardise(i) for i in case_rows}
        # A row is only a candidate if it is BOTH statistically unusual and
        # physically meaningful.  Either test alone gives a bad answer: sigma
        # alone flags two-micron indicator scatter, millimetres alone ignores how
        # repeatable this particular set actually is.
        #
        # Locked modes are excluded from blame entirely: their residual measures
        # the lock, not the round, and every round shares it.
        judged = [
            index for index in case_rows if labels[index][1] not in locked_values
        ]
        worst_absolute = max((abs(residuals[i]) for i in judged), default=0.0)
        worst_by_position[position] = (
            max((abs(standardise(i)) for i in judged), default=0.0)
            if worst_absolute > OUTLIER_FLOOR_MM
            else 0.0
        )
        case_details[position] = {
            "position": position,
            "label": trial.label or "",
            "loaded_master": loaded,
            "modes": modes.to_dict(),
            "residual": case_residuals,
            "standardised_residual": standardised,
            "tool_input": trial.readings.tool_output,
            "weight": min(weights[i] / base_weights[i] for i in case_rows),
        }

    # Decide the flags across the whole set, not row by row.  A per-row decision
    # can end up accusing most of the table, which tells the operator nothing
    # actionable: if the majority "disagrees", the set is inconsistent rather
    # than containing bad rows.
    outliers: List[int] = []
    inconsistent = False

    if len(usable) >= MIN_CASES_FOR_OUTLIER_FLAG:
        exceeding = [
            position
            for position, worst in worst_by_position.items()
            if worst > OUTLIER_FLAG_SIGMA
        ]
        allowance = int((len(usable) * MAX_OUTLIER_FRACTION) - 1e-9)
        if len(exceeding) > allowance:
            # No majority to appeal to: report the set, name nobody.
            inconsistent = True
        else:
            outliers = sorted(
                exceeding, key=lambda position: -worst_by_position[position]
            )

    for position in sorted(case_details):
        detail = case_details[position]
        detail["outlier"] = position in outliers
        per_case.append(detail)

    # ---- operator-facing notes ------------------------------------------- #
    if dof <= 0:
        notes.append(
            f"With {len(usable)} test cases the fit has no spare information to "
            f"estimate uncertainty from, so the intervals above are not "
            f"meaningful. Add another round."
        )
    if condition_number > CONDITION_LIMIT:
        notes.append(
            f"The test cases barely constrain the parameters (conditioning "
            f"{condition_number:.1e}). Vary the loaded master data between rounds "
            f"so each parameter is actually exercised."
        )
    for name in PARAMETERS:
        if not observable[name]:
            notes.append(
                f"{name} is not observable from these test cases; its reported "
                f"value is carried over rather than measured."
            )
    if inconsistent:
        notes.append(
            "No single row can be blamed: most of the test cases disagree with "
            "each other by more than their own repeatability. That points at the "
            "set rather than one entry -- most often the loaded master data was "
            "changed between rounds by more than the readings moved, which means "
            "the readings are not responding to the parameter being adjusted. "
            "Confirm the values were actually keyed into the control and that "
            "the indicator is reading the same feature every round."
        )
    elif outliers:
        notes.append(
            "Test case(s) "
            + ", ".join(str(p) for p in outliers)
            + " disagree with the rest and were down-weighted. Check for a "
            "mis-keyed reading or a setup that moved mid-round."
        )
    elif len(usable) < MIN_CASES_FOR_OUTLIER_FLAG:
        notes.append(
            f"With {len(usable)} test cases no row can be judged an outlier: "
            f"there is no majority for a row to disagree with. Rounds are still "
            f"weighted by their own repeatability. Add "
            f"{MIN_CASES_FOR_OUTLIER_FLAG - len(usable)} more to enable "
            f"bad-row detection."
        )
    if not converged:
        notes.append(
            "Robust reweighting hit its iteration cap; the estimate is usable "
            "but the data are unusually scattered."
        )
    worst_drift = max(abs(m.drift) for _, _, m, _ in usable)
    if worst_drift > 0.02:
        notes.append(
            f"Largest zero-station drift across the set is {worst_drift:.4f} mm "
            f"(A1 vs B2, same station). That is measurement scatter, not "
            f"geometry, and it widens every interval above."
        )

    # ---- lock diagnostics ------------------------------------------------- #
    lock_diagnostics = _lock_diagnostics(locked_values, free_fit, notes)
    lock_f_test = _lock_f_test(locked_values, fit, free_fit, notes)
    tool_diagnostics = _tool_diagnostics(usable, tool_lock, notes)

    if locked_values:
        held = ", ".join(
            f"{name} = {value:.4f}" for name, value in sorted(locked_values.items())
        )
        free_list = ", ".join(fit.free_names) or "nothing"
        notes.insert(
            0,
            f"Held exactly: {held}. Fitted: {free_list}. A locked axis is removed "
            f"from the fit, so it cannot absorb error from the others and the "
            f"remaining axes each gain a degree of freedom.",
        )

    diagnostics = _chart_diagnostics(
        usable=usable,
        labels=labels,
        residuals=residuals,
        sigmas=sigmas,
        standardise=standardise,
        locked_values=locked_values,
        master=master,
        standard_error=standard_error,
        interval95=interval95,
    )

    return Estimate(
        master=master,
        delta=delta,
        standard_error=standard_error,
        interval95=interval95,
        observable=observable,
        test_cases_used=len(usable),
        observations=n_obs,
        degrees_of_freedom=dof,
        rmse=rmse,
        max_abs_residual=max_abs_residual,
        condition_number=condition_number,
        irls_iterations=iterations,
        converged=converged,
        per_case=per_case,
        outliers=outliers,
        inconsistent=inconsistent,
        notes=notes,
        locks=locks.to_dict(),
        locked=[name for name in PARAMETERS if name in locked_values],
        free=list(fit.free_names),
        lock_diagnostics=lock_diagnostics,
        lock_f_test=lock_f_test,
        tool_lock=tool_lock.to_dict(),
        tool_diagnostics=tool_diagnostics,
        diagnostics=diagnostics,
    )


# --------------------------------------------------------------------------- #
# Lock diagnostics
# --------------------------------------------------------------------------- #
def _lock_diagnostics(
    locked_values: Dict[str, float],
    free_fit: _Fit,
    notes: List[str],
) -> Dict[str, Dict[str, Any]]:
    """Test every locked axis against what the data alone would have said.

    The comparison is a t test of the free estimate against the pinned value:

        t = (free_estimate - locked_value) / SE(free_estimate)

    A lock that survives this test is confirmation.  A lock that fails it is the
    single most useful thing the tool can tell the operator, because a wrong lock
    does not announce itself -- it silently shifts nothing at all, since the axis
    was never fitted.
    """
    diagnostics: Dict[str, Dict[str, Any]] = {}

    for name, locked_at in sorted(locked_values.items()):
        free_value = free_fit.values[name]
        free_error = free_fit.standard_error[name]
        difference = free_value - locked_at
        if free_error > 0:
            t_stat: Optional[float] = difference / free_error
        else:
            t_stat = None

        agrees = t_stat is None or abs(t_stat) <= LOCK_DISAGREEMENT_SIGMA
        if agrees:
            verdict = (
                "the data agree with this lock"
                if t_stat is not None
                else "no spare information to test this lock against"
            )
        else:
            verdict = (
                f"the data disagree with this lock by {abs(t_stat):.1f} sigma"
            )

        diagnostics[name] = {
            "locked_at": locked_at,
            "free_estimate": free_value,
            "standard_error": free_error,
            "difference": difference,
            "t_statistic": t_stat,
            "agrees": agrees,
            "verdict": verdict,
        }

        if not agrees:
            notes.append(
                f"{name} is locked at {locked_at:.4f} but the readings alone put "
                f"it at {free_value:.4f} +/- {free_error:.4f} -- a disagreement of "
                f"{abs(t_stat):.1f} sigma. Either the lock is wrong or something "
                f"in the setup moved. Unlock {name} and re-fit to see what the "
                f"data want."
            )

    return diagnostics


def _lock_f_test(
    locked_values: Dict[str, float],
    fit: _Fit,
    free_fit: _Fit,
    notes: List[str],
) -> Optional[Dict[str, Any]]:
    """F test on all locks at once (Draper & Smith 1998, sec. 3.3).

        F = ((SSR_locked - SSR_free) / q) / (SSR_free / dof_free)

    One axis at a time is covered by the t tests above; this asks the joint
    question, which is the right one when two axes are pinned together and each
    looks individually tolerable while the pair does not.
    """
    if not locked_values:
        return None

    q = len(locked_values)
    dof_free = free_fit.dof
    if dof_free <= 0:
        return {
            "statistic": None,
            "constraints": q,
            "dof_free": dof_free,
            "acceptable": True,
            "verdict": "not enough test cases to test the locks jointly",
        }

    ssr_free = free_fit.weighted_ssr_all
    ssr_locked = fit.weighted_ssr_all
    denominator = ssr_free / dof_free

    if denominator <= 0:
        return {
            "statistic": None,
            "constraints": q,
            "dof_free": dof_free,
            "acceptable": True,
            "verdict": "the free fit is exact, so the locks cannot be tested",
        }

    statistic = ((ssr_locked - ssr_free) / q) / denominator
    # Compared against the square of the t threshold: with q = 1 the F test and
    # the t test are the same test, so the two verdicts cannot contradict.
    limit = LOCK_DISAGREEMENT_SIGMA ** 2
    acceptable = statistic <= limit

    result = {
        "statistic": statistic,
        "constraints": q,
        "dof_free": dof_free,
        "limit": limit,
        "acceptable": acceptable,
        "verdict": (
            "the locked values are consistent with the readings"
            if acceptable
            else "the locked values, taken together, do not fit the readings"
        ),
    }

    if not acceptable and q > 1:
        notes.append(
            f"Taken together the {q} locked axes do not fit the readings "
            f"(F = {statistic:.1f} against a limit of {limit:.1f}). Try unlocking "
            f"them one at a time to find which one the data object to."
        )

    return result


def _tool_diagnostics(
    usable: Sequence[Tuple[int, Trial, ModeDecomposition, Dict[str, float]]],
    tool_lock: ToolLock,
    notes: List[str],
) -> Dict[str, Any]:
    """Check the reference tool geometry for consistency across the set.

    Two independent checks, because they catch different faults:

      1. Against the declared nominal, per round.  Catches a tool that was
         re-set, swapped, or mis-keyed in one specific round -- and names it.

      2. Correlation between R and the common mode across rounds.  A tool-length
         change is perfectly aliased with TZ (it shifts all four readings
         equally), so if R moved and the common mode moved with it, the TZ
         estimate is contaminated.  This check works even with no nominal
         declared, which is why it always runs.
    """
    readings = [(position, trial.readings.tool_output) for position, trial, _, _ in usable]
    commons = [modes.common for _, _, modes, _ in usable]
    values = [value for _, value in readings]

    spread = (max(values) - min(values)) if values else 0.0

    cases: List[Dict[str, Any]] = []
    exceeding: List[int] = []

    if tool_lock.enabled:
        nominal = float(tool_lock.nominal)  # type: ignore[arg-type]
        for position, value in readings:
            deviation = value - nominal
            within = abs(deviation) <= tool_lock.tolerance
            if not within:
                exceeding.append(position)
            cases.append(
                {
                    "position": position,
                    "observed": value,
                    "deviation": deviation,
                    "within_tolerance": within,
                }
            )

    correlation = _correlation(values, commons)
    correlation_t: Optional[float] = None
    correlated = False
    if correlation is not None and abs(correlation) < 1.0:
        count = len(values)
        correlation_t = correlation * math.sqrt(
            (count - 2) / (1.0 - correlation * correlation)
        )
        correlated = (
            abs(correlation) >= TOOL_CORRELATION_LIMIT
            and abs(correlation_t) > _t_critical(count - 2)
        )
    elif correlation is not None:
        # Perfect correlation: R and the common mode moved in lockstep.
        correlated = True

    if exceeding:
        listed = ", ".join(str(p) for p in exceeding)
        notes.append(
            f"Reference tool reading is locked at "
            f"{float(tool_lock.nominal):.4f} +/- {tool_lock.tolerance:.4f} mm, but "
            f"test case(s) {listed} are outside that band. A tool-length change is "
            f"indistinguishable from a TZ error inside one round, so those rounds "
            f"are measuring a different tool than the rest."
        )

    if correlated:
        notes.append(
            f"The reference tool reading and the common mode move together across "
            f"the set (r = {correlation:+.2f}). That is the signature of tool "
            f"geometry leaking into TZ rather than a real Z datum error -- "
            f"re-measure the tool and repeat the rounds that used the odd value."
        )

    return {
        "enabled": tool_lock.enabled,
        "nominal": tool_lock.nominal,
        "tolerance": tool_lock.tolerance,
        "spread": spread,
        "cases": cases,
        "out_of_tolerance": exceeding,
        "correlation_with_common_mode": correlation,
        "correlation_t": correlation_t,
        "correlated": correlated,
        "aliased_with": "TZ",
    }


# --------------------------------------------------------------------------- #
# Chart data
# --------------------------------------------------------------------------- #
def _chart_diagnostics(
    usable: Sequence[Tuple[int, Trial, ModeDecomposition, Dict[str, float]]],
    labels: Sequence[Tuple[int, str]],
    residuals: Sequence[float],
    sigmas: Sequence[float],
    standardise: Any,
    locked_values: Dict[str, float],
    master: Dict[str, float],
    standard_error: Dict[str, float],
    interval95: Dict[str, List[float]],
) -> Dict[str, Any]:
    """Everything the charts draw, computed once here.

    Deliberately server-side.  The browser previously re-derived numbers it drew,
    which is how a chart ends up disagreeing with the table above it.  There is
    one source of truth for every value on screen.
    """
    positions = [position for position, _, _, _ in usable]

    # Residual series, one per parameter, in test-case order.
    series: Dict[str, List[Dict[str, Any]]] = {name: [] for name in PARAMETERS}
    for index, (position, name) in enumerate(labels):
        series[name].append(
            {
                "position": position,
                "residual": residuals[index],
                "standardised": standardise(index),
                "sigma": sigmas[index],
                "locked": name in locked_values,
            }
        )

    # Run chart on the zero-station drift, with robust control limits.  Drift is
    # the honest noise channel (A1 and B2 are the same station), so its own
    # scatter sets the limits rather than an assumed tolerance.
    drifts = [modes.drift for _, _, modes, _ in usable]
    drift_centre, drift_scale = _robust_centre_and_scale(drifts)
    run_chart = {
        "points": [
            {"position": position, "value": value}
            for position, value in zip(positions, drifts)
        ],
        "centre": drift_centre,
        "sigma": drift_scale,
        "limit_2sigma": [drift_centre - 2 * drift_scale, drift_centre + 2 * drift_scale],
        "limit_3sigma": [drift_centre - 3 * drift_scale, drift_centre + 3 * drift_scale],
        "out_of_control": [
            position
            for position, value in zip(positions, drifts)
            if drift_scale > 0 and abs(value - drift_centre) > 3 * drift_scale
        ],
    }

    # Normal probability plot of the standardised residuals, Blom positions.
    standardised_all = sorted(
        standardise(index)
        for index, (_, name) in enumerate(labels)
        if name not in locked_values
    )
    qq = [
        {"theoretical": normal_quantile(p), "sample": value}
        for p, value in zip(_blom_positions(len(standardised_all)), standardised_all)
    ]

    # Per-case mode magnitudes: what the quality bars draw.
    mode_bars = [
        {
            "position": position,
            "common": modes.common,
            "differential": modes.differential,
            "symmetry": modes.symmetry,
            "drift": modes.drift,
            "sigma": modes.sigma,
        }
        for position, _, modes, _ in usable
    ]

    parameter_bars = [
        {
            "name": name,
            "value": master[name],
            "standard_error": standard_error[name],
            "interval95": interval95[name],
            "locked": name in locked_values,
        }
        for name in PARAMETERS
    ]

    return {
        "positions": positions,
        "residual_series": series,
        "run_chart": run_chart,
        "qq": qq,
        "mode_bars": mode_bars,
        "parameter_bars": parameter_bars,
        "tool_inputs": [
            {"position": position, "value": trial.readings.tool_output}
            for position, trial, _, _ in usable
        ],
    }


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
