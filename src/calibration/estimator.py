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

# This module is a re-export shim.  The implementation lives in the
# `src.calibration.est` package, split by single purpose and layered so that
# imports only ever point one way; see `src/calibration/est/__init__.py` for the
# layering and the one-way rule.  The docstring above is the method
# documentation for the whole estimator and stays here.
#
# Names are re-exported EXPLICITLY, in layer order.  Every name that any caller
# or test imports must be listed, including the private ones (`_fit_modes`,
# `_f_critical`, `_t_critical`) and `MODE_NOISE_GAIN`, none of which appear in
# `__all__`.  Do not replace this with `import *`.

from src.calibration.est.constants import (
    MODES,
    PARAMETERS,
    MODE_NOISE_GAIN,
    MIN_TEST_CASES,
    SIGMA_FLOOR,
    POOLED_SIGMA_FRACTION,
    HUBER_K,
    NOISE_ESTIMATES_PER_ROUND,
    CHI2_ACCEPTABLE,
    BIRGE_INFLATION_THRESHOLD,
    REPRODUCIBILITY_RATIO_LIMIT,
    LOO_RATIO_LIMIT,
    MIN_CASES_FOR_OUTLIER_FLAG,
    OUTLIER_FLAG_SIGMA,
    OUTLIER_FLOOR_MM,
    OUTLIER_GROSS_MM,
    MAX_OUTLIER_FRACTION,
    MAX_IRLS_ITERATIONS,
    CONDITION_LIMIT,
    CONVENTION_LEVERAGE_MIN,
    DUAL_FIT_SSR_RATIO_THRESHOLD,
    DUAL_FIT_CORRELATION_THRESHOLD,
    SIGN_FLIP_SPREAD_RATIO,
    SIGN_SIGNIFICANT_MM,
    TOOL_LOCK_TOLERANCE_MM,
    LOCK_DISAGREEMENT_SIGMA,
    TOOL_CORRELATION_LIMIT,
    _F_TEST_SSR_FLOOR,
)
from src.calibration.est.stats import (
    _T_TABLE,
    _t_critical,
    normal_quantile,
    _blom_positions,
    _correlation,
    _F_TABLE,
    _F_DENOMINATORS,
    _f_critical,
    _robust_centre_and_scale,
    _median,
)
from src.calibration.est.linalg import (
    _solve,
    _invert,
    _invert_3x3,
    _condition_estimate,
)
from src.calibration.est.modes import (
    ModeDecomposition,
    decompose_readings,
    pooled_sigma,
)
from src.calibration.est.trials import (
    _loaded_master,
    _reference_master,
)
from src.calibration.est.locks import (
    AxisLocks,
    ToolLock,
    NO_LOCKS,
    NO_TOOL_LOCK,
)
from src.calibration.est.estimate import (
    Estimate,
)
from src.calibration.est.fit import (
    _Fit,
    _fit_modes,
)
from src.calibration.est.forward import (
    predict_readings,
    evaluate_candidate,
)
from src.calibration.est.uncertainty import (
    _effective_dof,
    _duplicate_groups,
    _consistency,
    _variance_components,
    _prediction_interval,
    _cross_validate,
)
from src.calibration.est.diagnostics import (
    _convention_leverage,
    _dual_fit_sign_gate,
    _sign_consistency,
    _lock_diagnostics,
    _lock_f_test,
    _tool_diagnostics,
)
from src.calibration.est.charts import (
    _chart_diagnostics,
)
from src.calibration.est.verdict import (
    _verdict,
)
from src.calibration.est.core import (
    estimate_master_data,
)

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
    "pooled_sigma",
    "normal_quantile",
    "predict_readings",
    "evaluate_candidate",
    "estimate_master_data",
]


