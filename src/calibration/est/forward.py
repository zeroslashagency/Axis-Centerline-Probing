"""The forward model: predicted readings for candidate master data.

Depends on: constants, modes, trials.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence

from src.calibration.models import Trial

from src.calibration.est.constants import SIGMA_FLOOR
from src.calibration.est.modes import pooled_sigma
from src.calibration.est.trials import _loaded_master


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
