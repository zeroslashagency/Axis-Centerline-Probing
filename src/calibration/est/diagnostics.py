"""Sign, convention, lock and tool diagnostics.

`_dual_fit_sign_gate` re-runs the fit under the opposite sign convention, so
this module depends on `fit`.

Depends on: constants, stats, modes, locks, fit.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

from src.calibration.models import ANGLE_TOLERANCE_DEG, Trial

from src.calibration.est.constants import (
    CONVENTION_LEVERAGE_MIN,
    DUAL_FIT_CORRELATION_THRESHOLD,
    DUAL_FIT_SSR_RATIO_THRESHOLD,
    LOADED_BRACKET_LEVERAGE_MIN,
    LOADED_BRACKET_SIGMA,
    LOCK_DISAGREEMENT_SIGMA,
    MODES,
    MODE_NOISE_GAIN,
    OUTLIER_FLOOR_MM,
    PARAMETERS,
    SIGMA_FLOOR,
    SIGN_FLIP_SPREAD_RATIO,
    SIGN_SIGNIFICANT_MM,
    TOOL_CORRELATION_LIMIT,
    _F_TEST_SSR_FLOOR,
)
from src.calibration.est.stats import (
    _correlation,
    _t_critical,
)
from src.calibration.est.modes import ModeDecomposition
from src.calibration.est.locks import ToolLock
from src.calibration.est.fit import (
    _Fit,
    _fit_modes,
)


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

    Gated on the AZ-SPECIFIC leverage, not on the headline number: only assessed
    when the loaded AZ itself ranges over at least CONVENTION_LEVERAGE_MIN times
    its mode noise, and signs are not already broken.  Otherwise the inversion is
    invisible and the check must not manufacture a failure out of noise.

    The headline `leverage_ratio` is a max over TZ/AY/AZ, so gating on it let a
    set with 100 microns of TZ spread and IDENTICAL loaded AZ through: the
    differential sign was completely untestable, yet both flag arms were live on
    pure noise, which is the one path that could fail an answer for no reason.
    Only the AZ entry of `leverage_by_axis` says anything about the differential.

    Returns a dict with pass/assessed/flagged and the measured statistics.
    """
    blocked = bool(convention.get("blocked_by_signs", False))
    by_axis = convention.get("leverage_by_axis") or {}
    leverage = float(by_axis.get("AZ", 0.0))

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
            "note": "not assessed: the loaded AZ does not vary enough to test the differential sign (need >=4x noise)",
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

    # The AZ ROWS ONLY.  `weighted_ssr_all` sums every row, and because the design
    # is identity-diagonal the TZ and AY rows fit identically under both models --
    # the same constant lands in numerator and denominator and pulls the ratio
    # toward 1.0, blunting the threshold.  Scored at the base inverse-variance
    # weights, not the IRLS weights, so both fits are judged on one metric and the
    # ratio stays a likelihood ratio (identical rows, dof and parameter count).
    az_rows = [index for index, (_, name) in enumerate(labels) if name == "AZ"]

    def _az_ssr(fit: "_Fit") -> float:
        return sum(
            (fit.residuals[index] ** 2) / (float(sigmas[index]) ** 2)
            for index in az_rows
        )

    ssr_n = float(_az_ssr(normal_fit))
    ssr_f = float(_az_ssr(flipped_fit))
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

    # A NaN anywhere upstream would sail through every comparison below -- NaN < 0.6
    # is False, so nothing flags -- and then serialise as a bare `NaN` literal, which
    # is not valid JSON.  Same treatment as the spread ratio in _sign_consistency:
    # a statistic that is not finite was not measured.
    if ratio is not None and not math.isfinite(ratio):
        ratio = None
    if corr is not None and not math.isfinite(corr):
        corr = None

    # Neither statistic could be formed, so there is nothing to report either way.
    # Returning pass/assessed True here presented zero evidence as a clean bill of
    # health, which is the false confidence the grade policy exists to refuse: an
    # unmeasured check is unassessed, not passed.
    if ratio is None and corr is None:
        return {
            "assessed": False,
            "flagged": False,
            "ssr_ratio": None,
            "correlation": None,
            "ssr_normal": ssr_n,
            "ssr_flipped": ssr_f,
            "note": (
                "not assessed: the AZ rows fit exactly and there are too few rounds "
                "to correlate, so the differential sign was not tested"
            ),
        }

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

    WHAT NEITHER OF THEM CAN DO, and it is worth being explicit because the first
    version of this docstring implied otherwise.  Both are tests of whether R
    MOVED.  Neither can test whether R was WRONG ALL ALONG, and that is the case
    that actually reaches an operator: a tool measured once, keyed once, and used
    for every round.  Measured over 60 randomised trials with a constant 30 micron
    tool error, 10 rounds each, the sweep certified 35 of 60 answers that were
    wrong by up to 32 microns.  R never varied, so `spread` was 0.0, the
    correlation could not be formed, and "the tool reading is consistent across
    the set" passed on its merits every time -- correctly, because the tool
    geometry WAS held still. It was held still at the wrong value.

    A constant R error is perfectly aliased with TZ within this data (ISO
    230-1:2012 sec. 6.1.3), so nothing in these readings can separate the two: the
    honest answer is not a cleverer statistic here but a refusal to certify, which
    is what `_loaded_bracket` provides.  A constant tool error displaces the
    fitted TZ out of the range of loaded TZ values the operator actually ran, and
    that is visible where scatter is not.  `constant_across_set` is reported so a
    caller can tell "R confirmed steady across rounds" from "R was never
    independently varied, so this check had nothing to test"; the verdict's own
    wording for the second case is already "R did not vary".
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
        # True when R is the same number in every round, i.e. the tool was measured
        # once and reused.  Then "held still" is satisfied but says nothing about
        # whether the value is right, and the aliasing with TZ is unresolvable from
        # these readings alone -- see the docstring.  The verdict quotes this so it
        # can distinguish "confirmed steady" from "never independently checked".
        "constant_across_set": not resolvable,
        "aliased_with": "TZ",
    }


# --------------------------------------------------------------------------- #
# Systematic-bias exposure
# --------------------------------------------------------------------------- #
def _loaded_bracket(
    usable: Sequence[Tuple[int, Trial, ModeDecomposition, Dict[str, float]]],
    master: Dict[str, float],
    locked_values: Dict[str, float],
    reading_sigma: float,
    notes: List[str],
) -> Dict[str, Any]:
    """Whether the answer sits inside the loaded values the machine was run at.

    This is the only check on this list that can see a REPEATABLE error, and the
    reason is structural rather than statistical.  Every other check here is built
    on scatter -- chi2/dof, reproducibility, leave-one-out, the drift mode -- and a
    systematic bias produces no scatter.  See LOADED_BRACKET_SIGMA for the
    measurement: adding a 30 micron tool error, a 50 micron eccentric feature or a
    0.2 degree stop error to one set changes every scatter statistic by less than
    0.05 while moving the answer by 30, 50 and 174 microns respectively.

    The design is block-diagonal, so with a constant bias `b` on an axis's mode
    every row reads `loaded_i - truth + b` and the fit returns `truth - b`: the
    bias shifts the target and the fitted value together and cancels out of every
    residual exactly.  What it cannot hide is WHERE it puts the answer.  The
    loaded values straddle the truth by construction -- an operator keys in values
    near where they believe the axis is -- so the answer leaves the range that was
    actually tried precisely when the bias exceeds the range that was exercised.

    Inside the tried range the answer is interpolated between settings the machine
    was genuinely run at.  Outside it, nothing was measured at the value being
    reported, so a repeatable bias of that size is unfalsifiable from these
    readings: this is hidden extrapolation (Draper & Smith 1998 sec. 3.2;
    Montgomery, Peck & Vining 2012 sec. 3.7), and refusing to certify it is the
    honest answer rather than a conservative one.

    Judged per axis, in units of that axis's own mode noise.  An axis that was
    never varied is still judged, not exempted: its range is a single point, so an
    answer more than dial noise from it is a correction no second setting
    corroborates.  See LOADED_BRACKET_LEVERAGE_MIN for the measurement behind that
    choice (exempting them leaves the dishonest rate at 3.78% against 2.54%).

    A locked axis is excluded.  It was never fitted, so it cannot have been pushed
    anywhere by a bias, and its disagreement with the data is the lock
    diagnostics' job.

    WHAT IT CANNOT DO.  A bias smaller than the range the operator varied leaves
    the answer inside that range, and no check here can object to it -- see
    LOADED_BRACKET_SIGMA.  `loaded_span` is reported per axis so the operator can
    see the size of the bias they remain exposed to, since it is set by their own
    choice of how far to move the loaded values.
    """
    per_axis: Dict[str, Dict[str, Any]] = {}
    exceeding: List[str] = []
    assessable: List[str] = []

    for name in PARAMETERS:
        loaded_values = [loaded[name] for _, _, _, loaded in usable]
        mode_sigma = max(
            reading_sigma * MODE_NOISE_GAIN[MODES[name]], SIGMA_FLOOR
        )
        low = min(loaded_values) if loaded_values else 0.0
        high = max(loaded_values) if loaded_values else 0.0
        span = high - low
        leverage = span / mode_sigma
        fitted = master[name]
        # Signed distance past whichever end of the tried range it left, zero when
        # the answer sits inside.  Both ends, because a bias has no preferred sign.
        outside = max(0.0, fitted - high, low - fitted)
        ratio = outside / mode_sigma

        locked = name in locked_values
        # Leverage is the gate, not the answer: without a real range there is no
        # bracket to be outside of.
        assessed = (not locked) and leverage >= LOADED_BRACKET_LEVERAGE_MIN
        beyond = assessed and ratio > LOADED_BRACKET_SIGMA

        if assessed:
            assessable.append(name)
        if beyond:
            exceeding.append(name)

        per_axis[name] = {
            "loaded_low": low,
            "loaded_high": high,
            "loaded_span": span,
            "leverage_ratio": leverage,
            "fitted": fitted,
            "outside_by": outside,
            "outside_sigma": ratio,
            "assessed": assessed,
            "locked": locked,
            "within_tried_range": (not beyond),
        }

    assessed_any = bool(assessable)
    worst_ratio = max(
        (per_axis[name]["outside_sigma"] for name in assessable), default=0.0
    )
    worst_axis = None
    if assessable:
        worst_axis = max(assessable, key=lambda n: per_axis[n]["outside_sigma"])

    if not assessed_any:
        reading = (
            "whether the answer sits inside the loaded values that were actually "
            "tried cannot be judged: no axis was varied enough between rounds to "
            "form a range"
        )
    elif exceeding:
        listed = ", ".join(exceeding)
        worst_um = max(per_axis[name]["outside_by"] for name in exceeding) * 1000.0
        reading = (
            f"{listed} comes out {worst_um:.0f} um outside every value that was "
            f"loaded, so nothing was measured at the answer being reported"
        )
        notes.append(
            f"The fitted {listed} sits {worst_um:.0f} um outside the range of "
            f"values that were actually loaded in the control across these rounds "
            f"({worst_ratio:.1f}x the noise on that mode). Every value the machine "
            f"was genuinely run at is on one side of the answer, which is what a "
            f"repeatable bias looks like -- a wrong tool length, a feature that is "
            f"not concentric, or a rotary that does not stop exactly on station. "
            f"Such an error is identical in every round, so it adds no scatter and "
            f"the agreement checks above cannot see it. Re-measure the reference "
            f"tool, indicate a concentric feature, confirm the rotary stops on "
            f"0/-90/+90, then load a value near {master[worst_axis]:.4f} on "
            f"{worst_axis} and probe again: if the answer is real the readings will "
            f"come back near zero there."
        )
    else:
        reading = (
            "the answer falls inside the range of values that were actually "
            "loaded, so it is interpolated between settings the machine was run at"
        )

    return {
        "assessed": assessed_any,
        "within_tried_range": not exceeding,
        "axes_outside": exceeding,
        "axes_assessed": assessable,
        "worst_axis": worst_axis,
        "worst_outside_sigma": worst_ratio if assessed_any else None,
        "limit": LOADED_BRACKET_SIGMA,
        "by_axis": per_axis,
        "reading": reading,
    }


def _station_angle_diagnostics(
    usable: Sequence[Tuple[int, Trial, ModeDecomposition, Dict[str, float]]],
    probe_lever_mm: float,
    notes: List[str],
) -> Dict[str, Any]:
    """Whether the rounds were probed at the stations the mode algebra assumes.

    The whole four-reading -> three-mode decomposition assumes stations at exactly
    0, -90, +90 and 0.  `models.py` already records the angle actually showing on
    the control per station and validates it against ANGLE_TOLERANCE_DEG, but
    nothing downstream ever looked at the result, so a violated precondition
    reached the verdict as silence.

    It matters at the size an operator cares about because the error enters
    multiplied by the lever arm.  Measured against the independent simulator, a
    0.2 degree stop error on the +/-90 pair:

        lever arm    common mode    symmetry mode
          25 mm        -43.6 um        +43.6 um
          50 mm        -87.3 um        +87.3 um
         100 mm       -174.5 um       +174.5 um
         200 mm       -349.1 um       +349.1 um

    It lands wholly on the common and symmetry modes -- TZ and AY -- and leaves
    the differential untouched, so the classic halved difference survives while
    the other two axes are corrupted.  And because a stop error is the same every
    round it produces no scatter: on one eight-round set it moved the answer by
    174 microns while chi2/dof went from 0.79 to 0.75.

    Reported as a failure rather than a note because the assumption behind the
    basis is not satisfied: the arithmetic being applied is for a different
    geometry than the one that was probed.  `assessed` is False when no round
    carries a recorded angle, because the default is the nominal set and an
    unrecorded angle is an unanswered question, not a confirmed one.
    """
    recorded: List[int] = []
    offending: Dict[int, Dict[str, float]] = {}
    worst_deviation = 0.0

    for position, trial, _, _ in usable:
        readings = trial.readings
        deviations = readings.angle_deviations()
        # An all-nominal record is the dataclass default, so it cannot be
        # distinguished from "the operator did not record the angles".  Only a
        # round that actually reports a departure is evidence either way.
        if any(abs(value) > 0.0 for value in deviations.values()):
            recorded.append(position)
        off_nominal = readings.off_nominal_stations()
        if off_nominal:
            offending[position] = off_nominal
            worst_deviation = max(
                worst_deviation, max(abs(v) for v in off_nominal.values())
            )

    assessed = bool(recorded)
    # The lever arm turns degrees into microns.  It is not an operator input, so a
    # nominal is used purely to state the consequence in units they can act on.
    implied_um = (
        abs(probe_lever_mm * math.tan(math.radians(worst_deviation))) * 1000.0
        if worst_deviation
        else 0.0
    )

    if offending:
        listed = ", ".join(str(position) for position in sorted(offending))
        reading = (
            f"test case(s) {listed} were probed at angles further than "
            f"{ANGLE_TOLERANCE_DEG} degrees from 0/-90/+90, which is not the "
            f"geometry the halved difference assumes"
        )
        notes.append(
            f"Test case(s) {listed} record a rotary angle up to "
            f"{worst_deviation:.2f} degrees off the nominal 0/-90/+90 stations. "
            f"The four-reading decomposition assumes those exact stations, so a "
            f"stop error of this size biases TZ and AY by roughly "
            f"{implied_um:.0f} um on a {probe_lever_mm:.0f} mm lever arm and "
            f"leaves the differential -- and therefore AZ -- untouched. It is the "
            f"same error every round, so it adds no scatter and none of the "
            f"agreement checks can see it. Re-index the rotary onto station and "
            f"re-probe those rounds."
        )
    elif assessed:
        reading = (
            "every round records a rotary angle on the nominal 0/-90/+90 stations "
            "the decomposition assumes"
        )
    else:
        reading = (
            "no round recorded the rotary angle actually showing on the control, "
            "so whether the stations were on 0/-90/+90 was not checked"
        )

    return {
        "assessed": assessed,
        "on_station": not offending,
        "rounds_off_station": sorted(offending),
        "rounds_recorded": recorded,
        "worst_deviation_deg": worst_deviation,
        "tolerance_deg": ANGLE_TOLERANCE_DEG,
        "implied_bias_um": implied_um,
        "lever_arm_mm": probe_lever_mm,
        "reading": reading,
    }
