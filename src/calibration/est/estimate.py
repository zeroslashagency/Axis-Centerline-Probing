"""The estimator's result payload.

Depends on: constants.
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional

from src.calibration.est.constants import PARAMETERS


# --------------------------------------------------------------------------- #
# The estimate
# --------------------------------------------------------------------------- #
@dataclass
class Estimate:
    """Estimated master data plus everything needed to judge whether to trust it."""

    master: Dict[str, float]
    delta: Dict[str, float]
    standard_error: Dict[str, float]
    interval95: Dict[str, List[float]]
    observable: Dict[str, bool]
    test_cases_used: int
    observations: int
    degrees_of_freedom: int
    rmse: float
    max_abs_residual: float
    condition_number: float
    irls_iterations: int
    converged: bool
    per_case: List[Dict[str, Any]] = field(default_factory=list)
    outliers: List[int] = field(default_factory=list)
    #: True when most rows disagree with each other, so no single row can be
    #: blamed.  Distinct from "outliers is empty", which means the data is clean.
    inconsistent: bool = False
    notes: List[str] = field(default_factory=list)
    method: str = "weighted robust least squares (Huber IRLS) on orthogonal reading modes"
    #: Which axes were held, and to what.  Empty dict values mean nothing was locked.
    locks: Dict[str, Optional[float]] = field(default_factory=dict)
    locked: List[str] = field(default_factory=list)
    free: List[str] = field(default_factory=lambda: list(PARAMETERS))
    #: Per locked axis: the unconstrained estimate, its SE, and the t statistic
    #: of the disagreement, so a wrong lock is visible instead of absorbed.
    lock_diagnostics: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    #: F test on all locks at once, or None when nothing is locked.
    lock_f_test: Optional[Dict[str, Any]] = None
    tool_lock: Dict[str, Any] = field(default_factory=dict)
    tool_diagnostics: Dict[str, Any] = field(default_factory=dict)
    #: Everything the charts need, precomputed server-side so the browser draws
    #: rather than derives.
    diagnostics: Dict[str, Any] = field(default_factory=dict)
    #: Whether this answer can be trusted, and on what evidence.  Reduced
    #: chi-square, Birge ratio, variance components, cross-validation, prediction
    #: intervals, and a plain-language verdict.  This is the section that answers
    #: "how do I know this number is right".
    validation: Dict[str, Any] = field(default_factory=dict)
    #: Standard error inflated by the Birge ratio when the rounds disagree with
    #: each other.  Equal to `standard_error` when the set is consistent.  This is
    #: the figure to make a decision on.
    standard_error_external: Dict[str, float] = field(default_factory=dict)
    interval95_external: Dict[str, List[float]] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
