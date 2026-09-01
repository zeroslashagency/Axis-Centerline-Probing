"""The orthogonal reading decomposition and the pooled noise estimate.

Turns four indicator readings into the common / symmetry / differential / drift
modes that the fit actually observes.

Depends on: constants.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, asdict
from typing import Dict, Sequence

from src.calibration.est.constants import SIGMA_FLOOR


# --------------------------------------------------------------------------- #
# Mode decomposition
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class ModeDecomposition:
    """The four orthogonal modes of one reading vector."""

    common: float
    differential: float
    symmetry: float
    drift: float
    sigma: float

    def to_dict(self) -> Dict[str, float]:
        return asdict(self)


def pooled_sigma(drifts: Sequence[float]) -> float:
    """Pooled within-round scatter, mm, from every round's drift at once.

        s_pooled = sqrt( sum(drift_i^2) / (2N) )

    Each drift is a difference of two draws of the same noise process, so it
    carries 2 sigma^2; summing over N rounds and dividing by 2N gives a variance
    estimate with N degrees of freedom instead of the single degree of freedom one
    round can offer (GUM sec. 4.2; ISO 5725-2 sec. 6.4).

    This is the number the per-round sigmas are floored against, and it is also
    the honest figure to report as "repeatability" for the whole set.

    Floored at SIGMA_FLOOR, and not only for an empty list.  Zero drift is not
    evidence of zero noise: it means every round's zero station was keyed to the
    same number, which happens on a good setup and on any reading recorded to
    three decimals -- the repeat agreed to better than the indicator can read.
    Returning a literal 0.0 propagated into the round-to-round gates as "no
    repeatability data", and both of them then stood down on sets whose rounds
    disagreed by hundreds of microns.
    """
    values = [float(d) for d in drifts]
    if not values:
        return SIGMA_FLOOR
    return max(
        math.sqrt(sum(d * d for d in values) / (2.0 * len(values))), SIGMA_FLOOR
    )


def decompose_readings(
    a1: float,
    a2: float,
    b1: float,
    b2: float,
    sigma_floor: float = SIGMA_FLOOR,
) -> ModeDecomposition:
    """Project (A1, A2, B1, B2) onto the orthogonal physical mode basis.

    `sigma_floor` is the smallest sigma this round may claim.  The default is the
    indicator resolution, which is right when one round is all there is; the
    estimator passes the pooled floor instead, so a round that happened to repeat
    exactly cannot claim near-perfect precision on the strength of one number.
    """
    common = (a1 + a2 + b1 + b2) / 4.0
    differential = (b1 - a2) / 2.0
    symmetry = ((a1 + b2) - (a2 + b1)) / 4.0
    drift = b2 - a1

    # A1 and B2 are the same station.  Their difference is 2 draws of the same
    # noise process, so sigma = |difference| / sqrt(2).
    sigma = max(abs(drift) / math.sqrt(2.0), sigma_floor, SIGMA_FLOOR)

    return ModeDecomposition(
        common=common,
        differential=differential,
        symmetry=symmetry,
        drift=drift,
        sigma=sigma,
    )
