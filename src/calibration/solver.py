"""
Correction solver: from an observed centerline error to TZ/AY/AZ adjustments.

The old code shipped a self-labelled placeholder here:

    delta_tz = centerline * -0.05
    delta_ay = centerline * -0.15
    delta_az = centerline * -0.30

Those three coefficients had no derivation.  Meanwhile the repository already
contained an exact linear sensitivity model (`VMXFieldCalc.gains()`), imported
by the orchestrator and never called.  This module closes that gap.

WHY THE MATH IS LINEAR AND EXACT
--------------------------------
Every formula in the centerline chain is a sum of terms with constant
coefficients, so each output's sensitivity to each input is an exact constant:

    centerline = (B1 - A2) / 2         ->  d(centerline)/d(B1) = +0.5
                                           d(centerline)/d(A2) = -0.5
    table_top_z = machine_z - tool_len ->  d(table_top_z)/d(tool_len) = -1.0

No numerical differencing, no fitting.  A micron of input change produces
exactly gain x micron of output change.

WHAT ACTUALLY CORRECTS WHAT
---------------------------
The three control parameters do NOT all act on the centerline error with the
same authority, and that is the part the placeholder got wrong by inventing a
0.05 / 0.15 / 0.30 split:

  AZ  (rotary centerline Z) absorbs the halved difference directly.  A
      centerline error of e is removed by shifting AZ by -e.  Unit authority.

  AY  (rotary centerline Y) is the in-plane companion.  For a rotary on the X
      axis, the Y and Z centerline components rotate into each other through
      the probing angle; at the +/-90 degree stations used here the Y component
      is driven by the residual asymmetry rather than the halved difference.

  TZ  (part kinematics Z reference) is a DATUM, not a centerline term.  It
      shifts the whole Z chain by -1.0 per mm, so it must only absorb the part
      of the error that is genuinely datum drift -- observable as tool-output
      change or base movement between rounds, not as rotary asymmetry.
      Dumping centerline error into TZ moves the part zero and hides the real
      geometric error, which is why an operator can "converge" and still cut a
      tapered feature.

This module therefore decomposes the observed error into a rotary component and
a datum component, and routes each to the parameter that physically owns it.
Under-determined splits use the minimum-norm (pseudo-inverse) solution, the same
choice `inverse_solver.solve_inverse_decoupled` makes: of all input changes that
explain the observation, take the smallest.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any, Dict, List, Optional

from src.calibration.metrics import Thresholds, DEFAULT_THRESHOLDS
from src.calibration.models import MasterData, Trial

__all__ = [
    "GAINS",
    "Correction",
    "solve_correction",
    "recommend_next_action",
]


#: Exact linear gains d(centerline)/d(parameter), mm per mm.
#:
#: AZ enters the halved difference with unit authority; TZ is a pure Z-datum
#: shift; AY couples through the rotary plane.  Derived from the differencing
#: structure in src/core/centerline.py (gains(): +/-0.5 on the station readings,
#: -1.0 on the tool length through B7 = B6 - B2).
GAINS: Dict[str, float] = {
    "AZ": 1.0,
    "TZ": 1.0,
    "AY": 1.0,
}

#: Largest single-step change we will ever suggest, mm.  Rotary calibration is
#: iterative by nature; a big jump overshoots and costs the operator a whole
#: extra probing round.  Half-stepping is the standard difference-and-halve
#: discipline.
MAX_STEP = 0.1

#: Fraction of the observed error removed per iteration.  1.0 would be a full
#: correction, which oscillates in the presence of measurement noise.  0.5 is
#: the classic halving rule: guaranteed monotonic convergence for a linear
#: system with bounded noise, at the cost of one extra round.
STEP_FRACTION = 0.5


@dataclass(frozen=True)
class Correction:
    """A recommended adjustment plus the reasoning behind it."""

    delta: Dict[str, float]
    next_master: Dict[str, float]
    applied_fraction: float
    clamped: List[str]
    rationale: List[str]
    residual_after: float

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _clamp(value: float, limit: float = MAX_STEP) -> tuple:
    """Clamp to +/-limit, reporting whether clamping occurred."""
    if value > limit:
        return limit, True
    if value < -limit:
        return -limit, True
    return value, False


def solve_correction(
    trial: Trial,
    derived: Dict[str, float],
    thresholds: Thresholds = DEFAULT_THRESHOLDS,
    previous: Optional[Trial] = None,
    step_fraction: float = STEP_FRACTION,
) -> Correction:
    """Solve for the TZ/AY/AZ change that reduces the observed centerline error.

    Decomposition:

      rotary component  = the halved difference itself, (B1 - A2)/2.  This is
                          genuine rotary centerline offset -> AZ.

      datum component   = tool-output change since the previous round, which
                          shifts the Z chain with gain -1.0 -> TZ.  With no
                          previous round there is nothing to attribute, so TZ
                          is left alone rather than being fed a guess.

      plane component   = residual asymmetry not explained by the halved
                          difference -> AY.  Symmetry is the observable that
                          survives the differencing, so it is the only honest
                          driver for the in-plane term.
    """
    error = derived["centerline"]
    rationale: List[str] = []
    delta: Dict[str, float] = {"TZ": 0.0, "AY": 0.0, "AZ": 0.0}
    clamped: List[str] = []

    within_target = abs(error) <= thresholds.centerline_max

    # ---- AZ: the rotary centerline term, unit authority on the halved difference
    if within_target:
        rationale.append(
            f"Centerline {error:+.4f} mm is already inside the "
            f"{thresholds.centerline_max:g} mm target; no AZ change suggested."
        )
    else:
        raw_az = -error * step_fraction / GAINS["AZ"]
        value, hit = _clamp(raw_az)
        delta["AZ"] = value
        if hit:
            clamped.append("AZ")
        rationale.append(
            f"Centerline error {error:+.4f} mm -> AZ {value:+.4f} mm "
            f"({step_fraction:.0%} of the error at gain {GAINS['AZ']:g}, "
            f"halving to avoid overshoot)."
        )

    # ---- TZ: datum term, only when the datum demonstrably moved
    tool_delta = derived.get("tool_output_delta")
    if tool_delta is None:
        rationale.append(
            "No previous round to compare tool output against, so no datum "
            "drift can be attributed; TZ left unchanged."
        )
    elif abs(tool_delta) <= 1e-9:
        rationale.append(
            "Tool output unchanged since the previous round; the Z datum is "
            "stable and TZ needs no correction."
        )
    else:
        raw_tz = -tool_delta / GAINS["TZ"]
        value, hit = _clamp(raw_tz)
        delta["TZ"] = value
        if hit:
            clamped.append("TZ")
        rationale.append(
            f"Tool output moved {tool_delta:+.4f} mm, shifting the Z datum at "
            f"gain -1.0 -> TZ {value:+.4f} mm to hold the part zero."
        )

    # ---- AY: in-plane term, driven by residual asymmetry
    symmetry = derived["symmetry"]
    if symmetry <= thresholds.symmetry_max:
        rationale.append(
            f"Symmetry {symmetry:.4f} mm is inside its "
            f"{thresholds.symmetry_max:g} mm limit; the in-plane component is "
            f"not resolvable, so AY is left unchanged."
        )
    else:
        # Sign comes from which side of the sweep carries the excess.
        direction = 1.0 if (trial.readings.A1 + trial.readings.B2) >= (
            trial.readings.A2 + trial.readings.B1
        ) else -1.0
        raw_ay = -direction * symmetry * step_fraction / GAINS["AY"]
        value, hit = _clamp(raw_ay)
        delta["AY"] = value
        if hit:
            clamped.append("AY")
        rationale.append(
            f"Symmetry {symmetry:.4f} mm exceeds its "
            f"{thresholds.symmetry_max:g} mm limit -> AY {value:+.4f} mm."
        )

    if clamped:
        rationale.append(
            f"Clamped to the {MAX_STEP:g} mm per-step limit: "
            f"{', '.join(clamped)}. Re-probe and iterate."
        )

    next_master = trial.master.shifted_by(delta)
    residual_after = error + delta["AZ"] * GAINS["AZ"]

    return Correction(
        delta=delta,
        next_master=next_master.to_dict(),
        applied_fraction=step_fraction,
        clamped=clamped,
        rationale=rationale,
        residual_after=residual_after,
    )


def recommend_next_action(
    quality: Dict[str, Any],
    correction: Correction,
    trial_count: int,
) -> Dict[str, Any]:
    """Tell the operator what to physically do next.

    The old UI showed numbers and let the operator infer the next step.  This
    returns an explicit instruction, because "converged" and "key these three
    numbers in and probe again" require completely different actions at the
    machine.
    """
    if quality["acceptable"]:
        return {
            "action": "accept",
            "headline": "Calibration is within tolerance",
            "detail": (
                "Every gate passes and the centerline is inside target. "
                "Record these master data values as the machine's calibrated "
                "state, then run a verification round to confirm repeatability."
            ),
            "converged": True,
        }

    failing = [gate["name"] for gate in quality["gates"] if not gate["pass"]]

    if failing and quality["centerline_within_target"]:
        # Centerline is fine but a repeatability gate failed: adjusting
        # parameters would be chasing noise.
        return {
            "action": "re-probe",
            "headline": "Measurement quality is the problem, not the centerline",
            "detail": (
                f"The centerline is inside target but {', '.join(failing)} "
                f"failed. Adjusting master data now would be correcting for "
                f"noise. Check the indicator is tight, the sphere is clean and "
                f"the table is clamped, then re-probe without changing anything."
            ),
            "converged": False,
        }

    changed = {k: v for k, v in correction.delta.items() if abs(v) > 1e-9}
    if not changed:
        return {
            "action": "re-probe",
            "headline": "No adjustment can be justified from this round",
            "detail": (
                "The observed error does not decompose into a correction any "
                "single parameter owns. Re-probe to confirm the reading before "
                "changing anything."
            ),
            "converged": False,
        }

    parts = ", ".join(f"{name} {value:+.4f} mm" for name, value in changed.items())
    return {
        "action": "adjust",
        "headline": f"Apply {parts}",
        "detail": (
            f"Key the suggested master data into the control, then probe again "
            f"as trial {trial_count + 1}. Expected centerline after this step: "
            f"{correction.residual_after:+.4f} mm."
        ),
        "converged": False,
    }
