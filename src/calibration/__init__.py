"""
Rotary centerline calibration domain package.

One trial is one probing round, and a round is described by:

    machine base   x, y, z      the datum it was measured from
    master data    TZ, AY, AZ   the control parameters in force
    readings       tool_output, A1, A2, B1, B2

Five operator-entered readings per test case, an unbounded number of test cases
per run.

Module layout, dependencies pointing one way only:

    models           validation and data shapes
    metrics          derived values and quality gates   (single source of truth)
    solver           TZ/AY/AZ corrections from exact linear gains
    rotation_center  centre of rotation from probed poses -- the absolute
                     cross-check, independent of loaded master data
    store            run persistence
    service          the workflow
    api              Flask blueprint, HTTP only
"""

from src.calibration.metrics import DEFAULT_THRESHOLDS, Thresholds, derive, evaluate
from src.calibration.models import (
    CalibrationRun,
    MachineBase,
    MasterData,
    Readings,
    Trial,
    TrialRecord,
    ValidationError,
)
from src.calibration.rotation_center import (
    CenterResult,
    Pose,
    fit_circle_center,
    recover_angle_from_references,
    solve_two_pose,
)
from src.calibration.service import CalibrationService
from src.calibration.solver import solve_correction
from src.calibration.store import RunStore

__all__ = [
    "CalibrationRun",
    "CalibrationService",
    "CenterResult",
    "DEFAULT_THRESHOLDS",
    "MachineBase",
    "MasterData",
    "Pose",
    "Readings",
    "RunStore",
    "Thresholds",
    "Trial",
    "TrialRecord",
    "ValidationError",
    "derive",
    "evaluate",
    "fit_circle_center",
    "recover_angle_from_references",
    "solve_correction",
    "solve_two_pose",
]
