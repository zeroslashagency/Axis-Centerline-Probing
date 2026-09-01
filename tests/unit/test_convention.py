"""Regression tests for four defects found by adversarial simulation.

Each test here corresponds to a way the tool once returned a wrong answer while
reporting that it was certain. They are written against the failure, not against
the implementation, so a future refactor that reintroduces the failure fails the
test even if it renames everything around it.

1. A reversed station order was invisible. Indicating A2 and B1 the other way
   round returned an answer wrong by exactly twice the machine's current offset,
   with a standard error of 0.26 microns and a grade of "trustworthy, 6 of 6".
2. A zero-residual set reported a standard error of exactly zero, so a 300 micron
   error printed as an exact answer.
3. The same round typed five times reported 12 degrees of freedom.
4. The Huber correction was applied at full strength on clean data where nothing
   had been down-weighted, inflating every error bar by 18% for no reason.
"""

from __future__ import annotations

import unittest

from src.calibration.estimator import (
    CONVENTION_LEVERAGE_MIN,
    SIGMA_FLOOR,
    PARAMETERS,
    estimate_master_data,
)
from src.calibration.models import Trial


TRUTH = {"TZ": 607.681, "AY": 280.405, "AZ": 407.518}


def build(rows):
    """Rows of (loaded_TZ, loaded_AY, loaded_AZ, R, A1, A2, B1, B2) to Trials."""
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


def rounds(loaded_azs, swap=False):
    """Rounds that report TRUTH honestly, optionally with the stations reversed.

    The differential mode (B1 - A2)/2 has to equal loaded_AZ - truth_AZ for the
    readings to be consistent with the machine being off by that much. A small
    alternating jitter keeps the drift term non-zero so the set has a real
    repeatability rather than an artificial one.
    """
    built = []
    for index, loaded_az in enumerate(loaded_azs):
        jitter = 0.001 * (index % 3 - 1)
        offset = loaded_az - TRUTH["AZ"]
        a1, a2, b1, b2 = jitter, -offset + jitter, offset - jitter, jitter
        if swap:
            a2, b1 = b1, a2
        built.append(
            (TRUTH["TZ"], TRUTH["AY"], loaded_az, 127.0, a1, a2, b1, b2)
        )
    return built


class TestReversedStationOrder(unittest.TestCase):
    """The defect: a whole-set reorientation leaves no residual trace."""

    def test_a_reversed_set_is_caught_when_the_loaded_values_vary(self):
        """Varying loaded data is what breaks the symmetry.

        A reversed set can fit one constant perfectly while the loaded values
        stand still. Once they move, the reversal has to contradict itself, and
        the residuals finally show it.
        """
        # The loaded values must STRADDLE the truth, and that is not a detail of
        # test construction -- it is what an operator actually does.  You dial in
        # from both sides, so the answer lands inside the range you tried.  The
        # earlier version of this fixture loaded every round 100 um ABOVE the
        # truth, which makes the answer a pure extrapolation: nothing in the set
        # corroborates a value outside the values exercised.  The verdict now
        # says so (the "Answer sits inside the values actually tried" check), and
        # it is right to, so the fixture is fixed rather than the check relaxed.
        spread = [407.468, 407.568, 407.418, 407.618, 407.498, 407.538]
        honest = estimate_master_data(build(rounds(spread)))
        reversed_set = estimate_master_data(build(rounds(spread, swap=True)))

        self.assertAlmostEqual(honest.master["AZ"], TRUTH["AZ"], places=3)
        self.assertEqual(honest.validation["verdict"]["grade"], "trustworthy")

        self.assertNotEqual(
            reversed_set.validation["verdict"]["grade"],
            "trustworthy",
            "a reversed station order graded trustworthy: this is the defect",
        )
        self.assertGreater(
            reversed_set.rmse,
            10 * honest.rmse,
            "the reversal should leave a residual signature far above the noise",
        )

    def test_identical_loaded_values_are_reported_as_unverifiable(self):
        """When the tool cannot check the setup it has to say so.

        This is the dangerous case: the answer is wrong by twice the offset and
        every statistical check still passes, because there is nothing in the
        data that could distinguish the two orders. The honest response is to
        refuse the top grade and tell the operator why.
        """
        flat = [407.668] * 6
        estimate = estimate_master_data(build(rounds(flat)))
        convention = estimate.validation["convention"]

        self.assertFalse(convention["self_verifying"])
        self.assertLess(convention["leverage_ratio"], CONVENTION_LEVERAGE_MIN)
        self.assertNotEqual(
            estimate.validation["verdict"]["grade"],
            "trustworthy",
            "a set that cannot check its own setup must not be called trustworthy",
        )

        check = next(
            item
            for item in estimate.validation["verdict"]["checks"]
            if item["name"] == "Convention self-checkable"
        )
        self.assertFalse(check["pass"])
        self.assertIn("in reverse", check["detail"].lower())

    def test_the_reversed_answer_is_wrong_by_twice_the_offset(self):
        """Documents the size of the error, so its severity stays on record."""
        flat = [407.668] * 6
        reversed_set = estimate_master_data(build(rounds(flat, swap=True)))
        offset = 407.668 - TRUTH["AZ"]
        self.assertAlmostEqual(
            reversed_set.master["AZ"] - TRUTH["AZ"], 2 * offset, places=3
        )

    def test_leverage_is_reported_per_axis(self):
        """The operator needs to know WHICH axis is checkable, not just whether."""
        spread = [407.668, 407.368, 407.968, 407.668, 407.518, 407.818]
        estimate = estimate_master_data(build(rounds(spread)))
        convention = estimate.validation["convention"]

        self.assertEqual(set(convention["leverage_by_axis"]), set(PARAMETERS))
        self.assertEqual(set(convention["detectable"]), set(PARAMETERS))
        self.assertTrue(convention["detectable"]["AZ"])
        # TZ and AY were never moved in this set, so they carry no leverage.
        self.assertFalse(convention["detectable"]["TZ"])


class TestUncertaintyNeverPrintsAsExact(unittest.TestCase):
    """The defect: zero residuals gave a zero-width interval."""

    def setUp(self):
        row = (607.681, 280.405, 407.668, 127.0, 0.0, -0.150, 0.150, 0.0)
        self.estimate = estimate_master_data(build([row] * 5))

    def test_no_standard_error_is_zero(self):
        for name in PARAMETERS:
            self.assertGreater(
                self.estimate.standard_error[name],
                0.0,
                f"{name} reported a standard error of exactly zero",
            )

    def test_no_interval_has_zero_width(self):
        for name in PARAMETERS:
            low, high = self.estimate.interval95[name]
            self.assertGreater(
                high - low, 0.0, f"{name} reported a zero-width interval"
            )

    def test_the_floor_is_reported_so_it_is_not_mistaken_for_a_measurement(self):
        floor = self.estimate.validation["uncertainty_floor"]
        self.assertTrue(floor["floored"])
        self.assertTrue(set(floor["axes"]).issubset(set(PARAMETERS)))
        self.assertGreater(floor["floor_um"], 0.0)

    def test_the_floor_is_the_instrument_limit_not_an_arbitrary_number(self):
        """It must be traceable to the indicator resolution."""
        floor_mm = self.estimate.validation["uncertainty_floor"]["floor_um"] / 1000.0
        self.assertLessEqual(floor_mm, SIGMA_FLOOR)
        self.assertGreater(floor_mm, 0.0)

    def test_the_external_interval_respects_the_floor_too(self):
        """The Birge-inflated figure is the one an operator decides on."""
        for name in PARAMETERS:
            self.assertGreaterEqual(
                self.estimate.standard_error_external[name],
                self.estimate.standard_error[name] - 1e-12,
            )
            self.assertGreater(self.estimate.standard_error_external[name], 0.0)


class TestDuplicateRoundsBuyNoConfidence(unittest.TestCase):
    """The defect: copying a row was credited as measuring again."""

    def test_duplicates_do_not_inflate_the_effective_degrees_of_freedom(self):
        row = (607.681, 280.405, 407.668, 127.0, 0.0, -0.150, 0.150, 0.0)
        five = estimate_master_data(build([row] * 5))
        twenty = estimate_master_data(build([row] * 20))

        self.assertEqual(
            five.validation["effective_dof"]["interval"],
            twenty.validation["effective_dof"]["interval"],
            "typing the same round more times bought more confidence",
        )
        self.assertEqual(five.validation["effective_dof"]["distinct_rounds"], 1)
        self.assertEqual(twenty.validation["effective_dof"]["distinct_rounds"], 1)

    def test_duplicates_are_named_to_the_operator(self):
        row = (607.681, 280.405, 407.668, 127.0, 0.0, -0.150, 0.150, 0.0)
        estimate = estimate_master_data(build([row] * 5))
        self.assertTrue(estimate.validation["effective_dof"]["duplicate_groups"])
        self.assertTrue(
            any("same readings" in note for note in estimate.notes),
            "duplicated rounds were not reported back to the operator",
        )

    def test_a_fully_duplicated_set_is_not_graded_trustworthy(self):
        row = (607.681, 280.405, 407.668, 127.0, 0.0, -0.150, 0.150, 0.0)
        estimate = estimate_master_data(build([row] * 5))
        self.assertNotEqual(
            estimate.validation["verdict"]["grade"],
            "trustworthy",
            "one round typed five times was graded trustworthy",
        )

    def test_distinct_rounds_still_count(self):
        """The duplicate check must not punish genuinely different rounds.

        Every loaded value here is different, so no two rounds can collide. Note
        that the fixture used elsewhere in this file repeats 407.668 twice with the
        same jitter, and the detector correctly calls those two one round -- which
        is the behaviour, not a bug.
        """
        spread = [407.668, 407.618, 407.718, 407.648, 407.638, 407.698]
        estimate = estimate_master_data(build(rounds(spread)))
        self.assertEqual(estimate.validation["effective_dof"]["distinct_rounds"], 6)
        self.assertFalse(estimate.validation["effective_dof"]["duplicate_groups"])


class TestEffectiveDegreesOfFreedom(unittest.TestCase):
    """Each round gives three rows but only one reading of its own noise."""

    def test_the_interval_dof_is_below_the_fit_dof(self):
        spread = [407.668, 407.618, 407.718, 407.668, 407.638, 407.698]
        estimate = estimate_master_data(build(rounds(spread)))
        reported = estimate.validation["effective_dof"]

        self.assertEqual(reported["fit"], estimate.degrees_of_freedom)
        self.assertLess(
            reported["interval"],
            reported["fit"],
            "the interval was drawn on more degrees of freedom than the scale has",
        )

    def test_the_prediction_interval_is_never_narrower_than_the_confidence_interval(
        self,
    ):
        """Both rest on the same scale, so they must be drawn on the same t.

        This broke once: the confidence interval moved to the effective dof while
        the prediction interval kept the fit's dof, and the interval that carries
        MORE noise came out narrower than the one it contains.
        """
        spread = [407.668, 407.618, 407.718, 407.668, 407.638, 407.698]
        estimate = estimate_master_data(build(rounds(spread)))
        prediction = estimate.validation["prediction"]

        for name in PARAMETERS:
            interval = prediction["interval"][name]
            confidence = estimate.interval95[name]
            self.assertGreaterEqual(
                interval[1] - interval[0],
                confidence[1] - confidence[0] - 1e-12,
                f"{name} prediction interval is narrower than its confidence "
                f"interval",
            )


class TestHuberCorrectionIsDataDependent(unittest.TestCase):
    """The defect: a fixed 1.386 factor widened clean data by 18% for nothing."""

    def test_the_correction_tracks_the_weights_actually_applied(self):
        """The correction must be earned by real down-weighting, not assumed.

        The old code multiplied the variance by a fixed 1.3859 whatever the data
        did. Checked here through the invariant that made the fixed factor wrong:
        on a set the fit accepts, the reported uncertainty must stay close to what
        the unweighted scatter supports, rather than sitting a flat 18% above it.
        A blanket factor would put the ratio at sqrt(1.3859) = 1.177 for every
        clean set regardless of its weights.
        """
        spread = [407.668, 407.618, 407.718, 407.648, 407.638, 407.698]
        estimate = estimate_master_data(build(rounds(spread)))

        self.assertEqual(estimate.outliers, [])
        weights = [case["weight"] for case in estimate.per_case]
        self.assertTrue(
            all(weight > 0.99 for weight in weights),
            f"a clean set was materially down-weighted: {weights}",
        )

        # chi2/dof is formed from the same corrected scale. With the fixed factor
        # this sat a constant 1.386x above where the residuals put it; it should
        # now land near unity on data the fit is happy with.
        reduced = estimate.validation["consistency"]["reduced_chi_square"]
        self.assertIsNotNone(reduced)
        self.assertLess(
            reduced,
            1.386,
            "the scale still carries a blanket inflation on clean data",
        )

    def test_a_genuine_outlier_still_earns_a_correction(self):
        """Removing the blanket factor must not remove the real correction.

        A set with one bad round does get rows down-weighted, and there the
        deflation of the weighted sum of squares is real and must be corrected --
        otherwise the error bars tighten precisely when the data got worse.
        """
        spread = [407.668, 407.618, 407.718, 407.648, 407.638, 407.698]
        clean_rows = rounds(spread)
        dirty_rows = list(clean_rows)
        tz, ay, az, r, a1, a2, b1, b2 = dirty_rows[2]
        dirty_rows[2] = (tz, ay, az, r, a1, a2 - 0.100, b1, b2)

        clean = estimate_master_data(build(clean_rows))
        dirty = estimate_master_data(build(dirty_rows))

        self.assertGreater(
            dirty.standard_error["AZ"],
            clean.standard_error["AZ"],
            "a set with a bad round reported tighter uncertainty than a clean one",
        )


if __name__ == "__main__":
    unittest.main()
