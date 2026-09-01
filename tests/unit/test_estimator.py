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
    CONVENTION_LEVERAGE_MIN,
    DUAL_FIT_SSR_RATIO_THRESHOLD,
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


class TestDualFitSignGate(unittest.TestCase):
    """The differential-sign gate must test what it claims and nothing else.

    A swapped A2/B1 pair is the estimator's worst blind spot: the drift mode is
    untouched, chi2/dof stays near 1, and leave-one-out passes, so a wrong AZ
    grades trustworthy.  These tests pin the gate's preconditions, because a gate
    that fires without evidence is as harmful as one that never fires.
    """

    TRUTH = {"TZ": 607.681, "AY": 280.405, "AZ": 407.518}

    # Period-4 noise: repeats rather than trends, so it never looks like drift.
    NOISE = [
        (0.000, 0.002, -0.001, 0.001),
        (0.001, -0.002, 0.002, 0.000),
        (0.000, 0.001, -0.002, 0.001),
        (-0.001, 0.002, 0.001, -0.001),
    ]

    def _rounds(self, loaded_values, flip=False, noisy=True):
        """Build rounds from loaded values, optionally with A2/B1 swapped."""
        trials = []
        for index, loaded in enumerate(loaded_values):
            common = loaded["TZ"] - self.TRUTH["TZ"]
            symmetry = loaded["AY"] - self.TRUTH["AY"]
            differential = loaded["AZ"] - self.TRUTH["AZ"]
            a1 = common + symmetry
            a2 = common - differential - symmetry
            b1 = common + differential - symmetry
            b2 = common + symmetry
            if noisy:
                noise = self.NOISE[index % len(self.NOISE)]
                a1 += noise[0]
                a2 += noise[1]
                b1 += noise[2]
                b2 += noise[3]
            if flip:
                a2, b1 = b1, a2
            trials.append(
                make_trial(
                    loaded["TZ"], loaded["AY"], loaded["AZ"],
                    a1=a1, a2=a2, b1=b1, b2=b2,
                )
            )
        return trials

    def _varied_az(self, count, step=0.030):
        return [
            {
                "TZ": self.TRUTH["TZ"],
                "AY": self.TRUTH["AY"],
                "AZ": self.TRUTH["AZ"] + step * i,
            }
            for i in range(count)
        ]

    def test_tz_leverage_does_not_licence_a_differential_sign_verdict(self):
        """100 microns of TZ spread says nothing about the AZ sign.

        The headline leverage ratio is a MAX over the three axes, so gating on it
        let a set with identical loaded AZ through: the flip was untestable while
        both flag arms were live on pure noise, which is the one route to failing
        an answer for no reason at all.
        """
        loaded = [
            {
                "TZ": self.TRUTH["TZ"] + 0.100 * i / 4.0,
                "AY": self.TRUTH["AY"],
                "AZ": self.TRUTH["AZ"],
            }
            for i in range(5)
        ]
        estimate = estimate_master_data(self._rounds(loaded))
        convention = estimate.validation["convention"]
        dual = estimate.validation["dual_fit_sign"]

        self.assertGreaterEqual(
            convention["leverage_ratio"], CONVENTION_LEVERAGE_MIN,
            "fixture no longer carries the TZ leverage this test is about",
        )
        self.assertLess(convention["leverage_by_axis"]["AZ"], CONVENTION_LEVERAGE_MIN)
        self.assertFalse(
            dual["assessed"],
            "the gate claimed to have tested a differential sign it cannot see",
        )
        self.assertFalse(dual["flagged"])
        self.assertIsNone(dual["ssr_ratio"])

    def test_an_exact_fit_with_too_few_rounds_is_unassessed_not_passed(self):
        """No statistic could be formed, so there is nothing to pass on.

        Under three rounds the correlation is undefined, and an exact fit leaves
        the SSR at the floor with no ratio.  Reporting that as a pass counted
        zero evidence towards "N of M checks passed".
        """
        loaded = self._varied_az(2, step=0.050)
        estimate = estimate_master_data(self._rounds(loaded, noisy=False), min_cases=2)
        dual = estimate.validation["dual_fit_sign"]

        self.assertIsNone(dual["ssr_ratio"])
        self.assertIsNone(dual["correlation"])
        self.assertFalse(
            dual["assessed"],
            "a check that measured nothing was reported as assessed",
        )
        self.assertFalse(dual["flagged"])

        check = next(
            c for c in estimate.validation["verdict"]["checks"]
            if c["name"] == "Differential sign not inverted"
        )
        self.assertFalse(check["assessed"])
        self.assertNotIn(
            check,
            [
                c for c in estimate.validation["verdict"]["checks"]
                if c["pass"] and c["assessed"]
            ],
            "the unmeasured check was counted as evidence for the answer",
        )

    def test_az_only_ssr_ratio_is_sharper_than_the_all_rows_ratio(self):
        """The TZ and AY rows are identical under both models, so they dilute.

        The design is identity-diagonal: the fit separates per axis and those
        rows contribute the same constant to numerator and denominator, pulling
        the ratio toward 1.0 and blunting the threshold.
        """
        trials = self._rounds(self._varied_az(6), flip=True)
        estimate = estimate_master_data(trials)
        dual = estimate.validation["dual_fit_sign"]
        self.assertTrue(dual["assessed"])
        az_ratio = dual["ssr_ratio"]

        # Recompute the OLD statistic (every row, base weights) on the same fits.
        all_rows_ratio = self._all_rows_ratio(trials)

        self.assertLess(
            az_ratio, all_rows_ratio,
            "the AZ-only ratio is not sharper than the diluted one",
        )
        self.assertLess(az_ratio, DUAL_FIT_SSR_RATIO_THRESHOLD)

    def _all_rows_ratio(self, trials):
        """The pre-fix statistic: weighted SSR over every row of both fits."""
        from src.calibration.estimator import (
            MODE_NOISE_GAIN,
            MODES,
            _fit_modes,
            decompose_readings,
            pooled_sigma,
        )

        repeatability = pooled_sigma(
            [t.readings.B2 - t.readings.A1 for t in trials]
        )
        sigma_floor = max(0.5 * repeatability, SIGMA_FLOOR)

        rows, targets, sigmas, labels, loaded_az = [], [], [], [], {}
        for position, trial in enumerate(trials, start=1):
            modes = decompose_readings(
                trial.readings.A1, trial.readings.A2,
                trial.readings.B1, trial.readings.B2,
                sigma_floor=sigma_floor,
            )
            mode_values = modes.to_dict()
            loaded = {name: float(getattr(trial.master, name)) for name in PARAMETERS}
            loaded_az[position] = loaded["AZ"]
            for index, name in enumerate(PARAMETERS):
                row = [0.0, 0.0, 0.0]
                row[index] = 1.0
                rows.append(row)
                targets.append(loaded[name] - mode_values[MODES[name]])
                sigmas.append(
                    max(modes.sigma * MODE_NOISE_GAIN[MODES[name]], SIGMA_FLOOR)
                )
                labels.append((position, name))

        flipped = [
            2.0 * loaded_az[position] - target if name == "AZ" else target
            for target, (position, name) in zip(targets, labels)
        ]
        normal = _fit_modes(rows, targets, sigmas, labels, {})
        reflected = _fit_modes(rows, flipped, sigmas, labels, {})
        return reflected.weighted_ssr_all / normal.weighted_ssr_all

    def test_a_genuine_flip_with_real_az_leverage_is_flagged(self):
        estimate = estimate_master_data(self._rounds(self._varied_az(6), flip=True))
        dual = estimate.validation["dual_fit_sign"]
        self.assertTrue(dual["assessed"])
        self.assertTrue(dual["flagged"], "a swapped A2/B1 set was not caught")
        self.assertIn("A2/B1 swapped", dual["note"])
        self.assertNotEqual(estimate.validation["verdict"]["grade"], "trustworthy")

    def test_a_clean_set_with_real_az_leverage_is_not_flagged(self):
        estimate = estimate_master_data(self._rounds(self._varied_az(6)))
        dual = estimate.validation["dual_fit_sign"]
        self.assertTrue(
            dual["assessed"],
            "real AZ leverage was present, so the gate should have run",
        )
        self.assertFalse(
            dual["flagged"],
            f"a clean set was accused of a swapped setup: {dual['note']}",
        )
        self.assertGreaterEqual(dual["ssr_ratio"], DUAL_FIT_SSR_RATIO_THRESHOLD)

    def test_every_reported_statistic_is_json_safe(self):
        """No inf and no NaN: both serialise to literals no JSON parser accepts."""
        for flip in (False, True):
            estimate = estimate_master_data(self._rounds(self._varied_az(6), flip=flip))
            dual = estimate.validation["dual_fit_sign"]
            for key in ("ssr_ratio", "correlation", "ssr_normal", "ssr_flipped"):
                value = dual[key]
                if value is not None:
                    self.assertTrue(
                        math.isfinite(value),
                        f"{key} came back non-finite on flip={flip}",
                    )

    def test_a_non_self_verifying_set_can_never_grade_trustworthy(self):
        """Why the separate grade cap on convention leverage was dead code.

        "Convention self-checkable" is pass: False whenever the geometry cannot
        check itself, which puts at least one entry in `failed`, and a trustworthy
        grade requires `failed` to be empty.  So the set lands in a provisional or
        worse branch before any cap could run, and the cap duplicated a decision
        the checks list already makes.
        """
        loaded = [
            {"TZ": self.TRUTH["TZ"], "AY": self.TRUTH["AY"], "AZ": self.TRUTH["AZ"]}
            for _ in range(6)
        ]
        estimate = estimate_master_data(self._rounds(loaded))
        verdict = estimate.validation["verdict"]
        convention = estimate.validation["convention"]

        self.assertFalse(convention["self_verifying"])
        self.assertFalse(convention["blocked_by_signs"])
        check = next(
            c for c in verdict["checks"] if c["name"] == "Convention self-checkable"
        )
        self.assertFalse(check["pass"])
        self.assertNotEqual(verdict["grade"], "trustworthy")
        self.assertIn(
            "convention self-checkable",
            (verdict["headline"] + " " + verdict["detail"]).lower(),
            "the reason was not named to the operator",
        )


class TestSystematicBiasIsRefused(unittest.TestCase):
    """The defect: a REPEATABLE error is invisible to every scatter-based check.

    Measured against the independent physics simulator (tests/simulation/machine.py,
    which never imports the estimator), a 10,000-case sweep graded 1,122 of 9,997
    answers `trustworthy` while being wrong by more than 25 microns.  Isolating by
    error source, 60 trials each, 10 rounds, 5 micron dial noise:

        error source              certified-wrong   worst error
        none (IDEAL)                    0/60              0 um
        tool length error 30 um        35/60             32 um
        eccentricity 50 um             15/60             28 um
        angle stop error 0.2 deg       28/60            338 um

    All three offenders bias every round IDENTICALLY, so they add no round-to-round
    scatter: chi2/dof stays near 1, reproducibility looks fine, leave-one-out
    passes.  The intuition is backwards from the usual one -- random error is safe
    because the tool sees it and widens its intervals, while repeatable error is
    dangerous precisely because it is invisible to every check built on spread.

    These tests work in mode space rather than through the simulator, because the
    mode a given physical fault lands on is measured there and asserted here: each
    test names the fault, the mode it enters, and the magnitude.
    """

    TRUTH = {"TZ": 607.681, "AY": 280.405, "AZ": 407.518}

    def _rounds(self, bias_common=0.0, bias_symmetry=0.0, bias_differential=0.0,
                spread=0.010):
        """Six rounds carrying a CONSTANT bias on the named modes.

        The loaded values are varied about the truth, as an operator's would be,
        and `spread` is kept deliberately small (10 microns) relative to the biases
        under test: a bias smaller than the range that was exercised leaves the
        answer inside that range and is genuinely undetectable from four readings,
        which is a limit of the physics rather than of the check.  See
        LOADED_BRACKET_SIGMA.

        A small repeating jitter keeps the drift mode non-degenerate so the pooled
        sigma is a measured number rather than the floor.
        """
        trials = []
        for index, step in enumerate((-1.0, -0.6, -0.2, 0.2, 0.6, 1.0)):
            loaded = {
                "TZ": self.TRUTH["TZ"] + spread * step,
                "AY": self.TRUTH["AY"] - spread * step,
                "AZ": self.TRUTH["AZ"] + spread * step,
            }
            common = loaded["TZ"] - self.TRUTH["TZ"] + bias_common
            symmetry = loaded["AY"] - self.TRUTH["AY"] + bias_symmetry
            differential = loaded["AZ"] - self.TRUTH["AZ"] + bias_differential
            jitter = 0.0005 * ((index % 3) - 1)
            trials.append(
                make_trial(
                    loaded["TZ"], loaded["AY"], loaded["AZ"],
                    a1=common + symmetry + jitter,
                    a2=common - differential - symmetry + jitter,
                    b1=common + differential - symmetry + jitter,
                    b2=common + symmetry + jitter,
                )
            )
        return trials

    def _bracket_check(self, estimate):
        return next(
            check
            for check in estimate.validation["verdict"]["checks"]
            if check["name"] == "Answer sits inside the values actually tried"
        )

    def test_clean_data_is_still_certified(self):
        """The false-positive guard: honest data must still be usable.

        A tool that refuses everything drives the dishonest rate to zero and is
        worthless, because the operator stops reading it.  This is the test that
        stops the bias checks from being tightened into that.
        """
        estimate = estimate_master_data(self._rounds())

        for name in PARAMETERS:
            self.assertAlmostEqual(
                estimate.master[name], self.TRUTH[name], places=4,
                msg=f"{name} should be recovered exactly on unbiased data",
            )
        self.assertTrue(
            self._bracket_check(estimate)["pass"],
            "clean data was flagged as sitting outside its own loaded range",
        )
        self.assertEqual(
            estimate.validation["verdict"]["grade"], "trustworthy",
            "clean data must still be certified, or the tool is useless",
        )

    def test_a_constant_tool_length_error_is_refused_not_certified(self):
        """DEFECT 1: a tool error that never moves defeats the tool-geometry check.

        A wrong reference tool length is perfectly aliased with TZ -- it shifts all
        four readings equally, which is exactly the common mode -- and the estimator
        already knows this, refusing to fit R and reporting only its correlation
        with the common mode.  But that check asks whether R MOVED.  A tool measured
        once and reused is constant across every round, so there is no correlation
        to find, `spread` is zero, and "Tool geometry held still" passes on its
        merits: the geometry WAS held still, at the wrong value.

        30 microns of constant tool error, and the bias lands entirely on TZ.
        """
        estimate = estimate_master_data(self._rounds(bias_common=0.030))

        self.assertAlmostEqual(
            estimate.master["TZ"] - self.TRUTH["TZ"], -0.030, places=4,
            msg="the tool error should land wholly on TZ via the common mode",
        )
        self.assertAlmostEqual(
            estimate.master["AZ"], self.TRUTH["AZ"], places=4,
            msg="a common-mode bias must not touch the differential",
        )

        # The point of the defect: the scatter-based checks see nothing wrong.
        consistency = estimate.validation["consistency"]
        self.assertTrue(
            consistency["consistent"],
            "chi2/dof is expected to look FINE here -- that is the defect",
        )

        check = self._bracket_check(estimate)
        self.assertTrue(check["assessed"])
        self.assertFalse(
            check["pass"],
            "a 30 um constant tool error was certified: this is the defect",
        )
        self.assertIn("TZ", estimate.validation["loaded_bracket"]["axes_outside"])
        self.assertNotEqual(estimate.validation["verdict"]["grade"], "trustworthy")

    def test_an_eccentric_feature_is_refused_not_certified(self):
        """DEFECT 2: the +/-90 differencing does not cancel eccentricity.

        The documentation claims the halved difference cancels a once-per-rev term.
        Measured against the independent simulator, a 50 micron eccentric feature
        enters the differential as `eccentricity_mm * cos(phase)`:

            phase deg     differential um
                 0                  0.0
                30                -25.0
                90                -50.0

        So it cancels only at 90 and 270 degrees and leaks FULLY at phase zero.  A
        50 micron eccentric feature therefore puts up to 50 microns straight into
        AZ on an otherwise perfect machine, identically every round.
        """
        estimate = estimate_master_data(self._rounds(bias_differential=0.050))

        self.assertAlmostEqual(
            estimate.master["AZ"] - self.TRUTH["AZ"], -0.050, places=4,
            msg="the eccentric term should land wholly on AZ via the differential",
        )

        consistency = estimate.validation["consistency"]
        self.assertTrue(
            consistency["consistent"],
            "chi2/dof is expected to look FINE here -- that is the defect",
        )

        check = self._bracket_check(estimate)
        self.assertTrue(check["assessed"])
        self.assertFalse(
            check["pass"],
            "a 50 um eccentric feature was certified: this is the defect",
        )
        self.assertIn("AZ", estimate.validation["loaded_bracket"]["axes_outside"])
        self.assertNotEqual(estimate.validation["verdict"]["grade"], "trustworthy")

    def test_an_angular_stop_error_is_refused_not_certified(self):
        """DEFECT 3: the mode basis never corrects for the actual station angles.

        The estimator assumes stations at exactly 0/-90/+90.  Measured against the
        independent simulator, a 0.2 degree stop error on the +/-90 pair enters
        scaled by the lever arm and lands on the common and symmetry modes with
        OPPOSITE signs, leaving the differential untouched:

            lever arm    common mode    symmetry mode    differential
              50 mm        -87.3 um        +87.3 um           0.0 um
             200 mm       -349.1 um       +349.1 um           0.0 um

        So TZ and AY are corrupted while AZ -- the axis the halved difference is
        built for -- comes out clean.  `models.py` records the per-station angle and
        warns past ANGLE_TOLERANCE_DEG, but nothing downstream ever read it.

        This models the 50 mm case: 87 microns, the same every round.
        """
        estimate = estimate_master_data(
            self._rounds(bias_common=-0.087, bias_symmetry=0.087)
        )

        self.assertAlmostEqual(
            estimate.master["TZ"] - self.TRUTH["TZ"], 0.087, places=4,
            msg="a stop error should bias TZ through the common mode",
        )
        self.assertAlmostEqual(
            estimate.master["AZ"], self.TRUTH["AZ"], places=4,
            msg="a stop error leaves the differential, and so AZ, untouched",
        )

        consistency = estimate.validation["consistency"]
        self.assertTrue(
            consistency["consistent"],
            "chi2/dof is expected to look FINE here -- that is the defect",
        )

        check = self._bracket_check(estimate)
        self.assertTrue(check["assessed"])
        self.assertFalse(
            check["pass"],
            "an 87 um angular stop error was certified: this is the defect",
        )
        self.assertNotEqual(estimate.validation["verdict"]["grade"], "trustworthy")

    def test_a_recorded_off_station_angle_is_reported(self):
        """The recorded angles models.py already validates now reach the verdict.

        `Readings.angles` and `off_nominal_stations()` existed and were validated
        against ANGLE_TOLERANCE_DEG, but no consumer looked at the result, so a
        violated precondition reached the operator as silence.
        """
        trials = self._rounds()
        payload = trials[2].readings
        moved = type(payload)(
            tool_output=payload.tool_output,
            A1=payload.A1, A2=payload.A2, B1=payload.B1, B2=payload.B2,
            angles={"A1": 0.0, "A2": -90.0, "B1": 90.35, "B2": 0.0},
        )
        trials[2] = type(trials[2])(
            machine=trials[2].machine,
            master=trials[2].master,
            readings=moved,
            label=trials[2].label,
        )

        estimate = estimate_master_data(trials)
        stations = estimate.validation["station_angles"]

        self.assertTrue(stations["assessed"])
        self.assertFalse(stations["on_station"])
        self.assertIn(3, stations["rounds_off_station"])
        self.assertAlmostEqual(stations["worst_deviation_deg"], 0.35, places=6)

        check = next(
            c for c in estimate.validation["verdict"]["checks"]
            if c["name"] == "Stations probed on 0/-90/+90"
        )
        self.assertFalse(check["pass"])
        self.assertNotEqual(estimate.validation["verdict"]["grade"], "trustworthy")

    def test_the_bias_checks_do_not_fire_on_a_locked_axis(self):
        """A locked axis was never fitted, so no bias can have displaced it."""
        from src.calibration.estimator import AxisLocks

        locked_at = self.TRUTH["AZ"] + 0.080
        estimate = estimate_master_data(
            self._rounds(), locks=AxisLocks(AZ=locked_at)
        )

        entry = estimate.validation["loaded_bracket"]["by_axis"]["AZ"]
        self.assertTrue(entry["locked"])
        self.assertFalse(
            entry["assessed"],
            "a locked axis must not be judged for extrapolation: it was not fitted",
        )
        self.assertNotIn(
            "AZ", estimate.validation["loaded_bracket"]["axes_outside"]
        )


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
