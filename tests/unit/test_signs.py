"""Regression tests for signed (+/-) master data.

The trigger was a page from the operator's own notebook, dated 14 Feb 2025, where
the control held TZ = -607.681 and AZ = -407.518. Two separate things had to be
true and only one of them was:

1. Negative master data must be accepted and used as entered, all the way through
   to the answer. It always was in the arithmetic -- these tests pin it so a future
   bounds or parsing change cannot quietly start rejecting or absolute-valuing it.

2. When ONE axis carries opposite signs at the same magnitude across rounds of the
   same setup, that is a dropped minus sign while re-keying, not a machine fault.
   The estimator had no idea. The notebook's own rows -- AZ entered as -407.518 on
   the first and +407.668 on the rest -- returned chi2/dof = 39709, a
   reproducibility ratio of 7160 and five failed checks, every one of which blamed
   the indicator, the setup or the thermal state. The operator would have gone
   looking at the machine. These tests pin the diagnosis to the cell instead.
"""

from __future__ import annotations

import unittest

from src.calibration.estimator import (
    PARAMETERS,
    SIGN_FLIP_SPREAD_RATIO,
    SIGN_SIGNIFICANT_MM,
    estimate_master_data,
)
from src.calibration.models import Trial


#: Truth as the control actually held it on the notebook page: TZ and AZ negative.
NEGATIVE_TRUTH = {"TZ": -607.6810, "AY": 280.4050, "AZ": -407.5180}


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


def consistent_rounds(truth, loaded_azs):
    """Rounds whose readings honestly report `truth` at each loaded AZ.

    The differential mode (B1 - A2)/2 must equal loaded_AZ - truth_AZ for the
    readings to be consistent with the machine being off by that much. A small
    alternating jitter keeps the drift term non-zero so the set has a real
    measured repeatability rather than an artificial zero.
    """
    built = []
    for index, loaded_az in enumerate(loaded_azs):
        jitter = 0.001 * (index % 3 - 1)
        offset = loaded_az - truth["AZ"]
        a1, a2, b1, b2 = jitter, -offset + jitter, offset - jitter, jitter
        built.append((truth["TZ"], truth["AY"], loaded_az, 127.0, a1, a2, b1, b2))
    return built


class TestNegativeMasterDataIsAccepted(unittest.TestCase):
    """A negative loaded value is a real control value, not a validation error."""

    def test_all_three_axes_may_be_negative(self):
        trials = build(
            [
                (-607.681, -280.405, -407.518, 127.0, 0.000, 0.010, -0.010, 0.000),
                (-607.681, -280.405, -407.528, 127.0, 0.001, 0.020, -0.020, 0.001),
                (-607.681, -280.405, -407.538, 127.0, 0.000, 0.030, -0.030, 0.000),
                (-607.681, -280.405, -407.548, 127.0, -0.001, 0.040, -0.040, -0.001),
                (-607.681, -280.405, -407.558, 127.0, 0.000, 0.050, -0.050, 0.000),
            ]
        )
        estimate = estimate_master_data(trials)
        for name in PARAMETERS:
            self.assertLess(
                estimate.master[name],
                0.0,
                f"{name} was entered negative on every round and must come back "
                f"negative; a sign lost here is a 1.2 metre error on the machine",
            )

    def test_negative_truth_is_recovered_to_the_micron(self):
        """The whole point of the tool has to work in the negative half-space."""
        spread = [
            -407.5180,
            -407.5480,
            -407.4880,
            -407.5680,
            -407.4680,
            -407.5380,
        ]
        estimate = estimate_master_data(
            build(consistent_rounds(NEGATIVE_TRUTH, spread))
        )

        for name in PARAMETERS:
            self.assertAlmostEqual(
                estimate.master[name],
                NEGATIVE_TRUTH[name],
                places=3,
                msg=f"{name} was not recovered from consistently negative data",
            )

        self.assertTrue(estimate.validation["signs"]["consistent"])
        self.assertEqual(estimate.validation["signs"]["by_axis"]["TZ"]["sign"], "negative")
        self.assertEqual(estimate.validation["signs"]["by_axis"]["AZ"]["sign"], "negative")
        self.assertEqual(estimate.validation["signs"]["by_axis"]["AY"]["sign"], "positive")

    def test_the_interval_brackets_a_negative_answer(self):
        """An interval that ignored the sign would not contain the value at all."""
        spread = [-407.5180, -407.5480, -407.4880, -407.5680, -407.4680]
        estimate = estimate_master_data(
            build(consistent_rounds(NEGATIVE_TRUTH, spread))
        )
        low, high = estimate.interval95["AZ"]
        self.assertLess(low, estimate.master["AZ"])
        self.assertGreater(high, estimate.master["AZ"])
        self.assertLess(high, 0.0, "the whole interval should sit below zero")

    def test_a_sign_consistent_set_passes_the_sign_check(self):
        """Consistent negatives must not be reported as a problem."""
        spread = [-407.5180, -407.5480, -407.4880, -407.5680, -407.4680]
        estimate = estimate_master_data(
            build(consistent_rounds(NEGATIVE_TRUTH, spread))
        )
        checks = {
            check["name"]: check
            for check in estimate.validation["verdict"]["checks"]
        }
        self.assertIn("Signs agree across the set", checks)
        self.assertTrue(checks["Signs agree across the set"]["pass"])


class TestMixedSignIsCaughtAndNamed(unittest.TestCase):
    """The defect: one dropped minus sign got diagnosed as a machine fault."""

    #: The notebook's own three blocks, extended to the five-round minimum. The
    #: first row's AZ is positive where every other row is negative -- exactly the
    #: transcription slip the page shows.
    NOTEBOOK_WITH_FLIP = [
        (-607.681, 280.405, 407.518, 127.005, 0.000, 0.150, 0.130, 0.000),
        (-607.681, 280.405, -407.568, 127.005, 0.000, 0.160, 0.130, 0.020),
        (-607.681, 280.390, -407.618, 127.005, 0.010, 0.150, 0.100, 0.020),
        (-607.681, 280.405, -407.668, 127.005, 0.010, 0.160, 0.180, 0.020),
        (-607.661, 280.390, -407.718, 127.005, 0.020, 0.170, 0.200, 0.030),
    ]

    def test_the_flip_is_detected(self):
        estimate = estimate_master_data(build(self.NOTEBOOK_WITH_FLIP))
        signs = estimate.validation["signs"]
        self.assertFalse(signs["consistent"])
        self.assertEqual(signs["suspect_axes"], ["AZ"])

    def test_the_offending_row_is_named(self):
        """Naming the minority row is the whole value of the check.

        Four rows agree and one does not, so the one is mis-keyed. Reporting "the
        set disagrees" would leave the operator checking five rows and a machine.
        """
        estimate = estimate_master_data(build(self.NOTEBOOK_WITH_FLIP))
        self.assertEqual(
            estimate.validation["signs"]["by_axis"]["AZ"]["rounds_to_check"], [1]
        )

    def test_the_headline_points_at_the_sign_not_the_machine(self):
        """The regression that matters: what the operator reads first.

        Before this check the headline was "Do not key these values in yet: 5
        checks failed" and the detail blamed repeatability, reproducibility and
        cross-validation. Nothing said "sign".
        """
        estimate = estimate_master_data(build(self.NOTEBOOK_WITH_FLIP))
        verdict = estimate.validation["verdict"]

        self.assertEqual(verdict["grade"], "not trustworthy")
        self.assertIn("sign", verdict["headline"].lower())
        self.assertIn("AZ", verdict["headline"])
        self.assertIn("1", verdict["headline"])

    def test_the_sign_note_is_the_first_note(self):
        """Order matters: the cause must not be buried under its symptoms."""
        estimate = estimate_master_data(build(self.NOTEBOOK_WITH_FLIP))
        self.assertIn("sign", estimate.notes[0].lower())

    def test_a_flipped_tz_is_caught_too(self):
        """The check is per axis, not hard-coded to AZ."""
        rows = [list(row) for row in self.NOTEBOOK_WITH_FLIP]
        for row in rows:
            row[2] = -abs(row[2])  # make AZ consistent again
        rows[2][0] = abs(rows[2][0])  # and flip TZ on round 3 instead
        estimate = estimate_master_data(build([tuple(r) for r in rows]))
        signs = estimate.validation["signs"]
        self.assertEqual(signs["suspect_axes"], ["TZ"])
        self.assertEqual(signs["by_axis"]["TZ"]["rounds_to_check"], [3])


class TestSignCheckDoesNotFalseAlarm(unittest.TestCase):
    """A sign check that cries wolf is worse than none: it gets ignored."""

    def test_an_axis_sitting_on_zero_is_not_flagged(self):
        """A parameter parked at zero legitimately crosses it.

        AY at -0.002 one round and +0.003 the next is the indicator's last digit,
        not a keying error. The magnitudes are tiny, so the spread ratio stays far
        below the threshold and the values are below SIGN_SIGNIFICANT_MM anyway.
        """
        rows = [
            (-607.681, -0.002, -407.518, 127.0, 0.000, 0.010, -0.010, 0.000),
            (-607.681, 0.003, -407.528, 127.0, 0.001, 0.020, -0.020, 0.001),
            (-607.681, -0.001, -407.538, 127.0, 0.000, 0.030, -0.030, 0.000),
            (-607.681, 0.002, -407.548, 127.0, -0.001, 0.040, -0.040, -0.001),
            (-607.681, -0.003, -407.558, 127.0, 0.000, 0.050, -0.050, 0.000),
        ]
        estimate = estimate_master_data(build(rows))
        signs = estimate.validation["signs"]
        self.assertTrue(
            signs["consistent"],
            "an axis oscillating about zero by microns was flagged as mis-keyed",
        )
        self.assertEqual(signs["by_axis"]["AY"]["sign"], "zero")

    def test_all_positive_data_still_passes(self):
        """The original all-positive data set must be unaffected."""
        positive_truth = {"TZ": 607.6810, "AY": 280.4050, "AZ": 407.5180}
        spread = [407.5180, 407.5480, 407.4880, 407.5680, 407.4680]
        estimate = estimate_master_data(
            build(consistent_rounds(positive_truth, spread))
        )
        self.assertTrue(estimate.validation["signs"]["consistent"])
        self.assertEqual(estimate.validation["signs"]["by_axis"]["AZ"]["sign"], "positive")

    def test_thresholds_are_documented_constants(self):
        """Both numbers are tuned against measured data, so pin them."""
        self.assertEqual(SIGN_FLIP_SPREAD_RATIO, 10.0)
        self.assertEqual(SIGN_SIGNIFICANT_MM, 0.010)


class TestAFlippedSignCannotManufactureConfidence(unittest.TestCase):
    """A broken set must not read as reassuring anywhere on the page.

    The convention check measures the spread of the loaded values against the
    measurement noise. A flipped sign makes that spread enormous -- 815 mm instead
    of 0.17 mm -- so the check reported a leverage of 815076x and a green
    "self-verifying" badge on data that could not be used at all.
    """

    def test_the_convention_claim_is_withheld_until_the_signs_agree(self):
        estimate = estimate_master_data(
            build(TestMixedSignIsCaughtAndNamed.NOTEBOOK_WITH_FLIP)
        )
        convention = estimate.validation["convention"]
        self.assertTrue(convention["blocked_by_signs"])
        self.assertFalse(
            convention["self_verifying"],
            "a set with a flipped sign claimed it had verified its own setup",
        )

    def test_the_claim_returns_once_the_sign_is_fixed(self):
        corrected = [
            (tz, ay, -abs(az), r, a1, a2, b1, b2)
            for tz, ay, az, r, a1, a2, b1, b2 in (
                TestMixedSignIsCaughtAndNamed.NOTEBOOK_WITH_FLIP
            )
        ]
        convention = estimate_master_data(build(corrected)).validation["convention"]
        self.assertFalse(convention["blocked_by_signs"])
        self.assertTrue(convention["self_verifying"])

    def test_the_operator_is_not_told_the_same_thing_twice(self):
        """One cause, one instruction. Repetition is how notes stop being read."""
        estimate = estimate_master_data(
            build(TestMixedSignIsCaughtAndNamed.NOTEBOOK_WITH_FLIP)
        )
        convention_notes = [
            note for note in estimate.notes if "station" in note and "reversed" in note
        ]
        self.assertEqual(
            convention_notes,
            [],
            "the station-order advice was repeated on top of the sign advice",
        )


class TestSignCheckIsSeparableFromTheOtherChecks(unittest.TestCase):
    """Fixing the sign must actually clear the verdict, or the advice is wrong."""

    def test_correcting_the_sign_clears_the_failure(self):
        flipped = list(TestMixedSignIsCaughtAndNamed.NOTEBOOK_WITH_FLIP)
        corrected = [
            (tz, ay, -abs(az), r, a1, a2, b1, b2)
            for tz, ay, az, r, a1, a2, b1, b2 in flipped
        ]

        before = estimate_master_data(build(flipped))
        after = estimate_master_data(build(corrected))

        self.assertFalse(before.validation["signs"]["consistent"])
        self.assertTrue(after.validation["signs"]["consistent"])

        # The set is still noisy shop-floor data, so this does not claim the
        # verdict turns green -- only that the sign fault, and the two orders of
        # magnitude of nonsense it caused, are gone.
        self.assertLess(
            after.validation["consistency"]["reduced_chi_square"],
            before.validation["consistency"]["reduced_chi_square"] / 100.0,
            "correcting the sign should collapse the reported scatter",
        )
        self.assertGreater(
            after.validation["verdict"]["checks_passed"],
            before.validation["verdict"]["checks_passed"],
        )


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
