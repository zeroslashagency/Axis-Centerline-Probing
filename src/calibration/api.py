"""Re-export shim for backward compatibility.

`src.calibration.routes` is the canonical location (renamed to avoid
collision with `src.api.server`).  This module remains for one commit
so external imports keep working.

TODO: remove after next release -- update all imports to
`from src.calibration.routes import build_blueprint`.
"""

from src.calibration.routes import build_blueprint  # noqa: F401

__all__ = ["build_blueprint"]
