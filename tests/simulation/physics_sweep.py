"""
Large randomised sweep of the estimator against INDEPENDENT physics.

WHAT MAKES THIS DIFFERENT FROM run_study.py
-------------------------------------------
`run_study.py` drives `harness.py`, which builds its synthetic readings by
calling the estimator's own `predict_readings`.  Grader and subject share a
model, so the study can only ever confirm the estimator is self-consistent.  Two
things it structurally cannot see: the sign convention (the forward model depends
only on differences, so negating everything changes nothing) and the station
geometry (exact +/-90 is baked into a fixed algebra, never a number).

This sweep drives `machine.py` instead, which derives readings from rigid-body
kinematics and never imports the estimator.  Agreement here is evidence; the
same agreement in run_study.py was tautology.

WHAT IS RANDOMISED
------------------
Every case draws its own machine, setup and error budget, so the sweep explores a
space rather than repeating one point with fresh noise:

    truth                  the actual centreline and datum, including sign
    number of rounds        5..20, the range an operator really takes
    loaded-value spread     per axis and INDEPENDENT, unlike the harness's
                            collinear 0.5/-0.3 multipliers which hide any
                            mis-attribution between axes
    lever arm               25..200 mm; angular error scales with it
    sensitive direction     the dial's axis; the harness implicitly assumes one
    error budget            drawn from a named profile (see PROFILES)

WHAT IS SCORED
--------------
Per case: the signed error in each parameter against the truth the physics used,
whether the reported 95% interval covered it, the verdict grade, and the reported
chi squared.  Aggregated per profile that gives accuracy, calibration (does a 95%
interval actually cover 95% of the time) and, most importantly, HONESTY: how
often the tool said `trustworthy` while being wrong by more than a stated
tolerance.  That last number is the one that matters on a shop floor -- a wrong
answer labelled untrustworthy costs an hour, a wrong answer labelled trustworthy
scraps a part.

Stdlib only.  Run with:
    PYTHONPATH=. python3.12 tests/simulation/physics_sweep.py --cases 10000
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import sys
from typing import Any, Dict, List, Optional, Tuple

from src.calibration.estimator import PARAMETERS, estimate_master_data
from src.calibration.models import ValidationError
from tests.simulation.harness import build_trials
from tests.simulation.machine import (
    MachineErrors,
    MachineTruth,
    ProbeSetup,
    simulate_session,
)

#: A "wrong answer" for honesty accounting.  25 microns is 2.5x the 10 micron
#: convergence target in metrics.Thresholds.centerline_max, so it is
#: unambiguously out of tolerance rather than a borderline case.
WRONG_ANSWER_MM = 0.025


def draw_truth(rng: random.Random) -> MachineTruth:
    """A random machine, with a random SIGN.

    The sign is drawn deliberately.  Vendor documentation (Hurco's own trunnion
    procedure) shows these as negative machine coordinates, the 2014 shop sheet
    logs unsigned magnitudes, and the estimator claims to be sign-agnostic.  This
    is where that claim gets tested against physics instead of against an
    assumption.
    """
    sign = rng.choice((-1.0, 1.0))
    return MachineTruth(
        centreline_y=sign * rng.uniform(50.0, 400.0),
        centreline_z=sign * rng.uniform(50.0, 500.0),
        datum_z=sign * rng.uniform(100.0, 700.0),
    )


def draw_loaded_sequence(
    rng: random.Random,
    truth: MachineTruth,
    n_rounds: int,
    spread_mm: Dict[str, float],
) -> List[Dict[str, float]]:
    """Loaded master data per round, varied INDEPENDENTLY per axis.

    The existing harness moves all three axes off one scalar (`offset`,
    `0.5*offset`, `-0.3*offset`), which is perfectly collinear.  Collinear
    excitation cannot distinguish a correct mode->parameter mapping from one that
    swaps two axes, because both produce the same fitted values.  Drawing each
    axis independently removes that hiding place.
    """
    master = truth.as_master()
    out: List[Dict[str, float]] = []
    for _ in range(n_rounds):
        out.append({
            name: master[name] + rng.uniform(-spread_mm[name], spread_mm[name])
            for name in ("TZ", "AY", "AZ")
        })
    return out


#: Named error budgets.  Each is a plausible shop condition with a mechanism, not
#: an arbitrary knob setting, and each is meant to be attributable in the report.
PROFILES: Dict[str, Dict[str, Any]] = {
    # The control: good machine, careful operator, nothing but dial noise.
    "IDEAL": {},

    # A well-behaved shop: small noise, a touch of angular scatter.
    "GOOD_SHOP": {"angle_jitter_deg": 0.005},

    # The rotary does not stop exactly on station. Systematic, and it scales with
    # the lever arm, so it is invisible on a short arm and dominant on a long one.
    "ANGLE_ERROR": {"angle_error_deg": (0.0, -0.05, 0.05, 0.0)},
    "ANGLE_ERROR_BAD": {"angle_error_deg": (0.0, -0.2, 0.2, 0.0)},

    # The dominant behaviour of the only real dataset: ~85 micron/round of Z
    # growth, common to all four stations, tracking the tool value at r = 0.99.
    "THERMAL": {"thermal_per_round_mm": 0.085},
    "THERMAL_MILD": {"thermal_per_round_mm": 0.010},

    # Reversal lost motion. Enters the differential (-90 -> +90 is a reversal)
    # but NOT the drift mode (a repeat of the same station is not), which is
    # exactly the combination that defeats a drift-based sigma estimate.
    "BACKLASH": {"backlash_mm": 0.015},

    # The dial reads differently depending on approach direction.
    "HYSTERESIS": {"hysteresis_fraction": 0.05},

    # Bearing error motion: the axis wanders on a small orbit as it turns.
    "RADIAL_MOTION": {"radial_once_mm": 0.003, "radial_twice_mm": 0.001},

    # The feature is not concentric. Once-per-rev, and the +/-90 differencing is
    # specifically designed to cancel it -- so this profile is a self-test.
    "ECCENTRIC": {"eccentricity_mm": 0.050, "eccentricity_phase_deg": 30.0},

    # A wrong tool length. Perfectly aliased with the Z datum, which is why the
    # estimator refuses to fit it and only reports the correlation.
    "TOOL_ERROR": {"tool_length_error_mm": 0.030},

    # Correlated noise between rounds. No mean shift, just memory -- which
    # breaks the independence that pooled repeatability relies on.
    "CORRELATED": {"noise_rho": 0.8},

    # Everything at once, at plausible magnitudes. The realistic worst case.
    "COMBINED": {
        "angle_jitter_deg": 0.01,
        "angle_error_deg": (0.0, -0.03, 0.03, 0.0),
        "thermal_per_round_mm": 0.020,
        "backlash_mm": 0.008,
        "radial_once_mm": 0.002,
        "noise_rho": 0.4,
    },
}


def draw_case(rng: random.Random, profile: str) -> Dict[str, Any]:
    """One randomised case: machine, setup, error budget, loaded sequence."""
    truth = draw_truth(rng)
    n_rounds = rng.choice((5, 6, 8, 10, 12, 16, 20))
    noise = rng.choice((0.001, 0.002, 0.005, 0.010, 0.015, 0.030))

    # Independent per-axis spread. The low end is deliberately below the
    # convention-leverage threshold so the sweep includes sets the estimator
    # should REFUSE to certify, not only ones it can handle.
    spread = {name: rng.choice((0.005, 0.015, 0.050, 0.100))
              for name in ("TZ", "AY", "AZ")}

    probe = ProbeSetup(
        lever_arm_mm=rng.choice((25.0, 50.0, 100.0, 150.0, 200.0)),
        phase_deg=rng.uniform(0.0, 360.0),
        # Radial, which is the setup the estimator's mode basis actually inverts
        # and the one the vendor procedures describe (Haas builds the Z centre
        # from the Y readings at +/-90).  A few degrees of slop is included
        # because a real dial is set by hand and never lands on exactly zero --
        # that slop is a genuine error source and belongs in the sweep.  A fully
        # Z-sensitive dial is a DIFFERENT procedure, is not modelled by the
        # estimator, and is studied separately rather than mixed in here, where
        # it would swamp every profile with one known limitation.
        sensitive_deg=rng.choice((0.0, 0.0, 0.0, 0.0, 1.0, -1.0, 2.0)),
        out_of_plane_mm=rng.uniform(0.0, 50.0),
    )

    settings = dict(PROFILES[profile])
    settings.setdefault("noise_mm", noise)
    errors = MachineErrors(**settings)

    return {
        "profile": profile,
        "truth": truth,
        "loaded": draw_loaded_sequence(rng, truth, n_rounds, spread),
        "probe": probe,
        "errors": errors,
        "n_rounds": n_rounds,
        "noise_mm": errors.noise_mm,
        "spread": spread,
        "lever_arm_mm": probe.lever_arm_mm,
        "sensitive_deg": probe.sensitive_deg,
        "sign": 1.0 if truth.datum_z > 0 else -1.0,
    }


def run_case(case: Dict[str, Any], seed: int) -> Optional[Dict[str, Any]]:
    """Simulate, estimate, and score one case.  None if the estimator refused."""
    rows = simulate_session(
        case["truth"], case["loaded"],
        probe=case["probe"], errors=case["errors"], seed=seed,
    )
    try:
        estimate = estimate_master_data(build_trials(rows)).to_dict()
    except ValidationError:
        return None

    master = case["truth"].as_master()
    verdict = estimate["validation"]["verdict"]

    errors_mm: Dict[str, float] = {}
    covered: Dict[str, bool] = {}
    for name in PARAMETERS:
        fitted = estimate["master"][name]
        errors_mm[name] = fitted - master[name]
        low, high = estimate["interval95"][name]
        covered[name] = bool(low <= master[name] <= high)

    worst = max(abs(v) for v in errors_mm.values())
    grade = verdict.get("grade", "?")

    chi2: Optional[float] = None
    for check in verdict.get("checks", []):
        if str(check.get("name", "")).startswith("Scatter"):
            text = str(check.get("statistic", ""))
            if "=" in text:
                try:
                    chi2 = float(text.split("=")[-1])
                except ValueError:
                    chi2 = None
    return {
        "profile": case["profile"],
        "n_rounds": case["n_rounds"],
        "noise_mm": case["noise_mm"],
        "lever_arm_mm": case["lever_arm_mm"],
        "sensitive_deg": case["sensitive_deg"],
        "sign": case["sign"],
        "errors_mm": errors_mm,
        "covered": covered,
        "worst_mm": worst,
        "grade": grade,
        "chi2": chi2,
        # THE headline safety metric: certified AND wrong.
        "dishonest": grade == "trustworthy" and worst > WRONG_ANSWER_MM,
        "wrong": worst > WRONG_ANSWER_MM,
    }


def summarise(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Aggregate per profile, then overall."""
    by_profile: Dict[str, List[Dict[str, Any]]] = {}
    for row in results:
        by_profile.setdefault(row["profile"], []).append(row)

    summary: Dict[str, Any] = {"profiles": {}, "overall": {}}
    for profile, rows in sorted(by_profile.items()):
        n = len(rows)
        trustworthy = [r for r in rows if r["grade"] == "trustworthy"]
        summary["profiles"][profile] = {
            "cases": n,
            "median_worst_um": 1000.0 * _median([r["worst_mm"] for r in rows]),
            "p95_worst_um": 1000.0 * _percentile([r["worst_mm"] for r in rows], 95),
            "coverage_pct": 100.0 * _mean(
                [1.0 if all(r["covered"].values()) else 0.0 for r in rows]),
            "trustworthy_pct": 100.0 * len(trustworthy) / n,
            "wrong_pct": 100.0 * _mean([1.0 if r["wrong"] else 0.0 for r in rows]),
            "dishonest_pct": 100.0 * _mean(
                [1.0 if r["dishonest"] else 0.0 for r in rows]),
            "dishonest_count": sum(1 for r in rows if r["dishonest"]),
            "per_axis_bias_um": {
                name: 1000.0 * _mean([r["errors_mm"][name] for r in rows])
                for name in PARAMETERS
            },
        }

    n = len(results)
    summary["overall"] = {
        "cases": n,
        "coverage_pct": 100.0 * _mean(
            [1.0 if all(r["covered"].values()) else 0.0 for r in results]),
        "trustworthy_pct": 100.0 * _mean(
            [1.0 if r["grade"] == "trustworthy" else 0.0 for r in results]),
        "dishonest_pct": 100.0 * _mean(
            [1.0 if r["dishonest"] else 0.0 for r in results]),
        "dishonest_count": sum(1 for r in results if r["dishonest"]),
    }
    return summary


def _mean(values: List[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def _median(values: List[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2.0


def _percentile(values: List[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(int(round(pct / 100.0 * (len(ordered) - 1))), len(ordered) - 1)
    return ordered[index]


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Sweep the estimator against independent physics.")
    parser.add_argument("--cases", type=int, default=10000,
                        help="Total cases across all profiles")
    parser.add_argument("--seed", type=int, default=20260901)
    parser.add_argument("--profiles", default="",
                        help="Comma-separated subset of profiles")
    parser.add_argument("--output", default="")
    args = parser.parse_args()

    names = ([p.strip() for p in args.profiles.split(",") if p.strip()]
             or list(PROFILES))
    for name in names:
        if name not in PROFILES:
            print(f"unknown profile: {name}", file=sys.stderr)
            return 2

    per_profile = max(args.cases // len(names), 1)
    rng = random.Random(args.seed)
    results: List[Dict[str, Any]] = []
    refused = 0

    print(f"{len(names)} profiles x {per_profile} cases = "
          f"{len(names) * per_profile} total")
    for name in names:
        for index in range(per_profile):
            case = draw_case(rng, name)
            scored = run_case(case, seed=rng.randrange(1 << 30))
            if scored is None:
                refused += 1
                continue
            results.append(scored)
        done = PROFILES and name
        print(f"  {done:<16} done ({len(results)} scored, {refused} refused)",
              flush=True)

    summary = summarise(results)
    summary["refused"] = refused

    print()
    header = (f"{'profile':<16}{'cases':>6}{'med um':>8}{'p95 um':>9}"
              f"{'cover%':>8}{'trust%':>8}{'wrong%':>8}{'DISHON%':>9}")
    print(header)
    print("-" * len(header))
    for profile, stats in summary["profiles"].items():
        print(f"{profile:<16}{stats['cases']:>6}"
              f"{stats['median_worst_um']:>8.1f}{stats['p95_worst_um']:>9.1f}"
              f"{stats['coverage_pct']:>8.1f}{stats['trustworthy_pct']:>8.1f}"
              f"{stats['wrong_pct']:>8.1f}{stats['dishonest_pct']:>9.2f}")
    overall = summary["overall"]
    print("-" * len(header))
    print(f"{'OVERALL':<16}{overall['cases']:>6}{'':>8}{'':>9}"
          f"{overall['coverage_pct']:>8.1f}{overall['trustworthy_pct']:>8.1f}"
          f"{'':>8}{overall['dishonest_pct']:>9.2f}")
    print()
    print(f"DISHONEST = graded trustworthy while wrong by more than "
          f"{WRONG_ANSWER_MM * 1000:.0f} um. This is the number that matters: "
          f"{overall['dishonest_count']} of {overall['cases']}.")
    print(f"refused (estimator declined to fit): {refused}")

    if args.output:
        os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
        with open(args.output, "w", encoding="utf-8") as handle:
            json.dump(summary, handle, indent=2)
        print(f"summary written to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
