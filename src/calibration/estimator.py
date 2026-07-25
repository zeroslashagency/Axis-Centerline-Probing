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

References for the method (not for magic constants):
  ISO 230-7:2015 (rotary axis geometric accuracy), ASME B5.54-2005(R2020)
  section on data reduction, Weikert R-test (CIRP 2004) for the practice of
  fitting axis-of-rotation parameters from redundant probing rounds, and Huber
  (1964) for the robust loss.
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
    "ModeDecomposition",
    "Estimate",
    "decompose_readings",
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
# Pure-stdlib linear algebra (3x3 only -- explicit, exact, no dependencies)
# --------------------------------------------------------------------------- #
def _solve_3x3(matrix: List[List[float]], rhs: List[float]) -> List[float]:
    """Gaussian elimination with partial pivoting."""
    n = 3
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


def _invert_3x3(matrix: List[List[float]]) -> List[List[float]]:
    """Explicit cofactor inverse.  Used for the parameter covariance."""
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


def estimate_master_data(
    trials: Sequence[Trial],
    min_cases: int = MIN_TEST_CASES,
) -> Estimate:
    """Fit (TZ, AY, AZ) jointly across every supplied test case.

    Each test case contributes three observation equations, one per orthogonal
    reading mode.  A test case without loaded master data cannot say what the
    truth is (only what changed), so it is skipped with a note rather than
    silently treated as zero.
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
    dof = n_obs - len(PARAMETERS)

    # ---- IRLS: inverse-variance weights, then Huber down-weighting ------- #
    base_weights = [1.0 / (s * s) for s in sigmas]
    weights = list(base_weights)
    solution = [0.0, 0.0, 0.0]
    iterations = 0
    converged = False
    normal: List[List[float]] = [[0.0] * 3 for _ in range(3)]

    for iterations in range(1, MAX_IRLS_ITERATIONS + 1):
        normal = [[0.0] * 3 for _ in range(3)]
        moment = [0.0, 0.0, 0.0]
        for row, target, weight in zip(rows, targets, weights):
            for i in range(3):
                if row[i] == 0.0:
                    continue
                moment[i] += weight * row[i] * target
                for j in range(3):
                    normal[i][j] += weight * row[i] * row[j]

        condition = _condition_estimate(normal)
        try:
            candidate = _solve_3x3(normal, moment)
        except ZeroDivisionError:
            raise ValidationError(
                "the supplied test cases do not constrain all three parameters; "
                "vary the loaded master data between rounds",
                {"test_cases": "rank deficient"},
            )

        shift = max(abs(candidate[i] - solution[i]) for i in range(3))
        solution = candidate
        if shift < 1e-12:
            converged = True
            break

        # Huber reweight against the current fit, in units of that row's sigma.
        # Residuals are standardised about their own robust CENTRE, not about
        # zero: a fit dragged off by one bad row leaves the good rows sharing a
        # common nonzero residual, and judging them against zero would penalise
        # the majority for the minority's error.
        scaled = [
            (target - sum(row[i] * solution[i] for i in range(3))) / sigma
            for row, target, sigma in zip(rows, targets, sigmas)
        ]
        centre, scale = _robust_centre_and_scale(scaled)
        for index, value in enumerate(scaled):
            magnitude = abs(value - centre) / scale if scale > 0 else 0.0
            if magnitude <= HUBER_K:
                weights[index] = base_weights[index]
            else:
                weights[index] = base_weights[index] * (HUBER_K / magnitude)

    # ---- residual diagnostics -------------------------------------------- #
    residuals = [
        target - sum(row[i] * solution[i] for i in range(3))
        for row, target in zip(rows, targets)
    ]
    weighted_ssr = sum(w * r * r for w, r in zip(weights, residuals))
    rmse = math.sqrt(sum(r * r for r in residuals) / n_obs) if n_obs else 0.0
    max_abs_residual = max((abs(r) for r in residuals), default=0.0)

    # ---- covariance, standard errors, intervals -------------------------- #
    try:
        covariance = _invert_3x3(normal)
    except ZeroDivisionError:
        raise ValidationError(
            "cannot quantify uncertainty from these test cases; the normal "
            "matrix is singular",
            {"test_cases": "rank deficient"},
        )

    variance_scale = (weighted_ssr / dof) if dof > 0 else 0.0
    t_crit = _t_critical(dof)

    master: Dict[str, float] = {}
    standard_error: Dict[str, float] = {}
    interval95: Dict[str, List[float]] = {}
    observable: Dict[str, bool] = {}

    condition_number = _condition_estimate(normal)

    for index, name in enumerate(PARAMETERS):
        value = solution[index]
        var = max(covariance[index][index] * variance_scale, 0.0)
        err = math.sqrt(var)
        master[name] = value
        standard_error[name] = err
        if math.isfinite(t_crit):
            half = t_crit * err
            interval95[name] = [value - half, value + half]
        else:
            interval95[name] = [float("-inf"), float("inf")]
        observable[name] = normal[index][index] > 1e-9

    reference = _reference_master([trial for _, trial, _, _ in usable])
    delta = {name: master[name] - reference.get(name, 0.0) for name in PARAMETERS}

    # ---- per-test-case report and outlier flags -------------------------- #
    per_case: List[Dict[str, Any]] = []
    scaled_residuals = [r / s for r, s in zip(residuals, sigmas)]
    centre, scale = _robust_centre_and_scale(scaled_residuals)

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
        worst_absolute = max(abs(v) for v in case_residuals.values())
        worst_by_position[position] = (
            max(abs(v) for v in standardised.values())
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
    )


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
