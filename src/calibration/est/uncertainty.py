"""Effective degrees of freedom, consistency, variance components, intervals and
leave-one-out cross-validation.

`_cross_validate` re-runs the fit, so this module depends on `fit`.

Depends on: constants, stats, modes, fit.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

from src.calibration.models import ValidationError, Trial

from src.calibration.est.constants import (
    AUTOCORRELATION_BOUND_SD,
    AUTOCORRELATION_GATE_SD,
    AUTOCORRELATION_MIN_ROUNDS,
    AUTOCORRELATION_RHO_CAP,
    AUTOCORRELATION_VERDICT_SD,
    BIRGE_INFLATION_THRESHOLD,
    CHI2_ACCEPTABLE,
    LOO_RATIO_LIMIT,
    MODES,
    MODE_NOISE_GAIN,
    NOISE_ESTIMATES_PER_ROUND,
    OUTLIER_FLOOR_MM,
    PARAMETERS,
    REPRODUCIBILITY_RATIO_LIMIT,
    SIGMA_FLOOR,
)
from src.calibration.est.stats import (
    _f_critical,
    _t_critical,
)
from src.calibration.est.modes import (
    ModeDecomposition,
    pooled_sigma,
)
from src.calibration.est.fit import _fit_modes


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


def _round_mode_series(
    usable: Sequence[Tuple[int, Trial, ModeDecomposition, Dict[str, float]]],
) -> List[List[float]]:
    """The four mode series in round order, each centred on its own mean.

    One series per orthogonal reading mode, one point per round.  For the three
    modes a parameter is read off, the point is that round's OWN estimate of the
    parameter (`loaded - mode`), so the series is flat under a steady truth and
    carries only that round's error.  The DRIFT mode has no loaded counterpart and
    is used raw.

    Drift is included deliberately.  The fit consumes the other three modes, so a
    correlated component common to every round is partly absorbed into the fitted
    values and partly hidden; drift is the one mode the fit never touches, which
    makes it free evidence.  Measured: pooling four series rather than three moves
    the detection rate on rho = 0.8 at eight rounds from 0.57 to 0.93.
    """
    columns: Dict[str, List[float]] = {
        "common": [],
        "differential": [],
        "symmetry": [],
        "drift": [],
    }
    for _, _, modes, loaded in usable:
        values = modes.to_dict()
        for name in PARAMETERS:
            columns[MODES[name]].append(loaded[name] - values[MODES[name]])
        columns["drift"].append(values["drift"])

    series: List[List[float]] = []
    for column in columns.values():
        count = len(column)
        if count < AUTOCORRELATION_MIN_ROUNDS:
            continue
        mean = sum(column) / count
        centred = [value - mean for value in column]
        # A mode that moved by pure floating-point dust carries no ORDER to test.
        # On a set that fits exactly, the residuals are roundoff from the solve --
        # around 1e-14 mm -- and roundoff is not white noise: it is strongly
        # patterned by the arithmetic, so it reads as a near-perfect correlation and
        # would widen the error bars on the one kind of data that deserves it least.
        #
        # The bar is deliberately far below the indicator resolution rather than at
        # it.  Real readings are keyed to three decimals and quantised, so a genuine
        # series is never this small; but a series that is merely SMALL is still real
        # information, and excluding everything under a micron threw away honest
        # sets and left the check unassessed, which demoted them instead.
        spread = math.sqrt(sum(value * value for value in centred) / count)
        if spread < SIGMA_FLOOR * 1e-6:
            continue
        series.append(centred)
    return series


def _pooled_lag1(series: Sequence[Sequence[float]]) -> Optional[float]:
    """Lag-1 autocorrelation pooled across the mode series.

    Each series is normalised to unit sum of squares BEFORE pooling, so the four
    modes contribute equally.  Pooling raw would let the common mode dominate: it
    carries the largest absolute scatter of the four, and the question being asked
    is about correlation, which is scale free.
    """
    numerator = 0.0
    denominator = 0.0
    for values in series:
        count = len(values)
        if count < AUTOCORRELATION_MIN_ROUNDS:
            continue
        total = sum(value * value for value in values)
        if total <= 0.0:
            # A mode that did not move at all says nothing about ordering.
            continue
        scale = math.sqrt(total)
        scaled = [value / scale for value in values]
        numerator += sum(
            scaled[index] * scaled[index - 1] for index in range(1, count)
        )
        denominator += sum(value * value for value in scaled)
    return (numerator / denominator) if denominator > 0.0 else None


def _serial_correlation(
    usable: Sequence[Tuple[int, Trial, ModeDecomposition, Dict[str, float]]],
    repeatability: float,
) -> Dict[str, Any]:
    """Test whether the rounds are independent, and price it if they are not.

    Every interval this module reports divides a variance by the number of rounds,
    which is only right if the rounds are independent measurements (GUM JCGM
    100:2008 sec. 4.2).  A machine that is still warming, or a fixture that is
    still settling, produces rounds that each keep a fraction of the previous
    round's error instead -- and then N rounds carry the information of fewer than
    N, so every interval is too narrow by a factor the fit cannot see.

    Why this needs its own statistic: the correlated component is common to the
    rounds, so the FIT ABSORBS IT.  What survives into the residuals is the
    innovation, which is SMALLER than the true noise, so chi-square and the
    reproducibility ratio both improve as the data get worse -- measured, on
    rho = 0.8 against clean data at the same marginal sigma, chi2/dof falls 1.65 ->
    0.86 and reproducibility/repeatability falls 0.45 -> 0.34.  Neither can be
    retuned into catching this, because the evidence is not in the residual sizes.
    It is in their ORDER, and lag-1 autocorrelation is what reads order.

    The correction is the textbook effective sample size for a correlated mean:

        N_eff = N (1 - rho) / (1 + rho)

    applied as a FLOOR on the standard error rather than a multiplier on it, at
    `sigma_mode sqrt(V / N)` with `V = (1 + rho)/(1 - rho)`.  A floor is used
    because the fit's own standard error is already inflated a posteriori by
    `variance_scale`; multiplying would apply the round-to-round penalty on top of
    a bar that has already absorbed part of the scatter, and double counting is the
    mistake `_consistency` documents at length.  The floor is what an honest
    a-priori calculation on these N rounds would give, and taking the larger of the
    two is the conservative reading of both.

    `sigma_mode` comes from the pooled WITHIN-round drift, not from the
    between-round spread.  Under serial correlation the between-round sample SD is
    attenuated -- it is taken about a mean that has itself absorbed the correlated
    part -- while the within-round drift is unaffected, because a round's two zero
    readings are close enough in time to share the same offset and cancel it.  That
    was measured before it was relied on: pooled repeatability comes out 4.31 um on
    correlated data against 4.79 um on clean data at the same marginal sigma, i.e.
    unchanged within noise, while the fitted values scatter 1.5x further.
    """
    count = len(usable)
    series = _round_mode_series(usable)
    statistic = _pooled_lag1(series)

    result: Dict[str, Any] = {
        "assessed": False,
        "lag1": statistic,
        "rho": 0.0,
        "variance_inflation": 1.0,
        "factor": 1.0,
        "effective_rounds": float(count),
        "independent": True,
        "gate": None,
        "floor": {name: 0.0 for name in PARAMETERS},
        "reading": (
            f"fewer than {AUTOCORRELATION_MIN_ROUNDS} rounds, so round-to-round "
            f"independence cannot be tested"
        ),
    }

    if count < AUTOCORRELATION_MIN_ROUNDS:
        # Too few rounds to form the statistic at all.  `assessed` stays false so
        # the verdict counts this as neither evidence for the answer nor against it.
        return result

    if statistic is None:
        # Enough rounds, but no mode moved by more than roundoff.  This IS an
        # answer, not a failure to measure one: with no round-to-round scatter the
        # interval is set by the instrument's resolution floor rather than by
        # dividing a spread by N, so serial correlation has nothing to understate.
        # Reporting it "not assessed" demoted exactly-fitting sets to provisional on
        # the strength of a check that had no complaint to make.
        result["assessed"] = True
        result["reading"] = (
            "every round reproduces the others to within the indicator's "
            "resolution, so there is no round-to-round scatter for correlation to "
            "understate"
        )
        return result

    # The null: lag-1 of independent values taken about their own ESTIMATED mean is
    # negative, not zero, because the deviations must sum to zero.  -1/(N-1) is the
    # textbook value and matches the measured mean of this pooled statistic to
    # within 0.01 over N = 5..30.  Its sampling SD was measured on the same
    # statistic rather than assumed: SD sqrt(N) rises from 0.386 at N=5 towards
    # 0.586, fitted (0.586 - 1.02/N), and pooling four series in place of the three
    # the fit uses narrows it by sqrt(3/4).
    null_mean = -1.0 / (count - 1)
    null_sd = max(0.586 - 1.02 / count, 0.05) / math.sqrt(count) * math.sqrt(0.75)
    gate = null_mean + AUTOCORRELATION_GATE_SD * null_sd
    result["assessed"] = True
    result["gate"] = gate

    if statistic <= gate:
        result["reading"] = (
            "the rounds show no sign of carrying each other's error, so each one "
            "counts as an independent measurement"
        )
        return result

    # De-bias the estimate.  The raw coefficient is heavily attenuated at these
    # sample sizes -- measured E[r1] at a true rho of 0.8 is only 0.01 at N=5 and
    # 0.24 at N=8 -- and the slope of E[r1] against rho was measured on pure AR(1)
    # sequences of this statistic: (N - 3.4)/(N - 0.4), which recovers rho = 0.8 as
    # 0.76-0.79 across N = 5..30 where the textbook Marriott-Pope correction
    # recovers only 0.53-0.75.
    slope = max((count - 3.4) / (count - 0.4), 0.05)
    rho = (statistic - null_mean) / slope
    # Plus headroom, because the gate has already rejected independence and what is
    # left is a nuisance parameter to cover rather than a number to report.
    rho += AUTOCORRELATION_BOUND_SD * null_sd / slope
    rho = max(0.0, min(rho, AUTOCORRELATION_RHO_CAP))

    if rho <= 0.0:
        result["reading"] = (
            "the rounds show no sign of carrying each other's error, so each one "
            "counts as an independent measurement"
        )
        return result

    inflation = (1.0 + rho) / (1.0 - rho)
    result["rho"] = rho
    result["variance_inflation"] = inflation
    result["factor"] = math.sqrt(inflation)
    result["effective_rounds"] = count / inflation
    # Priced on the loose gate, but only CALLED OUT on the strict one.  See
    # AUTOCORRELATION_VERDICT_SD: widening a bar on weak evidence is cheap, refusing
    # to certify the set on the same weak evidence is not, and conflating the two
    # cost 15 points of "trustworthy" on data that was genuinely independent.
    result["independent"] = statistic <= (
        null_mean + AUTOCORRELATION_VERDICT_SD * null_sd
    )
    result["floor"] = {
        name: max(repeatability, SIGMA_FLOOR)
        * MODE_NOISE_GAIN[MODES[name]]
        * math.sqrt(inflation / count)
        for name in PARAMETERS
    }
    if result["independent"]:
        result["reading"] = (
            f"the rounds may carry a little of each other's error (lag-1 "
            f"{statistic:+.2f}); not enough to call the set unstable, but the error "
            f"bars are widened to cover it"
        )
    else:
        result["reading"] = (
            f"consecutive rounds carry {rho * 100:.0f}% of each other's error, so "
            f"these {count} rounds hold about as much information as "
            f"{result['effective_rounds']:.1f} independent ones"
        )
    return result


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
