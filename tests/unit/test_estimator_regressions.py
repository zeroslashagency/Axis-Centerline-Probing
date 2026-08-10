"""Regression locks for defects that were measured, not theorised.

Every test here corresponds to a specific wrong answer the tool gave a real
operator, and each one fails against the code as it stood before the fix.  They
are separated from `test_estimator.py` because that file tests the METHOD --
orthogonality, exact recovery, convergence -- while these pin the narrow
behaviours that were observed to be broken.  A structural test would not have
caught any of them: the arithmetic was fine, the reporting was not.

The comment above each test names the defect it locks in, so a future refactor
that "simplifies" one of these back to its old form has to argue with the failure
rather than with a bare assertion.
"""

from __future__ import annotations

import math
import unittest

from src.calibration.estimator import (
    HUBER_K,
    MODE_NOISE_GAIN,
    MODES,
    OUTLIER_FLOOR_MM,
    PARAMETERS,
    SIGMA_FLOOR,
    AxisLocks,
    _f_critical,
    _t_critical,
    estimate_master_data,
    pooled_sigma,
    predict_readings,
)
from src.calibration.models import Trial


TRUTH = {"TZ": 607.681, "AY": 280.405, "AZ": 407.518}

#: How far a lock is pinned from what the readings say, in mm.  300 microns is
#: the figure from the reported failure: far enough that no operator would call
#: it a rounding difference, and 150x the indicator resolution.
LOCK_ERROR_MM = 0.300


def make_trial(loaded, a1=0.0, a2=0.0, b1=0.0, b2=0.0, tool=127.005):
    return Trial.from_payload(
        {
            "machine": {"x": 120.101, "y": 328.785, "z": -474.627},
            "master": dict(loaded),
            "readings": {
                "tool_output": tool,
                "A1": a1,
                "A2": a2,
                "B1": b1,
                "B2": b2,
            },
        }
    )


def exact_round(loaded, truth=TRUTH):
    """A round whose readings are EXACTLY what the forward model predicts.

    Built through `predict_readings` rather than by re-deriving the inverse basis
    here, so the fixture cannot drift out of step with the physics the estimator
    runs.  Because that model sets drift to zero, B2 == A1: the zero station
    repeats perfectly, which is what drives the free fit's standard error to
    literal zero and is the precondition for the defects below.
    """
    readings = predict_readings(truth, loaded)
    return make_trial(
        loaded,
        a1=readings["A1"],
        a2=readings["A2"],
        b1=readings["B1"],
        b2=readings["B2"],
    )


def exact_set(offsets=(0.000, 0.050, -0.030, 0.020, -0.045)):
    """Rounds that load a different wrong value each time and read it back exactly.

    Varying the loaded values is what makes every axis observable; without it the
    fit could not say where any axis is and the locks would be untestable for a
    different and legitimate reason.
    """
    return [
        exact_round({name: TRUTH[name] + offset for name in PARAMETERS})
        for offset in offsets
    ]


class TestLockContradictedByData(unittest.TestCase):
    """DEFECT: three axes locked 300 microns from what the readings said graded
    "trustworthy", 8 of 8 checks passed, with zero-width confidence intervals.

    A locked axis is eliminated from the fit and held exactly, so a wrong lock
    shifts no residual, widens no interval, and produces no scatter for any other
    check to notice.  The verdict was never shown the lock diagnostics at all, so
    the one failure mode this tool exists to prevent -- keying a confidently wrong
    number into a control -- was the single thing it could not see.
    """

    def _estimate(self, error=LOCK_ERROR_MM):
        locks = AxisLocks(**{name: TRUTH[name] + error for name in PARAMETERS})
        return estimate_master_data(exact_set(), locks=locks)

    def test_a_lock_the_data_contradicts_is_not_graded_trustworthy(self):
        verdict = self._estimate().validation["verdict"]
        self.assertNotEqual(
            verdict["grade"], "trustworthy",
            f"a lock {LOCK_ERROR_MM * 1000:.0f} um from the readings was "
            f"presented as supported by the data: {verdict['headline']}",
        )

    def test_the_failing_check_names_the_locks(self):
        verdict = self._estimate().validation["verdict"]
        failed = [check for check in verdict["checks"] if not check["pass"]]
        self.assertTrue(failed, "no check failed at all")
        lock_checks = [
            check for check in failed if "lock" in check["name"].lower()
        ]
        self.assertTrue(
            lock_checks,
            f"nothing among the failing checks blamed the locks: "
            f"{[check['name'] for check in failed]}",
        )
        # The operator needs to know WHICH axis to unlock, not just that one is
        # wrong; all three are pinned here and all three are wrong.
        blamed = lock_checks[0]["detail"] + " " + lock_checks[0]["statistic"]
        for name in PARAMETERS:
            self.assertIn(name, blamed, f"{name} was not named as a bad lock")

    def test_the_headline_blames_the_lock_and_not_the_scatter(self):
        """Round-to-round agreement also fails here, but only BECAUSE the locks
        hold every round 300 microns off.  Blaming scatter sends the operator to
        re-probe a setup that is fine.
        """
        verdict = self._estimate().validation["verdict"]
        self.assertIn("lock", verdict["headline"].lower())

    def test_zero_width_intervals_do_not_read_as_confidence(self):
        # The intervals genuinely are zero-width -- a locked axis is held exactly
        # -- so the guard cannot be "widen them". It has to be that the verdict
        # refuses to call the answer trustworthy while they are.
        estimate = self._estimate()
        for name in PARAMETERS:
            low, high = estimate.interval95[name]
            self.assertEqual(low, high)
        self.assertNotEqual(estimate.validation["verdict"]["grade"], "trustworthy")

    def test_checks_passed_is_not_inflated_by_checks_that_never_ran(self):
        """With every axis locked chi2/dof cannot be formed, and "not available"
        used to be counted among the checks that passed -- which is how a green
        "8 of 8" sat on top of a fit that had tested nothing.
        """
        verdict = self._estimate().validation["verdict"]
        self.assertGreater(
            verdict["checks_unassessed"], 0,
            "with every axis locked at least one check cannot be assessed",
        )
        self.assertEqual(
            verdict["checks_passed"],
            verdict["checks_total"]
            - len([c for c in verdict["checks"] if not c["pass"]])
            - verdict["checks_unassessed"],
        )
        self.assertLess(verdict["checks_passed"], verdict["checks_total"])

    def test_a_lock_the_data_supports_is_still_accepted(self):
        # The guard must not become a blanket refusal to trust any locked fit.
        locks = AxisLocks(**{name: TRUTH[name] for name in PARAMETERS})
        estimate = estimate_master_data(exact_set(), locks=locks)
        for name in PARAMETERS:
            self.assertTrue(
                estimate.lock_diagnostics[name]["agrees"],
                f"{name} locked exactly on the truth was reported as disagreeing",
            )


class TestLockFTestOnAnExactFit(unittest.TestCase):
    """DEFECT: a CORRECT lock was reported red on a set that fits exactly.

    The joint F test guarded its denominator with `<= 0`, but on a set that fits
    exactly neither SSR is zero -- both are roundoff.  Measured on the eight
    rounds below with TZ locked on the truth to every digit: SSR_free 6.5e-20,
    SSR_locked 1.2e-19, so the ratio of two dust quantities came out F = 16.8
    against a limit of 9.0, and the grade fell to "provisional".

    That stayed invisible until the "Locked axes agree with the readings" check
    began surfacing the joint test to the operator, at which point a lock that
    was exactly right produced "Usable, with one reservation" -- while the
    per-axis t test on the same fit said "the data agree with this lock" with a
    difference of 0.0.  `_lock_f_test`'s own docstring promises those two cannot
    contradict each other.

    The fixture is deliberately NOT `exact_set()`.  That helper offsets all three
    axes by one common figure from a positive TRUTH, and the cancellation happens
    to land the residuals on literal 0.0 -- which the old `<= 0` guard caught, so
    the defect does not reproduce there.  These are the signed values off a real
    control (TZ and AZ negative) with the readings rounded to four decimals the
    way the JSON payload carries them, which is what leaves ~7e-14 of residual
    dust behind instead of a clean zero.

    The tests below fail against the `<= 0` guard and pass against the floor.
    """

    #: Signed as the operator keys them, not normalised to positive.
    SIGNED_TRUTH = {"TZ": -607.681, "AY": 280.405, "AZ": -407.518}

    #: Eight independently loaded rounds; every axis observable.
    LOADED = (
        (-607.5, 280.2, -407.3),
        (-607.9, 280.6, -407.7),
        (-607.6, 280.3, -407.45),
        (-608.0, 280.7, -407.8),
        (-607.4, 280.1, -407.2),
        (-607.75, 280.5, -407.6),
        (-607.55, 280.25, -407.35),
        (-608.1, 280.8, -407.9),
    )

    def _trials(self):
        trials = []
        for tz, ay, az in self.LOADED:
            loaded = {"TZ": tz, "AY": ay, "AZ": az}
            readings = predict_readings(self.SIGNED_TRUTH, loaded)
            trials.append(
                make_trial(
                    loaded,
                    # Four decimals: what the browser's JSON actually sends.
                    a1=round(readings["A1"], 4),
                    a2=round(readings["A2"], 4),
                    b1=round(readings["B1"], 4),
                    b2=round(readings["B2"], 4),
                )
            )
        return trials

    def _estimate(self, error=0.0):
        locks = AxisLocks(TZ=self.SIGNED_TRUTH["TZ"] + error)
        return estimate_master_data(self._trials(), locks=locks)

    def test_the_precondition_holds_the_free_fit_really_is_roundoff(self):
        # Both halves matter.  Below the indicator resolution, so the fit is
        # "exact" in every sense the operator cares about -- but strictly ABOVE
        # zero, which is the whole reason `<= 0` failed to catch it.  If a future
        # fixture change lands these residuals on literal 0.0 the old guard would
        # cover the case and the rest of this class would be testing nothing.
        estimate = self._estimate()
        self.assertLess(estimate.rmse, 1e-9)
        self.assertGreater(estimate.rmse, 0.0)

    def test_a_correct_lock_does_not_fail_the_joint_test(self):
        f_test = self._estimate().lock_f_test
        self.assertTrue(
            f_test["acceptable"],
            f"a lock on the truth was rejected jointly: {f_test}",
        )

    def test_the_joint_test_declines_rather_than_dividing_by_roundoff(self):
        # Declining is the honest answer: there is no residual signal to test
        # against, so no verdict is available either way.
        self.assertIsNone(self._estimate().lock_f_test["statistic"])

    def test_the_two_lock_diagnostics_do_not_contradict_each_other(self):
        estimate = self._estimate()
        self.assertTrue(estimate.lock_diagnostics["TZ"]["agrees"])
        self.assertTrue(estimate.lock_f_test["acceptable"])

    def test_the_operator_facing_check_passes_on_a_correct_lock(self):
        verdict = self._estimate().validation["verdict"]
        lock_check = next(
            check
            for check in verdict["checks"]
            if check["name"] == "Locked axes agree with the readings"
        )
        self.assertTrue(lock_check["pass"], lock_check["detail"])
        self.assertEqual(verdict["grade"], "trustworthy")

    def test_a_wrong_lock_is_still_caught_on_the_same_fixture(self):
        # The floor must not have bought the pass by disabling the check: the
        # per-axis t test still has to reject a lock that is plainly out.
        estimate = self._estimate(error=0.300)
        self.assertFalse(estimate.lock_diagnostics["TZ"]["agrees"])
        verdict = estimate.validation["verdict"]
        self.assertNotEqual(verdict["grade"], "trustworthy")
        self.assertIn("TZ", verdict["headline"])


class TestLockDiagnosticsWithoutASigma(unittest.TestCase):
    """DEFECT: `agrees` was `t_stat is None or abs(t_stat) <= LIMIT`, so a missing
    t statistic counted as agreement.

    On an exact set the free fit reproduces the readings perfectly, its standard
    error comes out at literal zero, and the t statistic is therefore undefined.
    "No evidence against the lock" was read as "evidence for the lock", so a lock
    300 microns out reported "the data agree with this lock".
    """

    def _diagnostic(self, error):
        locks = AxisLocks(TZ=TRUTH["TZ"] + error)
        estimate = estimate_master_data(exact_set(), locks=locks)
        return estimate.lock_diagnostics["TZ"]

    def test_the_precondition_holds_no_sigma_and_no_t_statistic(self):
        # If this stops being true the rest of the class is testing nothing.
        entry = self._diagnostic(LOCK_ERROR_MM)
        self.assertEqual(entry["standard_error"], 0.0)
        self.assertIsNone(entry["t_statistic"])

    def test_a_large_difference_does_not_agree_merely_for_want_of_a_sigma(self):
        entry = self._diagnostic(LOCK_ERROR_MM)
        self.assertFalse(
            entry["agrees"],
            f"a {LOCK_ERROR_MM * 1000:.0f} um disagreement was reported as "
            f"agreement because the standard error was zero",
        )

    def test_the_verdict_quotes_microns_when_it_has_no_sigma_to_quote(self):
        entry = self._diagnostic(LOCK_ERROR_MM)
        self.assertIn("micron", entry["verdict"])
        # Formatting a None t statistic into the note used to raise TypeError.
        self.assertIn("300.0", entry["verdict"])

    def test_the_note_reaches_the_operator_without_a_sigma(self):
        locks = AxisLocks(TZ=TRUTH["TZ"] + LOCK_ERROR_MM)
        estimate = estimate_master_data(exact_set(), locks=locks)
        self.assertTrue(
            any("is locked at" in note and "TZ" in note for note in estimate.notes),
            "the operator was never told the lock disagrees",
        )

    def test_a_difference_inside_the_indicator_resolution_still_agrees(self):
        """With no sigma the difference is judged against what the instrument can
        read.  Below one indicator division there is nothing to report, and
        calling that a disagreement would fail every well-set-up locked fit.
        """
        entry = self._diagnostic(SIGMA_FLOOR)
        self.assertLessEqual(abs(entry["difference"]), OUTLIER_FLOOR_MM)
        self.assertTrue(entry["agrees"])


class TestExternalIntervalIsNeverNarrower(unittest.TestCase):
    """DEFECT: the interval labelled "widened for disagreement" came back NARROWER
    than the internal one.

    Two causes, both fixed.  The external bar was formed on the fit's 3N-3 dof
    while the internal one used the effective dof, so at N=5 it borrowed
    t(12) = 2.179 against t(4) = 2.776 -- a 21% tighter figure purely from the
    lookup.  And the Birge factor was applied a second time on top of a covariance
    that already carried it.  Measured on this shape: internal TZ width 1.2415 um
    against an external 0.9745 um, on the interval the UI tells the operator to
    decide on.
    """

    #: A consistent, low-noise set: five rounds agreeing to a few microns with a
    #: repeating (non-trending) jitter, so the Birge inflation lands near 1.0 and
    #: the dof mismatch is the only thing left that could make the external bar
    #: narrower.  A trending pattern would be real changing geometry.
    JITTER = (0.0, 0.005, -0.005, 0.0025, -0.0025)

    def _estimate(self):
        trials = [
            make_trial(
                TRUTH,
                a1=0.0,
                a2=0.150 + self.JITTER[i],
                b1=0.130,
                b2=0.003,
            )
            for i in range(len(self.JITTER))
        ]
        return estimate_master_data(trials)

    def test_the_fixture_really_does_sit_near_a_birge_of_one(self):
        # The point of the fixture: no real inflation to hide behind, so any
        # narrowing is the defect rather than the data.
        consistency = self._estimate().validation["consistency"]
        self.assertAlmostEqual(consistency["birge_ratio"], 1.0, delta=0.2)

    def test_the_two_intervals_are_formed_on_the_same_dof(self):
        # The mechanism, asserted directly: these differed before the fix, and
        # the smaller t value alone produced the narrower "wider" interval.
        estimate = self._estimate()
        dof = estimate.validation["effective_dof"]
        self.assertNotEqual(
            dof["fit"], dof["interval"],
            "fixture no longer exercises the dof mismatch",
        )
        self.assertGreater(_t_critical(dof["interval"]), _t_critical(dof["fit"]))

    def test_external_interval_is_never_narrower_than_internal(self):
        estimate = self._estimate()
        for name in PARAMETERS:
            low, high = estimate.interval95[name]
            ext_low, ext_high = estimate.interval95_external[name]
            self.assertGreaterEqual(
                ext_high - ext_low, (high - low) - 1e-15,
                f"{name}: the interval sold as widened for disagreement came "
                f"back {(high - low - (ext_high - ext_low)) * 1000:.4f} um "
                f"NARROWER than the internal one",
            )

    def test_external_standard_error_is_never_below_internal(self):
        estimate = self._estimate()
        for name in PARAMETERS:
            self.assertGreaterEqual(
                estimate.standard_error_external[name],
                estimate.standard_error[name] - 1e-18,
                f"{name}: the figure the UI says to trust is tighter than the "
                f"one it is meant to widen",
            )


class TestPooledSigmaFloor(unittest.TestCase):
    """DEFECT: `pooled_sigma` floored an EMPTY list at SIGMA_FLOOR but let a list
    of exact zeros return 0.0.

    Zero drift is not evidence of zero noise: it means every round's zero station
    was keyed to the same number, which happens on a good setup and on any reading
    recorded to three decimals.  The literal 0.0 propagated into the
    round-to-round gates as "no repeatability data to compare against", and both
    of them then stood down on sets whose rounds disagreed by hundreds of microns.
    """

    def test_zero_drift_is_floored_not_taken_as_zero_noise(self):
        self.assertEqual(pooled_sigma([0.0] * 5), SIGMA_FLOOR)

    def test_an_empty_set_is_floored_as_it_always_was(self):
        self.assertEqual(pooled_sigma([]), SIGMA_FLOOR)

    def test_the_floor_never_understates_real_scatter(self):
        # The floor is a floor, not a clamp: real drift must come through.
        drifts = [0.060, -0.040, 0.050, -0.030, 0.045]
        expected = math.sqrt(sum(d * d for d in drifts) / (2.0 * len(drifts)))
        self.assertGreater(expected, SIGMA_FLOOR)
        self.assertAlmostEqual(pooled_sigma(drifts), expected, places=12)

    def test_the_result_is_always_positive(self):
        for drifts in ([], [0.0], [0.0] * 12, [0.0, 0.0, 1e-15]):
            self.assertGreaterEqual(pooled_sigma(drifts), SIGMA_FLOOR)


class TestFCriticalTable(unittest.TestCase):
    """DEFECT: `_f_critical` fell back to `max()` over every entry with
    num <= numerator and den <= denominator, and that set always contained
    (1, 2) = 18.51, the largest value in the table.

    Enumerated over the shapes `_variance_components` actually builds (numerator =
    rounds - free parameters, denominator = rounds), N=7 and every N from 9 to 13
    returned 18.51.  True F(6,9) at 95% is 3.37, so the reproducibility gate ran
    5-8x too permissive on most set sizes: a set whose rounds genuinely disagreed
    had to clear a bar meant for two degrees of freedom.  A gate that permissive is
    not conservative, it is switched off.
    """

    #: The (numerator, denominator) pairs the tool builds with all three axes
    #: free: numerator = N - 3, denominator = N.
    SHAPES = tuple((count - 3, count) for count in range(5, 14))

    #: Published 95th-percentile F values.  The tolerance absorbs the table's
    #: two-decimal rounding and the conservative neighbour step, not a factor of
    #: five.
    PUBLISHED = {
        (2, 12): 3.89,
        (3, 12): 3.49,
        (6, 9): 3.37,
        (12, 12): 2.69,
    }

    def test_the_corner_is_no_longer_returned_for_shapes_the_tool_builds(self):
        for numerator, denominator in self.SHAPES:
            with self.subTest(shape=(numerator, denominator)):
                self.assertLess(
                    _f_critical(numerator, denominator), 18.51,
                    f"F({numerator},{denominator}) still returns the (1,2) corner",
                )

    def test_the_shapes_that_used_to_return_the_corner_are_now_sane(self):
        # N=7 and N=9..13 are exactly the sizes that hit 18.51 before the fix.
        # Every true value across this range is under 4.2.
        for count in (7, 9, 10, 11, 12, 13):
            numerator, denominator = count - 3, count
            with self.subTest(rounds=count):
                self.assertLess(
                    _f_critical(numerator, denominator), 4.5,
                    f"{count} rounds: F({numerator},{denominator}) is far above "
                    f"any published 95% value for this shape",
                )

    def test_values_match_published_tables(self):
        for (numerator, denominator), published in self.PUBLISHED.items():
            with self.subTest(shape=(numerator, denominator)):
                self.assertAlmostEqual(
                    _f_critical(numerator, denominator), published, delta=0.15,
                    msg=f"F({numerator},{denominator}) disagrees with the "
                    f"published 95% value {published}",
                )

    def test_the_gate_is_still_conservative_not_merely_smaller(self):
        """Rounding UP is the point: an operator must never be told their rounds
        disagree on the strength of an approximated lookup.  So the returned value
        must sit at or above the true F, just not five times above it.
        """
        for (numerator, denominator), published in self.PUBLISHED.items():
            with self.subTest(shape=(numerator, denominator)):
                self.assertGreaterEqual(
                    _f_critical(numerator, denominator), published - 1e-9,
                )

    def test_f_falls_as_rounds_accumulate(self):
        # More data must never make the gate harder to clear.
        criticals = [_f_critical(num, den) for num, den in self.SHAPES]
        for earlier, later in zip(criticals, criticals[1:]):
            self.assertLessEqual(later, earlier + 1e-12)


class TestTCriticalMonotonicity(unittest.TestCase):
    """DEFECT: `_t_critical` took a `dof > 60 -> 1.96` shortcut BEFORE consulting
    the table.

    1.96 is the dof -> infinity limit and t approaches it from above, so returning
    it at a finite dof is anti-conservative rather than approximate.  It also put a
    step in the lookup: dof 60 returned 2.000 and dof 61 returned 1.96, so one
    extra round of data bought a 2% narrower interval out of the table rather than
    out of the readings.
    """

    def test_t_is_monotonically_non_increasing_in_dof(self):
        criticals = {dof: _t_critical(dof) for dof in range(1, 200)}
        for dof in range(1, 199):
            self.assertLessEqual(
                criticals[dof + 1], criticals[dof] + 1e-12,
                f"t rose from dof {dof} to {dof + 1}: "
                f"{criticals[dof]} -> {criticals[dof + 1]}",
            )

    def test_there_is_no_step_at_the_sixty_boundary(self):
        self.assertEqual(_t_critical(61), _t_critical(60))

    def test_no_finite_dof_returns_the_infinite_sample_limit(self):
        # 1.96 is the limit, never an attained value; anything above the last
        # tabulated dof holds the plateau instead.
        for dof in (61, 100, 500, 10_000):
            with self.subTest(dof=dof):
                self.assertGreater(_t_critical(dof), 1.96)

    def test_small_samples_are_still_treated_honestly(self):
        # The plateau must not have flattened the small-sample end.
        self.assertGreater(_t_critical(2), _t_critical(10))
        self.assertGreater(_t_critical(10), _t_critical(60))


class TestToolGeometryGateNeedsResolvableMovement(unittest.TestCase):
    """DEFECT: a 0.4 micron spread in the reference tool reading, moving in perfect
    lockstep with the common mode, gave r = 1.00 and FAILED the tool-geometry gate.

    0.4 microns is a fifth of one indicator division -- the same number keyed every
    round with a single digit of rounding noise.  The gate told the operator tool
    geometry was leaking into TZ when the tool had not moved at all.  A
    quantisation staircase produces the same perfect correlation.
    """

    #: 0.1 micron per round over five rounds: a 0.4 micron total spread, well
    #: under the 2 micron OUTLIER_FLOOR_MM this module uses everywhere else as the
    #: smallest difference it will call real.
    STEP_MM = 0.0001

    def _estimate(self, step=STEP_MM):
        # R and the common mode move together by construction: a common-mode shift
        # is a shift of all four readings, so this is r = 1.00 exactly.
        trials = [
            make_trial(
                TRUTH,
                a1=step * i,
                a2=step * i + 0.150,
                b1=step * i + 0.130,
                b2=step * i,
                tool=127.005 + step * i,
            )
            for i in range(5)
        ]
        return estimate_master_data(trials)

    def test_the_fixture_really_is_perfectly_correlated(self):
        # Without this the test would pass for the wrong reason.
        diagnostics = self._estimate().tool_diagnostics
        self.assertAlmostEqual(
            abs(diagnostics["correlation_with_common_mode"]), 1.0, places=9
        )

    def test_a_negligible_spread_is_not_called_a_correlation(self):
        diagnostics = self._estimate().tool_diagnostics
        self.assertLess(diagnostics["spread"], OUTLIER_FLOOR_MM)
        self.assertFalse(
            diagnostics["spread_resolvable"],
            "a spread below the indicator resolution was treated as measurable",
        )
        self.assertFalse(
            diagnostics["correlated"],
            "r = 1.00 over 0.4 microns was reported as tool error leaking into TZ",
        )

    def test_the_gate_passes_and_says_why(self):
        verdict = self._estimate().validation["verdict"]
        gate = next(
            check for check in verdict["checks"]
            if check["name"] == "Tool geometry held still"
        )
        self.assertTrue(gate["pass"])
        # Quoting "r = +1.00" next to a passing check reads as a contradiction,
        # so the statistic has to explain itself instead.
        self.assertNotIn("1.00", gate["statistic"])
        self.assertIn("resolve", gate["statistic"])

    def test_a_real_tool_movement_is_still_caught(self):
        # The precondition must not become a blanket amnesty: 50 microns per round
        # is a tool that genuinely moved.
        diagnostics = self._estimate(step=0.050).tool_diagnostics
        self.assertGreater(diagnostics["spread"], OUTLIER_FLOOR_MM)
        self.assertTrue(diagnostics["spread_resolvable"])
        self.assertTrue(
            diagnostics["correlated"],
            "a tool that moved 200 microns in lockstep with TZ went unreported",
        )


class TestAllLockedIsNotTooFewRounds(unittest.TestCase):
    """DEFECT: with every axis locked, the consistency gate reported "not enough
    test cases to judge consistency".

    Two different causes reach the same branch and they need opposite advice.  With
    every axis locked there are no free parameters left, so the fit carries no
    spare information no matter how many rounds are added -- telling the operator
    they need more test cases sent them to probe rounds that could not possibly
    help.
    """

    def _estimate(self, rounds=6):
        trials = [
            make_trial(
                TRUTH,
                a1=0.0,
                a2=0.150,
                b1=0.130,
                b2=0.001 + 0.0005 * (i % 3),
            )
            for i in range(rounds)
        ]
        locks = AxisLocks(**{name: TRUTH[name] for name in PARAMETERS})
        return estimate_master_data(trials, locks=locks)

    def test_the_message_does_not_blame_the_number_of_rounds(self):
        # Six rounds is above MIN_TEST_CASES, so "not enough test cases" is not
        # merely unhelpful here, it is false.
        consistency = self._estimate().validation["consistency"]
        self.assertIsNone(consistency["reduced_chi_square"])
        self.assertNotIn("not enough test cases", consistency["reading"])

    def test_the_message_names_the_locks_as_the_cause(self):
        consistency = self._estimate().validation["consistency"]
        self.assertIn("locked", consistency["reading"])
        self.assertIn("unlock", consistency["reading"].lower())

    def test_adding_rounds_does_not_change_the_diagnosis(self):
        """The distinguishing property: more data cannot fix this, so the advice
        must be identical at 6 rounds and at 20.
        """
        self.assertEqual(
            self._estimate(rounds=6).validation["consistency"]["reading"],
            self._estimate(rounds=20).validation["consistency"]["reading"],
        )

    def test_an_unlocked_fit_keeps_the_original_wording(self):
        # The too-few-rounds branch still exists and still applies when the cause
        # really is the row count.
        trials = [
            make_trial(TRUTH, a1=0.0, a2=0.150, b1=0.130, b2=0.001)
            for _ in range(3)
        ]
        consistency = estimate_master_data(
            trials, min_cases=3
        ).validation["consistency"]
        if consistency["reduced_chi_square"] is None:
            self.assertIn("not enough test cases", consistency["reading"])


class TestNoiseModelConstants(unittest.TestCase):
    """DEFECT: both constants were unpinned.  A verifier set every entry of
    MODE_NOISE_GAIN to 1.0, and changed HUBER_K from 1.345 to 2.5, with all 285
    tests still passing.

    Neither constant is arbitrary and neither is cosmetic.  The gains are what make
    chi2/dof, and therefore every reported interval, mean anything -- flattening
    them to 1.0 treats all three mode rows as equally noisy and measured 95%
    coverage falls to 76-79%.  A test suite that cannot tell the difference is not
    testing the uncertainty model.
    """

    #: The orthogonal mode basis over (A1, A2, B1, B2), from `decompose_readings`.
    #: Each gain is the sd multiplier the mode applies to i.i.d. indicator noise,
    #: which for a linear combination is the Euclidean norm of its coefficients.
    #: So gain^2 is the squared norm, and that is what is asserted -- deriving the
    #: constants from the basis rather than re-typing the four numbers, so a change
    #: to either one has to disagree with the other.
    BASIS = {
        "common": (0.25, 0.25, 0.25, 0.25),
        "differential": (0.0, -0.5, 0.5, 0.0),
        "symmetry": (0.25, -0.25, -0.25, 0.25),
        "drift": (-1.0, 0.0, 0.0, 1.0),
    }

    #: Squared norms of the rows above: common 0.25, differential 0.5,
    #: symmetry 0.25, drift 2.0.
    EXPECTED_SQUARED_GAIN = {
        "common": 0.25,
        "differential": 0.5,
        "symmetry": 0.25,
        "drift": 2.0,
    }

    def test_each_gain_is_the_norm_of_its_mode_vector(self):
        for mode, coefficients in self.BASIS.items():
            with self.subTest(mode=mode):
                squared_norm = sum(c * c for c in coefficients)
                self.assertAlmostEqual(
                    squared_norm, self.EXPECTED_SQUARED_GAIN[mode], places=12,
                    msg=f"{mode} basis vector changed shape",
                )
                self.assertAlmostEqual(
                    MODE_NOISE_GAIN[mode] ** 2, squared_norm, places=12,
                    msg=f"{mode} gain no longer matches its mode vector",
                )

    def test_the_gains_are_the_documented_values(self):
        self.assertAlmostEqual(MODE_NOISE_GAIN["common"], 0.5, places=12)
        self.assertAlmostEqual(MODE_NOISE_GAIN["symmetry"], 0.5, places=12)
        self.assertAlmostEqual(
            MODE_NOISE_GAIN["differential"], 1.0 / math.sqrt(2.0), places=12
        )
        self.assertAlmostEqual(
            MODE_NOISE_GAIN["drift"], math.sqrt(2.0), places=12
        )

    def test_the_gains_are_not_all_one(self):
        """The exact failure the verifier demonstrated.  Flattening the gains is
        the one change that leaves the fit running and every structural property
        intact while silently breaking interval coverage.
        """
        self.assertNotEqual(
            set(MODE_NOISE_GAIN.values()), {1.0},
            "the mode noise gains have been flattened to 1.0",
        )

    def test_the_modes_the_fit_actually_uses_all_carry_a_gain(self):
        # A gain missing for a mapped mode would be a KeyError at fit time.
        for name in PARAMETERS:
            self.assertIn(MODES[name], MODE_NOISE_GAIN)

    def test_huber_k_is_the_standard_constant(self):
        """1.345 is not a tuning knob.  It is the value giving 95% asymptotic
        efficiency against Gaussian noise while still bounding an outlier's
        influence, and it is what makes the robust fit's error bars comparable to
        an ordinary least-squares fit's on clean data.  Raising it towards 2.5
        widens the quadratic region until the fit is effectively unweighted least
        squares again, which is exactly the fragility the IRLS pass exists to
        remove -- and no existing test noticed the change.
        """
        self.assertAlmostEqual(HUBER_K, 1.345, places=12)


if __name__ == "__main__":
    unittest.main()
