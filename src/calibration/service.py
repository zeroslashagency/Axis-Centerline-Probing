"""
Calibration service: the one place that turns operator input into guidance.

Layering, deliberately strict:

    models.py   what the data is, and whether it is valid
    metrics.py  what the numbers mean          (no I/O, no state)
    solver.py   what to change                 (no I/O, no state)
    store.py    where runs live
    service.py  the workflow that combines them   <-- this file
    api.py      HTTP only: parse, delegate, serialise

The API layer performs no arithmetic.  That was the previous design's failure:
`next_tz = current + delta` was computed inside a Flask route, so the browser and
two Python modules each held a partial copy of the same rule.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

from src.calibration.metrics import (
    DEFAULT_THRESHOLDS,
    Thresholds,
    assess,
    compare_bases,
    derive,
    evaluate,
)
from src.calibration.models import (
    CalibrationRun,
    Trial,
    TrialRecord,
    ValidationError,
    _COORD_LIMIT,
    _bounded,
    _coerce_float,
)
from src.calibration.estimator import (
    MIN_TEST_CASES,
    PARAMETERS,
    TOOL_LOCK_TOLERANCE_MM,
    AxisLocks,
    ToolLock,
    estimate_master_data,
    evaluate_candidate,
)
from src.calibration.solver import solve_correction, recommend_next_action
from src.calibration.store import RunStore

__all__ = ["CalibrationService"]

#: Most test cases a single stateless fit will accept.
#:
#: There is a ceiling at all because cross-validation refits the whole set once
#: per round, so the work grows with the square of the list length: measured
#: through the request path, 250 cases take 0.74s, 500 take 2.3s, 1000 take 9.0s
#: and 2000 take 35s -- past the 30s function limit in vercel.json, on an endpoint
#: that needs no credentials.
#:
#: 200 is chosen to be far beyond real shop use (a calibration set is 5-30 rounds,
#: and MIN_TEST_CASES is 5) while keeping the worst accepted request well under a
#: second.  An operator will never see this limit; a script pointed at the public
#: URL will.
MAX_TEST_CASES = 200


class CalibrationService:
    """Stateless orchestration over a RunStore."""

    def __init__(self, store: Optional[RunStore] = None,
                 thresholds: Thresholds = DEFAULT_THRESHOLDS):
        self.store = store or RunStore()
        self.thresholds = thresholds

    # -- runs --------------------------------------------------------------- #

    def start_run(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        payload = payload or {}
        label = payload.get("machine_label") or ""
        axis = payload.get("rotary_axis") or "A"
        if not isinstance(label, str) or not isinstance(axis, str):
            raise ValidationError(
                "machine_label and rotary_axis must be text",
                {"machine_label": "must be text"},
            )
        run = self.store.create(machine_label=label.strip()[:120],
                                rotary_axis=axis.strip()[:8] or "A")
        return self.summarise(run)

    def get_run(self, run_id: str) -> Dict[str, Any]:
        return self.summarise(self.store.get(run_id))

    def list_runs(self) -> Dict[str, Any]:
        runs = self.store.list_runs()
        return {"runs": runs, "count": len(runs)}

    # -- trials ------------------------------------------------------------- #

    def preview(self, run_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Evaluate a trial WITHOUT storing it.

        Same computation as `add_trial`, so a preview can never disagree with
        the recorded result.  `stored: false` in the response is the only
        difference, and the UI keys its wording off that flag.
        """
        run = self.store.get(run_id)
        trial = Trial.from_payload(payload)
        assessment = self._assess(run, trial)
        return {
            "stored": False,
            "run_id": run.run_id,
            "trial": trial.to_dict(),
            **assessment,
        }

    def add_trial(self, run_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Record a trial.  There is no limit on how many a run may hold."""
        run = self.store.get(run_id)
        trial = Trial.from_payload(payload)
        assessment = self._assess(run, trial)

        # The index is assigned by the store, inside the lock that does the
        # append, so two concurrent adds to one run cannot be given the same
        # number.  The placeholder here is overwritten before the record lands.
        record = TrialRecord(
            index=0,
            trial=trial,
            derived=assessment["derived"],
            quality=assessment["quality"],
            notes=assessment["notes"],
        )
        self.store.append_trial(run, record)

        return {
            "stored": True,
            "run_id": run.run_id,
            "trial_count": run.count,
            "record": record.to_dict(),
            **assessment,
        }

    def update_trial(self, run_id: str, index: int,
                     payload: Dict[str, Any]) -> Dict[str, Any]:
        """Correct a recorded trial in place.

        Re-evaluated against the trial that precedes it in the run, not against
        the newest trial, so editing round 3 of 9 compares against round 2.
        """
        run = self.store.get(run_id)
        trial = Trial.from_payload(payload)

        # The predecessor lookup and the write have to be one atomic step.  Doing
        # them separately -- read the neighbour, assess against it, then store --
        # leaves a window where a concurrent delete renumbers the run, so the
        # edit is evaluated against one round and lands beside another.
        # `replace_trial_with` holds the store lock across the whole sequence and
        # hands the assessment the predecessor that is true at write time.
        captured: Dict[str, Any] = {}

        def build(previous_record: Optional[TrialRecord]) -> TrialRecord:
            previous = previous_record.trial if previous_record else None
            assessment = self._assess(run, trial, previous=previous)
            captured.update(assessment)
            return TrialRecord(
                index=index,
                trial=trial,
                derived=assessment["derived"],
                quality=assessment["quality"],
                notes=assessment["notes"],
            )

        record = self.store.replace_trial_with(run, index, build)
        assessment = captured

        return {
            "stored": True,
            "run_id": run.run_id,
            "trial_count": run.count,
            "record": record.to_dict(),
            **assessment,
        }

    def delete_trial(self, run_id: str, index: int) -> Dict[str, Any]:
        run = self.store.get(run_id)
        # Atomic: lookup, remove and persist under one lock, so a concurrent edit
        # cannot land on the round being deleted or on a shifted index.
        self.store.remove_trial(run, index)
        return self.summarise(run)

    # -- analysis ----------------------------------------------------------- #

    def _assess(self, run: CalibrationRun, trial: Trial,
                previous: Optional[Trial] = None) -> Dict[str, Any]:
        """Evaluate a trial in the context of the run it belongs to."""
        if previous is None:
            latest = run.latest()
            previous = latest.trial if latest else None

        result = evaluate(trial, self.thresholds, previous=previous)
        correction = solve_correction(
            trial, result["derived"], self.thresholds, previous=previous
        )
        guidance = recommend_next_action(
            result["quality"], correction, run.count
        )

        return {
            "derived": result["derived"],
            "quality": result["quality"],
            "notes": result["notes"],
            "correction": correction.to_dict(),
            "guidance": guidance,
        }

    @staticmethod
    def _numeric(value: Any, default: float = float("inf")) -> float:
        """Best-effort float for RANKING a stored value.

        `store._rehydrate` copies `derived` and `quality` out of the run file
        verbatim, with no type checking, so an older or hand-edited file can put
        a string (or a dict, or None) where a number belongs.  Ranking on that
        raised `TypeError: bad operand type for abs()` and the whole run became
        an HTTP 500 -- an unreadable trial should sort last, not kill the view.
        """
        if isinstance(value, bool) or not isinstance(value, (int, float, str)):
            return default
        try:
            result = float(value)
        except (TypeError, ValueError, OverflowError):
            return default
        if math.isnan(result) or math.isinf(result):
            return default
        return result

    @classmethod
    def _format_mm(cls, value: Any) -> str:
        """Render a stored millimetre value for the prose summary.

        `f"{value:+.4f}"` raises on anything non-numeric, and the value comes
        straight off disk, so this returns a readable placeholder instead.
        """
        number = cls._numeric(value, default=float("nan"))
        if math.isnan(number):
            return "unavailable"
        return f"{number:+.4f}"

    def summarise(self, run: CalibrationRun) -> Dict[str, Any]:
        """Whole-run view: trials, trend, base stability, and best round.

        `best` is chosen on absolute centerline among trials that pass every
        quality gate.  Ranking on centerline alone would crown a round whose
        readings were not repeatable -- a small halved difference between two
        untrustworthy numbers is not a good result.
        """
        trials = run.trials
        payload = run.to_dict()

        if not trials:
            payload.update(
                {
                    "trend": [],
                    "base_stability": compare_bases([]),
                    "best": None,
                    "converged": False,
                    "summary": "No trials recorded yet.",
                }
            )
            return payload

        trend = [
            {
                "index": record.index,
                "label": record.trial.label,
                "g_value": record.trial.g_value,
                "centerline": record.derived.get("centerline"),
                "variance": record.derived.get("variance"),
                "grade": record.quality.get("grade"),
                "acceptable": record.quality.get("acceptable", False),
                "tool_output": record.trial.readings.tool_output,
                "machine": record.trial.machine.to_dict(),
                "master": record.trial.master.to_dict(),
            }
            for record in trials
        ]

        acceptable = [r for r in trials if r.quality.get("acceptable")]
        pool = acceptable or trials
        best = min(pool, key=lambda r: abs(self._numeric(r.derived.get("centerline"))))

        stability = compare_bases([r.trial.machine for r in trials])
        latest = trials[-1]
        converged = bool(latest.quality.get("acceptable"))

        if converged:
            summary = (
                f"Trial {latest.index} is within tolerance on every gate. "
                f"Centerline {self._format_mm(latest.derived.get('centerline'))} mm."
            )
        elif acceptable:
            summary = (
                f"{len(acceptable)} of {run.count} trials passed every gate; "
                f"the best is trial {best.index} at "
                f"{self._format_mm(best.derived.get('centerline'))} mm. The latest round is not "
                f"yet within tolerance."
            )
        else:
            summary = (
                f"{run.count} trial(s) recorded, none within tolerance yet. "
                f"Closest is trial {best.index} at "
                f"{self._format_mm(best.derived.get('centerline'))} mm."
            )

        if stability["max_spread"] > 0:
            summary += (
                f" Machine base varies by up to {stability['max_spread']:.4f} mm "
                f"across the run."
            )

        payload.update(
            {
                "trend": trend,
                "base_stability": stability,
                "best": {
                    "index": best.index,
                    "centerline": best.derived.get("centerline"),
                    "grade": best.quality.get("grade"),
                    "master": best.trial.master.to_dict(),
                    "g_value": best.trial.g_value,
                    "selected_from": "passing trials" if acceptable else "all trials",
                },
                "converged": converged,
                "summary": summary,
                "thresholds": self.thresholds.to_dict(),
            }
        )
        return payload

    # -- joint estimation --------------------------------------------------- #

    def _parse_and_validate_trials(self, payload: Dict[str, Any]) -> List[Trial]:
        """Extract and validate `test_cases` from a request payload.

        Guards MAX_TEST_CASES and runs Trial.from_payload per entry, collecting
        per-field errors with positional prefixes so every bad cell is named in
        one response.
        """
        raw_cases = payload.get("test_cases")
        if not isinstance(raw_cases, list):
            raise ValidationError(
                "expected a list of test cases",
                {"test_cases": "required, must be a list"},
            )
        if len(raw_cases) > MAX_TEST_CASES:
            raise ValidationError(
                "too many test cases in one request",
                {"test_cases": f"at most {MAX_TEST_CASES} per request "
                               f"(received {len(raw_cases)})"},
            )

        trials: List[Trial] = []
        errors: Dict[str, str] = {}
        for position, entry in enumerate(raw_cases, start=1):
            if not isinstance(entry, dict):
                errors[f"test_cases.{position}"] = "expected an object"
                continue
            try:
                trials.append(Trial.from_payload(entry))
            except ValidationError as exc:
                for name, message in (exc.fields or {}).items():
                    errors[f"test_cases.{position}.{name}"] = message

        if errors:
            raise ValidationError("some test cases are incomplete", errors)
        return trials

    def estimate(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Fit master data across a batch of test cases sent in one request.

        This is deliberately stateless: the operator fills a table, presses one
        button, and gets an answer.  Nothing needs to be recorded first, so a
        batch can be re-keyed and re-fitted freely without polluting a run.
        """
        trials = self._parse_and_validate_trials(payload)

        locks = self._parse_locks(payload.get("locks"))
        tool_lock = self._parse_tool_lock(payload.get("tool_lock"))

        estimate = estimate_master_data(
            trials,
            min_cases=MIN_TEST_CASES,
            locks=locks,
            tool_lock=tool_lock,
        )

        per_case_quality = []
        for position, trial in enumerate(trials, start=1):
            derived = derive(trial.readings)
            quality = assess(derived, self.thresholds)
            per_case_quality.append(
                {
                    "position": position,
                    "centerline": derived["centerline"],
                    "variance": derived["variance"],
                    "drift": derived["drift"],
                    "grade": quality["grade"],
                    "acceptable": quality["acceptable"],
                }
            )

        return {
            "estimate": estimate.to_dict(),
            "quality": per_case_quality,
            "thresholds": self.thresholds.to_dict(),
            "min_test_cases": MIN_TEST_CASES,
            "toolkit": self._toolkit_reference(),
        }

    # -- adjust ------------------------------------------------------------- #

    def adjust(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Score a hand-adjusted master data set against the measured rounds.

        The operator nudges TZ, AY or AZ and asks "would these values have produced
        the readings I actually got?".  Stateless, like `estimate`, and it runs the
        same forward model the estimator inverts, so the answer here can never
        contradict the fit.
        """
        trials = self._parse_and_validate_trials(payload)

        candidate = self._parse_candidate(payload.get("candidate"))
        return {
            "adjust": evaluate_candidate(trials, candidate),
            "min_test_cases": MIN_TEST_CASES,
        }

    @staticmethod
    def _parse_candidate(raw: Any) -> Dict[str, float]:
        """All three axes are required: a partial candidate predicts nothing."""
        if not isinstance(raw, dict):
            raise ValidationError(
                "candidate must be an object with TZ, AY and AZ",
                {"candidate": "expected an object like {\"TZ\": 607.681, ...}"},
            )

        errors: Dict[str, str] = {}
        values: Dict[str, float] = {}
        for name in PARAMETERS:
            field_name = f"candidate.{name}"
            entry = raw.get(name)
            if entry is None or (isinstance(entry, str) and not entry.strip()):
                errors[field_name] = "required"
                continue
            # The Trial path's coercion, not a private copy of it: this is where
            # bool rejection, the NaN/infinity guard, the OverflowError guard for
            # a 400-digit bare integer, and the _COORD_LIMIT bound all come from.
            # Without the bound, 1e308 reached the forward model, whose squares
            # and sums overflow to inf, and Flask serialised that as a bare
            # `Infinity` the browser's JSON.parse throws the whole response away
            # on -- exactly the reasoning already written down for tool_lock.
            value = _coerce_float(entry, field_name, errors)
            value = _bounded(value, field_name, _COORD_LIMIT, errors)
            if value is None:
                continue
            values[name] = value

        if errors:
            raise ValidationError("the candidate master data is not usable", errors)
        return values

    # -- lock parsing ------------------------------------------------------- #

    @staticmethod
    def _parse_locks(raw: Any) -> AxisLocks:
        """Read `locks: {TZ: 123.456, AY: null, AZ: null}`.

        `null`, missing, or an empty string all mean "free" -- an empty input box
        in the browser must not be read as a lock at zero, which would pin the
        axis to a wildly wrong value and look like a catastrophic result.
        """
        if raw in (None, {}, ""):
            return AxisLocks()
        if not isinstance(raw, dict):
            raise ValidationError(
                "locks must be an object keyed by axis name",
                {"locks": "expected an object like {\"TZ\": 123.456}"},
            )

        errors: Dict[str, str] = {}
        values: Dict[str, Optional[float]] = {}
        for name in PARAMETERS:
            field_name = f"locks.{name}"
            entry = raw.get(name)
            if entry is None or (isinstance(entry, str) and not entry.strip()):
                values[name] = None
                continue
            # Same validated coercion the Trial path uses, so a lock inherits
            # bool rejection (`float(True)` is 1.0 and used to pin the axis at
            # 1 mm), the NaN/infinity guard, the OverflowError guard for a bare
            # 400-digit integer, and the _COORD_LIMIT bound that keeps 1e308 out
            # of the forward model.
            value = _coerce_float(entry, field_name, errors)
            value = _bounded(value, field_name, _COORD_LIMIT, errors)
            if value is None:
                values[name] = None
                continue
            values[name] = value

        unknown = [key for key in raw if key not in PARAMETERS]
        for key in unknown:
            errors[f"locks.{key}"] = "not an axis; expected TZ, AY or AZ"

        if errors:
            raise ValidationError("some locks are not usable", errors)

        return AxisLocks(**values)  # type: ignore[arg-type]

    @staticmethod
    def _parse_tool_lock(raw: Any) -> ToolLock:
        """Read `tool_lock: {nominal: 127.005, tolerance: 0.005}`.

        A nominal of `null` leaves the tool unlocked; the correlation check in the
        estimator still runs, because it needs no nominal to be useful.
        """
        if raw in (None, {}, ""):
            return ToolLock()
        if not isinstance(raw, dict):
            raise ValidationError(
                "tool_lock must be an object",
                {"tool_lock": "expected an object like {\"nominal\": 127.005}"},
            )

        errors: Dict[str, str] = {}

        nominal: Optional[float] = None
        entry = raw.get("nominal")
        if raw.get("enabled") is False:
            entry = None
        if entry not in (None, ""):
            try:
                nominal = float(entry)
            except (TypeError, ValueError, OverflowError):
                # OverflowError is not a ValueError: a bare 400-digit JSON
                # integer stays an int through json.loads, never becomes inf,
                # and used to escape as an HTTP 500 rather than this field error.
                errors["tool_lock.nominal"] = "must be a number, or empty to leave free"
            else:
                # NaN and the infinities survive float() and defeat every
                # comparison below (`nan < 0` is False), so they would reach the
                # estimator and end up in the JSON response as bare `NaN`, which
                # JSON.parse rejects -- the browser loses the whole answer to a
                # request that looked valid.  Reject them here, as _parse_locks does.
                if nominal != nominal or nominal in (float("inf"), float("-inf")):
                    errors["tool_lock.nominal"] = "must be a finite number"
                    nominal = None
                elif nominal < 0:
                    errors["tool_lock.nominal"] = "a tool reading cannot be negative"

        tolerance = TOOL_LOCK_TOLERANCE_MM
        raw_tolerance = raw.get("tolerance")
        if raw_tolerance not in (None, ""):
            try:
                tolerance = float(raw_tolerance)
            except (TypeError, ValueError, OverflowError):
                # As above: the bare huge-integer form reaches float() as an int.
                errors["tool_lock.tolerance"] = "must be a number"
            else:
                if tolerance != tolerance or tolerance in (float("inf"), float("-inf")):
                    errors["tool_lock.tolerance"] = "must be a finite number"
                    tolerance = TOOL_LOCK_TOLERANCE_MM
                elif tolerance <= 0:
                    errors["tool_lock.tolerance"] = "must be greater than zero"

        if errors:
            raise ValidationError("the tool lock is not usable", errors)

        return ToolLock(nominal=nominal, tolerance=tolerance)

    # -- toolkit ------------------------------------------------------------ #

    @staticmethod
    def _toolkit_reference() -> Dict[str, Any]:
        """Constants the measurement toolkit needs, served rather than hardcoded.

        The browser owns the arithmetic (it is instant and needs no round trip),
        but the CONVENTIONS come from here so the toolkit and the fit can never
        disagree about, say, what counts as acceptable repeatability.
        """
        return {
            "units": {
                "mm": 1.0,
                "um": 1000.0,
                "inch": 1.0 / 25.4,
                "thou": 1000.0 / 25.4,
            },
            "tir_to_radial": 0.5,
            "repeatability_divisor": math.sqrt(2.0),
            "coverage_k95": 2.0,
            "capability_sigma": 6.0,
            "sigma_floor_mm": 0.001,
        }

    # -- export ------------------------------------------------------------- #

    @staticmethod
    def _sanitize_csv_field(value: object) -> object:
        """Prefix CSV-injection payloads per OWASP.

        Spreadsheet formulas start with = + - @ (and tab/pipe variants).  A label
        like ``=cmd|' /C calc'!A0`` would execute on opening the export.  Prefix
        with a single quote so the cell is treated as text.

        Labels are the obvious untrusted column, but `grade` is loaded off disk
        by `store._rehydrate` with no type check, so a hand-edited or older run
        file can put arbitrary text there too -- it gets the same treatment.
        """
        if isinstance(value, str) and value and value[0] in ("=", "+", "-", "@"):
            return "'" + value
        return value

    def export_csv(self, run_id: str) -> str:
        """Flat CSV of a run.

        The previous API returned HTTP 501 for CSV, so a finished calibration
        could not leave the browser.  One row per trial, every input and derived
        value included.
        """
        import csv
        import io

        run = self.store.get(run_id)
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(
            [
                "index", "label", "recorded_at", "g_value",
                "machine_x", "machine_y", "machine_z",
                "TZ", "AY", "AZ",
                "tool_output", "A1", "A2", "B1", "B2",
                "angle_A1", "angle_A2", "angle_B1", "angle_B2",
                "centerline", "variance", "rotation_match", "symmetry", "drift",
                "grade", "acceptable",
            ]
        )
        for record in run.trials:
            trial = record.trial
            writer.writerow(
                [
                    record.index, self._sanitize_csv_field(trial.label), record.recorded_at,
                    "" if trial.g_value is None else trial.g_value,
                    trial.machine.x, trial.machine.y, trial.machine.z,
                    trial.master.TZ, trial.master.AY, trial.master.AZ,
                    trial.readings.tool_output, trial.readings.A1,
                    trial.readings.A2, trial.readings.B1, trial.readings.B2,
                    *[trial.readings.angles.get(s) for s in ("A1", "A2", "B1", "B2")],
                    record.derived.get("centerline"),
                    record.derived.get("variance"),
                    record.derived.get("rotation_match"),
                    record.derived.get("symmetry"),
                    record.derived.get("drift"),
                    self._sanitize_csv_field(record.quality.get("grade")),
                    record.quality.get("acceptable"),
                ]
            )
        return buffer.getvalue()
