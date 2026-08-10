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
    "pooled_sigma",
    "normal_quantile",
    "predict_readings",
    "evaluate_candidate",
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

#: Standard deviation gain of each reading mode relative to the indicator noise.
#:
#: Given i.i.d. indicator noise with sd s, each mode's scatter depends on how its
#: readings combine:
#:     common       = (A1+A2+B1+B2)/4  -> sd = s/2       (mean of 4)
#:     symmetry     = (A1+B2-A2-B1)/4  -> sd = sqrt(4)s/4 = s/2  (sum of 4 scaled)
#:     differential = (B1-A2)/2        -> sd = sqrt(2)s/2  (difference of 2 halved)
#:     drift        = B2-A1            -> sd = sqrt(2)s    (difference of 2)
#:
#: These are the multipliers by which a round's reading sigma (estimated from
#: drift) must be scaled to get each mode row's true observation noise.  Without
#: this the fit treats all three mode rows as equally noisy, chi2/dof is wrong,
#: and reported standard errors are too large (measured coverage was 76-79%
#: instead of the nominal 95%).
MODE_NOISE_GAIN: Dict[str, float] = {
    "common": 0.5,
    "symmetry": 0.5,
    "differential": 1.0 / math.sqrt(2.0),
    "drift": math.sqrt(2.0),
}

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

#: Fraction of the POOLED scatter below which no single round's sigma may fall.
#:
#: This exists because of a real, reproduced failure.  A round's sigma was taken
#: from its own drift alone: sigma_i = |B2 - A1| / sqrt(2).  That is a variance
#: estimate with ONE degree of freedom, and the sampling distribution of such an
#: estimate is chi with 1 dof -- its own relative standard error is sqrt(2), i.e.
#: 141%.  Treating it as an oracle is not a small approximation, it is using a
#: number that is wrong by a factor of two most of the time.
#:
#: The pathological case is not hypothetical.  Five real rounds, one of which
#: repeated its zero station exactly (drift = 0.000).  Its sigma hit the 1 micron
#: instrument floor, so its weight became 1/(0.001)^2 = 1e6, while a round with
#: 60 microns of drift got 556.  One round carried 1800 times the influence of
#: another, the fit collapsed onto it, and the tool reported +/-3.3 microns of
#: confidence on rounds that disagreed with each other by 250 microns.
#:
#: The fix is to pool.  The pooled estimate
#:
#:     s_pooled = sqrt( sum(drift_i^2) / (2N) )
#:
#: has N degrees of freedom instead of one (GUM JCGM 100:2008 sec. 4.2 on Type A
#: evaluation; ISO 5725-2:2019 sec. 6.4 on pooling within-condition variances).
#: Each round's sigma is then floored at a fraction of it, which is a cheap
#: stand-in for shrinking each estimate toward the pooled value -- the
#: James-Stein idea without the iteration, which matters in stdlib Python.
#:
#: At 0.5 a round can be weighted at most 4x the pooled variance, so a lucky zero
#: drift buys a modest advantage instead of a monopoly.  A genuinely repeatable
#: round is still trusted more than a sloppy one; it just cannot silence the rest.
POOLED_SIGMA_FRACTION = 0.5

#: Huber threshold in units of sigma.  1.345 is the standard choice giving 95%
#: efficiency against Gaussian noise while bounding an outlier's influence.
HUBER_K = 1.345

#: Number of independent noise estimates each round contributes.
#:
#: A round supplies three observation rows (one per axis) but only ONE reading of
#: its own noise: the drift B2 - A1, the single station measured twice.  The
#: variance behind every reported interval therefore rests on N numbers, not on
#: the 3N rows, and `dof = 3N - 3` overstates it by a factor of three.
#:
#: This matters at the sizes this tool works at.  With five rounds the fit claims
#: 12 degrees of freedom, t(12) = 2.179, when the scale estimate is closer to
#: t(5) = 2.571 -- a 18% narrower interval than the data supports.  Measured 95%
#: interval coverage was 76-79%; correcting the effective dof (with no other
#: change) moved it to 88-92%.  GUM JCGM 100:2008 sec. G.4 is explicit that when
#: uncertainty components carry different degrees of freedom the interval must be
#: formed on the EFFECTIVE dof, and the repo's literature notes record the same
#: conclusion for weighted least squares with estimated weights.
NOISE_ESTIMATES_PER_ROUND = 1

#: Reduced chi-square band that counts as "consistent with the assumed scatter".
#:
#: chi2/dof has expectation 1 when the sigmas are right.  Outside the band the set
#: is called inconsistent -- ABOVE it because the rounds disagree by more than
#: their own repeatability explains, and BELOW it because the sigmas themselves
#: were inflated by a bad round (see `_consistency` for why low is not good news).
#:
#: The original band, (0.4, 1.8), came from the textbook 95% interval for chi2/12.
#: That interval assumes sigmas fixed in advance, and these are estimated from the
#: same readings, which makes the realised distribution both shifted and much
#: heavier-tailed.  Measured over 200 clean sets of eight rounds at 15 microns:
#: median 1.33, 2.5th percentile 0.39, 97.5th percentile 6.02.  The textbook band
#: therefore rejected 38% of perfectly good data.
#:
#: Retuned against measured error rates across five scenarios (200 sets each,
#: eight rounds, 15 micron noise), percentage falling inside the band:
#:
#:     band          clean   1 outlier   2 outliers   poor rep.   drift
#:     (0.40, 1.8)     62%       78%         52%          11%       8%
#:     (0.50, 5.0)     89%       63%         29%           4%      64%
#:     (0.60, 5.0)     85%       48%         17%           1%      64%
#:
#: (0.60, 5.0) is the chosen trade: it accepts 85% of clean sets instead of 62%
#: while cutting the two-outlier acceptance from 52% to 17%.  The old band looks
#: better on "drift" only because it rejected almost everything, clean data
#: included, which is not discrimination.
CHI2_ACCEPTABLE = (0.6, 5.0)

#: Birge ratio above which the reported uncertainty is inflated.
#:
#: R_B = sqrt(chi2/dof) (Birge 1932).  When it exceeds one, the data are
#: internally inconsistent and national metrology institutes multiply the
#: standard error by R_B rather than pretending the disagreement is absent --
#: CODATA does exactly this for the fundamental constants.  The result is called
#: the externally consistent uncertainty, and it is the one an operator should
#: make a decision on.
BIRGE_INFLATION_THRESHOLD = 1.0

#: Reproducibility-to-repeatability ratio beyond which the set is called unstable.
#:
#: Two is generous: it says the round-to-round scatter may be twice each round's
#: own repeatability before the setup is called into question.  ISO 5725-2 treats
#: these as distinct variance components for exactly this reason, and ISO 230-2
#: Annex B applies the same separation to machine tool axes.
REPRODUCIBILITY_RATIO_LIMIT = 2.0

#: How many times the measurement noise a leave-one-out prediction may miss by.
#:
#: Cross-validation answers the operator's actual question -- "if I probe again
#: tomorrow, will it agree?" -- by refitting without each round and predicting the
#: round that was held out (Allen 1974, PRESS).  The miss is scored against what
#: measurement noise alone would produce, sigma * sqrt(1 + 1/(N-1)), so a ratio of
#: 1 means the rounds predict each other as well as the indicator permits.
#:
#: Three allows for genuine slack -- setups are not laboratory conditions -- while
#: still catching a set whose rounds are not measuring the same geometry.
#:
#: Predictive R-squared was tried first and rejected: it scores the fit against
#: "just average the rounds", which is an excellent null model when every round
#: measures the same unchanging truth, so clean data scored below zero.
LOO_RATIO_LIMIT = 3.0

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
#:
#: Raised from 3.5 to 4.5 after measuring what the flag actually achieves.  Over
#: 100 sets of eight rounds at 15 microns of noise, the fraction of sets with any
#: row flagged:
#:
#:     threshold   clean   1 outlier (100um)   2 outliers   poor repeatability
#:     3.5          39%          25%               9%              10%
#:     4.5          18%           5%               1%               6%
#:     6.0           7%           0%               0%               0%
#:
#: Note what this says: the flag fires MORE often on clean data than on data with a
#: planted 100 micron outlier.  It carries no discriminating information, and the
#: reason is structural -- the robust scale it standardises against is estimated
#: from the same rows, so a real outlier inflates the very yardstick meant to
#: measure it.  No threshold fixes that.
#:
#: What protects the answer is the Huber down-weighting, which does not depend on
#: the flag: with two planted 100 micron outliers the median AZ error is still
#: 2.1 microns.  So the threshold is chosen purely to stop the tool accusing
#: innocent rows -- 4.5 halves the false accusations at no real cost in detection,
#: because there was no reliable detection to lose.  Sets that are genuinely bad
#: are caught by the consistency and cross-validation checks instead.
OUTLIER_FLAG_SIGMA = 4.5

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

#: Absolute residual, mm, at which a row is named regardless of the statistics.
#:
#: The companion to OUTLIER_FLAG_SIGMA, and the reason raising that threshold costs
#: nothing.  A standardised residual is measured against a scale estimated from the
#: same rows, so a genuinely gross error -- a decimal point in the wrong place, a
#: reading typed into the wrong column -- inflates the yardstick along with itself
#: and can slip under any sigma threshold.  Fifty microns is far outside anything a
#: dial indicator and a competent setup produce on this procedure, so a residual
#: that large is a mistake in the data rather than scatter in the process, and it is
#: named on its size alone.
OUTLIER_GROSS_MM = 0.050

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
#:
#: Retained for the locked-axis paths, where eliminating an axis can genuinely
#: shrink the system.  It is NOT an observability safeguard for the ordinary fit:
#: the design there is identity-diagonal, so the condition number is 1.0 for every
#: data set ever supplied -- including five copies of one round.  The check that
#: does real work is the leverage test below; see CONVENTION_LEVERAGE_MIN.
CONDITION_LIMIT = 1e8

#: Ratio of loaded-value spread to measurement noise at which a reversed station
#: order stops being invisible.
#:
#: This exists because of a reproduced failure with no residual signature at all.
#: The four stations are indicated in an order the tool cannot see.  If A2 and B1
#: are read in reverse -- the operator working round the table the other way --
#: the answer comes back wrong by exactly 2 x (loaded - truth) and EVERY check
#: still passes.  Measured: truth AZ 407.5180, loaded 407.6680, reversed order
#: returns AZ 407.8180 with a standard error of 0.26 microns and a grade of
#: "trustworthy, 6 of 6".  The error scales with how far off the machine already
#: was, and it is presented as exact.  Nothing detects it because every statistic
#: is computed on residuals about a fitted constant, and a whole-set reorientation
#: fits a constant perfectly.
#:
#: What breaks the symmetry is VARIATION in the loaded master data.  A reversed
#: set can only fit one constant while the loaded values stand still; once they
#: move, the reversal has to contradict itself.  Measured rmse of a reversed
#: six-round set: identical loaded values 0.6 microns (invisible), 50 microns of
#: spread 38.7, 300 microns of spread 223.4.  Detection rate over 40 seeds:
#:
#:     spread      noise 5um    noise 25um
#:     identical      45%          47%      <- chance; the tool is blind
#:     20 um          92%          57%
#:     50 um         100%          65%
#:     100 um        100%          90%
#:     300 um        100%         100%
#:
#: The threshold is set at 4, i.e. the loaded values must range over at least four
#: times the measurement noise.  At 5 microns of noise that is the 20 micron row,
#: where detection is already 92% against 45% at chance.  Below it the tool cannot
#: honestly claim to have checked the setup, and says so instead of implying it.
CONVENTION_LEVERAGE_MIN = 4.0

#: SSR ratio below which the flipped-differential model is preferred.
#:
#: A true sign flip (A2 and B1 swapped) inverts the differential mode d -> -d.
#: Refitting with that inversion and comparing weighted SSR tells whether the
#: flipped geometry explains the data better: ratio = SSR_flipped / SSR_normal.
#: Under the correct sign the ratio is ~1.0; under a true flip it collapses to
#: <<1 (measured 0.15-0.35 on swapped sets with leverage >=4). 0.6 is conservative:
#: it flags clear flips without tripping on noise (clean sets measured 0.85-1.15).
DUAL_FIT_SSR_RATIO_THRESHOLD = 0.6

#: Correlation threshold for the differential-sign tell.
#:
#: When differential d = (B1-A2)/2 is inverted, loaded AZ and observed d
#: anti-correlate near -1 (normal geometry correlates near +1).  -0.85 separates
#: the two populations with margin: clean r ~ +0.8 to +0.99, flipped r ~ -0.99.
DUAL_FIT_CORRELATION_THRESHOLD = -0.85

#: How much bigger the raw spread of an axis's loaded values must be than the
#: spread of their magnitudes before a mixed sign is called a keying mistake.
#:
#: Hurco stores TZ and AZ as signed values, and on a real control they are often
#: negative (a notebook page from the shop floor: TZ -607.681, AZ -407.518).  So
#: negatives are legitimate input and are never rejected.  What is NOT legitimate
#: is the same axis carrying opposite signs across rounds of one setup: the rotary
#: centerline does not travel 815 mm between two probings.  That is a dropped or
#: added minus sign while re-keying the table.
#:
#: The tell is the ratio of the two spreads.  With AZ entered as -407.518 on one
#: row and +407.668 on the others the raw spread is 815.186 mm while the spread of
#: the magnitudes is 0.170 mm -- a ratio near 4800.  An axis genuinely sitting on
#: zero (AY at -0.002 and +0.003) gives a ratio of 5.  Ten separates them by a wide
#: margin in both directions, and the check only ever fires when both signs are
#: present on values large enough to mean something.
#:
#: Why this needs its own check: the fit CANNOT absorb a flipped sign, so it turns
#: the whole set to noise -- the notebook data above returns chi2/dof = 39709, a
#: reproducibility ratio of 7160 and five failed checks, all of them blaming the
#: indicator or the setup.  Every number the operator sees points at the machine
#: when the fault is one minus sign in one cell.
SIGN_FLIP_SPREAD_RATIO = 10.0

#: Magnitude below which a loaded value's sign carries no information, mm.  An
#: axis parked at zero may read -0.0004 one round and +0.0002 the next; that is
#: the indicator's last digit, not a keying error.  Ten microns is comfortably
#: above indicator resolution and far below any real centerline value.
SIGN_SIGNIFICANT_MM = 0.010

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

#: Weighted mean-square below which the free fit counts as exact, so the lock F
#: test declines to run rather than dividing by roundoff.
#:
#: The weights are 1/sigma^2 with sigma in mm, so a residual of one part in a
#: million of a micron -- far below anything an indicator can resolve -- still
#: lands above this.  A perfect fit measures ~1e-20 here, twelve orders below the
#: floor, so the guard separates "no signal" from "small signal" cleanly without
#: needing to know the sigma that produced it.
_F_TEST_SSR_FLOOR = 1e-12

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


def pooled_sigma(drifts: Sequence[float]) -> float:
    """Pooled within-round scatter, mm, from every round's drift at once.

        s_pooled = sqrt( sum(drift_i^2) / (2N) )

    Each drift is a difference of two draws of the same noise process, so it
    carries 2 sigma^2; summing over N rounds and dividing by 2N gives a variance
    estimate with N degrees of freedom instead of the single degree of freedom one
    round can offer (GUM sec. 4.2; ISO 5725-2 sec. 6.4).

    This is the number the per-round sigmas are floored against, and it is also
    the honest figure to report as "repeatability" for the whole set.

    Floored at SIGMA_FLOOR, and not only for an empty list.  Zero drift is not
    evidence of zero noise: it means every round's zero station was keyed to the
    same number, which happens on a good setup and on any reading recorded to
    three decimals -- the repeat agreed to better than the indicator can read.
    Returning a literal 0.0 propagated into the round-to-round gates as "no
    repeatability data", and both of them then stood down on sets whose rounds
    disagreed by hundreds of microns.
    """
    values = [float(d) for d in drifts]
    if not values:
        return SIGMA_FLOOR
    return max(
        math.sqrt(sum(d * d for d in values) / (2.0 * len(values))), SIGMA_FLOOR
    )


def decompose_readings(
    a1: float,
    a2: float,
    b1: float,
    b2: float,
    sigma_floor: float = SIGMA_FLOOR,
) -> ModeDecomposition:
    """Project (A1, A2, B1, B2) onto the orthogonal physical mode basis.

    `sigma_floor` is the smallest sigma this round may claim.  The default is the
    indicator resolution, which is right when one round is all there is; the
    estimator passes the pooled floor instead, so a round that happened to repeat
    exactly cannot claim near-perfect precision on the strength of one number.
    """
    common = (a1 + a2 + b1 + b2) / 4.0
    differential = (b1 - a2) / 2.0
    symmetry = ((a1 + b2) - (a2 + b1)) / 4.0
    drift = b2 - a1

    # A1 and B2 are the same station.  Their difference is 2 draws of the same
    # noise process, so sigma = |difference| / sqrt(2).
    sigma = max(abs(drift) / math.sqrt(2.0), sigma_floor, SIGMA_FLOOR)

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
    #: Whether this answer can be trusted, and on what evidence.  Reduced
    #: chi-square, Birge ratio, variance components, cross-validation, prediction
    #: intervals, and a plain-language verdict.  This is the section that answers
    #: "how do I know this number is right".
    validation: Dict[str, Any] = field(default_factory=dict)
    #: Standard error inflated by the Birge ratio when the rounds disagree with
    #: each other.  Equal to `standard_error` when the set is consistent.  This is
    #: the figure to make a decision on.
    standard_error_external: Dict[str, float] = field(default_factory=dict)
    interval95_external: Dict[str, List[float]] = field(default_factory=dict)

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


def _convention_leverage(
    usable: Sequence[Tuple[int, Any, Any, Dict[str, float]]],
    reading_sigma: float,
    signs_consistent: bool = True,
) -> Dict[str, Any]:
    """Whether THIS data set could catch a reversed station order.

    See CONVENTION_LEVERAGE_MIN for the failure and the measurements.  Leverage is
    the range of the loaded values on an axis divided by that axis's observation
    noise: the amount the fit is asked to track, in units of what it cannot see
    past.  Range rather than a standard deviation because two well-separated
    values give a real cross-check, and a standard deviation over five rounds is
    itself too noisy to threshold on.
    """
    per_axis: Dict[str, float] = {}
    detectable: Dict[str, bool] = {}
    for name in PARAMETERS:
        loaded_values = [loaded[name] for _, _, _, loaded in usable]
        spread = max(loaded_values) - min(loaded_values) if loaded_values else 0.0
        mode_sigma = max(
            reading_sigma * MODE_NOISE_GAIN[MODES[name]], SIGMA_FLOOR
        )
        ratio = spread / mode_sigma
        per_axis[name] = ratio
        detectable[name] = ratio >= CONVENTION_LEVERAGE_MIN

    # The setup is either indicated correctly or it is not; a single reversal
    # corrupts the whole set.  So the set is self-verifying when ANY axis carries
    # enough leverage to expose it, and the headline ratio is the best available.
    best = max(per_axis.values()) if per_axis else 0.0

    # A flipped sign manufactures leverage out of nothing: with AZ entered as
    # -407.518 on one row and +407.668 on the rest, the "spread" is 815 mm and this
    # check reported 815076x and a reassuring green "self-verifying" on a data set
    # that is not usable at all.  Leverage only means something once the signs
    # agree, so the claim is withheld until they do.
    self_verifying = signs_consistent and any(detectable.values())

    if not signs_consistent:
        note = (
            "Whether this set could catch a reversed station order cannot be judged "
            "yet: one axis carries opposite signs between rounds, which inflates "
            "the apparent spread of the loaded values by roughly twice the offset. "
            "Correct the sign and calculate again to get a real answer here."
        )
        return {
            "self_verifying": False,
            "leverage_ratio": best,
            "leverage_by_axis": per_axis,
            "detectable": detectable,
            "note": note,
            "blocked_by_signs": True,
        }

    if self_verifying:
        note = (
            "The loaded master data varies enough between rounds that a reversed "
            "station order could not fit the data quietly -- this set cross-checks "
            "its own setup."
        )
    else:
        note = (
            "Every round carries the same loaded master data, so the fit cannot "
            "tell a correct setup from one indicated in reverse: that mistake "
            "would return an answer roughly twice the current offset out and still "
            "look perfect.  Probe a few rounds at genuinely different loaded "
            "values -- shifting the loaded AZ by about 50 microns between rounds "
            "is enough -- and the tool can check it for you."
        )

    return {
        "self_verifying": self_verifying,
        "leverage_ratio": best,
        "leverage_by_axis": per_axis,
        "detectable": detectable,
        "note": note,
        "blocked_by_signs": False,
    }


def _dual_fit_sign_gate(
    usable: Sequence[Tuple[int, Any, Any, Dict[str, float]]],
    targets: Sequence[float],
    sigmas: Sequence[float],
    labels: Sequence[Tuple[int, str]],
    locked_values: Dict[str, float],
    convention: Dict[str, Any],
) -> Dict[str, Any]:
    """Dual-fit detector for an inverted differential mode (swapped A2/B1).

    Rebuilds targets with d -> -d (swap A2/B1) and refits. If the flipped model
    fits substantially better (SSR_flipped / SSR_normal < threshold) or the
    correlation between loaded AZ and differential is strongly negative, the
    differential sign is suspected to be inverted.

    Gated exactly like the leverage check: only assessed when leverage >=
    CONVENTION_LEVERAGE_MIN and not blocked_by_signs. Otherwise the inversion
    is invisible and the check must not manufacture a failure out of noise.

    Returns a dict with pass/assessed/flagged and the measured statistics.
    """
    blocked = bool(convention.get("blocked_by_signs", False))
    leverage = float(convention.get("leverage_ratio", 0.0))

    if blocked:
        return {
            "assessed": False,
            "flagged": False,
            "ssr_ratio": None,
            "correlation": None,
            "ssr_normal": None,
            "ssr_flipped": None,
            "note": "not assessed: sign disagreement inflates leverage, fix signs first",
        }
    if leverage < CONVENTION_LEVERAGE_MIN:
        return {
            "assessed": False,
            "flagged": False,
            "ssr_ratio": None,
            "correlation": None,
            "ssr_normal": None,
            "ssr_flipped": None,
            "note": "not assessed: insufficient loaded spread to test differential sign (need >=4x noise)",
        }
    if "AZ" in locked_values:
        return {
            "assessed": False,
            "flagged": False,
            "ssr_ratio": None,
            "correlation": None,
            "ssr_normal": None,
            "ssr_flipped": None,
            "note": "not assessed: AZ is locked, so differential sign has no fitted parameter to test",
        }

    # Correlation between loaded AZ and differential d = (B1-A2)/2.
    try:
        loaded_vals = [float(loaded["AZ"]) for _, _, _, loaded in usable]
        diffs = [float(modes.differential) for _, _, modes, _ in usable]
        corr = _correlation(loaded_vals, diffs)
    except Exception:
        corr = None

    # Build flipped targets: for AZ rows, target_flipped = 2*loaded_AZ - target_normal.
    pos_to_loaded_az: Dict[int, float] = {}
    for position, _, _, loaded in usable:
        pos_to_loaded_az[position] = float(loaded["AZ"])
    flipped_targets: List[float] = []
    for idx, (position, name) in enumerate(labels):
        if name == "AZ":
            flipped_targets.append(2.0 * pos_to_loaded_az[position] - float(targets[idx]))
        else:
            flipped_targets.append(float(targets[idx]))

    # Rebuild design rows (H is identity-diagonal, so reconstruction is exact).
    rows: List[List[float]] = []
    for _, name in labels:
        row = [0.0, 0.0, 0.0]
        row[PARAMETERS.index(name)] = 1.0
        rows.append(row)

    try:
        normal_fit = _fit_modes(rows, list(targets), list(sigmas), list(labels), dict(locked_values))
        flipped_fit = _fit_modes(rows, flipped_targets, list(sigmas), list(labels), dict(locked_values))
    except Exception:
        return {
            "assessed": False,
            "flagged": False,
            "ssr_ratio": None,
            "correlation": corr,
            "ssr_normal": None,
            "ssr_flipped": None,
            "note": "not assessed: fit failed under flipped model",
        }

    ssr_n = float(normal_fit.weighted_ssr_all)
    ssr_f = float(flipped_fit.weighted_ssr_all)
    # Guard against division by near-zero on exact fits (duplicate rounds etc).
    # When the normal fit is exact (SSR ~0), the ratio is not defined and would
    # serialize as Infinity, which is not valid JSON (see TestNonFinite...).
    # In that regime both models are exact to roundoff, so there is no
    # discriminating signal and the check should not flag.
    if ssr_n <= _F_TEST_SSR_FLOOR and ssr_f <= _F_TEST_SSR_FLOOR:
        ratio: Optional[float] = 1.0
    elif ssr_n <= _F_TEST_SSR_FLOOR:
        ratio = None  # exact fit: ratio undefined, do not flag, avoid inf in JSON
    else:
        ratio = ssr_f / ssr_n

    flagged_by_ssr = ratio is not None and ratio < DUAL_FIT_SSR_RATIO_THRESHOLD
    flagged_by_corr = corr is not None and corr < DUAL_FIT_CORRELATION_THRESHOLD
    flagged = bool(flagged_by_ssr or flagged_by_corr)

    if flagged:
        reasons: List[str] = []
        if flagged_by_ssr and ratio is not None:
            reasons.append(f"flipped model fits {1.0/max(ratio,1e-9):.1f}x better (SSR ratio {ratio:.2f} < {DUAL_FIT_SSR_RATIO_THRESHOLD})")
        if flagged_by_corr:
            reasons.append(f"loaded AZ anti-correlates with differential (r={corr:.2f} < {DUAL_FIT_CORRELATION_THRESHOLD})")
        note = "Differential sign suspected inverted (A2/B1 swapped): " + "; ".join(reasons) + ". Check that A2 was taken at -90 deg and B1 at +90 deg and not the reverse."
    else:
        if ratio is None:
            note = f"differential sign OK (exact fit, SSR ~0, r={corr:.2f})" if corr is not None else "differential sign OK (exact fit, SSR ~0)"
        else:
            note = (
                f"differential sign OK (SSR ratio {ratio:.2f} >= {DUAL_FIT_SSR_RATIO_THRESHOLD}"
                + (f", r={corr:.2f}" if corr is not None else "")
                + ")"
            )

    return {
        "assessed": True,
        "flagged": flagged,
        "ssr_ratio": ratio,
        "correlation": corr,
        "ssr_normal": ssr_n,
        "ssr_flipped": ssr_f,
        "note": note,
    }


def _sign_consistency(
    usable: Sequence[Tuple[int, Any, Any, Dict[str, float]]]
) -> Dict[str, Any]:
    """Whether each axis's loaded values keep one sign across the set.

    Signed input is expected: a Hurco control holds TZ and AZ negative on plenty
    of machines, and every value here passes through untouched whatever its sign.
    This only asks whether ONE axis changed sign between rounds of the same setup,
    which no rotary geometry can do -- see SIGN_FLIP_SPREAD_RATIO for the measured
    failure and why the fit itself cannot report it.

    Returns the sign actually seen per axis so the operator can be shown what the
    tool read, rather than being told a value was "invalid".
    """
    per_axis: Dict[str, Dict[str, Any]] = {}
    suspect: List[str] = []

    for name in PARAMETERS:
        values = [loaded[name] for _, _, _, loaded in usable]
        significant = [v for v in values if abs(v) >= SIGN_SIGNIFICANT_MM]
        negatives = [position for (position, _, _, loaded) in usable
                     if loaded[name] < 0.0 and abs(loaded[name]) >= SIGN_SIGNIFICANT_MM]
        positives = [position for (position, _, _, loaded) in usable
                     if loaded[name] > 0.0 and abs(loaded[name]) >= SIGN_SIGNIFICANT_MM]

        raw_spread = (max(values) - min(values)) if values else 0.0
        magnitudes = [abs(v) for v in values]
        magnitude_spread = (max(magnitudes) - min(magnitudes)) if magnitudes else 0.0

        mixed = bool(negatives) and bool(positives)
        # A mixed sign is only a keying error when the magnitudes agree: that is
        # what makes the raw spread enormous compared with the real variation.
        ratio = (
            raw_spread / magnitude_spread
            if magnitude_spread > 0.0
            else (float("inf") if raw_spread > 0.0 else 0.0)
        )
        flipped = mixed and ratio >= SIGN_FLIP_SPREAD_RATIO

        if flipped:
            suspect.append(name)

        if not significant:
            sign = "zero"
        elif negatives and positives:
            sign = "mixed"
        elif negatives:
            sign = "negative"
        else:
            sign = "positive"

        # The minority rows are the ones to look at: four rows agreeing and one
        # disagreeing means the one is mis-keyed, not the four.
        if flipped:
            odd = negatives if len(negatives) <= len(positives) else positives
        else:
            odd = []

        per_axis[name] = {
            "sign": sign,
            "negative_rounds": negatives,
            "positive_rounds": positives,
            "raw_spread": raw_spread,
            "magnitude_spread": magnitude_spread,
            "spread_ratio": ratio if math.isfinite(ratio) else None,
            "sign_flip_suspected": flipped,
            "rounds_to_check": sorted(odd),
        }

    consistent = not suspect

    if consistent:
        signs = ", ".join(
            f"{name} {per_axis[name]['sign']}" for name in PARAMETERS
        )
        note = (
            f"Every axis keeps one sign across the set ({signs}). Signed master "
            f"data is read as entered: a negative loaded value is a real control "
            f"value, not an error."
        )
    else:
        parts = []
        for name in suspect:
            rows = ", ".join(str(p) for p in per_axis[name]["rounds_to_check"])
            parts.append(f"{name} on test case(s) {rows}")
        note = (
            "The sign on "
            + "; ".join(parts)
            + " disagrees with the rest of the set at the same magnitude. A rotary "
            "centerline cannot move by twice its own offset between two probings, "
            "so this is a missing or extra minus sign while re-keying, not a "
            "machine fault. Fix the sign on those rows and calculate again -- "
            "every other check below is meaningless until it is corrected, because "
            "the fit has no way to absorb a flipped sign."
        )

    return {
        "consistent": consistent,
        "suspect_axes": suspect,
        "by_axis": per_axis,
        "note": note,
    }


def _duplicate_groups(
    usable: Sequence[Tuple[int, Any, Any, Dict[str, float]]]
) -> List[List[int]]:
    """Groups of rounds that are the same measurement typed more than once.

    Copying a row is not probing again.  Two rounds that agree to the indicator
    resolution on every reading AND on the loaded master data carry one round's
    worth of information between them, so they must not be counted twice when the
    interval is formed.  Comparison is at SIGMA_FLOOR (1 micron) rather than exact
    equality: a genuine re-probe never reproduces itself to the last bit, and an
    operator re-keying a row is the case this catches.
    """
    signatures: Dict[Tuple[int, ...], List[int]] = {}
    for position, trial, _, loaded in usable:
        readings = trial.readings
        key = tuple(
            int(round(value / SIGMA_FLOOR))
            for value in (
                readings.A1,
                readings.A2,
                readings.B1,
                readings.B2,
                loaded["TZ"],
                loaded["AY"],
                loaded["AZ"],
            )
        )
        signatures.setdefault(key, []).append(position)
    return [group for group in signatures.values() if len(group) > 1]


def _effective_dof(round_count: int, distinct_rounds: int, free_count: int) -> int:
    """Degrees of freedom behind the reported interval, not behind the fit.

    The fit legitimately has 3N - p rows minus parameters.  The SCALE those rows
    are judged against comes from the pooled drift, one number per DISTINCT round,
    so that is what the t quantile must be drawn on (GUM sec. G.4).  Duplicated
    rounds are excluded rather than deleted from the fit: the operator's data is
    left intact and reported back, it simply stops buying confidence it does not
    contain.

    One further degree of freedom is spent because the pooled scale is estimated
    from the same rounds being judged.  Not three: the three axes share a single
    pooled scale rather than each consuming their own.  This was settled by
    measurement, not taste -- CLEAN coverage over 200 trials at seed 42, nominal
    95%:

        effective dof   N=5 s=15um       N=8 s=15um       N=12 s=5um
        N               92.0/91.0/88.5   89.5/85.0/88.5   90.5/87.0/88.5
        N - 1           93.5/91.5/91.5   90.0/85.5/89.5   90.5/87.5/89.5
        N - 3           99.0/98.5/98.5   92.5/91.0/93.0   92.0/87.5/90.5

    N - 3 overshoots badly at five rounds (99% where 95% was asked for, i.e. the
    interval is now too wide to be useful), N is a little tight, N - 1 sits closest
    across all three sizes.  A residual 5-10 point shortfall remains at the larger
    sizes and is NOT papered over with another multiplier: it comes from the
    1 micron reading quantisation and the pooled-sigma floor, both of which make
    the scale estimate slightly optimistic.  The Birge-inflated external interval
    is the figure to decide on when that matters.
    """
    del round_count, free_count  # only the distinct rounds inform the scale
    return max(0, distinct_rounds * NOISE_ESTIMATES_PER_ROUND - 1)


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
    notes: List[str] = []

    anchored: List[Tuple[int, Trial, Dict[str, float]]] = []
    for position, trial in enumerate(trials, start=1):
        loaded = _loaded_master(trial)
        if loaded is None:
            notes.append(
                f"Test case {position} does not carry all three loaded values "
                f"(TZ, AY, AZ), so it cannot anchor an absolute estimate; it is "
                f"excluded from the fit."
            )
            continue
        anchored.append((position, trial, loaded))

    # Pool the within-round scatter BEFORE decomposing, so every round is judged
    # against the whole set's repeatability rather than its own single drift
    # reading.  See POOLED_SIGMA_FRACTION for the failure this prevents.
    repeatability = pooled_sigma(
        [trial.readings.B2 - trial.readings.A1 for _, trial, _ in anchored]
    )
    sigma_floor = max(POOLED_SIGMA_FRACTION * repeatability, SIGMA_FLOOR)

    usable: List[Tuple[int, Trial, ModeDecomposition, Dict[str, float]]] = [
        (
            position,
            trial,
            decompose_readings(
                trial.readings.A1,
                trial.readings.A2,
                trial.readings.B1,
                trial.readings.B2,
                sigma_floor=sigma_floor,
            ),
            loaded,
        )
        for position, trial, loaded in anchored
    ]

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
            # Scale the reading sigma by the mode-specific noise gain, floored.
            mode_sigma = max(modes.sigma * MODE_NOISE_GAIN[MODES[name]], SIGMA_FLOOR)
            sigmas.append(mode_sigma)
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

    # Duplicated rounds are reported, not removed: the operator keeps their table,
    # they just stop buying degrees of freedom the data does not contain.
    duplicates = _duplicate_groups(usable)
    duplicate_rows = sum(len(group) - 1 for group in duplicates)
    distinct_rounds = len(usable) - duplicate_rows
    for group in duplicates:
        listed = ", ".join(str(position) for position in group)
        notes.append(
            f"Test cases {listed} are the same readings and the same loaded "
            f"values to within a micron, so they count as one round: repeating a "
            f"row does not measure the geometry again."
        )

    # The interval is formed on the dof behind the SCALE, not behind the fit.
    effective_dof = _effective_dof(len(usable), distinct_rounds, len(fit.free_names))

    # With no spare information the honest t value is infinite, but an infinite
    # interval is not a usable answer: it serialises as `Infinity`, which is not
    # valid JSON, so the browser gets a parse error instead of a warning.  One
    # degree of freedom is used instead -- t = 12.706, an interval wide enough to
    # be obviously useless -- and the verdict's "enough spare data" check fails, so
    # the operator is told why rather than shown a broken page.
    t_crit = _t_critical(max(effective_dof, 1))

    # No interval may be narrower than the instrument can resolve.  A zero-residual
    # set (identical or duplicated rounds) drives variance_scale to zero, and the
    # tool would otherwise print +/-0.000 on an answer that can be 300 microns
    # wrong.  The floor is the reading resolution carried through the axis's mode
    # gain and averaged over the distinct rounds -- the best a perfect fit of this
    # many rounds could honestly claim.
    floor_divisor = math.sqrt(max(distinct_rounds, 1))
    standard_error_floor = {
        name: max(SIGMA_FLOOR * MODE_NOISE_GAIN[MODES[name]] / floor_divisor, 0.0)
        for name in PARAMETERS
    }
    floored_axes: List[str] = []

    master: Dict[str, float] = {}
    standard_error: Dict[str, float] = {}
    interval95: Dict[str, List[float]] = {}
    observable: Dict[str, bool] = {}

    free_column = {name: index for index, name in enumerate(fit.free_names)}

    for name in PARAMETERS:
        value = fit.values[name]
        err = fit.standard_error[name]
        if name not in locked_values and err < standard_error_floor[name]:
            err = standard_error_floor[name]
            floored_axes.append(name)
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
    worst_absolute_by_position: Dict[int, float] = {}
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
        worst_absolute_by_position[position] = worst_absolute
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
        # Either test names a row: the statistical one for rows that stand out
        # from their neighbours, the absolute one for rows too far out to be
        # measurement at all.  See OUTLIER_GROSS_MM for why the second is needed.
        exceeding = [
            position
            for position, worst in worst_by_position.items()
            if worst > OUTLIER_FLAG_SIGMA
            or worst_absolute_by_position.get(position, 0.0) > OUTLIER_GROSS_MM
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

    # ---- validation: can this answer be trusted? -------------------------- #
    weighted_ssr_free = sum(
        (1.0 / (sigmas[index] ** 2)) * fit.huber[index] * residuals[index] ** 2
        for index, (_, name) in enumerate(labels)
        if name not in locked_values
    )
    consistency = _consistency(
        weighted_ssr_free,
        dof,
        standard_error,
        master,
        locked_values,
        max_abs_residual,
        effective_dof,
    )
    components = _variance_components(
        usable, labels, residuals, repeatability, len(fit.free_names)
    )
    cross_validation = _cross_validate(
        usable, labels, targets, sigmas, locked_values, master
    )
    # The prediction interval needs the READING sigma (pooled repeatability), not
    # the residual scatter, because each mode scales it differently and the
    # interval formula applies the per-mode gain inside _prediction_interval.
    # Same effective dof as the confidence interval: both rest on the same pooled
    # scale, and drawing them on different t values would let the prediction
    # interval come out NARROWER than the confidence interval it contains.
    prediction = _prediction_interval(
        master,
        standard_error,
        repeatability,
        effective_dof,
        len(usable),
        locked_values,
    )

    if consistency["inflated"]:
        notes.append(
            f"The rounds disagree with each other by more than their own "
            f"repeatability explains (chi2/dof = "
            f"{consistency['reduced_chi_square']:.1f}). Every error bar has been "
            f"widened by {consistency['inflation']:.1f}x to reflect that; use the "
            f"wider figure when deciding whether to key these values in."
        )
    if not components["stable"]:
        notes.append(
            f"Repeatability within a round is {components['repeatability']*1000:.1f} "
            f"um but the rounds reproduce each other only to "
            f"{components['reproducibility']*1000:.1f} um. Something changes between "
            f"rounds -- indicator re-seating, thermal growth, or the master data not "
            f"actually being keyed in."
        )
    if cross_validation.get("available") and not cross_validation["trustworthy"]:
        worst = cross_validation.get("worst")
        notes.append(
            "Leaving one round out and predicting it from the others "
            + (
                f"misses by up to {worst['error']*1000:.0f} um (test case "
                f"{worst['position']}). "
                if worst
                else ""
            )
            + "The rounds are not measuring the same geometry, so treat the fitted "
            "values as provisional and take more rounds."
        )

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

    # The sign check goes FIRST in the notes: when it fires, every other note is
    # a downstream symptom of the same mis-keyed minus sign, and burying the cause
    # under seven lines blaming the indicator is how an operator ends up
    # re-shimming a machine that was fine.
    sign_check = _sign_consistency(usable)
    if not sign_check["consistent"]:
        notes.insert(0, sign_check["note"])

    convention = _convention_leverage(
        usable, repeatability, signs_consistent=sign_check["consistent"]
    )
    if convention.get("blocked_by_signs"):
        pass  # the sign note already says what to do; a second note would repeat it
    elif not convention["self_verifying"]:
        notes.append(
            "The loaded master data is the same in every round, so this fit cannot "
            "verify that the stations were indicated in the expected order. A "
            "reversed setup returns an answer about twice the current offset out "
            "with every check still passing. Vary the loaded values between rounds "
            "to make that mistake visible."
        )
    # Dual-fit sign gate: only meaningful when leverage is sufficient and signs
    # are not already broken (see gating inside the helper).
    dual_fit = _dual_fit_sign_gate(usable, targets, sigmas, labels, locked_values, convention)
    if dual_fit.get("assessed") and dual_fit.get("flagged"):
        notes.append(dual_fit["note"])
    if floored_axes:
        listed = ", ".join(floored_axes)
        notes.append(
            f"The scatter in {listed} came out smaller than the indicator can "
            f"resolve, so the uncertainty shown is the instrument's limit rather "
            f"than a measured spread. It is a floor, not a guarantee."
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
        targets=targets,
        repeatability=repeatability,
        cross_validation=cross_validation,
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
        validation={
            "verdict": _verdict(
                consistency,
                components,
                cross_validation,
                tool_diagnostics,
                outliers,
                inconsistent,
                dof,
                convention,
                effective_dof,
                sign_check,
                lock_diagnostics,
                lock_f_test,
                dual_fit,
            ),
            "signs": sign_check,
            "consistency": consistency,
            "variance_components": components,
            "cross_validation": cross_validation,
            "prediction": prediction,
            "convention": convention,
            "dual_fit_sign": dual_fit,
            "uncertainty_floor": {
                "floored": bool(floored_axes),
                "floor_um": min(
                    standard_error_floor[name] for name in PARAMETERS
                ) * 1000.0,
                "axes": floored_axes,
            },
            "effective_dof": {
                "fit": dof,
                "interval": effective_dof,
                "distinct_rounds": distinct_rounds,
                "duplicate_groups": duplicates,
            },
        },
        standard_error_external=consistency["standard_error_external"],
        interval95_external=consistency["interval95_external"],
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

        if t_stat is not None:
            agrees = abs(t_stat) <= LOCK_DISAGREEMENT_SIGMA
            verdict = (
                "the data agree with this lock"
                if agrees
                else f"the data disagree with this lock by {abs(t_stat):.1f} sigma"
            )
        else:
            # No t statistic, because the free fit reproduced the readings exactly
            # and its standard error came out at zero.  That used to count as
            # agreement, which is how a lock 300 microns from what the data said
            # was reported as "agrees" on a set the tool then graded trustworthy.
            # With no sigma to judge against, judge the raw difference against
            # what the instrument can resolve: OUTLIER_FLOOR_MM is two microns,
            # one division of the indicators used in this procedure, and is
            # already the threshold below which this module refuses to call any
            # discrepancy real.
            agrees = abs(difference) <= OUTLIER_FLOOR_MM
            verdict = (
                "no spare information to test this lock against, but it matches "
                "the readings to within the indicator resolution"
                if agrees
                else (
                    f"the readings put this axis {abs(difference) * 1000:.1f} "
                    f"microns from the lock, which is past the indicator "
                    f"resolution -- the fit has no scatter to test it against, "
                    f"so this is reported on size alone"
                )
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
            measured = (
                f"a disagreement of {abs(t_stat):.1f} sigma"
                if t_stat is not None
                else f"a disagreement of {abs(difference) * 1000:.1f} microns"
            )
            notes.append(
                f"{name} is locked at {locked_at:.4f} but the readings alone put "
                f"it at {free_value:.4f} +/- {free_error:.4f} -- {measured}. "
                f"Either the lock is wrong or something in the setup moved. "
                f"Unlock {name} and re-fit to see what the data want."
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

    # "Exact" has to mean "indistinguishable from exact", not "== 0.0".  The
    # weights are 1/sigma^2, so on a synthetic or perfectly repeating set both
    # SSRs come back at roundoff -- measured at 6e-20 free against 1.2e-19
    # locked on an 8-round set built from the forward model with the lock at the
    # CORRECT value.  Neither is zero, so the old `<= 0` test let the ratio
    # through, and F came out 16.8 against a limit of 9.0: a red verdict on a
    # lock that was right to every digit, while the per-axis t test on the same
    # data reported "the data agree with this lock" (difference 0.0).  The
    # docstring above promises those two cannot contradict.  Comparing against
    # the SSR the readings would produce at their own declared sigma keeps the
    # test scale-free: below this there is no fitted signal to divide by, only
    # the arithmetic's own dust.
    if denominator <= _F_TEST_SSR_FLOOR:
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
    # A correlation only means anything if R actually moved far enough to read.
    # Without this precondition a spread of 0.4 microns -- a fifth of one indicator
    # division, i.e. the same number keyed every round with a single digit of
    # rounding noise -- produced r = 1.00 and failed the gate, telling the operator
    # tool geometry was leaking into TZ when the tool had not moved at all. A
    # quantisation staircase does the same. OUTLIER_FLOOR_MM is the smallest
    # difference this module will call real anywhere else.
    resolvable = spread > OUTLIER_FLOOR_MM
    if correlation is not None and abs(correlation) < 1.0:
        count = len(values)
        correlation_t = correlation * math.sqrt(
            (count - 2) / (1.0 - correlation * correlation)
        )
        correlated = (
            resolvable
            and abs(correlation) >= TOOL_CORRELATION_LIMIT
            and abs(correlation_t) > _t_critical(count - 2)
        )
    elif correlation is not None:
        # Perfect correlation: R and the common mode moved in lockstep.  Still only
        # reportable if the movement was bigger than the indicator can resolve --
        # r = 1.00 over nothing is arithmetic, not evidence.
        correlated = resolvable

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
        # Whether R moved far enough for its correlation to mean anything.  Reported
        # so the verdict can say "R moved less than the indicator resolves" instead
        # of quoting an r of +1.00 next to a passing check, which reads as a
        # contradiction.
        "spread_resolvable": resolvable,
        "aliased_with": "TZ",
    }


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


def _consistency(
    weighted_ssr: float,
    dof: int,
    standard_error: Dict[str, float],
    master: Dict[str, float],
    locked_values: Dict[str, float],
    max_abs_residual: float = 0.0,
    interval_dof: Optional[int] = None,
) -> Dict[str, Any]:
    """Reduced chi-square, the Birge ratio, and the externally consistent error.

    chi2/dof has expectation 1 when the assumed sigmas are correct.  Above 1 the
    rounds scatter by more than their own repeatability accounts for; the Birge
    ratio R_B = sqrt(chi2/dof) (Birge 1932) says by how much, and multiplying the
    standard error by it gives the EXTERNALLY consistent uncertainty.

    This is what CODATA does with disagreeing measurements of a physical constant,
    and it is the honest thing to put in front of an operator: the alternative is
    a tight interval that the data do not support.
    """
    reduced = (weighted_ssr / dof) if dof > 0 else None
    birge = math.sqrt(reduced) if reduced is not None and reduced > 0 else None

    # A LOW reduced chi-square is not good news here, and treating it as "merely
    # conservative" was hiding real defects.  The sigmas are not independent of the
    # data: each round's sigma comes from its own drift, and the whole set's floor
    # comes from the pooled drift, so a round with a badly mis-keyed reading
    # inflates the denominator faster than it inflates the numerator.  Measured
    # over 200 sets of eight rounds at 15 microns of noise, median chi2/dof:
    #
    #     clean                     1.33
    #     one 100 um outlier        0.59
    #     two 100 um outliers       0.41
    #     poor repeatability        0.28
    #     drifting truth            3.80
    #
    # The statistic runs BACKWARDS across the outlier scenarios: the worse the
    # data, the better it scored.  That is why 74.5% of two-outlier sets used to be
    # graded trustworthy.  So a value well below one now fails the check rather
    # than passing it with a compliment.

    low, high = CHI2_ACCEPTABLE
    if reduced is None:
        consistent = True
        # Two different causes reach here, and they need different advice. With
        # every axis locked there are no free parameters left to fit, so the free
        # rows carry no spare information no matter how many rounds are added --
        # reporting "not enough test cases" sent the operator to probe more rounds
        # that could not possibly help.
        if len(locked_values) >= len(PARAMETERS):
            reading = (
                "every axis is locked, so there is nothing left to fit and the "
                "scatter cannot be judged: unlock an axis to test it against the "
                "readings"
            )
        else:
            reading = "not enough test cases to judge consistency"
    elif reduced > high:
        consistent = False
        reading = (
            f"the rounds scatter {birge:.1f} times more than their own "
            f"repeatability explains"
        )
    elif reduced < low and max_abs_residual > OUTLIER_FLOOR_MM:
        consistent = False
        reading = (
            f"the fit is {1.0/max(reduced, 1e-9):.1f} times tighter than the "
            f"readings' own repeatability allows, which usually means one round "
            f"is far enough out to have inflated the repeatability figure itself"
        )
    elif reduced < low:
        # Statistical significance is not physical significance.  Every round is
        # fitted to within the indicator's own resolution, so there is no scatter
        # left to explain and nothing to accuse: this is an exact fit on a very
        # repeatable setup, not a sigma inflated by a bad round.
        consistent = True
        reading = (
            "every round is reproduced to within the indicator's resolution, so "
            "the error bars are limited by the instrument rather than the scatter"
        )
    else:
        consistent = True
        reading = "the scatter matches what the readings' own repeatability predicts"

    # The Birge inflation is applied ONCE, and the covariance is where it lives.
    #
    # `_fit_modes` already scales every standard error by `variance_scale`, which is
    # reduced chi-square times the Huber correction (the a-posteriori covariance:
    # sigma^2 (H'WH)^-1 rather than the a-priori (H'WH)^-1).  Multiplying by
    # birge = sqrt(reduced) here as well raised the SAME disagreement to the power
    # 1.5: on the reported five-round set, reduced chi-square 35.0 gave a birge of
    # 5.92, and the external error bar came out 5.92x an internal error bar that had
    # already absorbed the factor -- 833 microns of interval on a set whose rounds
    # disagree by 250.
    #
    # The covariance is the one kept, not this one, and that was settled by
    # measurement.  Taking the chi-square out of `variance_scale` and leaving the
    # inflation here restores exactly the defect this repo's oldest regression test
    # was written for: internal standard error on the reported set drops to 4.3
    # microns against an RMSE of 82.4, i.e. a standard error 19x tighter than the
    # residuals it came from, and `test_the_standard_error_is_no_longer_absurdly_
    # tight` fails. The INTERNAL bar is the one an operator reads off the main
    # result, so it is the one that has to carry the scatter.
    #
    # The CODATA/Birge intent (see BIRGE_INFLATION_THRESHOLD) is unchanged: the
    # reported uncertainty is still inflated by the external consistency of the data
    # when the rounds disagree.  It is simply not inflated twice.  `inflation` is
    # kept in the payload because the UI names the factor and the operator is owed
    # the number; it is now the factor ALREADY carried by the internal bar rather
    # than an extra one applied on top.
    inflation = (
        birge if birge is not None and birge > BIRGE_INFLATION_THRESHOLD else 1.0
    )
    #: The factor still OUTSTANDING at this point, which is 1.0 because the
    #: covariance already carries it.  Named rather than inlined so the single place
    #: the inflation is applied stays obvious to the next reader.
    external_factor = 1.0

    external: Dict[str, float] = {}
    interval_external: Dict[str, List[float]] = {}
    # Formed on the SAME dof as the internal interval, which is the effective dof
    # and not the fit's row count.  Using the fit's 3N - 3 here made the interval
    # labelled "widened for disagreement" come out NARROWER than the internal one
    # whenever the Birge inflation was about 1.0 -- purely from the smaller t
    # value: at N=5, t(4) = 2.776 against t(12) = 2.179, so the figure the UI tells
    # the operator to decide on was 21% tighter than the one it was meant to widen.
    #
    # Floored at one dof for the same reason as the internal interval: an infinite
    # half-width cannot be serialised as JSON, and a very wide interval plus a
    # failed check tells the operator more than a broken response does.
    dof_external = interval_dof if interval_dof is not None else dof
    t_crit = _t_critical(max(dof_external, 1))
    for name in PARAMETERS:
        # The externally consistent error IS the internal one now: the inflation is
        # already in the covariance, so re-applying it here was the double count.
        # It keeps its own field because the UI and the stored runs read it, and
        # because it is the figure the operator is told to decide on.
        #
        # `inflation` is folded in with a max() rather than a bare multiply as belt
        # and braces: the UI presents this as the figure to trust ("use this",
        # "decide on the wider figure"), so it must never come out below the internal
        # bar.  Since the inflation is already in the covariance the factor here is
        # 1.0 and the two agree; the max() is what makes that a guarantee rather than
        # an arithmetic coincidence.
        err = max(standard_error[name] * external_factor, standard_error[name])
        external[name] = err
        if name in locked_values:
            interval_external[name] = [master[name], master[name]]
        elif math.isfinite(t_crit):
            half = t_crit * err
            interval_external[name] = [master[name] - half, master[name] + half]
        else:
            interval_external[name] = [float("-inf"), float("inf")]

    return {
        "reduced_chi_square": reduced,
        "birge_ratio": birge,
        "acceptable_range": [low, high],
        "consistent": consistent,
        "reading": reading,
        "inflation": inflation,
        "inflated": inflation > 1.0,
        "standard_error_external": external,
        "interval95_external": interval_external,
    }


def _variance_components(
    usable: Sequence[Tuple[int, Trial, ModeDecomposition, Dict[str, float]]],
    labels: Sequence[Tuple[int, str]],
    residuals: Sequence[float],
    repeatability: float,
    n_free: int,
) -> Dict[str, Any]:
    """Split the scatter into within-round and between-round components.

    Two different things get called "precision" and conflating them is how a tool
    ends up sounding confident about an unstable setup:

      * REPEATABILITY (within round): how well the same station repeats inside one
        round.  Measured by the drift mode, pooled across rounds.
      * REPRODUCIBILITY (between rounds): how well two rounds agree with each
        other.  Measured by the fit residuals.

    ISO 5725-2 treats these as separate variance components, and ISO 230-2 Annex B
    applies the same separation to machine tool axes.  The F ratio of the two is
    the hard statistic behind "your rounds disagree with each other by more than
    each round's own scatter".
    """
    count = len(usable)
    within = repeatability

    # Between-round mean square: one residual per round, averaged over the free
    # modes, so a round that is off in every mode counts once rather than thrice.
    per_round: Dict[int, List[float]] = {}
    for index, (position, _) in enumerate(labels):
        per_round.setdefault(position, []).append(residuals[index])

    round_means = [
        sum(values) / len(values) for values in per_round.values() if values
    ]
    dof_between = max(count - n_free, 0) or max(count - 1, 1)
    ms_between = (
        sum(value * value for value in round_means) / dof_between
        if round_means and dof_between > 0
        else 0.0
    )

    # The variance component is the excess of between over within.  A negative
    # excess is not a negative variance, it means the rounds agree at least as
    # well as their own repeatability -- reported as zero.
    between_variance = max(ms_between - within * within, 0.0)
    between = math.sqrt(between_variance)

    ratio = (
        math.sqrt(ms_between) / within if within > 0 else None
    )
    f_stat = (ms_between / (within * within)) if within > 0 else None
    f_crit = _f_critical(dof_between, count)

    if f_stat is None:
        stable = True
        reading = "no repeatability data to compare against"
    elif f_stat > f_crit and (ratio or 0) > REPRODUCIBILITY_RATIO_LIMIT:
        stable = False
        reading = (
            f"rounds disagree with each other {ratio:.1f} times more than each "
            f"round repeats itself"
        )
    else:
        stable = True
        reading = "round-to-round agreement is in line with each round's own repeatability"

    return {
        "repeatability": within,
        "reproducibility": between,
        "total": math.sqrt(within * within + between_variance),
        "ratio": ratio,
        "ratio_limit": REPRODUCIBILITY_RATIO_LIMIT,
        "f_statistic": f_stat,
        "f_critical": f_crit,
        "dof_between": dof_between,
        "stable": stable,
        "reading": reading,
    }


def _cross_validate(
    usable: Sequence[Tuple[int, Trial, ModeDecomposition, Dict[str, float]]],
    labels: Sequence[Tuple[int, str]],
    targets: Sequence[float],
    sigmas: Sequence[float],
    locked_values: Dict[str, float],
    master: Dict[str, float],
) -> Dict[str, Any]:
    """Leave-one-out cross-validation: predict each round from the others.

    This is the validation an operator can check by hand, and it answers the
    question they actually asked -- "if I probe again, will it agree?"  For each
    round: drop it, fit from the rest, then predict the round that was held out and
    compare against what was measured.

    Honest refits are used rather than the hat-matrix shortcut e_i/(1 - h_ii).
    The shortcut is exact only for ordinary least squares; this fit is robust and
    reweighted, so the algebra does not hold, and with a handful of rounds N extra
    3x3 solves cost nothing.

    Reported as PRESS, predictive R-squared (Allen 1974), and the worst round, so
    a fit that only looks good because it absorbed its own noise is visible.
    """
    count = len(usable)
    positions = [position for position, _, _, _ in usable]

    if count < 3:
        return {
            "available": False,
            "reading": "cross-validation needs at least three test cases",
        }

    rows_by_position: Dict[int, List[int]] = {}
    for index, (position, _) in enumerate(labels):
        rows_by_position.setdefault(position, []).append(index)

    per_round: List[Dict[str, Any]] = []
    press = 0.0
    squared_error_count = 0

    for held in positions:
        kept_rows = [
            index
            for index, (position, _) in enumerate(labels)
            if position != held
        ]
        if not kept_rows:
            continue

        sub_labels = [labels[index] for index in kept_rows]
        sub_rows = [[0.0, 0.0, 0.0] for _ in kept_rows]
        for slot, index in enumerate(kept_rows):
            sub_rows[slot][PARAMETERS.index(labels[index][1])] = 1.0
        sub_targets = [targets[index] for index in kept_rows]
        sub_sigmas = [sigmas[index] for index in kept_rows]

        try:
            sub_fit = _fit_modes(
                sub_rows, sub_targets, sub_sigmas, sub_labels, locked_values
            )
        except ValidationError:
            # Dropping this round leaves the rest unable to constrain the
            # parameters.  That is information: report it rather than failing.
            per_round.append(
                {
                    "position": held,
                    "predictable": False,
                    "error": None,
                    "per_parameter": {},
                }
            )
            continue

        errors: Dict[str, float] = {}
        for index in rows_by_position.get(held, []):
            name = labels[index][1]
            if name in locked_values:
                continue
            # The held-out round's own observation of this parameter, against what
            # the OTHER rounds predict it should have been.
            predicted = sub_fit.values[name]
            observed = targets[index]
            error = observed - predicted
            errors[name] = error
            press += error * error
            squared_error_count += 1

        per_round.append(
            {
                "position": held,
                "predictable": True,
                "error": max((abs(v) for v in errors.values()), default=0.0),
                "per_parameter": errors,
            }
        )

    mean_abs = (
        sum(entry["error"] for entry in per_round if entry["predictable"])
        / max(sum(1 for entry in per_round if entry["predictable"]), 1)
    )
    worst = max(
        (entry for entry in per_round if entry["predictable"]),
        key=lambda entry: entry["error"],
        default=None,
    )

    # The prediction miss is judged against MEASUREMENT NOISE, not against a
    # predictive R-squared.
    #
    # R-squared was the obvious choice and it is the wrong one here, which a clean
    # synthetic set proved: it compares the fit against the null model "just
    # average the rounds", and when the rounds all measure the same unchanging
    # truth that null model is excellent. Predictive R-squared then sits near zero
    # or below for GOOD data, and a perfectly consistent set gets failed. It is
    # answering a question nobody asked -- "does knowing which round this is help
    # predict it" -- when the question is "is the miss bigger than the noise".
    #
    # So the yardstick is the noise itself. A held-out round's own observation
    # scatters by sigma, and the prediction from the other N-1 rounds carries
    # roughly sigma/sqrt(N-1), so the expected miss is
    #
    #     sigma * sqrt(1 + 1/(N-1))
    #
    # and the ratio of the observed RMS miss to that is a number with an obvious
    # meaning: 1 means the rounds predict each other as well as the instrument
    # allows, 5 means they do not agree at all.
    #
    # Each parameter's mode has a different noise gain (common and symmetry get
    # s/2, differential gets s/sqrt(2)), so the expected variance is the average
    # of the three modes' variances, scaled by the LOO inflation factor.
    rms_error = math.sqrt(press / squared_error_count) if squared_error_count else 0.0
    reading_sigma = pooled_sigma([modes.drift for _, _, modes, _ in usable])
    # Average variance across the three modes (TZ, AY, AZ).
    avg_mode_variance = sum(
        (reading_sigma * MODE_NOISE_GAIN[MODES[name]]) ** 2
        for name in PARAMETERS
    ) / len(PARAMETERS)
    expected = math.sqrt(avg_mode_variance * (1.0 + 1.0 / max(count - 1, 1)))
    ratio = (rms_error / expected) if expected > 0 else None

    if ratio is None:
        trustworthy = True
        reading = "no measurement noise estimate to judge the prediction against"
    elif ratio > LOO_RATIO_LIMIT:
        trustworthy = False
        reading = (
            f"holding a round back and predicting it misses by {ratio:.1f} times "
            f"what measurement noise allows"
        )
    else:
        trustworthy = True
        reading = (
            "each round is predicted by the others to within measurement noise, so "
            "the answer is reproducible"
        )

    return {
        "available": True,
        "press": press,
        "rms_error": rms_error,
        "expected_error": expected,
        "ratio": ratio,
        "limit": LOO_RATIO_LIMIT,
        "mean_absolute_error": mean_abs,
        "worst": worst,
        "per_round": per_round,
        "observations_scored": squared_error_count,
        "trustworthy": trustworthy,
        "reading": reading,
        "method": "leave-one-out refit (Allen 1974, PRESS), scored against pooled noise",
    }


def _prediction_interval(
    master: Dict[str, float],
    standard_error: Dict[str, float],
    reading_sigma: float,
    dof: int,
    count: int,
    locked_values: Dict[str, float],
) -> Dict[str, Any]:
    """What the NEXT round will read, not how well the parameter is known.

    A confidence interval shrinks as rounds accumulate; it answers "how precisely
    do we know TZ".  A prediction interval does not shrink below the process noise,
    because it answers the operator's question: "if I probe again tomorrow, what
    will the indicator say?"

        half width = t * sqrt(s^2 + SE^2)

    where s is the mode-specific measurement noise (reading sigma scaled by the
    mode's noise gain).  Each mode has a different gain: common and symmetry are
    s/2, differential is s/sqrt(2).  Passing the reading sigma here and scaling it
    per-mode ensures each parameter's interval reflects the noise in its mode.
    """
    t_crit = _t_critical(max(dof, 1))
    reading_sigma = max(float(reading_sigma), 0.0)

    intervals: Dict[str, List[float]] = {}
    half_widths: Dict[str, float] = {}
    for name in PARAMETERS:
        if name in locked_values:
            intervals[name] = [master[name], master[name]]
            half_widths[name] = 0.0
            continue
        mode_sigma = reading_sigma * MODE_NOISE_GAIN[MODES[name]]
        spread = math.sqrt(
            mode_sigma * mode_sigma + standard_error[name] ** 2
        )
        half = t_crit * spread if math.isfinite(t_crit) else float("inf")
        half_widths[name] = half
        intervals[name] = (
            [master[name] - half, master[name] + half]
            if math.isfinite(half)
            else [float("-inf"), float("inf")]
        )

    return {
        "interval": intervals,
        "half_width": half_widths,
        "reading_sigma": reading_sigma,
        "test_cases": count,
        "reading": (
            "the range the next round should land in if nothing about the setup "
            "has changed"
        ),
    }


def predict_readings(
    candidate: Dict[str, float],
    loaded: Dict[str, float],
) -> Dict[str, float]:
    """Forward model: what the four indicator readings SHOULD be.

    The estimator runs backwards -- readings in, master data out.  This runs the
    same physics forwards, which is what makes the adjust module trustworthy: the
    operator nudges a value and sees the readings that value implies, computed from
    the same basis rather than from a separate approximation that could drift out
    of step with the fit.

    Inverting the mode basis with zero drift (A1 and B2 are the same station, so a
    prediction has no reason to disagree with itself):

        common       c = TZ_loaded - TZ_candidate
        symmetry     s = AY_loaded - AY_candidate
        differential d = AZ_loaded - AZ_candidate

        A1 = c + s        A2 = c - d - s
        B1 = c + d - s    B2 = c + s

    Verify by decomposing the result: (A1+A2+B1+B2)/4 = c, (B1-A2)/2 = d,
    ((A1+B2)-(A2+B1))/4 = s, B2-A1 = 0.  Exactly the modes that went in.
    """
    common = loaded["TZ"] - candidate["TZ"]
    symmetry = loaded["AY"] - candidate["AY"]
    differential = loaded["AZ"] - candidate["AZ"]

    return {
        "A1": common + symmetry,
        "A2": common - differential - symmetry,
        "B1": common + differential - symmetry,
        "B2": common + symmetry,
    }


def evaluate_candidate(
    trials: Sequence[Trial],
    candidate: Dict[str, float],
    repeatability: Optional[float] = None,
) -> Dict[str, Any]:
    """Score a hand-adjusted master data set against every round that was measured.

    This is the arithmetic behind the adjust module.  The operator moves TZ, AY or
    AZ and gets, immediately:

      * the reading each round WOULD have produced with those values loaded;
      * how far that is from what the round actually read;
      * the worst and RMS miss across the set, in microns; and
      * whether every round lands inside measurement noise.

    It shares `predict_readings` and `pooled_sigma` with the estimator, so the
    module cannot drift out of sync with the fit it is adjusting -- the two are the
    same physics run in opposite directions.
    """
    anchored = [
        (position, trial, loaded)
        for position, trial in enumerate(trials, start=1)
        if (loaded := _loaded_master(trial)) is not None
    ]

    if not anchored:
        return {
            "available": False,
            "reading": "no test case carries all three loaded values",
        }

    if repeatability is None:
        repeatability = pooled_sigma(
            [trial.readings.B2 - trial.readings.A1 for _, trial, _ in anchored]
        )
    envelope = max(repeatability, SIGMA_FLOOR)

    per_case: List[Dict[str, Any]] = []
    squared = 0.0
    count = 0

    for position, trial, loaded in anchored:
        predicted = predict_readings(candidate, loaded)
        measured = {
            "A1": trial.readings.A1,
            "A2": trial.readings.A2,
            "B1": trial.readings.B1,
            "B2": trial.readings.B2,
        }
        errors = {
            station: measured[station] - predicted[station]
            for station in ("A1", "A2", "B1", "B2")
        }
        worst = max(abs(value) for value in errors.values())
        for value in errors.values():
            squared += value * value
            count += 1

        per_case.append(
            {
                "position": position,
                "loaded_master": loaded,
                "predicted": predicted,
                "measured": measured,
                "error": errors,
                "worst_error": worst,
                # Inside the noise this round actually carries.
                #
                # The bar is 2 sigma of the SET's pooled repeatability combined
                # with THIS round's own drift, because the prediction assumes zero
                # drift and a round that shifted 60 microns between its two zero
                # readings cannot be reproduced more closely than that. Scoring
                # against pooled repeatability alone failed the fitted values
                # themselves on clean data, which would have told the operator
                # their own best answer was unacceptable.
                "within_noise": worst <= 2.0 * envelope + abs(measured["B2"] - measured["A1"]),
            }
        )

    rms = math.sqrt(squared / count) if count else 0.0
    worst_case = max(per_case, key=lambda entry: entry["worst_error"])
    outside = [entry["position"] for entry in per_case if not entry["within_noise"]]

    return {
        "available": True,
        "candidate": dict(candidate),
        "per_case": per_case,
        "rms_error": rms,
        "worst_error": worst_case["worst_error"],
        "worst_position": worst_case["position"],
        "repeatability": envelope,
        "envelope_2sigma": 2.0 * envelope,
        "cases_outside_noise": outside,
        "acceptable": not outside,
        "reading": (
            "every round is reproduced to within measurement noise by these values"
            if not outside
            else f"test case(s) {', '.join(str(p) for p in outside)} cannot be "
            f"reproduced by these values"
        ),
        "method": "forward model on the orthogonal reading modes",
    }


def _verdict(
    consistency: Dict[str, Any],
    components: Dict[str, Any],
    cross_validation: Dict[str, Any],
    tool_diagnostics: Dict[str, Any],
    outliers: Sequence[int],
    inconsistent: bool,
    dof: int,
    convention: Dict[str, Any],
    effective_dof: int,
    signs: Dict[str, Any],
    lock_diagnostics: Optional[Dict[str, Dict[str, Any]]] = None,
    lock_f_test: Optional[Dict[str, Any]] = None,
    dual_fit: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """One plain-language answer to "can I trust this?", with the reasons.

    Deliberately conservative: any failing check pulls the grade down.  A tool that
    says "good" while one of its own checks is red is worse than no tool, because
    the operator stops reading the detail.

    `lock_diagnostics` and `lock_f_test` are part of that promise.  Neither used to
    be passed in at all, so the one situation this tool exists to prevent -- keying
    a confidently wrong number into a control -- was the one it could not see:
    three axes locked 300 microns from what the readings said graded "trustworthy",
    8 of 8, with zero-width intervals, because a locked axis is never fitted and so
    contributes no scatter for the other checks to notice.

    A check that cannot be assessed reads as "not assessed" and does not count as
    passed.  The same defect had chi2/dof unavailable (every axis locked leaves no
    free rows) counting towards "8 of 8", which is how a green headline sat on top
    of a fit that had tested nothing.
    """
    locks = lock_diagnostics or {}
    disagreeing = sorted(
        name for name, entry in locks.items() if entry.get("agrees") is False
    )
    joint = lock_f_test or {}
    dual = dual_fit or {}

    checks: List[Dict[str, Any]] = [
        {
            # Listed first on purpose.  A flipped sign fails five of the checks
            # below with statistics in the tens of thousands, none of which names
            # the cause; this one does, and the headline promotes it.
            "name": "Signs agree across the set",
            "pass": bool(signs["consistent"]),
            "detail": signs["note"],
            "statistic": (
                "one sign per axis"
                if signs["consistent"]
                else "sign disagreement on " + ", ".join(signs["suspect_axes"])
            ),
        },
        {
            "name": "Scatter matches repeatability",
            "pass": bool(consistency["consistent"]),
            # Unavailable is not the same as satisfied.  With every axis locked there
            # are no free rows, so chi2/dof cannot be formed at all -- and this used
            # to be counted among the checks that passed.
            "assessed": consistency["reduced_chi_square"] is not None,
            "detail": consistency["reading"],
            "statistic": (
                f"chi2/dof = {consistency['reduced_chi_square']:.2f}"
                if consistency["reduced_chi_square"] is not None
                else "not assessed"
            ),
        },
        {
            "name": "Rounds agree with each other",
            "pass": bool(components["stable"]),
            "assessed": components["ratio"] is not None,
            "detail": components["reading"],
            "statistic": (
                f"reproducibility / repeatability = {components['ratio']:.1f}"
                if components["ratio"] is not None
                else "not assessed"
            ),
        },
        {
            "name": "Answer survives dropping a round",
            "pass": bool(cross_validation.get("trustworthy", True)),
            "assessed": cross_validation.get("ratio") is not None,
            "detail": cross_validation.get("reading", ""),
            "statistic": (
                f"predicts held-out round to {cross_validation['ratio']:.1f}x noise"
                if cross_validation.get("ratio") is not None
                else "not assessed"
            ),
        },
        {
            "name": "Tool geometry held still",
            "pass": not tool_diagnostics.get("correlated", False)
            and not tool_diagnostics.get("out_of_tolerance"),
            # No `assessed` flag: an R that did not move IS this check passing on its
            # merits, not a check that could not be run.  The question is whether the
            # tool geometry held still, and an unvarying reading answers it directly.
            # Only the correlation STATISTIC needs R to have moved, which is what the
            # wording below distinguishes.
            "detail": (
                "the reference tool reading tracks the common mode, so TZ is "
                "carrying tool error"
                if tool_diagnostics.get("correlated")
                else "the tool reading is consistent across the set"
            ),
            "statistic": (
                f"r = {tool_diagnostics['correlation_with_common_mode']:+.2f}"
                if tool_diagnostics.get("correlation_with_common_mode") is not None
                and tool_diagnostics.get("spread_resolvable")
                else "R moved less than the indicator resolves"
                if tool_diagnostics.get("correlation_with_common_mode") is not None
                else "R did not vary"
            ),
        },
        {
            # A failure, not a warning.  This is the one state in which a
            # 300-micron error is reported as exact, so it must pull the grade
            # down like any other red check.  See CONVENTION_LEVERAGE_MIN.
            "name": "Convention self-checkable",
            "pass": bool(convention["self_verifying"]),
            "detail": convention["note"],
            "statistic": (
                f"loaded spread = {convention['leverage_ratio']:.1f}x noise"
            ),
        },
        {
            # Dual-fit: d -> -d (swap A2/B1). Only assessed when there is
            # enough leverage to see the flip and signs are not already broken.
            # See DUAL_FIT_SSR_RATIO_THRESHOLD and CONVENTION_LEVERAGE_MIN.
            "name": "Differential sign not inverted",
            "pass": not dual.get("flagged", False),
            "assessed": bool(dual.get("assessed", False)),
            "detail": dual.get("note", "differential sign test not assessed: insufficient leverage"),
            "statistic": (
                f"SSR ratio {dual['ssr_ratio']:.2f}, r={dual['correlation']:.2f}"
                if dual.get("assessed") and dual.get("ssr_ratio") is not None and dual.get("correlation") is not None
                else f"SSR ratio {dual['ssr_ratio']:.2f}"
                if dual.get("assessed") and dual.get("ssr_ratio") is not None
                else f"r={dual['correlation']:.2f}"
                if dual.get("assessed") and dual.get("correlation") is not None
                else "not assessed"
            ),
        },
        {
            "name": "No round contradicts the rest",
            "pass": not inconsistent and not outliers,
            "detail": (
                "most rounds disagree with each other"
                if inconsistent
                else f"test case(s) {', '.join(str(p) for p in outliers)} were down-weighted"
                if outliers
                else "every round agrees with the fit"
            ),
            "statistic": (
                "set-level disagreement"
                if inconsistent
                else f"{len(outliers)} flagged"
            ),
        },
        {
            # Judged on the EFFECTIVE dof, not the fit's row count.  Each round
            # contributes three rows but only one reading of its own noise, and
            # duplicated rounds contribute none, so the fit's 3N - 3 overstates
            # what is available to estimate an interval from.
            "name": "Enough spare data to judge the fit",
            "pass": effective_dof > 0,
            "detail": (
                "the fit has redundancy to estimate uncertainty from"
                if effective_dof > 0
                else "no independent spare information, so the intervals are not "
                "meaningful: take more rounds that differ from each other"
            ),
            "statistic": (
                f"{effective_dof} effective degrees of freedom "
                f"({dof} fitted rows)"
            ),
        },
    ]

    # Only when something is actually locked.  An unlocked fit should not carry a
    # check that can never fail -- that would dilute "8 of 8" into noise.
    if locks:
        agreeing = [
            name for name, entry in locks.items() if entry.get("agrees") is not False
        ]
        # The joint F test fails the same check as the per-axis t tests.  With one
        # lock the two are the same test (F = t^2, see _lock_f_test), and with two or
        # more the F test is the one that catches a pair which each look individually
        # tolerable while the pair does not.  Either red fails the check.
        joint_rejects = joint.get("statistic") is not None and not joint.get(
            "acceptable", True
        )
        checks.append(
            {
                # A failure, not a note.  A wrong lock is silent by construction:
                # the axis is held exactly where it was pinned, so it shifts
                # nothing, widens nothing, and every other check on this list can
                # pass while the answer is hundreds of microns out.
                "name": "Locked axes agree with the readings",
                "pass": not disagreeing and not joint_rejects,
                "detail": (
                    "the readings disagree with the value pinned on "
                    + ", ".join(disagreeing)
                    + ": either the lock is wrong or the setup moved, so unlock and "
                    "re-fit before keying anything in"
                    if disagreeing
                    else joint.get(
                        "verdict", "the locked values do not fit the readings"
                    )
                    if joint_rejects
                    else "every locked axis matches what the readings alone say"
                ),
                "statistic": (
                    ", ".join(
                        f"{name} off by "
                        f"{abs(locks[name]['difference']) * 1000:.1f} um"
                        for name in disagreeing
                    )
                    if disagreeing
                    else f"F = {joint['statistic']:.1f} against a limit of "
                    f"{joint.get('limit', 0.0):.1f}"
                    if joint_rejects
                    else f"{len(agreeing)} lock(s) confirmed by the data"
                ),
            }
        )

    # Anything that did not say otherwise was assessed.  Only the checks that can
    # genuinely go unmeasured carry the flag.
    for check in checks:
        check.setdefault("assessed", True)

    failed = [check for check in checks if not check["pass"]]
    # A check that could not be assessed is neither a pass nor a failure: it does not
    # pull the grade down on its own, but it must not be counted as evidence FOR the
    # answer either.  "8 of 8 checks passed" over a fit where two of them could not
    # be formed is exactly the false confidence this module is built to refuse.
    unassessed = [
        check for check in checks if check["pass"] and not check["assessed"]
    ]

    if not failed and not unassessed:
        grade = "trustworthy"
        headline = "This answer is supported by the data"
        detail = (
            "Every consistency check passed. Key the values into the control and "
            "confirm with one verification round against the prediction interval."
        )
    elif not failed:
        # Nothing red, but not everything could be measured.  Provisional rather than
        # trustworthy: the checks that did run agree with the answer, and the ones
        # that could not run have not cleared it.
        grade = "provisional"
        listed = ", ".join(check["name"].lower() for check in unassessed)
        headline = f"Usable, but {len(unassessed)} check(s) could not be assessed"
        detail = (
            f"Nothing in the data contradicts this answer, but {listed} could not be "
            f"evaluated on what was entered, so the set is not fully self-checking. "
            f"Use the externally consistent error bars when deciding."
        )
    elif len(failed) == 1:
        grade = "provisional"
        headline = f"Usable, with one reservation: {failed[0]['name'].lower()}"
        detail = (
            f"{failed[0]['detail'].capitalize()}. The fitted values are still the "
            f"best estimate from what was entered, but use the wider (externally "
            f"consistent) error bars when deciding."
        )
    elif disagreeing and signs["consistent"]:
        # A wrong lock owns the headline for the same reason a flipped sign does: it
        # is a number the operator typed, not a fault in the machine, and it is
        # fixable in one edit.  Without this the headline read "2 checks failed" and
        # went on to blame round-to-round agreement -- which does fail, but only
        # BECAUSE the locked axes are holding every round 300 microns off.  Naming
        # scatter there sends an operator to re-probe a setup that is fine.
        grade = "not trustworthy"
        listed = ", ".join(disagreeing)
        headline = f"Check the locked value on {listed}: the readings disagree"
        worst = max(
            (abs(locks[name]["difference"]) for name in disagreeing), default=0.0
        )
        detail = (
            f"The readings put {listed} up to {worst * 1000:.0f} um from where they "
            f"were pinned. A locked axis is held exactly, so the fit cannot correct "
            f"it and cannot warn you through the error bars -- they come back at "
            f"zero width. Unlock and re-fit to see what the data want. The other "
            f"{len(failed) - 1} failed check(s) are downstream of the same locks."
        )
    elif not signs["consistent"]:
        # A sign disagreement is a data-entry fault, not a measurement one, and it
        # invalidates every statistic computed after it.  So it owns the headline
        # instead of being one of "5 checks failed" -- the operator needs to fix a
        # cell and press calculate again, not question their indicator.
        grade = "not trustworthy"
        rows = sorted({
            position
            for name in signs["suspect_axes"]
            for position in signs["by_axis"][name]["rounds_to_check"]
        })
        listed = ", ".join(str(position) for position in rows)
        headline = (
            "Check the sign on test case "
            + listed
            + f": {', '.join(signs['suspect_axes'])} disagrees with the rest"
        )
        detail = (
            signs["note"]
            + f" The other {len(failed) - 1} failed check(s) are consequences of "
            f"the same entry, so they will clear once the sign is corrected."
        )
    else:
        grade = "not trustworthy"
        headline = f"Do not key these values in yet: {len(failed)} checks failed"
        detail = (
            "The readings do not support a confident answer. "
            + " ".join(f"{check['name']}: {check['detail']}." for check in failed[:3])
        )

    # A) Leverage gate promotion: never trustworthy without self-verifying geometry,
    # even if every other check somehow passed. Respect blocked_by_signs (sign
    # disagreement already owns the headline and grade).
    if (
        not convention.get("self_verifying")
        and not convention.get("blocked_by_signs")
        and grade == "trustworthy"
    ):
        grade = "provisional"
        headline = "Usable, with one reservation: convention self-checkable"
        detail = (
            f"{convention['note']} The fitted values are still the best estimate "
            f"from what was entered, but without varied loaded values the tool "
            f"cannot verify the station convention, so the answer is capped at "
            f"provisional."
        )

    return {
        "grade": grade,
        "headline": headline,
        "detail": detail,
        "checks": checks,
        # Passed counts only the checks that were actually assessed, so the "N of M"
        # the UI prints can no longer be inflated by checks that never ran.
        "checks_passed": len(checks) - len(failed) - len(unassessed),
        "checks_total": len(checks),
        "checks_unassessed": len(unassessed),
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
    targets: Sequence[float] = (),
    repeatability: float = 0.0,
    cross_validation: Optional[Dict[str, Any]] = None,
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

    # Agreement chart: what each round says the parameter is, against the fitted
    # answer, with the repeatability envelope. This is the chart that answers
    # "approximately we achieved this" -- every round's own opinion, side by side
    # with the consensus, so agreement is something the operator SEES rather than
    # something the tool asserts.
    agreement: Dict[str, Any] = {"envelope": repeatability, "series": {}}
    for name in PARAMETERS:
        entries = []
        for index, (position, mode_name) in enumerate(labels):
            if mode_name != name or index >= len(targets):
                continue
            entries.append(
                {
                    "position": position,
                    "observed": targets[index],
                    "fitted": master[name],
                    "deviation": targets[index] - master[name],
                    "sigma": sigmas[index],
                    "locked": name in locked_values,
                }
            )
        agreement["series"][name] = entries

    # Predicted-vs-measured, straight from cross-validation: each round predicted
    # by the OTHER rounds. Points on the diagonal mean the set is reproducible.
    predicted_vs_measured: List[Dict[str, Any]] = []
    if cross_validation and cross_validation.get("available"):
        target_by_key = {
            (position, name): targets[index]
            for index, (position, name) in enumerate(labels)
            if index < len(targets)
        }
        for entry in cross_validation.get("per_round", []):
            if not entry.get("predictable"):
                continue
            for name, error in (entry.get("per_parameter") or {}).items():
                observed = target_by_key.get((entry["position"], name))
                if observed is None:
                    continue
                predicted_vs_measured.append(
                    {
                        "position": entry["position"],
                        "parameter": name,
                        "measured": observed,
                        "predicted": observed - error,
                        "error": error,
                    }
                )

    return {
        "positions": positions,
        "residual_series": series,
        "run_chart": run_chart,
        "qq": qq,
        "mode_bars": mode_bars,
        "parameter_bars": parameter_bars,
        "agreement": agreement,
        "predicted_vs_measured": predicted_vs_measured,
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
