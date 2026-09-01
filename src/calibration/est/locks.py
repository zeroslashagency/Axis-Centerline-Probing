"""Operator-declared constraints: locked axes and a locked tool offset.

Depends on: constants.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple

from src.calibration.est.constants import (
    PARAMETERS,
    TOOL_LOCK_TOLERANCE_MM,
)


# --------------------------------------------------------------------------- #
# Locks
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class AxisLocks:
    """Which axes are pinned, and to what.

    `None` means free.  A number means the axis is held at EXACTLY that value and
    eliminated from the fit -- not nudged towards it, not weighted against it.
    """

    TZ: Optional[float] = None
    AY: Optional[float] = None
    AZ: Optional[float] = None

    @property
    def locked_names(self) -> Tuple[str, ...]:
        return tuple(name for name in PARAMETERS if getattr(self, name) is not None)

    @property
    def free_names(self) -> Tuple[str, ...]:
        return tuple(name for name in PARAMETERS if getattr(self, name) is None)

    def value(self, name: str) -> Optional[float]:
        return getattr(self, name)

    def to_dict(self) -> Dict[str, Optional[float]]:
        return {name: getattr(self, name) for name in PARAMETERS}


@dataclass(frozen=True)
class ToolLock:
    """A declared nominal for the reference tool reading R.

    Not a fitted parameter: R is perfectly aliased with TZ inside a single test
    case, so the only honest thing to do is check consistency between cases and
    say which round moved.
    """

    nominal: Optional[float] = None
    tolerance: float = TOOL_LOCK_TOLERANCE_MM

    @property
    def enabled(self) -> bool:
        return self.nominal is not None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "enabled": self.enabled,
            "nominal": self.nominal,
            "tolerance": self.tolerance,
        }


NO_LOCKS = AxisLocks()
NO_TOOL_LOCK = ToolLock()
