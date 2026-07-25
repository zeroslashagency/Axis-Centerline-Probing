"""
Unit tests for the calibration domain: validation, metrics, solver, run growth.

Run from the repository root:
    PYTHONPATH=. python3 -m unittest tests.unit.test_calibration_models -v
"""

import unittest

from src.calibration.metrics import Thresholds, derive, evaluate
from src.calibration.models import (
    CalibrationRun,
    MachineBase,
    MasterData,
    Readings,
    Trial,
    TrialRecord,
    ValidationError,
)
from src.calibration.solver import solve_correction


def payload(**overrides):
    """A valid trial payload; override any nested key with a dict."""
    body = {
        "machine": {"x": 120.101, "y": 328.785, "z": -474.627},
        "master": {"TZ": 607.681, "AY": 280.405, "AZ": 407.518},
        "readings": {
            "tool_output": 127.005,
            "A1": 0.0,
            "A2": 0.15,
            "B1": 0.13,
            "B2": 0.0,
        },
        "g_value": 0.0,
        "label": "baseline",
    }
    for key, value in overrides.items():
        if isinstance(value, dict) and isinstance(body.get(key), dict):
            body[key] = {**body[key], **value}
        else:
            body[key] = value
    return body


class TestTrialValidation(unittest.TestCase):
    def test_accepts_a_complete_payload(self):
        trial = Trial.from_payload(payload())
        self.assertEqual(trial.machine.x, 120.101)
        self.assertEqual(trial.readings.tool_output, 127.005)
        self.assertEqual(trial.master.TZ, 607.681)
        self.assertEqual(trial.label, "baseline")

    def test_all_five_readings_are_required(self):
        """tool_output is a first-class reading, not an optional extra."""
        for missing in Readings.FIELDS:
            body = payload()
            del body["readings"][missing]
            with self.assertRaises(ValidationError) as ctx:
                Trial.from_payload(body)
            self.assertIn(f"readings.{missing}", ctx.exception.fields)

    def test_machine_base_is_required(self):
        body = payload()
        del body["machine"]
        with self.assertRaises(ValidationError) as ctx:
            Trial.from_payload(body)
        self.assertIn("machine", " ".join(ctx.exception.fields))

    def test_every_bad_field_is_reported_at_once(self):
        """One round-trip should surface all problems, not just the first."""
        body = payload(
            machine={"x": "abc"},
            readings={"A1": None, "B1": "xyz"},
        )
        with self.assertRaises(ValidationError) as ctx:
            Trial.from_payload(body)
        fields = ctx.exception.fields
        self.assertIn("machine.x", fields)
        self.assertIn("readings.A1", fields)
        self.assertIn("readings.B1", fields)

    def test_numeric_strings_are_accepted(self):
        """A browser form always submits strings."""
        body = payload(
            machine={"x": "120.101", "y": "328.785", "z": "-474.627"},
            readings={"tool_output": "127.005", "A1": "0", "A2": "0.15",
                      "B1": "0.13", "B2": "0"},
        )
        trial = Trial.from_payload(body)
        self.assertAlmostEqual(trial.machine.z, -474.627)
        self.assertAlmostEqual(trial.readings.A2, 0.15)

    def test_booleans_are_rejected(self):
        """True is an int in Python and would silently become 1.0."""
        with self.assertRaises(ValidationError):
            Trial.from_payload(payload(readings={"A1": True}))

    def test_nan_and_infinity_are_rejected(self):
        for bad in ("nan", "inf", "-inf"):
            with self.assertRaises(ValidationError):
                Trial.from_payload(payload(readings={"A1": bad}))

    def test_machine_coordinate_typed_into_a_reading_is_caught(self):
        """A reading is a deflection; 328.785 there means a mis-keyed field."""
        with self.assertRaises(ValidationError) as ctx:
            Trial.from_payload(payload(readings={"A1": 328.785}))
        self.assertIn("readings.A1", ctx.exception.fields)

    def test_negative_tool_output_is_rejected(self):
        with self.assertRaises(ValidationError):
            Trial.from_payload(payload(readings={"tool_output": -5.0}))

    def test_g_value_is_optional(self):
        body = payload()
        del body["g_value"]
        self.assertIsNone(Trial.from_payload(body).g_value)


class TestMetrics(unittest.TestCase):
    def test_centerline_is_the_halved_difference(self):
        derived = derive(Readings(tool_output=127.0, A1=0.0, A2=0.15, B1=0.13, B2=0.0))
        self.assertAlmostEqual(derived["centerline"], (0.13 - 0.15) / 2)

    def test_all_derived_values(self):
        derived = derive(Readings(tool_output=127.0, A1=0.98, A2=1.0, B1=1.0, B2=1.01))
        self.assertAlmostEqual(derived["centerline"], 0.0)
        self.assertAlmostEqual(derived["variance"], 0.03)
        self.assertAlmostEqual(derived["rotation_match"], 0.0)
        self.assertAlmostEqual(derived["symmetry"], 0.005)
        self.assertAlmostEqual(derived["drift"], 0.03)

    def test_historical_trial_12_grades_out(self):
        """Trial 12 of the 2014 record: the best round in the dataset."""
        trial = Trial.from_payload(
            payload(readings={"A1": 0.98, "A2": 1.0, "B1": 1.0, "B2": 1.01},
                    g_value=1.0)
        )
        result = evaluate(trial)
        self.assertAlmostEqual(result["derived"]["centerline"], 0.0)
        self.assertTrue(result["quality"]["centerline_within_target"])

    def test_drift_gate_is_reported(self):
        """B2 vs A1 was collected but never used by the old code."""
        trial = Trial.from_payload(
            payload(readings={"A1": 0.0, "A2": 0.1, "B1": 0.1, "B2": 0.09})
        )
        names = [gate["name"] for gate in evaluate(trial)["quality"]["gates"]]
        self.assertIn("drift", names)

    def test_thresholds_are_overridable(self):
        loose = Thresholds(variance_max=1.0, rotation_match_max=1.0,
                           symmetry_max=1.0, drift_max=1.0, centerline_max=1.0)
        trial = Trial.from_payload(payload())
        self.assertTrue(evaluate(trial, loose)["quality"]["acceptable"])
        self.assertFalse(evaluate(trial)["quality"]["acceptable"])

    def test_grade_scales_with_gates_passed(self):
        good = Trial.from_payload(
            payload(readings={"A1": 0.98, "A2": 1.0, "B1": 1.0, "B2": 0.99})
        )
        bad = Trial.from_payload(
            payload(readings={"A1": 0.0, "A2": 0.5, "B1": 0.1, "B2": 0.4})
        )
        self.assertEqual(evaluate(good)["quality"]["grade"], "excellent")
        self.assertEqual(evaluate(bad)["quality"]["grade"], "poor")


class TestRotaryAngles(unittest.TestCase):
    """A station probed at the wrong angle invalidates the halved difference."""

    def test_angles_default_to_nominal(self):
        trial = Trial.from_payload(payload())
        self.assertEqual(trial.readings.angles["A1"], 0.0)
        self.assertEqual(trial.readings.angles["A2"], -90.0)
        self.assertEqual(trial.readings.angles["B1"], 90.0)
        self.assertEqual(trial.readings.angles["B2"], 0.0)
        self.assertEqual(trial.readings.off_nominal_stations(), {})

    def test_supplied_angles_are_recorded(self):
        trial = Trial.from_payload(
            payload(readings={"angles": {"A1": 0.0, "A2": -89.5, "B1": 90.0, "B2": 0.0}})
        )
        self.assertAlmostEqual(trial.readings.angles["A2"], -89.5)

    def test_off_nominal_station_is_flagged(self):
        trial = Trial.from_payload(
            payload(readings={"angles": {"A2": -89.0}})
        )
        off = trial.readings.off_nominal_stations()
        self.assertIn("A2", off)
        self.assertAlmostEqual(off["A2"], 1.0)

    def test_operator_is_warned_about_a_wrong_angle(self):
        trial = Trial.from_payload(payload(readings={"angles": {"B1": 87.0}}))
        notes = evaluate(trial)["notes"]
        self.assertTrue(any("Rotary angle not at nominal" in note for note in notes),
                        notes)

    def test_tiny_angle_error_is_tolerated(self):
        """Indexers position to arc-seconds; 0.05 deg is not worth a warning."""
        trial = Trial.from_payload(payload(readings={"angles": {"A2": -90.05}}))
        self.assertEqual(trial.readings.off_nominal_stations(), {})

    def test_impossible_angle_is_rejected(self):
        with self.assertRaises(ValidationError) as ctx:
            Trial.from_payload(payload(readings={"angles": {"A2": 5000}}))
        self.assertIn("readings.angles.A2", ctx.exception.fields)

    def test_non_numeric_angle_is_rejected(self):
        with self.assertRaises(ValidationError):
            Trial.from_payload(payload(readings={"angles": {"A2": "sideways"}}))

    def test_angles_appear_in_derived_output(self):
        derived = evaluate(Trial.from_payload(payload()))["derived"]
        self.assertIn("angles", derived)
        self.assertIn("angle_deviations", derived)


class TestBaseAndToolTracking(unittest.TestCase):
    def test_base_movement_is_detected_and_explained(self):
        first = Trial.from_payload(payload())
        second = Trial.from_payload(payload(machine={"z": -474.527}))
        result = evaluate(second, previous=first)
        self.assertAlmostEqual(result["derived"]["base_shift"], 0.1, places=6)
        self.assertTrue(any("base moved" in note for note in result["notes"]))

    def test_tool_output_change_is_detected(self):
        first = Trial.from_payload(payload())
        second = Trial.from_payload(payload(readings={"tool_output": 127.055}))
        result = evaluate(second, previous=first)
        self.assertAlmostEqual(result["derived"]["tool_output_delta"], 0.05, places=6)
        self.assertTrue(any("Tool output changed" in n for n in result["notes"]))

    def test_identical_base_reports_no_shift(self):
        first = Trial.from_payload(payload())
        second = Trial.from_payload(payload())
        result = evaluate(second, previous=first)
        self.assertAlmostEqual(result["derived"]["base_shift"], 0.0)
        self.assertFalse(any("base moved" in note for note in result["notes"]))


class TestSolver(unittest.TestCase):
    def test_correction_opposes_the_error(self):
        # A2 - B1 = 0.10, so centerline = -0.05: five times the 10 um target.
        trial = Trial.from_payload(
            payload(readings={"A1": 0.0, "A2": 0.20, "B1": 0.10, "B2": 0.0})
        )
        result = evaluate(trial)
        correction = solve_correction(trial, result["derived"])
        self.assertLess(result["derived"]["centerline"], 0)
        self.assertGreater(correction.delta["AZ"], 0)

    def test_error_exactly_at_target_needs_no_correction(self):
        """(0.13 - 0.15)/2 = -0.010 mm sits exactly on the 10 um limit."""
        trial = Trial.from_payload(
            payload(readings={"A1": 0.0, "A2": 0.15, "B1": 0.13, "B2": 0.0})
        )
        result = evaluate(trial)
        self.assertAlmostEqual(result["derived"]["centerline"], -0.01)
        self.assertTrue(result["quality"]["centerline_within_target"])
        correction = solve_correction(trial, result["derived"])
        self.assertAlmostEqual(correction.delta["AZ"], 0.0)

    def test_correction_shrinks_the_residual(self):
        trial = Trial.from_payload(
            payload(readings={"A1": 0.0, "A2": 0.20, "B1": 0.10, "B2": 0.0})
        )
        result = evaluate(trial)
        correction = solve_correction(trial, result["derived"])
        self.assertLess(
            abs(correction.residual_after),
            abs(result["derived"]["centerline"]),
        )

    def test_no_adjustment_when_already_on_target(self):
        trial = Trial.from_payload(
            payload(readings={"A1": 0.98, "A2": 1.0, "B1": 1.0, "B2": 0.99})
        )
        correction = solve_correction(trial, evaluate(trial)["derived"])
        self.assertAlmostEqual(correction.delta["AZ"], 0.0)

    def test_tz_is_untouched_without_evidence_of_datum_drift(self):
        """The old heuristic always moved TZ, hiding geometric error in the datum."""
        trial = Trial.from_payload(
            payload(readings={"A1": 0.0, "A2": 0.5, "B1": 0.1, "B2": 0.0})
        )
        correction = solve_correction(trial, evaluate(trial)["derived"])
        self.assertAlmostEqual(correction.delta["TZ"], 0.0)

    def test_tz_absorbs_tool_output_drift(self):
        first = Trial.from_payload(payload())
        second = Trial.from_payload(payload(readings={"tool_output": 127.055}))
        result = evaluate(second, previous=first)
        correction = solve_correction(second, result["derived"], previous=first)
        self.assertAlmostEqual(correction.delta["TZ"], -0.05, places=6)

    def test_steps_are_clamped(self):
        trial = Trial.from_payload(
            payload(readings={"A1": 0.0, "A2": 5.0, "B1": -5.0, "B2": 0.0})
        )
        correction = solve_correction(trial, evaluate(trial)["derived"])
        self.assertLessEqual(abs(correction.delta["AZ"]), 0.1 + 1e-12)
        self.assertIn("AZ", correction.clamped)

    def test_every_correction_carries_reasoning(self):
        trial = Trial.from_payload(payload())
        correction = solve_correction(trial, evaluate(trial)["derived"])
        self.assertTrue(correction.rationale)
        self.assertTrue(all(isinstance(line, str) for line in correction.rationale))

    def test_next_master_applies_the_delta(self):
        trial = Trial.from_payload(
            payload(readings={"A1": 0.0, "A2": 0.15, "B1": 0.13, "B2": 0.0})
        )
        correction = solve_correction(trial, evaluate(trial)["derived"])
        self.assertAlmostEqual(
            correction.next_master["AZ"],
            trial.master.AZ + correction.delta["AZ"],
        )

    def test_iterating_the_correction_converges(self):
        """Halving must drive the error down monotonically, not oscillate."""
        error = 0.5
        history = [error]
        for _ in range(25):
            trial = Trial.from_payload(
                payload(readings={"A1": 0.0, "A2": -error, "B1": error, "B2": 0.0})
            )
            derived = evaluate(trial)["derived"]
            correction = solve_correction(trial, derived)
            error = abs(correction.residual_after)
            history.append(error)
        self.assertLess(history[-1], 0.01)
        for earlier, later in zip(history, history[1:]):
            self.assertLessEqual(later, earlier + 1e-12)


class TestRunGrowth(unittest.TestCase):
    def _record(self, run, index_source=None):
        trial = Trial.from_payload(payload())
        return TrialRecord(index=run.next_index(), trial=trial, derived={}, quality={})

    def test_a_run_accepts_far_more_than_twelve_trials(self):
        """Humans do not have a cap; neither does the run."""
        run = CalibrationRun(run_id="test")
        for _ in range(500):
            run.add(self._record(run))
        self.assertEqual(run.count, 500)

    def test_indices_are_monotonic_and_never_reused(self):
        run = CalibrationRun(run_id="test")
        for _ in range(5):
            run.add(self._record(run))
        run.remove(3)
        self.assertEqual(run.next_index(), 6)
        run.add(self._record(run))
        self.assertEqual([r.index for r in run.trials], [1, 2, 4, 5, 6])

    def test_a_trial_can_be_corrected(self):
        run = CalibrationRun(run_id="test")
        run.add(self._record(run))
        fixed = Trial.from_payload(payload(readings={"A2": 0.99}, label="re-read"))
        run.replace(1, TrialRecord(index=1, trial=fixed, derived={}, quality={}))
        self.assertEqual(run.get(1).trial.label, "re-read")
        self.assertEqual(run.count, 1)

    def test_unknown_index_raises(self):
        run = CalibrationRun(run_id="test")
        with self.assertRaises(ValidationError):
            run.get(99)

    def test_master_data_shift(self):
        master = MasterData(TZ=607.681, AY=280.405, AZ=407.518)
        shifted = master.shifted_by({"AZ": 0.01})
        self.assertAlmostEqual(shifted.AZ, 407.528)
        self.assertAlmostEqual(shifted.TZ, 607.681)

    def test_machine_base_distance(self):
        a = MachineBase(x=0.0, y=0.0, z=0.0)
        b = MachineBase(x=3.0, y=4.0, z=0.0)
        self.assertAlmostEqual(a.distance_to(b), 5.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
