"""The public entry point that drives every other module in this package.

Depends on: everything below it in the layering.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Sequence, Tuple

from src.calibration.models import ValidationError, Trial

from src.calibration.est.constants import (
    CONDITION_LIMIT,
    MAX_OUTLIER_FRACTION,
    MIN_CASES_FOR_OUTLIER_FLAG,
    MIN_TEST_CASES,
    MODES,
    MODE_NOISE_GAIN,
    NOMINAL_LEVER_ARM_MM,
    OUTLIER_FLAG_SIGMA,
    OUTLIER_FLOOR_MM,
    OUTLIER_GROSS_MM,
    PARAMETERS,
    POOLED_SIGMA_FRACTION,
    SIGMA_FLOOR,
)
from src.calibration.est.stats import (
    _robust_centre_and_scale,
    _t_critical,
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
    NO_LOCKS,
    NO_TOOL_LOCK,
    ToolLock,
)
from src.calibration.est.estimate import Estimate
from src.calibration.est.fit import _fit_modes
from src.calibration.est.uncertainty import (
    _consistency,
    _cross_validate,
    _duplicate_groups,
    _effective_dof,
    _prediction_interval,
    _serial_correlation,
    _variance_components,
)
from src.calibration.est.diagnostics import (
    _convention_leverage,
    _dual_fit_sign_gate,
    _loaded_bracket,
    _lock_diagnostics,
    _lock_f_test,
    _sign_consistency,
    _station_angle_diagnostics,
    _tool_diagnostics,
)
from src.calibration.est.charts import _chart_diagnostics
from src.calibration.est.verdict import _verdict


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

    # Rounds that carry each other's error are not N independent measurements, and
    # every standard error above was divided by N.  This tests the assumption and,
    # when it fails, raises the floor to what N rounds of correlated data can
    # honestly support.  On independent data it returns a floor of zero and changes
    # nothing at all -- see `_serial_correlation` for why that is by construction
    # and not by luck.
    serial = _serial_correlation(usable, repeatability)
    correlated_axes: List[str] = []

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
        # A locked axis is held exactly and carries no uncertainty of its own, so
        # there is nothing to widen: the disagreement with the data is reported by
        # the lock diagnostics instead.
        if name not in locked_values and err < serial["floor"][name]:
            err = serial["floor"][name]
            correlated_axes.append(name)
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

    # ---- systematic-bias exposure ----------------------------------------- #
    # These two are the only checks that can see a REPEATABLE error.  Every other
    # diagnostic in this function is built on scatter, and a systematic bias
    # produces none: see LOADED_BRACKET_SIGMA for the 2,990-case measurement and
    # the block-diagonal algebra that makes residual-based detection impossible.
    bracket = _loaded_bracket(
        usable, master, locked_values, repeatability, notes
    )
    station_angles = _station_angle_diagnostics(usable, NOMINAL_LEVER_ARM_MM, notes)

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
    if correlated_axes and serial["independent"]:
        notes.append(
            f"The rounds show a hint of carrying each other's error (lag-1 "
            f"correlation {serial['lag1']:+.2f}). It is not strong enough to call "
            f"the set unstable, but the error bars above have been widened to cover "
            f"it rather than assuming it away."
        )
    if not serial["independent"]:
        notes.append(
            f"The rounds are not independent of each other: consecutive rounds "
            f"carry {serial['rho'] * 100:.0f}% of each other's error, so these "
            f"{len(usable)} rounds hold about as much information as "
            f"{serial['effective_rounds']:.1f} independent ones. Every error bar "
            f"above has been widened to match. This is what a machine that is "
            f"still warming up, or a fixture that is still settling, looks like -- "
            f"let it stabilise and re-probe rather than averaging more rounds, "
            f"because more correlated rounds do not buy what they appear to."
        )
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
                serial,
                bracket,
                station_angles,
            ),
            "signs": sign_check,
            "loaded_bracket": bracket,
            "station_angles": station_angles,
            "consistency": consistency,
            "variance_components": components,
            "serial_correlation": serial,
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
            "correlation_floor": {
                "floored": bool(correlated_axes),
                "axes": correlated_axes,
                "rho": serial["rho"],
                "effective_rounds": serial["effective_rounds"],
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
