"""Chart payloads for the UI: residuals, QQ plot, leverage.

Depends on: constants, stats, modes.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple

from src.calibration.models import Trial

from src.calibration.est.constants import PARAMETERS
from src.calibration.est.stats import (
    _blom_positions,
    _robust_centre_and_scale,
    normal_quantile,
)
from src.calibration.est.modes import ModeDecomposition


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
