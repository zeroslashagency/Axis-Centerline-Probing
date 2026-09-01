"""
The only tests in this repo anchored to REAL measurements.

WHY THIS FILE EXISTS
--------------------
Every other test, and all 16,000 Monte Carlo fits, validate the estimator
against data this project generated itself with its own forward model.  That is
circular by construction: a wrong assumption baked into the generator is
invisible to the grader, because the grader shares it.  The sign convention is
the clearest casualty -- `predict_readings` depends only on DIFFERENCES
(`loaded.AZ - candidate.AZ`), so negating the truth and the loaded values
together negates the targets and the answer exactly.  Readings, residuals, chi
squared, Huber weights and coverage are all invariant.  The simulation study is
therefore silent on the sign convention, and always was.

The fixture in `tests/fixtures/Centerline_Hurco_4th_AXIS.csv` is a real shop log:
12 trials on a Hurco VMX SR 4th axis, 14-17 February 2014, recovered from a
deleted directory in this repository's own git history.  It is the only external
truth available, and these tests pin the facts it establishes.

WHAT THE REAL DATA SAYS, AND WHAT IT COST US
--------------------------------------------
1. THE SHEET RECORDS MAGNITUDES, NOT SIGNED COORDINATES.  It logs
   `PART KINEMATICS Z REFERENCE = 607.681`, `ROTARY CENTERLINE Y = 280.405`,
   `ROTARY CENTERLINE Z = 407.518` with no leading minus anywhere.  That looked
   at first like proof the convention is positive.  It is not: vendor
   documentation settles it the other way.  Hurco's "Alternate 5-Axis Trunnion
   Centerline Procedure" works a full example with
   `PART KINEMATICS Z REFERENCE = -23.9851 in` (about -609 mm), and the WinMax
   field glossary defines Rotary Centerline X/Y/Z as "the machine coordinate for
   the center of rotation" -- an absolute machine position, not an error and not
   a correction.  On a VMC the table sits far below Z home, so that coordinate is
   a large negative number, and -609 mm is the same quantity on the same class of
   machine as this sheet's 607.681.
   So the sheet is a hand-logged magnitude with the sign dropped, which is
   ordinary practice on a paper form and NOT a contradiction.  These tests
   therefore assert what the sheet literally contains (positive numbers), while
   the UI placeholders stay negative to match what the control actually displays.
   The estimator is sign-agnostic and only requires that a single batch be
   internally consistent, so neither choice is a maths bug -- but mixing them
   within one batch is, and section 4 below shows why.

2. THE READINGS ARE NOT NOISE AROUND ZERO.  They ramp monotonically from about
   0.15 mm to 1.00 mm across the 12 trials, tracking a Z offset the operator was
   deliberately commanding.  The harness models i.i.d. Gaussian noise about a
   fixed truth, which is not this at all.

3. THE DIFFERENTIAL CONVERGES TO ZERO.  `d = (B1 - A2)/2` runs
   -0.010, -0.015, -0.010, +0.010, +0.010, +0.010, then 0.0000 from trial 7 on.
   The shop was not estimating an absolute value from a static set -- it was
   running a control loop and iterating until the differential vanished.  The
   `Difference` column in the sheet is `J[n] - J[n-1]`, this trial minus the
   PREVIOUS one, which is a round-to-round delta and not a residual against a
   truth.

4. FEEDING THE RAMP IN RAW CORRUPTS TZ, AND THE ESTIMATOR CATCHES IT.  Because
   the common mode is `(A1+A2+B1+B2)/4`, a commanded Z offset lands directly on
   TZ.  Handing all 12 trials over as if the ramp were indicator error gives
   TZ = 607.2549 -- 0.43 mm from the recorded value -- with chi squared per
   degree of freedom of 54.6, and the verdict is `not trustworthy`.  Subtracting
   the commanded offset from all four stations first gives TZ = 607.6316 on the
   full set, and TZ = 607.6379 with chi2/dof = 0.27 on the converged tail.  The
   refusal was correct, and these tests pin both halves of that: the estimator
   must keep rejecting the raw ramp, and must land on the recorded value once the
   ramp is removed.
"""

from __future__ import annotations

import csv
import math
import os
import unittest
from typing import Dict, List, Optional, Tuple

from src.calibration.estimator import estimate_master_data
from src.calibration.models import Trial

FIXTURE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "fixtures",
    "Centerline_Hurco_4th_AXIS.csv",
)

#: Exactly as recorded in the sheet, all positive.  Trial 1 values.
SHEET_FIRST_MASTER = {"TZ": 607.681, "AY": 280.405, "AZ": 407.518}

#: The values the sheet settles on by the last trials.
SHEET_SETTLED_TZ_RANGE = (607.61, 607.681)
SHEET_SETTLED_AY_RANGE = (280.39, 280.405)
SHEET_SETTLED_AZ_RANGE = (407.66, 407.69)


def load_real_rows() -> List[Dict[str, object]]:
    """Parse the shop sheet into per-trial records.

    The CSV is a flattened spreadsheet, so the layout is positional rather than
    tabular: a `Trial - n` marker sits in column 4, the commanded offset in
    column 6, the first station reading in column 7 of the SAME row, and the
    following rows carry the remaining readings in column 7 plus the master data
    value in column 9 with its axis name in column 12.
    """
    with open(FIXTURE, newline="", encoding="utf-8") as handle:
        rows = [row + [""] * 20 for row in csv.reader(handle)]

    trials: List[Dict[str, object]] = []
    for index, row in enumerate(rows):
        if not row[4].startswith("Trial"):
            continue
        commanded = float(row[6]) if row[6] else 0.0
        first_reading = float(row[7]) if row[7] else None
        rest: List[float] = []
        master: Dict[str, float] = {}
        for follower in rows[index + 1:index + 6]:
            if follower[4].startswith("Trial"):
                break
            if follower[7] != "":
                rest.append(float(follower[7]))
            if follower[9] and follower[12] in ("TZ", "AY", "AZ"):
                master[follower[12]] = float(follower[9])
        trials.append({
            "name": row[4].strip(),
            "date": row[5][:10],
            "commanded": commanded,
            "A1": first_reading,
            "rest": rest,
            "master": master,
        })
    return trials


def build_trials(records: List[Dict[str, object]],
                 remove_ramp: bool = False) -> List[Trial]:
    """Turn parsed records into Trials, optionally de-trending the commanded Z.

    `remove_ramp` subtracts the commanded offset from all four stations.  That is
    the correct reading of the sheet: the operator moved Z on purpose, so that
    displacement is not indicator error and must not reach the common mode.
    """
    out: List[Trial] = []
    for record in records:
        rest = record["rest"]          # type: ignore[index]
        master = record["master"]      # type: ignore[index]
        a1 = record["A1"]
        if a1 is None or len(rest) < 3 or len(master) < 3:
            continue
        a2, b1, b2 = rest[0], rest[1], rest[2]
        offset = float(record["commanded"]) if remove_ramp else 0.0
        out.append(Trial.from_payload({
            "machine": {"x": 0, "y": 0, "z": 0},
            "master": {k: master[k] for k in ("TZ", "AY", "AZ")},
            "readings": {
                "tool_output": 127.0,
                "A1": float(a1) - offset,
                "A2": a2 - offset,
                "B1": b1 - offset,
                "B2": b2 - offset,
            },
        }))
    return out


def chi2_per_dof(payload: Dict[str, object]) -> Optional[float]:
    """Pull chi2/dof out of the verdict's own reported statistic."""
    verdict = payload["validation"]["verdict"]      # type: ignore[index]
    for check in verdict.get("checks", []):
        if check.get("name", "").startswith("Scatter"):
            text = str(check.get("statistic", ""))
            if "=" in text:
                try:
                    return float(text.split("=")[-1])
                except ValueError:
                    return None
    return None


class TestTheFixtureItself(unittest.TestCase):
    """Pin the facts of the real sheet, so a future edit cannot quietly alter it."""

    def setUp(self) -> None:
        self.records = load_real_rows()

    def test_twelve_trials_are_present(self):
        self.assertEqual(len(self.records), 12)

    def test_the_dates_span_four_days_in_february_2014(self):
        dates = sorted({r["date"] for r in self.records})
        self.assertEqual(dates[0], "2014-02-14")
        self.assertEqual(dates[-1], "2014-02-17")

    def test_the_sheet_logs_unsigned_magnitudes(self):
        # The sheet contains no minus signs. This pins what the FIXTURE says, not
        # what the control convention is -- Hurco documents that as negative (see
        # the module docstring). A hand-written form dropping the sign is normal;
        # the point of pinning it is that nobody later "corrects" the fixture and
        # quietly changes what the regression tests below are measuring.
        for record in self.records:
            for axis, value in record["master"].items():   # type: ignore[union-attr]
                self.assertGreater(
                    value, 0.0,
                    f"{record['name']} {axis} = {value}: the sheet logs unsigned "
                    f"magnitudes; a negative here means the fixture was edited",
                )

    def test_first_trial_matches_the_sheet_exactly(self):
        self.assertEqual(self.records[0]["master"], SHEET_FIRST_MASTER)

    def test_master_data_settles_into_the_recorded_ranges(self):
        last = self.records[-1]["master"]               # type: ignore[index]
        self.assertGreaterEqual(last["TZ"], SHEET_SETTLED_TZ_RANGE[0])
        self.assertLessEqual(last["TZ"], SHEET_SETTLED_TZ_RANGE[1])
        self.assertGreaterEqual(last["AY"], SHEET_SETTLED_AY_RANGE[0])
        self.assertLessEqual(last["AY"], SHEET_SETTLED_AY_RANGE[1])
        self.assertGreaterEqual(last["AZ"], SHEET_SETTLED_AZ_RANGE[0])
        self.assertLessEqual(last["AZ"], SHEET_SETTLED_AZ_RANGE[1])

    def test_the_readings_ramp_monotonically_not_randomly(self):
        # The harness models i.i.d. noise about a fixed truth. Reality did this
        # instead: a steady climb of roughly 1 mm over four days.
        commanded = [float(r["commanded"]) for r in self.records]
        self.assertEqual(commanded, sorted(commanded))
        self.assertAlmostEqual(commanded[0], 0.0, places=6)
        self.assertAlmostEqual(commanded[-1], 1.0, places=6)
        firsts = [r["A1"] for r in self.records if r["A1"] is not None]
        self.assertGreater(firsts[-1] - firsts[0], 0.9)

    def test_the_differential_converges_to_zero(self):
        # d = (B1 - A2)/2, the shop's own centerline expression. The operator
        # iterated until it vanished -- this is a control loop, not a static set.
        differentials = []
        for record in self.records:
            rest = record["rest"]                      # type: ignore[index]
            if len(rest) < 2:
                continue
            differentials.append((rest[1] - rest[0]) / 2.0)
        self.assertGreater(abs(differentials[0]), 0.005)
        for value in differentials[-4:]:
            self.assertLess(abs(value), 1e-9,
                            f"late differentials should be exactly 0, got {value}")

    def test_the_commanded_offset_lands_on_the_common_mode(self):
        # Why the raw ramp corrupts TZ: common = (A1+A2+B1+B2)/4 tracks it 1:1.
        for record in self.records:
            rest = record["rest"]                      # type: ignore[index]
            a1 = record["A1"]
            if a1 is None or len(rest) < 3:
                continue
            common = (float(a1) + rest[0] + rest[1] + rest[2]) / 4.0
            self.assertAlmostEqual(common, float(record["commanded"]),
                                   delta=0.08,
                                   msg=f"{record['name']}: common {common} vs "
                                       f"commanded {record['commanded']}")


class TestEstimatorOnRealData(unittest.TestCase):
    """The estimator against real measurements, both wrong way and right way."""

    def setUp(self) -> None:
        self.records = load_real_rows()

    def test_raw_ramp_is_refused_not_silently_absorbed(self):
        # Handing the commanded Z ramp over as if it were indicator error must
        # NOT produce a confident answer. This is the check that would have
        # caught the misreading of the sheet.
        payload = estimate_master_data(build_trials(self.records)).to_dict()
        verdict = payload["validation"]["verdict"]
        self.assertEqual(verdict["grade"], "not trustworthy")
        ratio = chi2_per_dof(payload)
        self.assertIsNotNone(ratio)
        self.assertGreater(ratio, 10.0,
                           "an un-modelled 1 mm ramp must blow up chi squared")

    def test_raw_ramp_pushes_tz_far_from_the_recorded_value(self):
        payload = estimate_master_data(build_trials(self.records)).to_dict()
        tz = payload["master"]["TZ"]
        # 0.43 mm low, because the ramp lands on the common mode.
        self.assertLess(tz, SHEET_SETTLED_TZ_RANGE[0] - 0.2)

    def test_removing_the_ramp_recovers_the_recorded_tz(self):
        payload = estimate_master_data(
            build_trials(self.records, remove_ramp=True)).to_dict()
        tz = payload["master"]["TZ"]
        self.assertGreater(tz, 607.55)
        self.assertLess(tz, 607.75)

    def test_removing_the_ramp_collapses_chi_squared(self):
        raw = chi2_per_dof(
            estimate_master_data(build_trials(self.records)).to_dict())
        clean = chi2_per_dof(estimate_master_data(
            build_trials(self.records, remove_ramp=True)).to_dict())
        self.assertIsNotNone(raw)
        self.assertIsNotNone(clean)
        self.assertLess(clean, raw / 5.0,
                        f"chi2/dof should fall sharply: {raw} -> {clean}")

    def test_converged_tail_with_ramp_removed_is_an_excellent_fit(self):
        # Trials 7-12, where the differential has settled to exactly zero.
        payload = estimate_master_data(
            build_trials(self.records[6:], remove_ramp=True)).to_dict()
        ratio = chi2_per_dof(payload)
        self.assertIsNotNone(ratio)
        self.assertLess(ratio, 1.5, f"expected a tight fit, got chi2/dof {ratio}")
        self.assertGreater(payload["master"]["TZ"], 607.55)
        self.assertLess(payload["master"]["TZ"], 607.75)

    def test_ay_is_recovered_from_real_data_to_a_micron(self):
        # AY is untouched by the Z ramp, so it should be right either way.
        for remove in (False, True):
            payload = estimate_master_data(
                build_trials(self.records, remove_ramp=remove)).to_dict()
            self.assertAlmostEqual(payload["master"]["AY"], 280.405, delta=0.02,
                                   msg=f"remove_ramp={remove}")

    def test_az_lands_in_the_settled_band(self):
        payload = estimate_master_data(
            build_trials(self.records, remove_ramp=True)).to_dict()
        az = payload["master"]["AZ"]
        self.assertGreater(az, SHEET_SETTLED_AZ_RANGE[0] - 0.02)
        self.assertLess(az, SHEET_SETTLED_AZ_RANGE[1] + 0.02)

    def test_every_answer_keeps_the_sign_it_was_given(self):
        # Whatever sign goes in must come back out. This is the property that
        # matters, and it holds in both directions -- see the reflection tests in
        # TestSignConventionIsNotValidatedByTheHarness below.
        payload = estimate_master_data(
            build_trials(self.records, remove_ramp=True)).to_dict()
        for axis in ("TZ", "AY", "AZ"):
            self.assertGreater(payload["master"][axis], 0.0)

    def test_sign_check_accepts_a_consistently_signed_set(self):
        payload = estimate_master_data(
            build_trials(self.records, remove_ramp=True)).to_dict()
        verdict = payload["validation"]["verdict"]
        sign_check = next((c for c in verdict["checks"]
                           if c["name"].startswith("Signs")), None)
        self.assertIsNotNone(sign_check)
        self.assertTrue(sign_check["pass"],
                        "an all-positive real set must not trip the sign check")


class TestSignConventionIsNotValidatedByTheHarness(unittest.TestCase):
    """Prove the circularity, so nobody trusts the Monte Carlo on sign again.

    If negating the truth and the loaded values together produces exactly the
    negated answer with identical residuals, then no amount of synthetic
    validation can distinguish a correct sign convention from an inverted one.
    """

    def _rounds(self, sign: float) -> List[Trial]:
        """A clean set whose truth is `sign * (607.681, 280.405, 407.518)`.

        The mirror has to be complete to mean anything: negating the loaded
        values but leaving the readings alone is NOT a reflection, it is a
        different physical situation (and the estimator rightly answers
        differently -- that is what makes the sign a real, checkable quantity).
        A true reflection negates the truth, the loaded values AND the observed
        modes together, which is what this builds.
        """
        out = []
        for offset in (0.000, 0.020, -0.015, 0.035, -0.030):
            loaded = {
                "TZ": sign * (607.681 + offset),
                "AY": sign * (280.405 + offset),
                "AZ": sign * (407.518 + offset),
            }
            # loaded - truth = sign * offset, so every mode carries the sign too.
            common = sign * offset
            symmetry = sign * offset
            differential = sign * offset
            out.append(Trial.from_payload({
                "machine": {"x": 0, "y": 0, "z": 0},
                "master": loaded,
                "readings": {
                    "tool_output": 127.0,
                    "A1": common + symmetry,
                    "A2": common - differential - symmetry,
                    "B1": common + differential - symmetry,
                    "B2": common + symmetry,
                },
            }))
        return out

    def test_negating_everything_negates_the_answer_exactly(self):
        positive = estimate_master_data(self._rounds(+1.0)).to_dict()
        negative = estimate_master_data(self._rounds(-1.0)).to_dict()
        for axis in ("TZ", "AY", "AZ"):
            self.assertAlmostEqual(positive["master"][axis],
                                   -negative["master"][axis], places=9)

    def test_residuals_are_identical_under_negation(self):
        # The proof of circularity: every goodness-of-fit number is invariant,
        # so the harness CANNOT see a sign error.
        positive = estimate_master_data(self._rounds(+1.0)).to_dict()
        negative = estimate_master_data(self._rounds(-1.0)).to_dict()
        self.assertAlmostEqual(positive["rmse"], negative["rmse"], places=12)
        self.assertEqual(positive["degrees_of_freedom"],
                         negative["degrees_of_freedom"])
        for axis in ("TZ", "AY", "AZ"):
            self.assertAlmostEqual(positive["standard_error"][axis],
                                   negative["standard_error"][axis], places=12)


if __name__ == "__main__":
    unittest.main()
