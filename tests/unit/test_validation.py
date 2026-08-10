"""Tests for the weighting fix, the validation statistics, and the adjust module.

The first class here is a regression test for a real, reported defect, and it is
the most important test in this file: the tool told a machinist it knew the answer
to +/-3.3 microns from five rounds that disagreed with each other by 250 microns.

The cause was weighting each round by its own single drift reading. One round
repeated its zero station exactly, so its sigma hit the 1 micron instrument floor,
its weight became 1e6 against 556 for the sloppiest round, and the fit collapsed
onto it. The reported uncertainty was the correct standard error of a fit that had
thrown away four of its five rounds.

Everything else here exists so that answer can be checked rather than believed.
"""

from __future__ import annotations

import math
import unittest

from src.calibration.estimator import (
    CHI2_ACCEPTABLE,
    LOO_RATIO_LIMIT,
    POOLED_SIGMA_FRACTION,
    SIGMA_FLOOR,
    PARAMETERS,
    AxisLocks,
    decompose_readings,
    estimate_master_data,
    evaluate_candidate,
    pooled_sigma,
    predict_readings,
)
from src.calibration.models import Trial, ValidationError
from src.calibration.service import CalibrationService
from src.calibration.store import RunStore


TRUTH = {"TZ": 607.681, "AY": 280.405, "AZ": 407.518}

#: The exact five rounds the defect was reported with.  Round 1 has drift 0.000,
#: which is what triggered the runaway weight.
REPORTED_ROWS = [
    (607.681, 280.405, 407.518, 0.000, 0.000, 0.150, 0.130, 0.000),
    (607.681, 280.405, 407.668, 0.000, 0.000, 0.160, 0.130, 0.020),
    (607.681, 280.390, 407.518, 0.100, 0.090, 0.150, 0.130, 0.130),
    (607.681, 280.405, 407.688, 0.200, 0.210, 0.160, 0.180, 0.250),
    (607.661, 280.390, 407.668, 0.300, 0.280, 0.280, 0.300, 0.340),
]


def build(rows):
    return [
        Trial.from_payload(
            {
                "machine": {"x": tz, "y": ay, "z": az},
                "master": {"TZ": tz, "AY": ay, "AZ": az},
                "readings": {
                    "tool_output": r,
                    "A1": a1,
                    "A2": a2,
                    "B1": b1,
                    "B2": b2,
                },
            }
        )
        for tz, ay, az, r, a1, a2, b1, b2 in rows
    ]


def consistent_rows(count=7, noise_scale=1.0):
    """Rounds that genuinely measure the same geometry, with small honest noise.

    The loaded values move round to round (otherwise nothing is observable) and the
    noise pattern repeats rather than trending, so every round samples the same
    distribution.
    """
    pattern = (0.001, -0.002, 0.0015, -0.001, 0.002, -0.0015, 0.001)
    offsets = (0.0, 0.02, -0.015, 0.01, -0.005, 0.025, -0.02, 0.015, -0.01, 0.005)
    rows = []
    for index in range(count):
        offset = offsets[index % len(offsets)]
        tz = TRUTH["TZ"] + offset
        ay = TRUTH["AY"] + offset / 2
        az = TRUTH["AZ"] - offset
        common = tz - TRUTH["TZ"]
        symmetry = ay - TRUTH["AY"]
        differential = az - TRUTH["AZ"]
        noise = pattern[index % len(pattern)] * noise_scale
        rows.append(
            (
                tz,
                ay,
                az,
                127.005,
                common + symmetry,
                common - differential - symmetry + noise,
                common + differential - symmetry + noise,
                common + symmetry + noise / 2,
            )
        )
    return rows


class TestOneRoundCannotDominateTheFit(unittest.TestCase):
    """Regression: a round that repeated its zero exactly took over the fit.

    sigma_i = |drift_i| / sqrt(2) is a variance estimate with ONE degree of
    freedom; its own relative standard error is sqrt(2), i.e. 141%.  Trusting it
    absolutely means a lucky zero buys near-infinite weight.
    """

    def setUp(self):
        self.trials = build(REPORTED_ROWS)
        self.estimate = estimate_master_data(self.trials)

    def test_pooled_sigma_has_n_degrees_of_freedom(self):
        drifts = [row[7] - row[4] for row in REPORTED_ROWS]
        expected = math.sqrt(sum(d * d for d in drifts) / (2 * len(drifts)))
        self.assertAlmostEqual(pooled_sigma(drifts), expected, places=12)

    def test_a_zero_drift_round_no_longer_gets_a_runaway_weight(self):
        """Weights must be comparable.  Before the fix: 1e6 against 556."""
        pooled = pooled_sigma([row[7] - row[4] for row in REPORTED_ROWS])
        floor = max(POOLED_SIGMA_FRACTION * pooled, SIGMA_FLOOR)

        sigmas = [
            decompose_readings(row[4], row[5], row[6], row[7], sigma_floor=floor).sigma
            for row in REPORTED_ROWS
        ]
        weights = [1.0 / (s * s) for s in sigmas]
        spread = max(weights) / min(weights)

        # 1/POOLED_SIGMA_FRACTION^2 is the most the floor can buy any round.
        self.assertLessEqual(spread, 1.0 / (POOLED_SIGMA_FRACTION ** 2) * 25)
        self.assertLess(spread, 100, f"weight spread {spread:.0f} is still extreme")

    def test_the_zero_drift_round_is_floored_at_the_pooled_fraction(self):
        pooled = pooled_sigma([row[7] - row[4] for row in REPORTED_ROWS])
        floor = max(POOLED_SIGMA_FRACTION * pooled, SIGMA_FLOOR)
        modes = decompose_readings(0.0, 0.150, 0.130, 0.0, sigma_floor=floor)
        self.assertEqual(modes.drift, 0.0)
        self.assertAlmostEqual(modes.sigma, floor, places=12)
        self.assertGreater(modes.sigma, SIGMA_FLOOR)

    def test_the_standard_error_is_no_longer_absurdly_tight(self):
        """The reported SE must be commensurate with the actual scatter.

        Before the fix: RMSE 0.1062 mm with SE 0.0033 mm -- a factor of 32.  A
        standard error thirty times smaller than the residuals it came from is not
        a confidence interval, it is an artefact.
        """
        ratio = self.estimate.rmse / self.estimate.standard_error["TZ"]
        self.assertLess(ratio, 6.0, f"RMSE is {ratio:.1f}x the standard error")

    def test_the_single_round_sigma_floor_is_unchanged_for_one_round(self):
        """With no set to pool against, the instrument resolution is still right."""
        modes = decompose_readings(0.0, 0.150, 0.130, 0.0)
        self.assertAlmostEqual(modes.sigma, SIGMA_FLOOR, places=12)

    def test_pooled_sigma_of_nothing_is_the_instrument_floor(self):
        self.assertEqual(pooled_sigma([]), SIGMA_FLOOR)


class TestConsistency(unittest.TestCase):
    """Reduced chi-square, the Birge ratio, and the inflated error bar."""

    def test_reported_data_is_flagged_inconsistent(self):
        estimate = estimate_master_data(build(REPORTED_ROWS))
        consistency = estimate.validation["consistency"]
        self.assertGreater(consistency["reduced_chi_square"], CHI2_ACCEPTABLE[1])
        self.assertFalse(consistency["consistent"])
        self.assertTrue(consistency["inflated"])

    def test_consistent_data_is_not_inflated(self):
        estimate = estimate_master_data(build(consistent_rows()))
        consistency = estimate.validation["consistency"]
        self.assertTrue(consistency["consistent"])
        self.assertEqual(consistency["inflation"], 1.0)

    def test_the_birge_ratio_is_the_root_of_reduced_chi_square(self):
        estimate = estimate_master_data(build(REPORTED_ROWS))
        consistency = estimate.validation["consistency"]
        self.assertAlmostEqual(
            consistency["birge_ratio"],
            math.sqrt(consistency["reduced_chi_square"]),
            places=12,
        )

    def test_the_birge_inflation_is_carried_by_the_internal_error_already(self):
        """The inflation is applied ONCE, in the covariance.

        This test used to assert external == internal * inflation, which was the
        double count: `_fit_modes` already scales the covariance by reduced
        chi-square, so multiplying by birge = sqrt(reduced) again raised the same
        disagreement to the power 1.5 (5.9x on top of a bar that had already
        absorbed the factor).  The reported factor is still surfaced, because the
        UI names it and the operator is owed the number -- it is now the factor the
        internal bar already carries rather than an extra one applied on top.
        """
        estimate = estimate_master_data(build(REPORTED_ROWS))
        consistency = estimate.validation["consistency"]
        self.assertGreater(consistency["inflation"], 1.0)
        for name in PARAMETERS:
            self.assertAlmostEqual(
                estimate.standard_error_external[name],
                estimate.standard_error[name],
                places=12,
            )

    def test_the_external_error_is_never_narrower_than_the_internal_one(self):
        for rows in (REPORTED_ROWS, consistent_rows()):
            estimate = estimate_master_data(build(rows))
            for name in PARAMETERS:
                self.assertGreaterEqual(
                    estimate.standard_error_external[name],
                    estimate.standard_error[name] - 1e-15,
                )

    def test_the_external_interval_brackets_the_estimate(self):
        estimate = estimate_master_data(build(REPORTED_ROWS))
        for name in PARAMETERS:
            low, high = estimate.interval95_external[name]
            self.assertLessEqual(low, estimate.master[name])
            self.assertGreaterEqual(high, estimate.master[name])

    def test_the_external_interval_is_never_narrower_than_the_internal_one(self):
        """Never narrower, on any data -- the operator is told to decide on it.

        Asserted as ">=" rather than ">" because the inflation now lives in the
        covariance, so on a disagreeing set the two intervals coincide instead of
        the external one being a second multiple of the first.  The direction is
        what matters and it is the one that was actually broken: both intervals used
        to be formed on DIFFERENT dof (effective for internal, the fit's 3N-3 for
        external), so the figure labelled "widened for disagreement" came out 21%
        TIGHTER than the internal one whenever the inflation was about 1.0.
        """
        for rows in (REPORTED_ROWS, consistent_rows()):
            estimate = estimate_master_data(build(rows))
            for name in PARAMETERS:
                internal = estimate.interval95[name]
                external = estimate.interval95_external[name]
                self.assertGreaterEqual(
                    external[1] - external[0],
                    (internal[1] - internal[0]) - 1e-15,
                )

    def test_a_locked_axis_keeps_a_point_interval_when_inflated(self):
        estimate = estimate_master_data(
            build(REPORTED_ROWS), locks=AxisLocks(TZ=607.681)
        )
        self.assertEqual(estimate.interval95_external["TZ"], [607.681, 607.681])


class TestVarianceComponents(unittest.TestCase):
    """Repeatability within a round is not the same thing as agreement between."""

    def test_reported_data_shows_reproducibility_far_worse_than_repeatability(self):
        estimate = estimate_master_data(build(REPORTED_ROWS))
        components = estimate.validation["variance_components"]
        self.assertGreater(components["ratio"], components["ratio_limit"])
        self.assertFalse(components["stable"])

    def test_consistent_data_is_called_stable(self):
        estimate = estimate_master_data(build(consistent_rows()))
        self.assertTrue(estimate.validation["variance_components"]["stable"])

    def test_repeatability_equals_the_pooled_drift_sigma(self):
        estimate = estimate_master_data(build(REPORTED_ROWS))
        expected = pooled_sigma([row[7] - row[4] for row in REPORTED_ROWS])
        self.assertAlmostEqual(
            estimate.validation["variance_components"]["repeatability"],
            expected,
            places=12,
        )

    def test_the_variance_component_is_never_negative(self):
        """A between-round excess below zero is zero, not a negative variance."""
        for rows in (REPORTED_ROWS, consistent_rows(), consistent_rows(5)):
            estimate = estimate_master_data(build(rows))
            self.assertGreaterEqual(
                estimate.validation["variance_components"]["reproducibility"], 0.0
            )

    def test_the_f_test_is_reported_with_its_own_critical_value(self):
        estimate = estimate_master_data(build(REPORTED_ROWS))
        components = estimate.validation["variance_components"]
        self.assertIsNotNone(components["f_statistic"])
        self.assertGreater(components["f_critical"], 0.0)


class TestCrossValidation(unittest.TestCase):
    """Hold a round back, predict it from the others, and compare."""

    def test_reported_data_fails_to_predict_a_held_out_round(self):
        estimate = estimate_master_data(build(REPORTED_ROWS))
        cv = estimate.validation["cross_validation"]
        self.assertTrue(cv["available"])
        self.assertGreater(cv["ratio"], LOO_RATIO_LIMIT)
        self.assertFalse(cv["trustworthy"])

    def test_consistent_data_predicts_a_held_out_round(self):
        estimate = estimate_master_data(build(consistent_rows()))
        cv = estimate.validation["cross_validation"]
        self.assertLess(cv["ratio"], LOO_RATIO_LIMIT)
        self.assertTrue(cv["trustworthy"])

    def test_every_round_is_scored(self):
        rows = consistent_rows(6)
        estimate = estimate_master_data(build(rows))
        cv = estimate.validation["cross_validation"]
        self.assertEqual(len(cv["per_round"]), 6)
        self.assertTrue(all(entry["predictable"] for entry in cv["per_round"]))

    def test_the_worst_round_is_named(self):
        estimate = estimate_master_data(build(REPORTED_ROWS))
        worst = estimate.validation["cross_validation"]["worst"]
        self.assertIn(worst["position"], range(1, 6))
        self.assertGreater(worst["error"], 0.0)

    def test_the_miss_is_scored_against_measurement_noise(self):
        """The yardstick must be the noise, not a variance-explained ratio.

        Predictive R-squared was tried and rejected: it compares against "just
        average the rounds", which is an excellent null model when every round
        measures the same unchanging truth -- so clean data scored below zero and a
        perfectly consistent set was failed.
        """
        estimate = estimate_master_data(build(consistent_rows()))
        cv = estimate.validation["cross_validation"]
        self.assertGreater(cv["expected_error"], 0.0)
        self.assertAlmostEqual(
            cv["ratio"], cv["rms_error"] / cv["expected_error"], places=12
        )

    def test_a_locked_axis_is_not_cross_validated(self):
        """A locked axis is not fitted, so predicting it says nothing."""
        estimate = estimate_master_data(
            build(consistent_rows()), locks=AxisLocks(TZ=TRUTH["TZ"])
        )
        for entry in estimate.validation["cross_validation"]["per_round"]:
            self.assertNotIn("TZ", entry["per_parameter"])


class TestPredictionInterval(unittest.TestCase):
    def test_the_prediction_interval_is_wider_than_the_confidence_interval(self):
        """It has to be: it carries the process noise as well as the fit error."""
        for rows in (REPORTED_ROWS, consistent_rows()):
            estimate = estimate_master_data(build(rows))
            prediction = estimate.validation["prediction"]
            for name in PARAMETERS:
                confidence = estimate.interval95[name]
                predicted = prediction["interval"][name]
                self.assertGreaterEqual(
                    predicted[1] - predicted[0],
                    confidence[1] - confidence[0] - 1e-12,
                    f"{name} prediction interval is not wider",
                )

    def test_the_prediction_band_is_physically_plausible(self):
        """Regression: this once reported +/-7 mm for a 27 micron process.

        The weighted variance scale was passed where a millimetre sigma belonged.
        That quantity is dimensionless -- residuals over their sigmas -- so the band
        came out three orders of magnitude too wide: absurd, but not obviously so at
        a glance.
        """
        estimate = estimate_master_data(build(REPORTED_ROWS))
        prediction = estimate.validation["prediction"]
        for name in PARAMETERS:
            half = prediction["half_width"][name]
            self.assertLess(half, 1.0, f"{name} prediction half width is {half} mm")
            self.assertGreater(half, 0.0)

    def test_the_residual_sigma_is_in_millimetres(self):
        """The reading sigma is the pooled repeatability, in mm."""
        estimate = estimate_master_data(build(REPORTED_ROWS))
        sigma = estimate.validation["prediction"]["reading_sigma"]
        # Comparable with the repeatability it came from.
        repeatability = estimate.validation["variance_components"]["repeatability"]
        self.assertAlmostEqual(sigma, repeatability, places=6)

    def test_a_locked_axis_predicts_itself_exactly(self):
        estimate = estimate_master_data(
            build(consistent_rows()), locks=AxisLocks(AZ=407.5)
        )
        self.assertEqual(
            estimate.validation["prediction"]["interval"]["AZ"], [407.5, 407.5]
        )


class TestVerdict(unittest.TestCase):
    def test_reported_data_is_not_trustworthy(self):
        estimate = estimate_master_data(build(REPORTED_ROWS))
        verdict = estimate.validation["verdict"]
        self.assertEqual(verdict["grade"], "not trustworthy")
        self.assertLess(verdict["checks_passed"], verdict["checks_total"])

    def test_consistent_data_is_trustworthy(self):
        estimate = estimate_master_data(build(consistent_rows()))
        verdict = estimate.validation["verdict"]
        self.assertEqual(verdict["grade"], "trustworthy")
        self.assertEqual(verdict["checks_passed"], verdict["checks_total"])

    def test_every_check_carries_a_statistic(self):
        estimate = estimate_master_data(build(REPORTED_ROWS))
        for check in estimate.validation["verdict"]["checks"]:
            self.assertTrue(check["name"])
            self.assertTrue(check["statistic"])
            self.assertIsInstance(check["pass"], bool)

    def test_the_grade_cannot_be_good_while_a_check_fails(self):
        """The whole point: a green headline over a red check destroys trust."""
        for rows in (REPORTED_ROWS, consistent_rows(), consistent_rows(5)):
            estimate = estimate_master_data(build(rows))
            verdict = estimate.validation["verdict"]
            failed = [c for c in verdict["checks"] if not c["pass"]]
            if failed:
                self.assertNotEqual(verdict["grade"], "trustworthy")

    def test_the_tool_correlation_is_one_of_the_checks(self):
        estimate = estimate_master_data(build(REPORTED_ROWS))
        names = [c["name"] for c in estimate.validation["verdict"]["checks"]]
        self.assertIn("Tool geometry held still", names)


class TestForwardModel(unittest.TestCase):
    """predict_readings must be the exact inverse of decompose_readings."""

    def test_predicted_readings_decompose_back_to_the_input(self):
        candidate = {"TZ": 607.681, "AY": 280.405, "AZ": 407.518}
        loaded = {"TZ": 607.700, "AY": 280.395, "AZ": 407.530}
        predicted = predict_readings(candidate, loaded)
        modes = decompose_readings(
            predicted["A1"], predicted["A2"], predicted["B1"], predicted["B2"]
        )
        self.assertAlmostEqual(modes.common, loaded["TZ"] - candidate["TZ"], places=12)
        self.assertAlmostEqual(modes.symmetry, loaded["AY"] - candidate["AY"], places=12)
        self.assertAlmostEqual(
            modes.differential, loaded["AZ"] - candidate["AZ"], places=12
        )

    def test_a_prediction_has_no_drift(self):
        predicted = predict_readings(TRUTH, {"TZ": 1.0, "AY": 2.0, "AZ": 3.0})
        self.assertAlmostEqual(predicted["B2"] - predicted["A1"], 0.0, places=12)

    def test_matching_candidate_and_loaded_predicts_zero_readings(self):
        predicted = predict_readings(TRUTH, dict(TRUTH))
        for value in predicted.values():
            self.assertAlmostEqual(value, 0.0, places=12)


class TestAdjustModule(unittest.TestCase):
    def setUp(self):
        self.rows = consistent_rows(6)
        self.trials = build(self.rows)
        self.estimate = estimate_master_data(self.trials)

    def test_the_fitted_answer_is_acceptable_to_the_adjust_module(self):
        """The two must agree: the fit's own answer cannot fail its own check."""
        result = evaluate_candidate(self.trials, self.estimate.master)
        self.assertTrue(result["available"])
        self.assertTrue(
            result["acceptable"],
            f"the fitted values were rejected: {result['reading']}",
        )

    def test_moving_a_value_increases_the_miss(self):
        base = evaluate_candidate(self.trials, self.estimate.master)
        moved = evaluate_candidate(
            self.trials, {**self.estimate.master, "TZ": self.estimate.master["TZ"] + 0.05}
        )
        self.assertGreater(moved["rms_error"], base["rms_error"])

    def test_a_large_move_is_rejected(self):
        moved = evaluate_candidate(
            self.trials, {**self.estimate.master, "AZ": self.estimate.master["AZ"] + 0.2}
        )
        self.assertFalse(moved["acceptable"])
        self.assertTrue(moved["cases_outside_noise"])

    def test_the_miss_scales_with_the_move(self):
        """A 50 micron move must move the readings by about 50 microns."""
        moved = evaluate_candidate(
            self.trials, {**self.estimate.master, "TZ": self.estimate.master["TZ"] + 0.05}
        )
        self.assertAlmostEqual(moved["rms_error"], 0.05, delta=0.01)

    def test_every_round_is_reported_with_all_four_stations(self):
        result = evaluate_candidate(self.trials, self.estimate.master)
        self.assertEqual(len(result["per_case"]), len(self.rows))
        for entry in result["per_case"]:
            for station in ("A1", "A2", "B1", "B2"):
                self.assertIn(station, entry["predicted"])
                self.assertIn(station, entry["measured"])
                self.assertIn(station, entry["error"])

    def test_the_error_is_measured_minus_predicted(self):
        result = evaluate_candidate(self.trials, self.estimate.master)
        for entry in result["per_case"]:
            for station in ("A1", "A2", "B1", "B2"):
                self.assertAlmostEqual(
                    entry["error"][station],
                    entry["measured"][station] - entry["predicted"][station],
                    places=12,
                )

    def test_the_fit_cannot_be_beaten_by_hand(self):
        """Least squares minimises this, so no nudge should lower the RMS.

        Checks the two modules really are the same physics: if a hand-set value
        beat the fit, one of them would be wrong.
        """
        base = evaluate_candidate(self.trials, self.estimate.master)["rms_error"]
        for name in PARAMETERS:
            for step in (-0.002, -0.0005, 0.0005, 0.002):
                candidate = {
                    **self.estimate.master,
                    name: self.estimate.master[name] + step,
                }
                nudged = evaluate_candidate(self.trials, candidate)["rms_error"]
                self.assertGreaterEqual(
                    nudged, base - 1e-9, f"{name} {step:+} beat the fit"
                )

    def test_no_anchored_case_reports_unavailable(self):
        bare = Trial.from_payload(
            {
                "machine": {"x": 1.0, "y": 2.0, "z": 3.0},
                "readings": {
                    "tool_output": 127.0,
                    "A1": 0.0,
                    "A2": 0.0,
                    "B1": 0.0,
                    "B2": 0.0,
                },
            }
        )
        result = evaluate_candidate([bare], TRUTH)
        self.assertFalse(result["available"])


class TestAdjustService(unittest.TestCase):
    def setUp(self):
        self.service = CalibrationService(store=RunStore(directory=None))
        self.payload = {
            "test_cases": [
                {
                    "machine": {"x": tz, "y": ay, "z": az},
                    "master": {"TZ": tz, "AY": ay, "AZ": az},
                    "readings": {
                        "tool_output": r,
                        "A1": a1,
                        "A2": a2,
                        "B1": b1,
                        "B2": b2,
                    },
                }
                for tz, ay, az, r, a1, a2, b1, b2 in consistent_rows(6)
            ]
        }

    def test_a_candidate_is_scored(self):
        result = self.service.adjust({**self.payload, "candidate": dict(TRUTH)})
        self.assertTrue(result["adjust"]["available"])
        self.assertEqual(result["adjust"]["candidate"]["TZ"], TRUTH["TZ"])

    def test_a_missing_candidate_is_rejected(self):
        with self.assertRaises(ValidationError) as caught:
            self.service.adjust(dict(self.payload))
        self.assertIn("candidate", caught.exception.fields)

    def test_a_partial_candidate_is_rejected(self):
        with self.assertRaises(ValidationError) as caught:
            self.service.adjust({**self.payload, "candidate": {"TZ": 607.681}})
        self.assertIn("candidate.AY", caught.exception.fields)
        self.assertIn("candidate.AZ", caught.exception.fields)

    def test_a_non_numeric_candidate_is_rejected(self):
        with self.assertRaises(ValidationError) as caught:
            self.service.adjust(
                {**self.payload, "candidate": {**TRUTH, "TZ": "abc"}}
            )
        self.assertIn("candidate.TZ", caught.exception.fields)

    def test_string_numbers_are_accepted(self):
        """A browser form sends strings."""
        result = self.service.adjust(
            {
                **self.payload,
                "candidate": {name: str(value) for name, value in TRUTH.items()},
            }
        )
        self.assertTrue(result["adjust"]["available"])

    def test_adjust_needs_no_run_and_records_nothing(self):
        before = self.service.list_runs()["count"]
        self.service.adjust({**self.payload, "candidate": dict(TRUTH)})
        self.assertEqual(self.service.list_runs()["count"], before)


class TestValidationChartPayload(unittest.TestCase):
    def setUp(self):
        self.estimate = estimate_master_data(build(consistent_rows(6)))

    def test_the_agreement_series_covers_every_round(self):
        agreement = self.estimate.diagnostics["agreement"]
        for name in PARAMETERS:
            self.assertEqual(len(agreement["series"][name]), 6)

    def test_the_agreement_deviation_is_observed_minus_fitted(self):
        agreement = self.estimate.diagnostics["agreement"]
        for name in PARAMETERS:
            for entry in agreement["series"][name]:
                self.assertAlmostEqual(
                    entry["deviation"], entry["observed"] - entry["fitted"], places=12
                )

    def test_the_envelope_is_the_pooled_repeatability(self):
        self.assertAlmostEqual(
            self.estimate.diagnostics["agreement"]["envelope"],
            self.estimate.validation["variance_components"]["repeatability"],
            places=12,
        )

    def test_predicted_vs_measured_has_a_point_per_scored_observation(self):
        points = self.estimate.diagnostics["predicted_vs_measured"]
        self.assertEqual(
            len(points),
            self.estimate.validation["cross_validation"]["observations_scored"],
        )

    def test_predicted_plus_error_returns_the_measurement(self):
        for point in self.estimate.diagnostics["predicted_vs_measured"]:
            self.assertAlmostEqual(
                point["predicted"] + point["error"], point["measured"], places=12
            )

    def test_every_validation_number_is_finite(self):
        """One NaN silently blanks an SVG path rather than raising."""

        def walk(value, path="validation"):
            if isinstance(value, dict):
                for key, item in value.items():
                    walk(item, f"{path}.{key}")
            elif isinstance(value, list):
                for index, item in enumerate(value):
                    walk(item, f"{path}[{index}]")
            elif isinstance(value, float):
                self.assertTrue(math.isfinite(value), f"{path} is {value}")

        walk(self.estimate.validation)
        walk(self.estimate.diagnostics, "diagnostics")


if __name__ == "__main__":
    unittest.main()
