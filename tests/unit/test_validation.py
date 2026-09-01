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
import random
import unittest

from src.calibration.estimator import (
    CHI2_ACCEPTABLE,
    LOO_RATIO_LIMIT,
    MODE_NOISE_GAIN,
    MODES,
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
from src.calibration.est.uncertainty import _serial_correlation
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


def ar1_rows(count=12, sigma=0.004, rho=0.85, seed=5):
    """Rounds whose noise carries over: noise_i = rho noise_{i-1} + innovation.

    The innovation is scaled by sqrt(1 - rho^2), so the MARGINAL scatter of every
    reading is exactly `sigma` and the set is directly comparable with
    `independent_rows` at the same sigma.  Nothing here is "more noise": it is the
    same amount of noise, arriving in a correlated order.

    Deterministic from `seed` so a failure is reproducible rather than flaky.
    """
    rng = random.Random(seed)
    innovation = math.sqrt(1.0 - rho * rho)
    carried = [0.0, 0.0, 0.0, 0.0]
    offsets = [0.05 * (index / (count - 1) - 0.5) for index in range(count)]
    rows = []
    for offset in offsets:
        tz = TRUTH["TZ"] + offset
        ay = TRUTH["AY"] + offset * 0.5
        az = TRUTH["AZ"] - offset * 0.3
        predicted = predict_readings(TRUTH, {"TZ": tz, "AY": ay, "AZ": az})
        carried = [
            rho * previous + rng.gauss(0, sigma) * innovation for previous in carried
        ]
        rows.append(
            (
                tz,
                ay,
                az,
                127.0,
                predicted["A1"] + carried[0],
                predicted["A2"] + carried[1],
                predicted["B1"] + carried[2],
                predicted["B2"] + carried[3],
            )
        )
    return rows


def independent_rows(count=12, sigma=0.004, seed=5):
    """The same rounds with the same marginal sigma and NO carry-over.

    The control for `ar1_rows`.  Any difference in what the estimator reports
    between the two is attributable to the ordering alone.
    """
    rng = random.Random(seed)
    offsets = [0.05 * (index / (count - 1) - 0.5) for index in range(count)]
    rows = []
    for offset in offsets:
        tz = TRUTH["TZ"] + offset
        ay = TRUTH["AY"] + offset * 0.5
        az = TRUTH["AZ"] - offset * 0.3
        predicted = predict_readings(TRUTH, {"TZ": tz, "AY": ay, "AZ": az})
        rows.append(
            (
                tz,
                ay,
                az,
                127.0,
                predicted["A1"] + rng.gauss(0, sigma),
                predicted["A2"] + rng.gauss(0, sigma),
                predicted["B1"] + rng.gauss(0, sigma),
                predicted["B2"] + rng.gauss(0, sigma),
            )
        )
    return rows


class TestSerialCorrelationBetweenRounds(unittest.TestCase):
    """DEFECT: rounds that carried each other's error were reported as independent.

    Every interval this module reports divides a variance by the number of rounds,
    which is only honest if the rounds are independent measurements (GUM JCGM
    100:2008 sec. 4.2).  A machine still warming, or a fixture still settling, gives
    AR(1) noise across rounds instead, and then N rounds carry the information of
    fewer than N.

    Measured before the fix, 40 trials at eight rounds and 5 microns of noise
    against a nominal 95%: coverage 0.50/0.42/0.60 on TZ/AY/AZ, with 40% of those
    runs still graded trustworthy.  The reported standard error understated the
    true spread of the fitted values by 2.9x.

    The reason it was invisible is the subject of the first test below, and it is
    the whole point of this class: the checks that already existed moved the WRONG
    WAY, so the defect could not be reached by retuning any of them.
    """

    def test_the_existing_checks_do_not_get_worse_on_correlated_data(self):
        """Why a new statistic was needed rather than a tighter threshold.

        The fit for each axis is a weighted mean of the per-round estimates, so a
        correlated component common to every round is absorbed into that mean.  What
        is left in the residuals is the INNOVATION, which is smaller than the
        marginal noise by sqrt(1 - rho^2).  So chi-square and the
        reproducibility ratio both IMPROVE as the data get worse.

        This test pins that inversion.  If a future change makes the residual-based
        statistics respond correctly to serial correlation, this will fail, and the
        autocorrelation machinery may then be simplified.
        """
        correlated = estimate_master_data(build(ar1_rows())).validation
        independent = estimate_master_data(build(independent_rows())).validation

        self.assertLessEqual(
            correlated["consistency"]["reduced_chi_square"],
            independent["consistency"]["reduced_chi_square"],
            "chi2/dof is expected to be no worse on correlated data, which is "
            "exactly why it cannot be used to detect it",
        )
        self.assertLessEqual(
            correlated["variance_components"]["ratio"],
            independent["variance_components"]["ratio"],
            "the reproducibility ratio is expected to be no worse on correlated "
            "data, for the same reason",
        )

    def test_correlated_rounds_are_detected(self):
        """The mechanism: lag-1 ordering, which is where the evidence actually is."""
        serial = estimate_master_data(build(ar1_rows())).validation[
            "serial_correlation"
        ]
        self.assertTrue(serial["assessed"])
        self.assertGreater(serial["lag1"], serial["gate"])
        self.assertGreater(serial["rho"], 0.0)
        self.assertLess(
            serial["effective_rounds"],
            len(ar1_rows()),
            "correlated rounds must be worth fewer than their count",
        )

    def test_intervals_widen_on_correlated_data(self):
        """The fix: the reported uncertainty reflects the lost independence."""
        correlated = estimate_master_data(build(ar1_rows()))
        independent = estimate_master_data(build(independent_rows()))

        for name in PARAMETERS:
            wide = correlated.interval95[name]
            narrow = independent.interval95[name]
            self.assertGreater(
                wide[1] - wide[0],
                narrow[1] - narrow[0],
                f"{name}: the interval on correlated rounds must be wider than on "
                f"independent rounds of the same marginal noise",
            )

    def test_the_widening_is_the_effective_sample_size_correction(self):
        """Not an arbitrary multiplier: sqrt((1 + rho)/(1 - rho)) on N rounds."""
        estimate = estimate_master_data(build(ar1_rows()))
        serial = estimate.validation["serial_correlation"]
        rho = serial["rho"]
        self.assertAlmostEqual(
            serial["variance_inflation"], (1.0 + rho) / (1.0 - rho), places=12
        )
        self.assertAlmostEqual(
            serial["effective_rounds"],
            len(ar1_rows()) / serial["variance_inflation"],
            places=12,
        )

    def test_the_floor_is_built_from_within_round_repeatability(self):
        """Deliberate: the between-round spread is attenuated, the drift is not.

        Under serial correlation the between-round sample SD is taken about a mean
        that has already absorbed the correlated part, so it understates.  A round's
        own drift is unaffected, because its two zero readings are close enough in
        time to share the offset and cancel it.
        """
        estimate = estimate_master_data(build(ar1_rows()))
        serial = estimate.validation["serial_correlation"]
        components = estimate.validation["variance_components"]
        repeatability = components["repeatability"]
        inflation = serial["variance_inflation"]
        count = len(ar1_rows())
        for name in PARAMETERS:
            expected = (
                repeatability
                * MODE_NOISE_GAIN[MODES[name]]
                * math.sqrt(inflation / count)
            )
            self.assertAlmostEqual(serial["floor"][name], expected, places=12)

    def test_independent_data_is_never_called_unstable(self):
        """False-positive guard, on the decision that actually costs the operator.

        Two thresholds, two costs.  Widening a bar on weak evidence is cheap
        insurance; declaring the set unstable is a much stronger claim, so it needs
        a stronger threshold.  This pins the strong one: honest rounds must never
        FAIL the independence check, across seeds and sizes.

        The gate that only widens the bar is deliberately looser and does fire
        occasionally on independent data -- measured at 7-25% depending on N.  That
        is priced in and checked separately below: it costs a slightly wider
        interval, not a verdict.
        """
        for count, seed in ((12, 5), (8, 17), (8, 23), (12, 31), (20, 41), (6, 59)):
            rows = independent_rows(count=count, seed=seed)
            estimate = estimate_master_data(build(rows))
            serial = estimate.validation["serial_correlation"]
            self.assertTrue(
                serial["independent"],
                f"N={count} seed={seed}: independent rounds were called "
                f"correlated: {serial['reading']}",
            )
            check = next(
                entry
                for entry in estimate.validation["verdict"]["checks"]
                if entry["name"] == "Rounds are independent of each other"
            )
            self.assertTrue(check["pass"], f"N={count} seed={seed}: {check['detail']}")

    def test_a_set_below_the_gate_is_left_exactly_alone(self):
        """Gated, not shrunk: below the gate the factor is 1.0, not merely near it.

        This is the property that keeps well-behaved sets from paying for the check.
        A shrunken point estimate would widen every interval a little, including the
        ones that were already right.
        """
        rows = independent_rows(count=8, seed=17)
        estimate = estimate_master_data(build(rows))
        serial = estimate.validation["serial_correlation"]
        self.assertLessEqual(serial["lag1"], serial["gate"])
        self.assertEqual(serial["rho"], 0.0)
        self.assertEqual(serial["variance_inflation"], 1.0)
        self.assertEqual(
            serial["effective_rounds"],
            float(estimate.test_cases_used),
            "every round must still count as one",
        )
        for name in PARAMETERS:
            self.assertEqual(serial["floor"][name], 0.0)
        self.assertFalse(
            estimate.validation["correlation_floor"]["floored"],
            "no axis should have been widened",
        )

    def test_a_widened_set_below_the_verdict_threshold_still_passes(self):
        """The middle band: pay for the doubt in the interval, not in the grade."""
        rows = independent_rows(count=12, seed=5)
        estimate = estimate_master_data(build(rows))
        serial = estimate.validation["serial_correlation"]
        # This particular set clears the widening gate without clearing the
        # verdict threshold, which is the band this test exists to cover.
        self.assertGreater(serial["lag1"], serial["gate"])
        self.assertGreater(serial["rho"], 0.0)
        self.assertTrue(
            serial["independent"],
            "a hint of correlation must not fail the check on its own",
        )

    def test_the_check_reaches_the_verdict(self):
        estimate = estimate_master_data(build(independent_rows()))
        check = next(
            entry
            for entry in estimate.validation["verdict"]["checks"]
            if entry["name"] == "Rounds are independent of each other"
        )
        self.assertTrue(check["pass"])
        self.assertTrue(check["assessed"])

    def test_too_few_rounds_is_not_assessed_rather_than_passed(self):
        """A statistic that cannot be formed is not evidence for the answer.

        Five rounds is the estimator's own minimum, so this is tested by calling the
        helper directly rather than through a set the fit would refuse.
        """
        rows = independent_rows(count=5, seed=3)
        usable = [
            (position, trial, decompose_readings(
                trial.readings.A1,
                trial.readings.A2,
                trial.readings.B1,
                trial.readings.B2,
            ), {name: getattr(trial.master, name) for name in PARAMETERS})
            for position, trial in enumerate(build(rows)[:4], start=1)
        ]
        serial = _serial_correlation(usable, repeatability=0.004)
        self.assertFalse(serial["assessed"])
        self.assertIsNone(serial["gate"])
        self.assertTrue(serial["independent"])
        self.assertEqual(serial["variance_inflation"], 1.0)

    def test_an_exact_fit_is_answered_not_declined(self):
        """No scatter means nothing for correlation to understate.

        On a set that reproduces itself to within the indicator's resolution the
        interval comes from the resolution floor, not from dividing a spread by N,
        so serial correlation cannot make it too narrow.  That is a real answer, and
        marking it "not assessed" demoted exactly-fitting sets to provisional.
        """
        rows = []
        for offset in (0.0, 0.02, -0.015, 0.01, -0.005, 0.025, -0.02, 0.015):
            loaded = {
                "TZ": TRUTH["TZ"] + offset,
                "AY": TRUTH["AY"] + offset * 0.5,
                "AZ": TRUTH["AZ"] - offset * 0.3,
            }
            predicted = predict_readings(TRUTH, loaded)
            rows.append(
                (
                    loaded["TZ"],
                    loaded["AY"],
                    loaded["AZ"],
                    127.0,
                    predicted["A1"],
                    predicted["A2"],
                    predicted["B1"],
                    predicted["B2"],
                )
            )
        serial = estimate_master_data(build(rows)).validation["serial_correlation"]
        self.assertTrue(serial["assessed"])
        self.assertTrue(serial["independent"])
        self.assertIsNone(serial["lag1"])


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
