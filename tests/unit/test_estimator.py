"""Tests for the joint master-data estimator.

The point of these tests is that the estimator must be right for reasons, not
right by coincidence.  So they check the structural properties of the method
(orthogonality, exact recovery on noise-free data, convergence of the interval
as data accumulate, robustness to a bad row) rather than pinning outputs to
numbers a refactor would break.
"""

from __future__ import annotations

import math
import unittest

from src.calibration.estimator import (
    HUBER_K,
    MIN_CASES_FOR_OUTLIER_FLAG,
    MIN_TEST_CASES,
    OUTLIER_FLOOR_MM,
    SIGMA_FLOOR,
    MODES,
    PARAMETERS,
    decompose_readings,
    estimate_master_data,
)
from src.calibration.models import Trial, ValidationError


def make_trial(tz, ay, az, tool=127.005, a1=0.0, a2=0.0, b1=0.0, b2=0.0, label=""):
    return Trial.from_payload(
        {
            "machine": {"x": 120.101, "y": 328.785, "z": -474.627},
            "master": {"TZ": tz, "AY": ay, "AZ": az},
            "readings": {
                "tool_output": tool,
                "A1": a1,
                "A2": a2,
                "B1": b1,
                "B2": b2,
            },
            "label": label,
        }
    )


class TestModeDecomposition(unittest.TestCase):
    """The basis must be orthogonal, or attributing modes double-counts."""

    def test_basis_vectors_are_mutually_orthogonal(self):
        basis = {
            "common": (0.25, 0.25, 0.25, 0.25),
            "differential": (0.0, -0.5, 0.5, 0.0),
            "symmetry": (0.25, -0.25, -0.25, 0.25),
            "drift": (-1.0, 0.0, 0.0, 1.0),
        }
        names = list(basis)
        for i, first in enumerate(names):
            for second in names[i + 1:]:
                dot = sum(a * b for a, b in zip(basis[first], basis[second]))
                self.assertAlmostEqual(
                    dot, 0.0, places=12,
                    msg=f"{first} and {second} are not orthogonal",
                )

    def test_decomposition_matches_the_documented_expressions(self):
        modes = decompose_readings(0.00, 0.15, 0.13, 0.00)
        self.assertAlmostEqual(modes.common, (0.00 + 0.15 + 0.13 + 0.00) / 4)
        self.assertAlmostEqual(modes.differential, (0.13 - 0.15) / 2)
        self.assertAlmostEqual(modes.symmetry, ((0.00 + 0.00) - (0.15 + 0.13)) / 4)
        self.assertAlmostEqual(modes.drift, 0.00 - 0.00)

    def test_differential_matches_the_spreadsheet_centerline(self):
        # Cell B20 of the VMX workbook: (measurement@+90 - measurement@-90)/2
        modes = decompose_readings(0.0, 0.15, 0.13, 0.0)
        self.assertAlmostEqual(modes.differential, -0.010, places=9)

    def test_pure_datum_shift_shows_only_in_the_common_mode(self):
        modes = decompose_readings(0.05, 0.05, 0.05, 0.05)
        self.assertAlmostEqual(modes.common, 0.05)
        self.assertAlmostEqual(modes.differential, 0.0)
        self.assertAlmostEqual(modes.symmetry, 0.0)

    def test_pure_rotary_offset_does_not_leak_into_the_datum_mode(self):
        modes = decompose_readings(0.0, -0.02, 0.02, 0.0)
        self.assertAlmostEqual(modes.common, 0.0)
        self.assertAlmostEqual(modes.differential, 0.02)

    def test_repeated_station_disagreement_is_treated_as_noise(self):
        modes = decompose_readings(0.0, 0.1, 0.1, 0.03)
        self.assertAlmostEqual(modes.drift, 0.03)
        self.assertAlmostEqual(modes.sigma, 0.03 / math.sqrt(2.0))

    def test_sigma_never_collapses_to_zero(self):
        modes = decompose_readings(0.1, 0.1, 0.1, 0.1)
        self.assertGreater(modes.sigma, 0.0)


class TestExactRecovery(unittest.TestCase):
    """On noise-free data the fit must return the truth exactly."""

    def test_recovers_truth_from_noise_free_cases(self):
        truth = {"TZ": 607.681, "AY": 280.405, "AZ": 407.518}
        # Each case loads a different wrong value; the reading reports the error.
        trials = []
        for offset in (0.000, 0.050, -0.030, 0.020, -0.045):
            loaded = {name: truth[name] + offset for name in PARAMETERS}
            # Build readings whose modes equal the loaded-minus-truth errors.
            trials.append(
                _synthesise(loaded, truth)
            )

        estimate = estimate_master_data(trials)
        for name in PARAMETERS:
            self.assertAlmostEqual(
                estimate.master[name], truth[name], places=9,
                msg=f"{name} not recovered exactly",
            )

    def test_zero_readings_mean_the_loaded_values_are_the_truth(self):
        trials = [make_trial(607.681, 280.405, 407.518) for _ in range(5)]
        estimate = estimate_master_data(trials)
        self.assertAlmostEqual(estimate.master["TZ"], 607.681, places=9)
        self.assertAlmostEqual(estimate.master["AY"], 280.405, places=9)
        self.assertAlmostEqual(estimate.master["AZ"], 407.518, places=9)

    def test_residuals_vanish_on_consistent_data(self):
        trials = [make_trial(607.681, 280.405, 407.518) for _ in range(6)]
        estimate = estimate_master_data(trials)
        self.assertLess(estimate.rmse, 1e-12)
        self.assertLess(estimate.max_abs_residual, 1e-12)


class TestUncertainty(unittest.TestCase):
    def test_each_case_contributes_three_observation_equations(self):
        trials = [make_trial(607.681, 280.405, 407.518) for _ in range(5)]
        estimate = estimate_master_data(trials)
        self.assertEqual(estimate.observations, 15)
        self.assertEqual(estimate.degrees_of_freedom, 12)

    def test_the_default_minimum_leaves_real_degrees_of_freedom(self):
        # Three rounds would give dof 6 on paper but no redundancy per parameter;
        # the default exists so the intervals reported are meaningful.
        trials = [make_trial(607.681, 280.405, 407.518) for _ in range(MIN_TEST_CASES)]
        estimate = estimate_master_data(trials)
        self.assertGreater(estimate.degrees_of_freedom, 0)

    def test_more_test_cases_shrink_the_interval(self):
        """Repeated measurement of one truth must converge as rounds accumulate.

        The noise pattern here repeats with period 4 rather than trending, so
        every additional round samples the same distribution. A monotonic drift
        in the readings would be a real changing geometry, and widening the
        interval would then be the correct response -- which is why the fixture
        must not contain one.
        """
        noise = (0.000, 0.004, -0.003, 0.002)

        def spread(count):
            trials = [
                make_trial(
                    607.681, 280.405, 407.518,
                    a1=0.0,
                    a2=0.15 + noise[i % len(noise)],
                    b1=0.13,
                    b2=noise[(i + 2) % len(noise)],
                )
                for i in range(count)
            ]
            est = estimate_master_data(trials)
            low, high = est.interval95["AZ"]
            return high - low

        narrow = spread(20)
        wide = spread(5)
        self.assertLess(narrow, wide, "adding test cases must tighten the interval")

    def test_noisy_rounds_widen_the_interval(self):
        clean = [
            make_trial(607.681, 280.405, 407.518, a1=0.0, a2=0.15, b1=0.13, b2=0.001)
            for _ in range(5)
        ]
        noisy = [
            make_trial(607.681, 280.405, 407.518, a1=0.0, a2=0.15, b1=0.13, b2=0.06 * (i % 2 or 1))
            for i in range(5)
        ]
        clean_est = estimate_master_data(clean)
        noisy_est = estimate_master_data(noisy)
        self.assertLessEqual(
            clean_est.standard_error["AZ"], noisy_est.standard_error["AZ"] + 1e-12
        )

    def test_interval_brackets_the_point_estimate(self):
        trials = [
            make_trial(607.681, 280.405, 407.518, a1=0.0, a2=0.15 + 0.01 * i, b1=0.13, b2=0.002 * i)
            for i in range(5)
        ]
        estimate = estimate_master_data(trials)
        for name in PARAMETERS:
            low, high = estimate.interval95[name]
            self.assertLessEqual(low, estimate.master[name])
            self.assertLessEqual(estimate.master[name], high)


class TestRobustness(unittest.TestCase):
    def test_one_mis_keyed_row_does_not_hijack_the_answer(self):
        good = [
            make_trial(607.681, 280.405, 407.518, a1=0.0, a2=0.15, b1=0.13, b2=0.002)
            for _ in range(6)
        ]
        clean_estimate = estimate_master_data(good)

        # An operator types 1.5 instead of 0.15 in one row.
        polluted = list(good)
        polluted.append(
            make_trial(607.681, 280.405, 407.518, a1=0.0, a2=1.5, b1=0.13, b2=0.002)
        )
        robust_estimate = estimate_master_data(polluted)

        drift = abs(robust_estimate.master["AZ"] - clean_estimate.master["AZ"])
        self.assertLess(
            drift, 0.05,
            "a single fat-fingered entry moved the estimate too far",
        )

    def test_the_bad_row_is_reported_not_hidden(self):
        trials = [
            make_trial(607.681, 280.405, 407.518, a1=0.0, a2=0.15, b1=0.13, b2=0.002)
            for _ in range(6)
        ]
        trials.append(
            make_trial(607.681, 280.405, 407.518, a1=0.0, a2=1.5, b1=0.13, b2=0.002)
        )
        estimate = estimate_master_data(trials)
        self.assertIn(7, estimate.outliers)
        self.assertTrue(
            any("disagree" in note for note in estimate.notes),
            "the operator was not told a test case was down-weighted",
        )

    def test_down_weighted_case_carries_a_weight_below_one(self):
        trials = [
            make_trial(607.681, 280.405, 407.518, a1=0.0, a2=0.15, b1=0.13, b2=0.002)
            for _ in range(6)
        ]
        trials.append(
            make_trial(607.681, 280.405, 407.518, a1=0.0, a2=1.5, b1=0.13, b2=0.002)
        )
        estimate = estimate_master_data(trials)
        bad = next(c for c in estimate.per_case if c["position"] == 7)
        self.assertLess(bad["weight"], 1.0)

    def test_most_rows_disagreeing_is_a_set_problem_not_a_row_problem(self):
        """An outlier is a minority. If the majority "disagrees", blame the set.

        Real failure this caught: five rounds whose readings agreed to two
        microns got three of them flagged, because the loaded AZ was varying by
        0.150 mm between rounds while the readings barely moved. Naming three of
        five rows tells the operator nothing actionable; naming the pattern does.
        """
        trials = [
            make_trial(607.681, 280.405, 407.518, a1=0, a2=0.150, b1=0.130, b2=0.000),
            make_trial(607.681, 280.405, 407.668, a1=0, a2=0.152, b1=0.130, b2=0.002),
            make_trial(607.681, 280.390, 407.668, a1=0, a2=0.148, b1=0.131, b2=0.001),
            make_trial(607.681, 280.390, 407.688, a1=0, a2=0.151, b1=0.129, b2=0.002),
            make_trial(607.681, 280.400, 407.668, a1=0, a2=0.149, b1=0.130, b2=0.001),
        ]
        estimate = estimate_master_data(trials)
        self.assertTrue(estimate.inconsistent)
        self.assertEqual(
            estimate.outliers, [],
            "rows were accused when the whole set was the problem",
        )
        self.assertTrue(
            any("No single row can be blamed" in note for note in estimate.notes)
        )

    def test_a_genuine_minority_outlier_is_still_named(self):
        # The set-level guard must not swallow a real single bad row.
        trials = [
            make_trial(607.681, 280.405, 407.518, a1=0, a2=0.150, b1=0.130, b2=0.001)
            for _ in range(6)
        ]
        trials.append(
            make_trial(607.681, 280.405, 407.518, a1=0, a2=1.5, b1=0.130, b2=0.001)
        )
        estimate = estimate_master_data(trials)
        self.assertFalse(estimate.inconsistent)
        self.assertEqual(estimate.outliers, [7])

    def test_flagged_rows_never_reach_half_the_set(self):
        trials = [
            make_trial(607.681, 280.405, 407.518, a1=0, a2=0.150, b1=0.130, b2=0.001)
            for _ in range(3)
        ]
        trials += [
            make_trial(607.681, 280.405, 407.518, a1=0, a2=1.5 + 0.1 * i, b1=0.130, b2=0.001)
            for i in range(3)
        ]
        estimate = estimate_master_data(trials)
        self.assertLess(
            len(estimate.outliers), len(trials) / 2,
            "flagging reached or exceeded half the set",
        )

    def test_worst_row_is_named_first(self):
        trials = [
            make_trial(607.681, 280.405, 407.518, a1=0, a2=0.150, b1=0.130, b2=0.001)
            for _ in range(8)
        ]
        trials.append(
            make_trial(607.681, 280.405, 407.518, a1=0, a2=0.9, b1=0.130, b2=0.001)
        )
        trials.append(
            make_trial(607.681, 280.405, 407.518, a1=0, a2=3.0, b1=0.130, b2=0.001)
        )
        estimate = estimate_master_data(trials)
        self.assertTrue(estimate.outliers, "no row flagged at all")
        self.assertEqual(
            estimate.outliers[0], 10,
            f"worst row not listed first: {estimate.outliers}",
        )

    def test_clean_data_is_neither_flagged_nor_called_inconsistent(self):
        trials = [
            make_trial(607.681, 280.405, 407.518, a1=0, a2=0.150, b1=0.130, b2=0.001)
            for _ in range(6)
        ]
        estimate = estimate_master_data(trials)
        self.assertEqual(estimate.outliers, [])
        self.assertFalse(estimate.inconsistent)

    def test_micron_scatter_is_never_flagged_however_significant_it_looks(self):
        """Statistical significance is not physical significance.

        With tight repeatability the robust scale gets very small, so a row
        differing by two microns can exceed the sigma threshold. Two microns is
        one dial-indicator division. Sending the operator back to re-probe over
        it destroys trust in the tool, so an absolute floor gates the flag.
        """
        trials = [
            make_trial(607.681, 280.405, 407.518, a1=0, a2=0.150, b1=0.130, b2=0.000),
            make_trial(607.681, 280.405, 407.518, a1=0, a2=0.152, b1=0.130, b2=0.002),
            make_trial(607.681, 280.405, 407.518, a1=0, a2=0.148, b1=0.131, b2=0.001),
            make_trial(607.681, 280.405, 407.518, a1=0, a2=0.151, b1=0.129, b2=0.002),
            make_trial(607.681, 280.405, 407.518, a1=0, a2=0.149, b1=0.130, b2=0.001),
        ]
        estimate = estimate_master_data(trials)
        self.assertEqual(
            estimate.outliers, [],
            "indicator-resolution scatter was reported as a bad row",
        )
        self.assertFalse(estimate.inconsistent)

    def test_the_floor_is_one_indicator_division_not_an_arbitrary_number(self):
        self.assertEqual(OUTLIER_FLOOR_MM, 2 * SIGMA_FLOOR)

    def test_a_row_wrong_by_millimetres_still_gets_flagged(self):
        # The floor must not become a blanket amnesty.
        trials = [
            make_trial(607.681, 280.405, 407.518, a1=0, a2=0.150, b1=0.130, b2=0.001)
            for _ in range(6)
        ]
        trials.append(
            make_trial(607.681, 280.405, 407.518, a1=0, a2=0.850, b1=0.130, b2=0.001)
        )
        estimate = estimate_master_data(trials)
        self.assertEqual(estimate.outliers, [7])

    def test_ordinary_scatter_is_not_reported_as_bad_data(self):
        """Real workbook rounds differ from each other; that is not an outlier.

        The robust scale is estimated from the rows being judged, so a threshold
        set too tight accuses ordinary scatter and sends the operator back to
        re-probe rounds that were fine.
        """
        trials = [
            make_trial(607.681, 280.405, 407.518, a1=0.00, a2=0.150, b1=0.130, b2=0.000),
            make_trial(607.681, 280.405, 407.518, a1=0.00, a2=0.152, b1=0.130, b2=0.002),
            make_trial(607.681, 280.405, 407.518, a1=0.00, a2=0.148, b1=0.131, b2=0.001),
            make_trial(607.681, 280.405, 407.518, a1=0.00, a2=0.151, b1=0.129, b2=0.002),
            make_trial(607.681, 280.405, 407.518, a1=0.00, a2=0.149, b1=0.130, b2=0.001),
        ]
        estimate = estimate_master_data(trials)
        self.assertEqual(
            estimate.outliers, [],
            "normal scatter was reported as bad data",
        )

    def test_below_the_flagging_threshold_the_silence_is_explained(self):
        # Reachable only by a caller lowering min_cases deliberately.
        trials = [
            make_trial(607.681, 280.405, 407.518, a1=0.0, a2=0.15, b1=0.13, b2=0.02)
            for _ in range(3)
        ]
        estimate = estimate_master_data(trials, min_cases=3)
        self.assertTrue(
            any("no row can be judged an outlier" in note for note in estimate.notes),
            "silence about outliers was not explained",
        )

    def test_down_weighting_protects_a_fit_even_without_an_accusation(self):
        clean = [
            make_trial(607.681, 280.405, 407.518, a1=0.0, a2=0.15, b1=0.13, b2=0.002)
            for _ in range(3)
        ]
        baseline = estimate_master_data(clean, min_cases=3)

        polluted = clean[:2] + [
            make_trial(607.681, 280.405, 407.518, a1=0.0, a2=2.0, b1=0.13, b2=0.002)
        ]
        estimate = estimate_master_data(polluted, min_cases=3)
        self.assertLess(
            abs(estimate.master["AZ"] - baseline.master["AZ"]), 0.6,
            "a wild row moved a minimal fit almost unchecked",
        )

    def test_a_sloppy_round_is_trusted_less_than_a_tight_one(self):
        # Same reported centerline, but one round's zero station repeats badly.
        tight = make_trial(607.681, 280.405, 407.518, a1=0.0, a2=0.15, b1=0.13, b2=0.0)
        sloppy = make_trial(607.681, 280.405, 407.518, a1=0.0, a2=0.15, b1=0.13, b2=0.08)
        tight_modes = decompose_readings(0.0, 0.15, 0.13, 0.0)
        sloppy_modes = decompose_readings(0.0, 0.15, 0.13, 0.08)
        self.assertLess(tight_modes.sigma, sloppy_modes.sigma)

        estimate = estimate_master_data([tight, sloppy, tight, tight, tight, tight])
        self.assertTrue(any("drift" in note for note in estimate.notes))


class TestGuardsAndReporting(unittest.TestCase):
    def test_fewer_than_the_minimum_is_rejected(self):
        trials = [
            make_trial(607.681, 280.405, 407.518)
            for _ in range(MIN_TEST_CASES - 1)
        ]
        with self.assertRaises(ValidationError) as ctx:
            estimate_master_data(trials)
        self.assertIn("test_cases", ctx.exception.fields)

    def test_default_minimum_is_five(self):
        self.assertEqual(MIN_TEST_CASES, 5)

    def test_default_minimum_exceeds_the_parameter_count(self):
        # Three rounds is the algebraic minimum; the default is deliberately
        # higher so the fit has redundancy to spend on uncertainty and on
        # identifying a bad row.
        self.assertGreater(MIN_TEST_CASES, len(PARAMETERS))

    def test_outlier_flagging_is_live_at_the_default_minimum(self):
        self.assertLessEqual(MIN_CASES_FOR_OUTLIER_FLAG, MIN_TEST_CASES)

    def test_cases_without_full_master_data_are_excluded_with_a_note(self):
        trials = [make_trial(607.681, 280.405, 407.518) for _ in range(5)]
        partial = Trial.from_payload(
            {
                "machine": {"x": 120.101, "y": 328.785, "z": -474.627},
                "master": {"TZ": 607.681},
                "readings": {
                    "tool_output": 127.005,
                    "A1": 0.0, "A2": 0.1, "B1": 0.1, "B2": 0.0,
                },
            }
        )
        estimate = estimate_master_data(trials + [partial])
        self.assertEqual(estimate.test_cases_used, 5)
        self.assertTrue(any("all three loaded values" in n for n in estimate.notes))

    def test_no_master_data_at_all_is_a_clear_error(self):
        trials = [
            Trial.from_payload(
                {
                    "machine": {"x": 1.0, "y": 2.0, "z": 3.0},
                    "readings": {
                        "tool_output": 127.005,
                        "A1": 0.0, "A2": 0.1, "B1": 0.1, "B2": 0.0,
                    },
                }
            )
            for _ in range(6)
        ]
        with self.assertRaises(ValidationError):
            estimate_master_data(trials)

    def test_every_parameter_is_observable_from_normal_data(self):
        trials = [
            make_trial(607.681, 280.405, 407.518, a1=0.01 * i, a2=0.15, b1=0.13, b2=0.01 * i)
            for i in range(6)
        ]
        estimate = estimate_master_data(trials)
        for name in PARAMETERS:
            self.assertTrue(estimate.observable[name], f"{name} reported unobservable")

    def test_delta_is_relative_to_the_most_recent_loaded_values(self):
        trials = [
            make_trial(607.681, 280.405, 407.518),
            make_trial(607.681, 280.405, 407.518),
            make_trial(607.681, 280.405, 407.518),
            make_trial(607.681, 280.405, 407.518),
            make_trial(607.700, 280.405, 407.518),
        ]
        estimate = estimate_master_data(trials)
        self.assertAlmostEqual(
            estimate.delta["TZ"], estimate.master["TZ"] - 607.700, places=9
        )

    def test_report_names_every_parameter_and_mode(self):
        trials = [make_trial(607.681, 280.405, 407.518) for _ in range(5)]
        estimate = estimate_master_data(trials)
        for name in PARAMETERS:
            self.assertIn(name, estimate.master)
            self.assertIn(name, estimate.standard_error)
            self.assertIn(name, estimate.interval95)
        for case in estimate.per_case:
            for mode in ("common", "differential", "symmetry", "drift"):
                self.assertIn(mode, case["modes"])

    def test_mode_mapping_is_the_documented_physical_one(self):
        self.assertEqual(MODES["AZ"], "differential")
        self.assertEqual(MODES["TZ"], "common")
        self.assertEqual(MODES["AY"], "symmetry")

    def test_unlimited_test_cases(self):
        trials = [
            make_trial(607.681, 280.405, 407.518,
                       a1=0.0, a2=0.15, b1=0.13, b2=0.001 * (i % 5))
            for i in range(400)
        ]
        estimate = estimate_master_data(trials)
        self.assertEqual(estimate.test_cases_used, 400)
        self.assertEqual(estimate.observations, 1200)


class TestHistoricalData(unittest.TestCase):
    """Against the real trials extracted from Centerline_Hurco 4th AXIS.xlsx."""

    # (A1, A2, B1, B2, TZ, AY, AZ) from the workbook rows.
    ROWS = [
        (0.00, 0.15, 0.13, 0.00, 607.681, 280.405, 407.518),
        (0.00, 0.16, 0.13, 0.02, 607.681, 280.405, 407.668),
        (0.10, 0.15, 0.13, 0.13, 607.681, 280.390, 407.668),
        (0.20, 0.16, 0.18, 0.25, 607.681, 280.390, 407.688),
        (0.30, 0.28, 0.30, 0.34, 607.661, 280.390, 407.668),
        (0.40, 0.38, 0.40, 0.38, 607.661, 280.400, 407.668),
    ]

    def _trials(self):
        return [
            make_trial(tz, ay, az, a1=a1, a2=a2, b1=b1, b2=b2, label=f"trial {i}")
            for i, (a1, a2, b1, b2, tz, ay, az) in enumerate(self.ROWS, start=1)
        ]

    def test_fit_lands_near_the_workbook_master_values(self):
        estimate = estimate_master_data(self._trials())
        # The workbook's own values sit in a tight band; the fit must land in it.
        self.assertAlmostEqual(estimate.master["TZ"], 607.67, delta=0.3)
        self.assertAlmostEqual(estimate.master["AY"], 280.40, delta=0.3)
        self.assertAlmostEqual(estimate.master["AZ"], 407.66, delta=0.3)

    def test_fit_reports_real_uncertainty_on_real_data(self):
        estimate = estimate_master_data(self._trials())
        self.assertGreater(estimate.degrees_of_freedom, 0)
        for name in PARAMETERS:
            self.assertGreater(estimate.standard_error[name], 0.0)

    def test_historical_first_trial_centerline_is_ten_microns(self):
        modes = decompose_readings(*self.ROWS[0][:4])
        self.assertAlmostEqual(modes.differential, -0.010, places=9)

    def test_fit_is_reproducible(self):
        first = estimate_master_data(self._trials())
        second = estimate_master_data(self._trials())
        self.assertEqual(first.master, second.master)


def _synthesise(loaded, truth):
    """Build a trial whose reading modes encode loaded-minus-truth exactly.

    Inverting the mode basis:
        A1 = c + s        A2 = c - d - s
        B1 = c + d - s    B2 = c + s
    with drift 0, so the round reads as noise-free.
    """
    common = loaded["TZ"] - truth["TZ"]
    symmetry = loaded["AY"] - truth["AY"]
    differential = loaded["AZ"] - truth["AZ"]

    a1 = common + symmetry
    a2 = common - differential - symmetry
    b1 = common + differential - symmetry
    b2 = common + symmetry

    return make_trial(
        loaded["TZ"], loaded["AY"], loaded["AZ"],
        a1=a1, a2=a2, b1=b1, b2=b2,
    )


if __name__ == "__main__":
    unittest.main()
