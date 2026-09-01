"""
Data model for rotary centerline calibration trials.

ONE trial == one physical probing round on the machine.  A round is only
interpretable if you record three groups of numbers together:

  1. MACHINE BASE      x, y, z  -- the DRO position the round was taken from.
                       This is the datum the readings are relative to.  It moves
                       during calibration (that is the whole point of adjusting
                       the part-kinematics Z reference), so it cannot be a
                       session-level constant recorded once.  A reading of
                       "0.013" means nothing unless you know which base it was
                       measured from.

  2. TOOL OUTPUT       the tool-setter / indicator length reading for the round.
                       The Z datum chain in both original spreadsheets subtracts
                       tool length from machine Z:
                         table_top_z = machine_z - tool_length
                       (VMX field sheet B7 = B6 - B2;
                        BC sheet C105 = C104 - C73 - C75)
                       Swap the indicator or re-zero the tool and every Z number
                       in the round shifts.  Per-trial field, not a constant.

  3. FOUR INDICATOR READINGS  A1, A2, B1, B2 at 0 / -90 / +90 / 0 degrees.

Groups 2 and 3 are the five numbers the operator reads off the machine for each
test case.  Group 1 is the base those five are anchored to.

Nothing here caps the number of trials.  A calibration run is a list that grows
until the operator stops adding to it.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

__all__ = [
    "ValidationError",
    "MachineBase",
    "Readings",
    "MasterData",
    "Trial",
    "TrialRecord",
    "CalibrationRun",
    "utc_now",
]


def utc_now() -> str:
    """Timezone-aware ISO timestamp.  Naive datetimes cause silent ordering bugs."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class ValidationError(ValueError):
    """Raised when submitted data is not physically interpretable.

    Carries a per-field map so the UI can mark the exact input that is wrong
    instead of showing one generic message.
    """

    def __init__(
        self,
        message: str,
        fields: Optional[Dict[str, str]] = None,
        not_found: bool = False,
    ):
        super().__init__(message)
        self.message = message
        self.fields: Dict[str, str] = fields or {}
        #: True when the failure is a missing resource, so the HTTP layer can
        #: answer 404 instead of 400 without pattern-matching on message text.
        self.not_found = not_found

    def to_dict(self) -> Dict[str, Any]:
        return {"error": self.message, "fields": self.fields}


# --------------------------------------------------------------------------- #
# Coercion helpers
# --------------------------------------------------------------------------- #

# Travel envelope sanity band in mm.  Wide on purpose: this rejects typos and
# unit mistakes (an operator entering microns, or a stray keystroke), not
# legitimate machine positions.  Hurco VMX/VM linear travels and rotary
# centerline parameters all sit comfortably inside this.
_COORD_LIMIT = 10_000.0

# An indicator reading is a deflection, not a position.  Anything past this and
# the indicator is off the part or the operator typed a machine coordinate into
# a reading field -- a mistake worth catching loudly.
_READING_LIMIT = 100.0


def _coerce_float(value: Any, field_name: str, errors: Dict[str, str]) -> Optional[float]:
    """Strictly coerce to float, recording a per-field error instead of raising.

    Accepts int/float and numeric strings (a browser form always sends strings).
    Rejects bool, None, empty string, NaN and infinity.  `True` is an int in
    Python and would silently become 1.0, so it is checked explicitly.
    """
    if value is None:
        errors[field_name] = "required"
        return None
    if isinstance(value, bool):
        # `float(True)` is 1.0, so a bool would sail through as a real reading.
        # Named as a type error rather than "required" so a caller reusing this
        # helper for an OPTIONAL field still reports something truthful.
        errors[field_name] = "not a number: bool"
        return None

    if isinstance(value, str):
        text = value.strip()
        if not text:
            errors[field_name] = "required"
            return None
        try:
            value = float(text)
        except (ValueError, OverflowError):
            errors[field_name] = f"not a number: {value!r}"
            return None

    if not isinstance(value, (int, float)):
        errors[field_name] = f"not a number: {type(value).__name__}"
        return None

    try:
        result = float(value)
    except OverflowError:
        # A bare JSON integer literal with hundreds of digits stays an int
        # through `json.loads` -- there is no float conversion on the way in, so
        # it never becomes `inf` and the finiteness check below never sees it.
        # `float()` on it raises OverflowError, which is NOT a ValueError, so
        # without this branch the request died as a generic 500 instead of a
        # named field error.
        errors[field_name] = "not a finite number"
        return None
    if math.isnan(result) or math.isinf(result):
        errors[field_name] = "not a finite number"
        return None
    return result


def _bounded(
    value: Optional[float],
    field_name: str,
    limit: float,
    errors: Dict[str, str],
) -> Optional[float]:
    if value is None:
        return None
    if abs(value) > limit:
        errors[field_name] = f"outside plausible range (|value| > {limit:g} mm)"
        return None
    return value


# --------------------------------------------------------------------------- #
# Machine base -- the datum a trial is anchored to
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class MachineBase:
    """DRO machine position (mm) the trial's readings were taken from."""

    x: float
    y: float
    z: float

    @classmethod
    def from_payload(
        cls,
        payload: Any,
        errors: Dict[str, str],
        prefix: str = "machine",
    ) -> Optional["MachineBase"]:
        if not isinstance(payload, dict):
            errors[prefix] = "expected an object with x, y and z"
            return None

        values = {}
        for axis in ("x", "y", "z"):
            raw = payload.get(axis)
            got = _coerce_float(raw, f"{prefix}.{axis}", errors)
            values[axis] = _bounded(got, f"{prefix}.{axis}", _COORD_LIMIT, errors)

        if any(v is None for v in values.values()):
            return None
        return cls(x=values["x"], y=values["y"], z=values["z"])

    def to_dict(self) -> Dict[str, float]:
        return asdict(self)

    def distance_to(self, other: "MachineBase") -> float:
        """Euclidean distance in mm.  Used to flag a base shift between trials."""
        return math.sqrt(
            (self.x - other.x) ** 2
            + (self.y - other.y) ** 2
            + (self.z - other.z) ** 2
        )


# --------------------------------------------------------------------------- #
# The five operator-entered numbers
# --------------------------------------------------------------------------- #

#: Nominal rotary angle for each indicator station, in degrees.
#:
#: These are the angles the procedure assumes.  Both Hurco and Haas make the
#: zero-degree station a hard precondition ("ensure the B-axis angle is at zero
#: degrees when measuring Z Table Offset, Offset Z and Zero Calibration"), and
#: the halved difference is only valid if the two 90-degree stations really are
#: opposite.  Recording the angle actually used lets a violated precondition be
#: seen after the fact instead of silently corrupting the result.
NOMINAL_ANGLES: Dict[str, float] = {"A1": 0.0, "A2": -90.0, "B1": 90.0, "B2": 0.0}

#: How far a station may sit from its nominal angle before it is worth flagging.
#: Rotary indexers position to a few arc-seconds, so a whole tenth of a degree
#: is a generous allowance that only catches real mistakes.
ANGLE_TOLERANCE_DEG = 0.1


@dataclass(frozen=True)
class Readings:
    """The five values read off the machine for one test case.

    tool_output -- tool-setter / indicator length for this round (mm).
    A1 -- indicator at 0 degrees (initial zero reference).
    A2 -- indicator at -90 degrees.
    B1 -- indicator at +90 degrees.
    B2 -- indicator back at 0 degrees (drift / repeatability check).

    `angles` optionally records the rotary angle actually showing on the control
    at each station.  It defaults to the nominal set, so existing payloads keep
    working, but when supplied it makes the procedure auditable.
    """

    tool_output: float
    A1: float
    A2: float
    B1: float
    B2: float
    angles: Dict[str, float] = field(default_factory=lambda: dict(NOMINAL_ANGLES))

    #: Field order as presented in the UI and expected in payloads.
    FIELDS = ("tool_output", "A1", "A2", "B1", "B2")

    #: The four indicator stations, in probing order.
    STATIONS = ("A1", "A2", "B1", "B2")

    def angle_deviations(self) -> Dict[str, float]:
        """Signed difference between the recorded and nominal angle per station."""
        return {
            station: self.angles.get(station, NOMINAL_ANGLES[station]) - NOMINAL_ANGLES[station]
            for station in self.STATIONS
        }

    def off_nominal_stations(self) -> Dict[str, float]:
        """Stations whose angle is further from nominal than the tolerance."""
        return {
            station: deviation
            for station, deviation in self.angle_deviations().items()
            if abs(deviation) > ANGLE_TOLERANCE_DEG
        }

    @classmethod
    def from_payload(
        cls,
        payload: Any,
        errors: Dict[str, str],
        prefix: str = "readings",
    ) -> Optional["Readings"]:
        if not isinstance(payload, dict):
            errors[prefix] = "expected an object with tool_output, A1, A2, B1, B2"
            return None

        values: Dict[str, Optional[float]] = {}

        tool = _coerce_float(payload.get("tool_output"), f"{prefix}.tool_output", errors)
        tool = _bounded(tool, f"{prefix}.tool_output", _COORD_LIMIT, errors)
        if tool is not None and tool < 0:
            errors[f"{prefix}.tool_output"] = "tool output cannot be negative"
            tool = None
        values["tool_output"] = tool

        for name in cls.STATIONS:
            got = _coerce_float(payload.get(name), f"{prefix}.{name}", errors)
            values[name] = _bounded(got, f"{prefix}.{name}", _READING_LIMIT, errors)

        if any(v is None for v in values.values()):
            return None

        # Angles are optional; anything missing or unparseable falls back to the
        # nominal value rather than rejecting an otherwise complete round.
        angles = dict(NOMINAL_ANGLES)
        supplied = payload.get("angles")
        if isinstance(supplied, dict):
            for station in cls.STATIONS:
                raw = supplied.get(station)
                if raw in (None, ""):
                    continue
                angle_errors: Dict[str, str] = {}
                angle = _coerce_float(raw, f"{prefix}.angles.{station}", angle_errors)
                if angle is None:
                    errors.update(angle_errors)
                elif abs(angle) > 360.0:
                    errors[f"{prefix}.angles.{station}"] = "outside -360..360 degrees"
                else:
                    angles[station] = angle

        if errors:
            return None
        return cls(angles=angles, **values)  # type: ignore[arg-type]

    def to_dict(self) -> Dict[str, float]:
        return asdict(self)

    def indicator_values(self) -> List[float]:
        return [self.A1, self.A2, self.B1, self.B2]


# --------------------------------------------------------------------------- #
# Master data -- the three numbers the operator keys into the control
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class MasterData:
    """Control parameters under adjustment (OPTIONAL).

    TZ -- part kinematics Z reference (mm)
    AY -- rotary centerline Y (mm)
    AZ -- rotary centerline Z (mm)
    
    All fields are optional. If not provided, corrections are still calculated
    from the readings alone, but the "next_master" field will be omitted.
    """

    TZ: Optional[float] = None
    AY: Optional[float] = None
    AZ: Optional[float] = None

    FIELDS = ("TZ", "AY", "AZ")

    @classmethod
    def from_payload(
        cls,
        payload: Any,
        errors: Dict[str, str],
        prefix: str = "master",
    ) -> Optional["MasterData"]:
        """Parse master data. Returns empty MasterData if payload is missing/empty."""
        # Allow completely missing master data
        if payload is None or payload == {}:
            return cls()
            
        if not isinstance(payload, dict):
            errors[prefix] = "expected an object with TZ, AY and AZ"
            return None

        values: Dict[str, Optional[float]] = {}
        for name in cls.FIELDS:
            raw = payload.get(name)
            # Skip if field is missing or empty string
            if raw in (None, ""):
                values[name] = None
                continue
            got = _coerce_float(raw, f"{prefix}.{name}", errors)
            values[name] = _bounded(got, f"{prefix}.{name}", _COORD_LIMIT, errors)

        # Allow partial data - don't require all three if any are provided
        return cls(**values)  # type: ignore[arg-type]

    def to_dict(self) -> Dict[str, float]:
        return {k: v for k, v in asdict(self).items() if v is not None}

    def shifted_by(self, delta: Dict[str, float]) -> "MasterData":
        return MasterData(
            TZ=(self.TZ or 0.0) + delta.get("TZ", 0.0),
            AY=(self.AY or 0.0) + delta.get("AY", 0.0),
            AZ=(self.AZ or 0.0) + delta.get("AZ", 0.0),
        )


# --------------------------------------------------------------------------- #
# A trial: base + master data + five readings
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class Trial:
    """One complete test case, exactly as submitted by the operator.

    `label` is free text so an operator can write "after re-shim" instead of
    memorising trial numbers.  `g_value` is the fixture/offset value under test
    and is optional -- during refinement rounds there is no sweep value.
    """

    machine: MachineBase
    master: MasterData
    readings: Readings
    g_value: Optional[float] = None
    label: str = ""

    @classmethod
    def from_payload(cls, payload: Any) -> "Trial":
        """Build a Trial or raise ValidationError listing every bad field at once."""
        errors: Dict[str, str] = {}

        if not isinstance(payload, dict):
            raise ValidationError("expected a JSON object", {"body": "not an object"})

        machine = MachineBase.from_payload(payload.get("machine"), errors)
        master = MasterData.from_payload(payload.get("master"), errors)
        readings = Readings.from_payload(payload.get("readings"), errors)

        g_value: Optional[float] = None
        if payload.get("g_value") not in (None, ""):
            g_value = _coerce_float(payload.get("g_value"), "g_value", errors)
            g_value = _bounded(g_value, "g_value", _COORD_LIMIT, errors)

        label = payload.get("label") or ""
        if not isinstance(label, str):
            errors["label"] = "must be text"
            label = ""
        label = label.strip()[:120]

        if errors:
            raise ValidationError(
                f"{len(errors)} field(s) need attention", errors
            )

        assert machine is not None and master is not None and readings is not None
        return cls(
            machine=machine,
            master=master,
            readings=readings,
            g_value=g_value,
            label=label,
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "machine": self.machine.to_dict(),
            "master": self.master.to_dict(),
            "readings": self.readings.to_dict(),
            "g_value": self.g_value,
            "label": self.label,
        }


@dataclass
class TrialRecord:
    """A stored trial: what was submitted, plus everything derived from it.

    `derived` and `quality` are plain dicts produced by the metrics module so
    that this class never duplicates calibration maths.
    """

    index: int
    trial: Trial
    derived: Dict[str, Any]
    quality: Dict[str, Any]
    notes: List[str] = field(default_factory=list)
    recorded_at: str = field(default_factory=utc_now)

    def to_dict(self) -> Dict[str, Any]:
        payload = self.trial.to_dict()
        payload.update(
            {
                "index": self.index,
                "derived": self.derived,
                "quality": self.quality,
                "notes": self.notes,
                "recorded_at": self.recorded_at,
            }
        )
        return payload


# --------------------------------------------------------------------------- #
# A run: an unbounded ordered list of trials
# --------------------------------------------------------------------------- #

@dataclass
class CalibrationRun:
    """A calibration session.  Trials are appended without limit.

    There is deliberately no `max_trials` and no expected trial count.  An
    operator keeps probing until the numbers converge; software should not
    decide that eleven rounds were enough.
    """

    run_id: str
    machine_label: str = ""
    rotary_axis: str = "A"
    trials: List[TrialRecord] = field(default_factory=list)
    created_at: str = field(default_factory=utc_now)
    updated_at: str = field(default_factory=utc_now)

    def add(self, record: TrialRecord) -> TrialRecord:
        self.trials.append(record)
        self.updated_at = utc_now()
        return record

    def replace(self, index: int, record: TrialRecord) -> TrialRecord:
        """Correct an already-recorded trial.

        A fat-fingered reading is the most common shop-floor mistake; without
        this the only options are living with bad data or restarting the run.
        """
        position = self._position_of(index)
        record.index = index
        self.trials[position] = record
        self.updated_at = utc_now()
        return record

    def remove(self, index: int) -> TrialRecord:
        position = self._position_of(index)
        removed = self.trials.pop(position)
        self.updated_at = utc_now()
        return removed

    def get(self, index: int) -> TrialRecord:
        return self.trials[self._position_of(index)]

    def _position_of(self, index: int) -> int:
        for position, record in enumerate(self.trials):
            if record.index == index:
                return position
        raise ValidationError(
            f"no trial with index {index} in this run",
            {"index": "unknown trial"},
            not_found=True,
        )

    def next_index(self) -> int:
        """Monotonic index.  Never reuses a number, even after deletions."""
        return max((record.index for record in self.trials), default=0) + 1

    @property
    def count(self) -> int:
        return len(self.trials)

    def latest(self) -> Optional[TrialRecord]:
        return self.trials[-1] if self.trials else None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "run_id": self.run_id,
            "machine_label": self.machine_label,
            "rotary_axis": self.rotary_axis,
            "trial_count": self.count,
            "trials": [record.to_dict() for record in self.trials],
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }
