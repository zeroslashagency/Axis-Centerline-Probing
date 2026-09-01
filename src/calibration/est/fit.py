"""The weighted, robust (IRLS/Huber) constrained least-squares fit itself.

This is the seam that fixes the import direction for the whole package:
`uncertainty._cross_validate` and `diagnostics._dual_fit_sign_gate` both re-run
the fit, so those modules depend on this one and never the reverse.

Depends on: constants, stats, linalg.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Sequence, Tuple

from src.calibration.models import ValidationError

from src.calibration.est.constants import (
    HUBER_K,
    MAX_IRLS_ITERATIONS,
    PARAMETERS,
)
from src.calibration.est.stats import _robust_centre_and_scale
from src.calibration.est.linalg import (
    _condition_estimate,
    _invert,
    _solve,
)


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
    # Huber down-weighting deflates the SSR: a row held at weight w contributes
    # only w of its squared residual, so the sum is smaller than the number of
    # rows it is about to be divided by.  The correction is the REALISED mean
    # weight on this data set -- the fraction of an ordinary sum of squares that
    # actually survived down-weighting -- so it is exactly 1.0 when nothing was
    # down-weighted and grows only as rows are genuinely pulled in.
    #
    # A fixed factor was tried first and rejected.  The textbook constant for
    # k = 1.345 under Gaussian noise inflates every standard error by 18% even on
    # clean data where every weight is 1.0, which is not a correction but a
    # blanket widening.  Its apparent success was a coincidence: sqrt(1.3859) =
    # 1.177, and the t ratio between 5 and 12 degrees of freedom is 2.571/2.179 =
    # 1.180.  It was standing in for the effective-dof error, which is fixed
    # properly at NOISE_ESTIMATES_PER_ROUND.
    huber_scale_correction = 1.0
    if free_rows:
        realised = sum(huber[index] for index in free_rows) / len(free_rows)
        if realised > 0.0:
            huber_scale_correction = 1.0 / realised
    variance_scale = (
        (weighted_ssr_free / dof) * huber_scale_correction if dof > 0 else 0.0
    )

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
