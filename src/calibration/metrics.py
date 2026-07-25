"""
Calibration metrics: the single source of truth.

Before this module the same four formulas and three thresholds were written out
in five separate places (both orchestrators, vmx_integration, the phase models,
the historical JSON, plus JS copies in the browser).  Changing a threshold in
one place made the others quietly lie.  Everything now derives from the
constants and functions here.

Formulas, all in millimetres:

    centerline     = (B1 - A2) / 2      halved difference of the opposite
                                        rotary stations -- the offset the
                                        machine has to take out
    variance       = max(readings) - min(readings)
    rotation_match = |A2 - B1|          the two 90-degree stations should mirror
    symmetry       = |(A1 + B2)/2 - (A2 + B1)/2|
    drift          = |B2 - A1|          same station, start vs end: pure
                                        repeatability, catches a moved
                                        indicator or thermal growth
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any, Dict, List, Optional

from src.calibration.models import MachineBase, Readings, Trial

__all__ = [
    "Thresholds",
    "DEFAULT_THRESHOLDS",
    "centerline_of",
    "derive",
    "assess",
    "evaluate",
    "compare_bases",
]


@dataclass(frozen=True)
class Thresholds:
    """Acceptance limits in mm.

    Defaults match the criteria recorded in the original Hurco spreadsheet
    (variance 0.05, rotation match 0.02, symmetry 0.05).  `drift_max` is added
    here because B2 exists precisely to be compared against A1, and nothing in
    the old code ever used it.  `centerline_max` (10 um) is the convergence
    target for the centerline itself.

    Every limit is overridable per run -- a roughing fixture and a precision
    5-axis job do not share a tolerance.
    """

    variance_max: float = 0.05
    rotation_match_max: float = 0.02
    symmetry_max: float = 0.05
    drift_max: float = 0.02
    centerline_max: float = 0.01

    #: Gates that decide the excellent/good/fair/poor grade, in report order.
    GATE_FIELDS = (
        ("variance", "variance_max"),
        ("rotation_match", "rotation_match_max"),
        ("symmetry", "symmetry_max"),
        ("drift", "drift_max"),
    )

    @classmethod
    def from_payload(cls, payload: Any) -> "Thresholds":
        """Build from a partial dict; unknown keys ignored, bad values fall back."""
        if not isinstance(payload, dict):
            return cls()

        values: Dict[str, float] = {}
        for name in ("variance_max", "rotation_match_max", "symmetry_max",
                     "drift_max", "centerline_max"):
            raw = payload.get(name)
            if raw in (None, ""):
                continue
            try:
                candidate = float(raw)
            except (TypeError, ValueError):
                continue
            if candidate > 0:
                values[name] = candidate
        return cls(**values)

    def to_dict(self) -> Dict[str, float]:
        return asdict(self)


DEFAULT_THRESHOLDS = Thresholds()


def centerline_of(readings: Readings) -> float:
    """The halved difference: (B1 - A2) / 2."""
    return (readings.B1 - readings.A2) / 2.0


def derive(readings: Readings) -> Dict[str, float]:
    """Compute every derived quantity from one set of readings."""
    values: List[float] = readings.indicator_values()
    return {
        "centerline": centerline_of(readings),
        "variance": max(values) - min(values),
        "rotation_match": abs(readings.A2 - readings.B1),
        "symmetry": abs(
            (readings.A1 + readings.B2) / 2.0 - (readings.A2 + readings.B1) / 2.0
        ),
        "drift": abs(readings.B2 - readings.A1),
        "mean_reading": sum(values) / len(values),
        "tool_output": readings.tool_output,
        "angles": dict(readings.angles),
        "angle_deviations": readings.angle_deviations(),
    }


def assess(
    derived: Dict[str, float],
    thresholds: Thresholds = DEFAULT_THRESHOLDS,
) -> Dict[str, Any]:
    """Grade derived values against thresholds.

    Returns the per-gate detail as well as the verdict, so the UI can show
    *which* gate failed rather than just a colour.  Every gate that contributes
    to the grade is reported -- the old UI hid the symmetry gate while still
    letting it change the verdict.
    """
    gates = []
    passed = 0
    for metric_name, limit_name in Thresholds.GATE_FIELDS:
        value = derived[metric_name]
        limit = getattr(thresholds, limit_name)
        ok = value <= limit
        passed += int(ok)
        gates.append(
            {
                "name": metric_name,
                "value": value,
                "limit": limit,
                "pass": ok,
                "margin": limit - value,
            }
        )

    grade = ("poor", "fair", "fair", "good", "excellent")[passed]

    centerline_abs = abs(derived["centerline"])
    return {
        "gates": gates,
        "gates_passed": passed,
        "gates_total": len(gates),
        "grade": grade,
        "centerline_within_target": centerline_abs <= thresholds.centerline_max,
        "centerline_abs": centerline_abs,
        "acceptable": passed == len(gates) and centerline_abs <= thresholds.centerline_max,
        "thresholds": thresholds.to_dict(),
    }


def evaluate(
    trial: Trial,
    thresholds: Thresholds = DEFAULT_THRESHOLDS,
    previous: Optional[Trial] = None,
) -> Dict[str, Any]:
    """Full evaluation of a trial: derived values, grade, and cross-trial notes.

    `previous` enables the checks that only make sense between rounds: a moved
    machine base or a changed tool output means the two rounds are not directly
    comparable, and the operator needs to be told rather than left to wonder why
    the numbers jumped.
    """
    derived = derive(trial.readings)
    quality = assess(derived, thresholds)
    notes: List[str] = []

    if previous is not None:
        base_shift = trial.machine.distance_to(previous.machine)
        derived["base_shift"] = base_shift
        if base_shift > 0.0:
            notes.append(
                f"Machine base moved {base_shift:.4f} mm since the previous trial "
                f"-- readings are measured from a different datum."
            )

        tool_delta = trial.readings.tool_output - previous.readings.tool_output
        derived["tool_output_delta"] = tool_delta
        if abs(tool_delta) > 1e-9:
            notes.append(
                f"Tool output changed {tool_delta:+.4f} mm since the previous "
                f"trial -- the Z datum chain shifted with it."
            )

    # A station probed at the wrong angle invalidates the halved difference, so
    # this is reported before any conclusion is drawn from the numbers.
    off_nominal = trial.readings.off_nominal_stations()
    if off_nominal:
        detail = ", ".join(
            f"{station} off by {deviation:+.2f} deg" for station, deviation in off_nominal.items()
        )
        notes.append(
            f"Rotary angle not at nominal for {detail}. The halved difference "
            f"assumes the two 90 degree stations are exactly opposite and the "
            f"zero stations are exactly at zero; re-probe at the correct angles."
        )

    if not quality["centerline_within_target"]:
        notes.append(
            f"Centerline {derived['centerline']:+.4f} mm is outside the "
            f"{thresholds.centerline_max:g} mm target."
        )

    for gate in quality["gates"]:
        if not gate["pass"]:
            notes.append(
                f"{gate['name'].replace('_', ' ').capitalize()} "
                f"{gate['value']:.4f} mm exceeds the {gate['limit']:g} mm limit."
            )

    return {"derived": derived, "quality": quality, "notes": notes}


def compare_bases(bases: List[MachineBase]) -> Dict[str, float]:
    """Spread of machine bases across a run, per axis and overall.

    A large spread means the run mixes rounds taken from different datums, which
    invalidates any attempt to compare their centerlines directly.
    """
    if not bases:
        return {"x_spread": 0.0, "y_spread": 0.0, "z_spread": 0.0, "max_spread": 0.0}

    spreads = {}
    for axis in ("x", "y", "z"):
        values = [getattr(base, axis) for base in bases]
        spreads[f"{axis}_spread"] = max(values) - min(values)
    spreads["max_spread"] = max(spreads.values())
    return spreads
