"""Reading loaded and reference master data off trials.

Depends on: constants.
"""

from __future__ import annotations

from typing import Dict, Optional, Sequence

from src.calibration.models import Trial

from src.calibration.est.constants import PARAMETERS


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
