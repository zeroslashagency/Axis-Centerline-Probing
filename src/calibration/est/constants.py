"""Structural constants and the rationale for every threshold.

Nothing here is fitted or tunable: each value is either an exact consequence of
the differencing geometry or a documented decision, and the prose above each
constant is the record of WHY it has that value.

Depends on nothing.  Every other module in this package may import it.
"""

from __future__ import annotations

import math
from typing import Dict, Tuple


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

# --------------------------------------------------------------------------- #
# Serial correlation between rounds
# --------------------------------------------------------------------------- #
#: Rounds that are not independent of each other break the one assumption every
#: interval in this module rests on, and they do it WITHOUT tripping any of the
#: checks above.  That combination -- silent, and confidently wrong -- is the
#: reason these four constants exist.
#:
#: THE MEASUREMENT.  A slowly warming machine or a settling fixture produces AR(1)
#: noise across rounds: each round keeps a fraction rho of the previous round's
#: error.  Scaled so the MARGINAL scatter is unchanged (innovation sqrt(1 - rho^2)
#: sigma), it is the same noise as CLEAN with memory added, so it is directly
#: comparable.  At rho = 0.8, 40 trials, seed 11, nominal 95%:
#:
#:      N   sigma   CLEAN worst-axis   AR(1) worst-axis
#:      5    5 um         0.90               0.57
#:      8    5 um         0.90               0.42
#:     12    5 um         0.82               0.40
#:     20    5 um         0.82               0.25
#:
#: Coverage FALLS as rounds are added, which is the signature of a variance that
#: is divided by N when it should be divided by N_eff.  The reported standard
#: error understated the true spread by 2.6x at N=5 rising to 4.8x at N=20.
#:
#: WHY THE EXISTING CHECKS CANNOT SEE IT.  Measured on the same data:
#:
#:      statistic                       CLEAN    AR(1) rho=0.8
#:      chi2/dof                         1.65        0.86
#:      reproducibility / repeatability  0.45        0.34
#:
#: BOTH move the WRONG WAY.  The fit for each axis is a weighted mean of the
#: per-round estimates (each parameter is read off its own orthogonal mode, so the
#: normal matrix is diagonal), and a correlated component common to every round is
#: absorbed almost entirely into that mean.  What is left in the residuals is the
#: INNOVATION, which is smaller than the marginal noise by exactly sqrt(1 - rho^2)
#: = 0.6.  So the residual-based statistics get quieter as the data get worse, and
#: the Birge/external path -- which is driven by chi2 -- inflates LESS, not more.
#: No amount of retuning CHI2_ACCEPTABLE or REPRODUCIBILITY_RATIO_LIMIT can
#: recover this: the information is not in the residual magnitudes at all, it is
#: in their ORDER.
#:
#: So the ORDER is what gets tested.  Lag-1 autocorrelation of the per-round mode
#: series is the standard statistic for it, and the correction is the standard
#: effective-sample-size one (GUM JCGM 100:2008 sec. 4.2 assumes independence;
#: Bartlett 1946 and Newey & West 1987 give the variance of a mean when it fails).

#: Standard deviations above the null mean that the lag-1 statistic must reach
#: before any correction is applied at all.
#:
#: This is a GATE, not a shrinkage, and the distinction is the whole design.  On
#: independent data the correction is exactly 1.0 -- not "approximately 1.0" --
#: for every set that does not clear the gate, so honest data is left alone by
#: construction rather than by a factor that happens to be small.  Shrinking a
#: point estimate instead was tried and rejected: it widens every interval a
#: little, including the ones that are already right, which is precisely the
#: blanket widening this module refuses elsewhere (see HUBER_K's history).
#:
#: One at 1.0 SD is a one-sided test at about 16%, deliberately looser than the
#: usual 5%.  The asymmetry is not sloppiness, it is the cost function: a set
#: wrongly corrected gets an interval maybe 1.3x wider than it needed, while a set
#: wrongly PASSED gets an interval 3x too narrow and a "trustworthy" badge on it.
#: Measured false-positive rate on CLEAN at this threshold is 7-25% depending on
#: N, and CLEAN's coverage does not fall in ANY cell of the grid as a result.
AUTOCORRELATION_GATE_SD = 1.0

#: Sampling SDs added to the de-biased lag-1 estimate once the gate has fired.
#:
#: After the gate rejects independence, rho is a nuisance parameter that has to be
#: COVERED rather than point-estimated -- GUM sec. 4.3 treats an imperfectly known
#: correction exactly this way.  The point estimate is badly downward biased here
#: (measured: rho_hat averages 0.42-0.70 against a true 0.8, worst at small N),
#: and using it directly leaves worst-axis coverage at 0.68.  One SD of headroom
#: brings it to 0.83.  Two was tested and rejected: no further coverage gain,
#: 30% wider intervals.
AUTOCORRELATION_BOUND_SD = 1.0

#: Largest lag-1 correlation the correction will act on.
#:
#: The variance inflation (1 + rho)/(1 - rho) is a pole at rho = 1, so an
#: unbounded estimate can produce an arbitrarily wide interval from one unlucky
#: set.  At the cap the factor is 4.36, which is already an interval no operator
#: will key a number off -- past this point the honest answer is "these rounds are
#: not independent measurements, take them again", which the verdict says.
AUTOCORRELATION_RHO_CAP = 0.9

#: Standard deviations at which the correlation stops being priced and starts being
#: REPORTED as a failed check.
#:
#: Two different decisions with two different costs, so two different thresholds.
#: Widening an interval is cheap insurance and is worth buying on weak evidence;
#: refusing to certify a set is a much stronger claim and needs stronger evidence.
#: Measured on clean, genuinely independent data at 40 trials per cell, the loose
#: gate fires on 7-25% of sets -- harmless when all it does is widen a bar that was
#: already close to right, but it cost 15 points of "trustworthy" when it also
#: turned a check red, which is a tool crying wolf at honest work.
#:
#: At 2.0 SD the measured false-alarm rate on clean data falls to 0-5% while the
#: true-positive rate on rho = 0.8 stays at 0.65-1.00 for eight rounds and up,
#: because a real correlation of that size clears both bars comfortably.  Sets
#: between the two thresholds get the wider interval and a note, not a red check:
#: the answer is still usable, its uncertainty just reflects the doubt.
AUTOCORRELATION_VERDICT_SD = 2.0

#: Rounds needed before the lag-1 statistic is formed at all.
#:
#: Below five rounds the statistic is dominated by its own bias correction: the
#: null mean is -1/(N-1), which at N=4 is -0.33 against a sampling SD of 0.17, so
#: the de-biasing does more work than the data. Five is where the measured
#: recovery of a known rho = 0.8 first becomes usable rather than noise.
AUTOCORRELATION_MIN_ROUNDS = 5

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
#:
#: The ratio is formed over the AZ ROWS ALONE, not over every row of the fit.
#: The design is identity-diagonal, so the fit separates per axis and the TZ and
#: AY rows carry byte-identical residuals under both models: including them adds
#: the same constant to numerator and denominator and compresses the ratio toward
#: 1.0, which is 2/3 of the statistic measuring nothing.  Analytically the honest
#: quantity is ratio_AZ = (V_L + V_d + 2C) / (V_L + V_d - 2C) with V_L the spread
#: of the loaded AZ, V_d the spread of the differential and C their covariance.
#: Both fits use the same base (inverse-variance) weights, the same rows and the
#: same parameter count, so the SSR ratio IS the likelihood ratio between the two
#: geometries and needs no dof correction.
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

#: How far outside the range of LOADED values an answer may sit, in units of that
#: axis's own mode noise, before the set stops being self-checking.
#:
#: THE DEFECT THIS EXISTS FOR.  A 10,000-case sweep against independent physics
#: (tests/simulation/physics_sweep.py, which never imports this package) graded
#: 1,122 of 9,997 cases `trustworthy` while being wrong by more than 25 microns.
#: Isolating by error source, 60 trials each, 10 rounds, 5 micron dial noise:
#:
#:     error source              certified-wrong   worst error
#:     none (IDEAL)                    0/60              0 um
#:     tool length error 30 um        35/60             32 um
#:     eccentricity 50 um             15/60             28 um
#:     angle stop error 0.2 deg       28/60            338 um
#:
#: All three offenders are SYSTEMATIC and REPEATABLE: they bias every round
#: identically, so they add no round-to-round scatter, so chi2/dof stays near 1,
#: reproducibility looks fine and leave-one-out passes.  The usual intuition is
#: backwards here -- random error is safe because the tool sees it and widens its
#: intervals; repeatable error is dangerous because it is invisible to every
#: scatter-based check.
#:
#: WHY NO RESIDUAL STATISTIC CAN SEE IT, which is why this constant is a range
#: and not a residual threshold.  The design is block-diagonal: each parameter is
#: read off its own orthogonal mode, so with a constant bias b on that mode every
#: row reads `mode_i = loaded_i - truth + b` and the fit returns `truth - b`.
#: The bias moves the target and the fitted value by the SAME amount, so it
#: cancels out of every residual exactly.  Measured on one eight-round set, same
#: seed and same noise draws, adding each offender:
#:
#:     case            rmse um   chi2   repro/rep   loo    worst error
#:     clean              2.27   0.79        0.30   0.90        0.4 um
#:     tool +30 um        2.27   0.79        0.30   0.90       30.4 um
#:     ecc 50 um @90      2.27   0.79        0.30   0.90       50.4 um
#:     angle 0.2 deg      2.23   0.75        0.30   0.87      174.2 um
#:
#: Every scatter statistic is identical to two decimals while the error grows
#: 125-fold.  An absolute-residual check (RMSE against pooled sigma) was measured
#: and rejected on this evidence: rmse/sigma came out 0.61 median on the
#: dishonest cases against 0.57-0.70 on the certified-and-correct ones, i.e. no
#: separation at all, because a constant bias leaves no residual to be large.
#:
#: WHAT DOES SURVIVE THE ALGEBRA.  The same equation says where the bias goes:
#: the answer is displaced from the truth by exactly -b, while the loaded values
#: the operator tried straddle the truth by construction (an operator keys in
#: values near where they believe the axis is).  So the answer leaves the range
#: of loaded values actually tried precisely when the bias exceeds the range that
#: was exercised.  Inside that range the answer is interpolated between settings
#: the machine was actually run at; outside it, the answer rests on the mode
#: algebra alone, and a systematic bias is exactly what pushes it there.
#:
#: This is the standard refusal to extrapolate a fit beyond its own design space
#: (Draper & Smith 1998 sec. 3.2 on prediction outside the observed range of the
#: regressors; Montgomery, Peck & Vining 2012 sec. 3.7 on hidden extrapolation),
#: and here it is not merely conservative: outside the loaded range there is no
#: setting the answer was checked against, so a repeatable bias is unfalsifiable.
#:
#: WHY IT IS SCALED BY MODE NOISE rather than being a fixed micron figure.  The
#: question is whether the answer sits outside the tried range by more than the
#: dial could have put it there, so it has to be judged against what the dial can
#: resolve on that mode -- the same `reading_sigma * MODE_NOISE_GAIN` yardstick
#: `_convention_leverage` already uses.  A fixed micron gate was measured and
#: rejected: on certified cases the correction magnitude ran to a median 85 um on
#: IDEAL against 92 um on TOOL_ERROR, which does not discriminate at all.
#:
#: THE CHOSEN VALUE, measured over 2,990 cases across all 13 sweep profiles:
#:
#:     K      DISHONEST%   IDEAL trust%   overall trust%
#:     none        10.37           47.0             31.7
#:     0.0          2.14           42.2             18.7
#:     0.5          2.21           44.8             19.7
#:     1.0          2.27           45.7             20.1
#:     2.0          2.54           46.1             21.1
#:     3.0          2.91           46.1             21.9
#:     4.0          3.18           46.1             22.5
#:     8.0          4.21           46.5             24.1
#:
#: 2.0 is the chosen trade: it cuts the dishonest rate from 10.37% to 2.54% while
#: costing the IDEAL profile 0.9 points of trust (47.0 -> 46.1), well inside the
#: 10-point allowance.  Tightening to 0.0 buys only 0.4 further points of honesty
#: and costs 4.8 points of IDEAL trust, because a clean answer legitimately lands
#: a hair outside the loaded range on noise alone.  Loosening to 4.0 crosses the
#: 3% honesty target.  A small positive value is also the physically honest one:
#: the boundary of the tried range is not a cliff, and an answer a couple of
#: microns of dial noise past it has not really been extrapolated.
#:
#: WHAT THIS CHECK CANNOT DO, stated because the ceiling is structural rather than
#: a tuning shortfall.  A bias SMALLER than the range the operator varied leaves
#: the answer inside that range, where this check cannot object and nothing else
#: can see it either.  That is why TOOL_ERROR retains a 22% dishonest rate after
#: the gate: a 30 micron tool error against a +/-50 micron loaded spread is
#: genuinely unfalsifiable from four readings, and the tool's honest options are to
#: pass it or to refuse every set that varied its loaded values generously.  The
#: residual exposure is bounded by the loaded spread, which is the operator's own
#: choice and is reported to them as `loaded_span`.
LOADED_BRACKET_SIGMA = 2.0

#: Lever arm, mm, used ONLY to restate a recorded angular stop error in microns.
#:
#: An angle error enters the reading multiplied by the distance from the rotation
#: centre to the probed feature, so degrees alone do not tell an operator whether
#: to care.  That distance is not one of the five numbers the procedure collects,
#: so it cannot be read off the data; 50 mm is used because it is the typical
#: ground pin the vendor procedures describe and the simulator's own default.
#:
#: It never enters a fit, a weight or a threshold -- only the wording of a note.
#: The DECISION to flag is made on the recorded angle against ANGLE_TOLERANCE_DEG,
#: which is an operator-visible number that does not depend on this one.  At 50 mm
#: a 0.2 degree stop error restates as 175 microns; the same error on a 200 mm
#: platter rim is 698, so the figure quoted is deliberately the conservative end.
NOMINAL_LEVER_ARM_MM = 50.0

#: Minimum loaded range, in units of mode noise, for the bracket check above to
#: be assessable at all.  Zero: an axis that was never varied is still judged.
#:
#: Gating this at CONVENTION_LEVERAGE_MIN was the first attempt, on the reasoning
#: that without a range there is no bracket to be outside of.  Measured, it leaves
#: the dishonest rate at 3.78%, above the 3% target, and the cases it exempts are
#: exactly the ones worth catching: a set that varied TZ generously and left AZ on
#: a single value has a well-corroborated TZ and an AZ resting on nothing.
#:
#: Zero is also the more honest reading of the statistic.  When an axis holds one
#: loaded value its range is a single point, so an answer more than dial noise away
#: from it is a correction that no second setting corroborates: it rests entirely
#: on the mode algebra, which is precisely the state a repeatable bias produces.
#: Refusing to certify that is the same refusal, applied to a range of width zero
#: rather than exempting it.
#:
#:     leverage gate    DISHONEST%   IDEAL trust%
#:     4.0                    3.78           46.1
#:     0.0 (this)             2.54           46.1
#:
#: IDEAL is unchanged at 46.1%: a clean fit lands on its loaded value to within
#: dial noise whether or not that value was varied, so the gate costs it nothing.
#:
#: Kept as a named constant rather than inlined so the decision stays visible, and
#: separate from CONVENTION_LEVERAGE_MIN because that one answers a different
#: question -- whether a REVERSED station order could be caught -- and the two
#: should be retunable independently.
LOADED_BRACKET_LEVERAGE_MIN = 0.0
