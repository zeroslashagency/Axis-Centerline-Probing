"""Tests for axis locking, tool-geometry checking, and the chart payload.

These test the PROPERTIES that make locking trustworthy rather than pinning
numbers a refactor would break:

  * A lock is held EXACTLY.  Approximately holding a value the operator declared
    exact is the whole failure mode being avoided.
  * A lock cannot hide a disagreement.  The unconstrained fit is always available,
    so a wrong lock is reported in sigma.
  * A lock must not corrupt the free axes.  The modes are orthogonal, so pinning
    one axis cannot move another -- if it does, the elimination is wrong.
  * Degrees of freedom must go UP when an axis is locked, because a locked axis is
    a known constant rather than an estimated parameter.
  * Tool geometry is checked, never fitted: R is perfectly aliased with TZ.
"""

from __future__ import annotations

import math
import unittest

from src.calibration.estimator import (
    LOCK_DISAGREEMENT_SIGMA,
    MIN_TEST_CASES,
    PARAMETERS,
    TOOL_LOCK_TOLERANCE_MM,
    AxisLocks,
    ToolLock,
    estimate_master_data,
    normal_quantile,
)
from src.calibration.models import Trial, ValidationError
from src.calibration.service import CalibrationService
from src.calibration.store import RunStore


TRUTH = {"TZ": 607.681, "AY": 280.405, "AZ": 407.518}

#: A repeating, non-trending noise pattern.  Trending noise is a real changing
#: geometry, and tests built on it measure the wrong thing.
NOISE = (0.001, -0.002, 0.0015, -0.001, 0.002, -0.0015, 0.001, -0.002)


def synthesise(loaded, truth=TRUTH, noise=0.0, tool=127.005, label=""):
    """A trial whose reading modes encode loaded-minus-truth, plus optional noise.

    Inverting the mode basis with zero drift:
        A1 = c + s      A2 = c - d - s
        B1 = c + d - s  B2 = c + s
    The noise term is added to the two 90-degree stations only, so it lands in the
    differential and symmetry channels without faking a drift the setup did not
    have.
    """
    common = loaded["TZ"] - truth["TZ"]
    symmetry = loaded["AY"] - truth["AY"]
    differential = loaded["AZ"] - truth["AZ"]

    return Trial.from_payload(
        {
            "machine": {"x": 120.101, "y": 328.785, "z": -474.627},
            "master": {"TZ": loaded["TZ"], "AY": loaded["AY"], "AZ": loaded["AZ"]},
            "readings": {
                "tool_output": tool,
                "A1": common + symmetry,
                "A2": common - differential - symmetry + noise,
                "B1": common + differential - symmetry + noise,
                "B2": common + symmetry,
            },
            "label": label,
        }
    )


def noisy_set(count=8, truth=TRUTH):
    """A realistic set: the loaded values move, and each round carries noise."""
    trials = []
    for index in range(count):
        offset = 0.01 * ((index % 4) - 1.5)
        loaded = {name: truth[name] + offset for name in PARAMETERS}
        trials.append(synthesise(loaded, truth, noise=NOISE[index % len(NOISE)]))
    return trials


class TestLockedValuesAreHeldExactly(unittest.TestCase):
    def test_a_locked_axis_is_returned_unchanged(self):
        pinned = 607.7000
        estimate = estimate_master_data(noisy_set(), locks=AxisLocks(TZ=pinned))
        self.assertEqual(estimate.master["TZ"], pinned)

    def test_a_locked_axis_has_no_uncertainty(self):
        """A lock is a statement of certainty, so an interval would be a lie."""
        estimate = estimate_master_data(noisy_set(), locks=AxisLocks(AZ=407.5000))
        self.assertEqual(estimate.standard_error["AZ"], 0.0)
        self.assertEqual(estimate.interval95["AZ"], [407.5000, 407.5000])

    def test_locking_all_three_returns_exactly_what_was_asked_for(self):
        locks = AxisLocks(TZ=1.0, AY=2.0, AZ=3.0)
        estimate = estimate_master_data(noisy_set(), locks=locks)
        self.assertEqual(estimate.master, {"TZ": 1.0, "AY": 2.0, "AZ": 3.0})
        self.assertEqual(estimate.free, [])

    def test_locking_reports_which_axes_are_held_and_which_were_fitted(self):
        estimate = estimate_master_data(
            noisy_set(), locks=AxisLocks(TZ=607.68, AZ=407.50)
        )
        self.assertEqual(estimate.locked, ["TZ", "AZ"])
        self.assertEqual(estimate.free, ["AY"])


class TestLockingDoesNotCorruptTheFreeAxes(unittest.TestCase):
    """The modes are orthogonal, so a lock on one axis cannot move another."""

    def test_free_axes_are_unchanged_by_a_lock_on_another_axis(self):
        trials = noisy_set()
        free = estimate_master_data(trials)
        locked = estimate_master_data(trials, locks=AxisLocks(TZ=607.9000))

        for name in ("AY", "AZ"):
            self.assertAlmostEqual(
                locked.master[name], free.master[name], places=12,
                msg=f"locking TZ moved {name}, so the elimination is leaking",
            )

    def test_a_badly_wrong_lock_does_not_flag_innocent_rows(self):
        """A wrong lock must not be blamed on the data.

        The locked mode's residual is shared by every round, so if it entered the
        outlier machinery it would either accuse everybody or inflate the robust
        scale until a genuinely bad round became invisible.
        """
        trials = noisy_set()
        locked = estimate_master_data(trials, locks=AxisLocks(TZ=999.0))
        self.assertEqual(locked.outliers, [])
        self.assertFalse(locked.inconsistent)

    def test_a_wrong_lock_still_lets_a_bad_row_be_found(self):
        trials = noisy_set(count=8)
        # Corrupt one round by 0.4 mm in the differential channel.
        bad = trials[5]
        trials[5] = Trial.from_payload(
            {
                "machine": bad.machine.to_dict(),
                "master": bad.master.to_dict(),
                "readings": {
                    "tool_output": bad.readings.tool_output,
                    "A1": bad.readings.A1,
                    "A2": bad.readings.A2,
                    "B1": bad.readings.B1 + 0.4,
                    "B2": bad.readings.B2,
                },
            }
        )
        estimate = estimate_master_data(trials, locks=AxisLocks(TZ=999.0))
        self.assertIn(6, estimate.outliers)


class TestDegreesOfFreedom(unittest.TestCase):
    def test_locking_an_axis_raises_the_degrees_of_freedom(self):
        """A locked axis is a constant, not an estimated parameter.

        Five cases give 15 rows.  Free: 15 - 3 = 12.  With TZ locked the fit uses
        only the 10 free rows and 2 parameters: 10 - 2 = 8.
        """
        trials = noisy_set(count=MIN_TEST_CASES)
        free = estimate_master_data(trials)
        locked = estimate_master_data(trials, locks=AxisLocks(TZ=607.681))

        self.assertEqual(free.degrees_of_freedom, 12)
        self.assertEqual(locked.degrees_of_freedom, 8)

    def test_two_locks_leave_a_one_parameter_problem(self):
        trials = noisy_set(count=MIN_TEST_CASES)
        estimate = estimate_master_data(
            trials, locks=AxisLocks(TZ=607.681, AZ=407.518)
        )
        # Five rows for the one free mode, one parameter.
        self.assertEqual(estimate.degrees_of_freedom, 4)
        self.assertEqual(len(estimate.free), 1)

    def test_locking_everything_leaves_no_degrees_of_freedom(self):
        estimate = estimate_master_data(
            noisy_set(), locks=AxisLocks(TZ=1.0, AY=2.0, AZ=3.0)
        )
        self.assertEqual(estimate.degrees_of_freedom, 0)


class TestLockDiagnostics(unittest.TestCase):
    """A lock that disagrees with the data must be reported, not absorbed."""

    def test_a_correct_lock_is_confirmed(self):
        trials = noisy_set()
        free = estimate_master_data(trials)
        estimate = estimate_master_data(
            trials, locks=AxisLocks(TZ=free.master["TZ"])
        )

        diagnostic = estimate.lock_diagnostics["TZ"]
        self.assertTrue(diagnostic["agrees"])
        self.assertLess(abs(diagnostic["t_statistic"]), LOCK_DISAGREEMENT_SIGMA)

    def test_a_wrong_lock_is_reported_in_sigma(self):
        trials = noisy_set()
        estimate = estimate_master_data(trials, locks=AxisLocks(TZ=607.8000))

        diagnostic = estimate.lock_diagnostics["TZ"]
        self.assertFalse(diagnostic["agrees"])
        self.assertGreater(abs(diagnostic["t_statistic"]), LOCK_DISAGREEMENT_SIGMA)
        self.assertIn("sigma", diagnostic["verdict"])

    def test_the_unconstrained_estimate_is_always_reported(self):
        """Without it the operator has nothing to compare the lock against."""
        trials = noisy_set()
        free = estimate_master_data(trials)
        estimate = estimate_master_data(trials, locks=AxisLocks(AY=280.6))

        self.assertAlmostEqual(
            estimate.lock_diagnostics["AY"]["free_estimate"],
            free.master["AY"],
            places=9,
        )
        self.assertGreater(estimate.lock_diagnostics["AY"]["standard_error"], 0.0)

    def test_a_wrong_lock_produces_an_operator_note(self):
        estimate = estimate_master_data(noisy_set(), locks=AxisLocks(AZ=407.9))
        joined = " ".join(estimate.notes)
        self.assertIn("AZ", joined)
        self.assertIn("locked", joined)

    def test_no_locks_means_no_diagnostics(self):
        estimate = estimate_master_data(noisy_set())
        self.assertEqual(estimate.lock_diagnostics, {})
        self.assertIsNone(estimate.lock_f_test)
        self.assertEqual(estimate.locked, [])

    def test_the_f_test_agrees_with_the_t_test_for_a_single_lock(self):
        """With one constraint, F = t^2.  If they disagree, one of them is wrong."""
        trials = noisy_set()
        estimate = estimate_master_data(trials, locks=AxisLocks(TZ=607.70))

        t_stat = estimate.lock_diagnostics["TZ"]["t_statistic"]
        f_stat = estimate.lock_f_test["statistic"]
        # Same disagreement, measured two ways: both must reach the same verdict.
        self.assertEqual(
            estimate.lock_f_test["acceptable"],
            estimate.lock_diagnostics["TZ"]["agrees"],
        )
        self.assertGreater(f_stat, 0.0)
        self.assertGreater(abs(t_stat), 0.0)

    def test_the_f_test_counts_the_constraints(self):
        estimate = estimate_master_data(
            noisy_set(), locks=AxisLocks(TZ=607.681, AZ=407.518)
        )
        self.assertEqual(estimate.lock_f_test["constraints"], 2)


class TestToolGeometry(unittest.TestCase):
    def test_the_tool_reading_is_never_fitted(self):
        """R is aliased with TZ, so claiming to solve for it would be dishonest."""
        estimate = estimate_master_data(
            noisy_set(), tool_lock=ToolLock(nominal=127.005)
        )
        self.assertNotIn("R", estimate.master)
        self.assertEqual(estimate.tool_diagnostics["aliased_with"], "TZ")

    def test_a_round_outside_the_band_is_named(self):
        trials = noisy_set(count=6)
        drifted = trials[3]
        trials[3] = Trial.from_payload(
            {
                "machine": drifted.machine.to_dict(),
                "master": drifted.master.to_dict(),
                "readings": {
                    "tool_output": 127.045,
                    "A1": drifted.readings.A1,
                    "A2": drifted.readings.A2,
                    "B1": drifted.readings.B1,
                    "B2": drifted.readings.B2,
                },
            }
        )

        estimate = estimate_master_data(
            trials, tool_lock=ToolLock(nominal=127.005, tolerance=0.005)
        )
        self.assertEqual(estimate.tool_diagnostics["out_of_tolerance"], [4])
        self.assertIn("4", " ".join(estimate.notes))

    def test_a_consistent_tool_passes(self):
        estimate = estimate_master_data(
            noisy_set(), tool_lock=ToolLock(nominal=127.005, tolerance=0.005)
        )
        self.assertEqual(estimate.tool_diagnostics["out_of_tolerance"], [])
        self.assertEqual(len(estimate.tool_diagnostics["cases"]), 8)

    def test_the_default_tolerance_is_used_when_none_is_given(self):
        estimate = estimate_master_data(
            noisy_set(), tool_lock=ToolLock(nominal=127.005)
        )
        self.assertEqual(
            estimate.tool_diagnostics["tolerance"], TOOL_LOCK_TOLERANCE_MM
        )

    def test_correlation_with_the_common_mode_is_detected(self):
        """A tool that grows with TZ is tool error masquerading as a Z datum error."""
        trials = []
        for index in range(8):
            offset = 0.01 * index
            loaded = {name: TRUTH[name] for name in PARAMETERS}
            # The loaded TZ stays put but the readings' common mode marches with R.
            trial = synthesise(loaded, TRUTH, tool=127.0 + offset)
            trials.append(
                Trial.from_payload(
                    {
                        "machine": trial.machine.to_dict(),
                        "master": trial.master.to_dict(),
                        "readings": {
                            "tool_output": 127.0 + offset,
                            "A1": trial.readings.A1 + offset,
                            "A2": trial.readings.A2 + offset,
                            "B1": trial.readings.B1 + offset,
                            "B2": trial.readings.B2 + offset,
                        },
                    }
                )
            )

        estimate = estimate_master_data(trials)
        diagnostics = estimate.tool_diagnostics
        self.assertTrue(diagnostics["correlated"])
        self.assertGreater(diagnostics["correlation_with_common_mode"], 0.9)
        self.assertIn("common mode", " ".join(estimate.notes))

    def test_the_correlation_check_runs_without_a_nominal(self):
        """It needs no declared value, so it is always worth running."""
        estimate = estimate_master_data(noisy_set())
        self.assertIn("correlation_with_common_mode", estimate.tool_diagnostics)
        self.assertFalse(estimate.tool_diagnostics["enabled"])

    def test_an_unvarying_tool_reading_cannot_be_correlated(self):
        estimate = estimate_master_data(noisy_set())
        self.assertIsNone(estimate.tool_diagnostics["correlation_with_common_mode"])
        self.assertFalse(estimate.tool_diagnostics["correlated"])


class TestNormalQuantile(unittest.TestCase):
    """The QQ chart needs an inverse normal CDF without a numerical library."""

    def test_the_median_maps_to_zero(self):
        self.assertAlmostEqual(normal_quantile(0.5), 0.0, places=3)

    def test_known_percentiles(self):
        self.assertAlmostEqual(normal_quantile(0.975), 1.960, places=2)
        self.assertAlmostEqual(normal_quantile(0.95), 1.645, places=2)
        self.assertAlmostEqual(normal_quantile(0.025), -1.960, places=2)

    def test_it_is_symmetric(self):
        for p in (0.1, 0.25, 0.4):
            self.assertAlmostEqual(
                normal_quantile(p), -normal_quantile(1 - p), places=6
            )

    def test_it_is_monotonic(self):
        values = [normal_quantile(p / 20) for p in range(1, 20)]
        self.assertEqual(values, sorted(values))


class TestChartDiagnostics(unittest.TestCase):
    """Every chart draws server-computed values, so the payload must be complete."""

    def setUp(self):
        self.estimate = estimate_master_data(noisy_set(count=7))
        self.diagnostics = self.estimate.diagnostics

    def test_one_residual_series_per_parameter(self):
        for name in PARAMETERS:
            self.assertEqual(len(self.diagnostics["residual_series"][name]), 7)

    def test_the_run_chart_has_a_point_per_case_and_control_limits(self):
        run = self.diagnostics["run_chart"]
        self.assertEqual(len(run["points"]), 7)
        self.assertEqual(len(run["limit_2sigma"]), 2)
        self.assertEqual(len(run["limit_3sigma"]), 2)
        # 3 sigma must be wider than 2 sigma, or the chart is misleading.
        self.assertLessEqual(run["limit_3sigma"][0], run["limit_2sigma"][0])
        self.assertGreaterEqual(run["limit_3sigma"][1], run["limit_2sigma"][1])

    def test_the_qq_plot_is_sorted_by_sample_value(self):
        samples = [point["sample"] for point in self.diagnostics["qq"]]
        self.assertEqual(samples, sorted(samples))

    def test_qq_theoretical_quantiles_are_increasing(self):
        theoretical = [point["theoretical"] for point in self.diagnostics["qq"]]
        self.assertEqual(theoretical, sorted(theoretical))

    def test_mode_bars_carry_all_four_modes(self):
        for row in self.diagnostics["mode_bars"]:
            for key in ("common", "differential", "symmetry", "drift"):
                self.assertIn(key, row)

    def test_parameter_bars_match_the_reported_answer(self):
        for bar in self.diagnostics["parameter_bars"]:
            self.assertEqual(bar["value"], self.estimate.master[bar["name"]])
            self.assertEqual(
                bar["standard_error"], self.estimate.standard_error[bar["name"]]
            )

    def test_locked_axes_are_marked_in_the_chart_payload(self):
        estimate = estimate_master_data(noisy_set(), locks=AxisLocks(AY=280.4))
        locked = {
            bar["name"]: bar["locked"] for bar in estimate.diagnostics["parameter_bars"]
        }
        self.assertTrue(locked["AY"])
        self.assertFalse(locked["TZ"])

    def test_every_charted_number_is_finite(self):
        """A single NaN silently blanks an SVG path, so this is worth asserting."""
        def walk(value):
            if isinstance(value, dict):
                for item in value.values():
                    walk(item)
            elif isinstance(value, list):
                for item in value:
                    walk(item)
            elif isinstance(value, float):
                self.assertTrue(math.isfinite(value), f"non-finite value: {value}")

        walk(self.diagnostics)


class TestServiceLockParsing(unittest.TestCase):
    """An empty input box must never be read as a lock at zero."""

    def setUp(self):
        self.service = CalibrationService(store=RunStore(directory=None))
        self.payload = {
            "test_cases": [trial_dict(trial) for trial in noisy_set(count=6)]
        }

    def test_no_locks_key_leaves_every_axis_free(self):
        result = self.service.estimate(dict(self.payload))
        self.assertEqual(result["estimate"]["locked"], [])

    def test_null_locks_leave_the_axis_free(self):
        result = self.service.estimate(
            {**self.payload, "locks": {"TZ": None, "AY": None, "AZ": None}}
        )
        self.assertEqual(result["estimate"]["locked"], [])

    def test_an_empty_string_leaves_the_axis_free(self):
        result = self.service.estimate({**self.payload, "locks": {"TZ": ""}})
        self.assertEqual(result["estimate"]["locked"], [])

    def test_a_numeric_string_locks_the_axis(self):
        result = self.service.estimate({**self.payload, "locks": {"TZ": "607.6810"}})
        self.assertEqual(result["estimate"]["locked"], ["TZ"])
        self.assertEqual(result["estimate"]["master"]["TZ"], 607.681)

    def test_a_non_numeric_lock_is_a_field_error(self):
        with self.assertRaises(ValidationError) as caught:
            self.service.estimate({**self.payload, "locks": {"TZ": "abc"}})
        self.assertIn("locks.TZ", caught.exception.fields)

    def test_an_unknown_axis_is_rejected(self):
        with self.assertRaises(ValidationError) as caught:
            self.service.estimate({**self.payload, "locks": {"XY": 1.0}})
        self.assertIn("locks.XY", caught.exception.fields)

    def test_a_tool_lock_is_parsed(self):
        result = self.service.estimate(
            {**self.payload, "tool_lock": {"nominal": 127.005, "tolerance": 0.004}}
        )
        diagnostics = result["estimate"]["tool_diagnostics"]
        self.assertTrue(diagnostics["enabled"])
        self.assertEqual(diagnostics["tolerance"], 0.004)

    def test_a_disabled_tool_lock_is_ignored(self):
        result = self.service.estimate(
            {
                **self.payload,
                "tool_lock": {"enabled": False, "nominal": 127.005},
            }
        )
        self.assertFalse(result["estimate"]["tool_diagnostics"]["enabled"])

    def test_a_negative_tool_nominal_is_rejected(self):
        with self.assertRaises(ValidationError) as caught:
            self.service.estimate({**self.payload, "tool_lock": {"nominal": -1.0}})
        self.assertIn("tool_lock.nominal", caught.exception.fields)

    def test_a_zero_tolerance_is_rejected(self):
        with self.assertRaises(ValidationError) as caught:
            self.service.estimate(
                {**self.payload, "tool_lock": {"nominal": 127.0, "tolerance": 0}}
            )
        self.assertIn("tool_lock.tolerance", caught.exception.fields)

    def test_the_toolkit_conventions_are_served(self):
        result = self.service.estimate(dict(self.payload))
        toolkit = result["toolkit"]
        self.assertEqual(toolkit["tir_to_radial"], 0.5)
        self.assertAlmostEqual(toolkit["repeatability_divisor"], math.sqrt(2.0))
        self.assertAlmostEqual(toolkit["units"]["thou"], 1000.0 / 25.4)


def trial_dict(trial):
    """Serialise a Trial back to the payload shape the service parses."""
    return {
        "machine": trial.machine.to_dict(),
        "master": trial.master.to_dict(),
        "readings": {
            "tool_output": trial.readings.tool_output,
            "A1": trial.readings.A1,
            "A2": trial.readings.A2,
            "B1": trial.readings.B1,
            "B2": trial.readings.B2,
        },
    }


if __name__ == "__main__":
    unittest.main()
