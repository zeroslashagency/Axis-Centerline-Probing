"""
The independent physics simulator, checked against the REAL 2014 shop log.

WHY THIS FILE EXISTS
--------------------
`tests/simulation/machine.py` derives indicator readings from rigid-body
kinematics and never imports the estimator, so agreement between the two means
something.  But "independent" is not the same as "faithful": a simulator can be
perfectly self-consistent and still model a machine that does not exist.  The
only external truth available is `tests/fixtures/Centerline_Hurco_4th_AXIS.csv`,
12 trials on a Hurco VMX SR taken 14-17 February 2014, and this file calibrates
the simulator against it and then pins what the calibrated simulator reveals.

Facts (a)-(e) referenced below are the ones established in
`tests/unit/test_real_shop_data.py`; `load_real_rows` is imported from there
rather than re-parsed, so there is exactly one parser for the fixture.

WHAT THE CALIBRATION FOUND
--------------------------
1. THE RAMP IS REPRODUCED, AND IT IS PURELY COMMON MODE.  The real OLS slopes on
   the three populated stations are +84.02, +85.49 and +96.61 micron per trial,
   mean +88.71.  `thermal_per_round_mm` is a per-round constant added to all four
   stations, so it reproduces the mean slope essentially exactly (to within the
   1 micron indicator quantisation) but CANNOT reproduce the 12.6 micron spread
   BETWEEN the three stations -- a single common term makes all four slopes
   identical by construction.  That residual spread is real structure the
   thermal model does not contain, and the tests below state the tolerance
   rather than hiding it.

2. FACT (c) HOLDS EXACTLY, AND IT IS A STRUCTURAL PROPERTY, NOT A COINCIDENCE.
   A common-mode ramp cancels in `d = (B1 - A2)/2` identically, for any ramp
   magnitude, at any round, on top of any centreline error.  Verified up to a
   5 mm/round ramp -- 60x the real one -- with `d` unchanged to the last bit.
   This is what makes the real sheet's "d -> 0 from trial 7" compatible with a
   1 mm reading climb, and it is the strongest single constraint the fixture
   places on the simulator.

3. THE +/-90 DIFFERENCING DOES NOT CANCEL ECCENTRICITY.  The module docstring of
   machine.py says eccentricity "is exactly what the +/-90 differencing is
   designed to cancel -- so it is a good self-test".  Measured, it is not: on the
   Z-sensitive dial the procedure actually uses, eccentricity enters `d` as
   exactly `eccentricity_mm * cos(phase)`.  It cancels only at phase 90 and 270
   degrees.  At phase 0 a 50 micron eccentric feature puts a full 50 microns into
   the differential -- five times the 10 micron convergence target -- and it is
   indistinguishable from a real centreline offset.  The tests pin the cos law,
   because a self-test that passes only for one setup phase is not a self-test.

4. BACKLASH ENTERS THE DRIFT MODE TOO.  The docstring says backlash "applies on
   direction change only, so -90 then +90 picks it up but a repeat of the same
   station does not".  The station order is 0, -90, +90, 0: the final zero is
   reached by reversing back from +90, so it IS a direction change.  Measured,
   `backlash_mm` puts `b/2` into `d` AND `-b/2` into the drift mode `B2 - A1`.
   That matters because the estimator uses the drift mode as its honest noise
   estimate (see `decompose_readings`): backlash therefore inflates the sigma it
   is weighted by, so a systematic error masquerades as random scatter.

5. THE NON-CIRCULAR ROUND TRIP CLOSES -- AT THE RADIAL SETUP, AND ONLY THERE.
   This entry used to read "DOES NOT CLOSE": with every error source off and zero
   noise, physics-generated rounds came back wrong by up to 20 microns on the
   Z-sensitive dial and 32 microns on the Y-sensitive one, and the cause was
   diagnosed as a mode-attribution disagreement in the ESTIMATOR.  It was not.
   The reconciliation recorded in `tests/unit/test_physics_reconciliation.py`
   found three defects in the SIMULATOR -- a rotation-difference reading model
   that made the theta = 0 stations blind to the centreline, a table-mounted dial
   that cannot reverse the AY term the way the estimator's basis does, and a
   `truth - loaded` sign convention where the documented model requires
   `loaded - truth`.  With those corrected the round trip closes exactly at the
   radial setup (`sensitive_deg = 0`, `Y_DIAL` below): 0.0000 microns on all
   three axes, rmse 0.0, chi2/dof 0.00, graded `trustworthy`.

   What survives is the SETUP dependence, and it survives with teeth.  The
   Z-sensitive dial (`sensitive_deg = 90`) still misses -- 12.48 microns worst
   axis on noise-free data -- because on that dial AY drives the differential and
   AZ splits between common and symmetry, which is not the basis the estimator
   inverts.  The estimator does not quietly return the wrong answer there: it
   reports chi2/dof = 1136.66 and grades the set `not trustworthy`.  The class
   below pins both halves, because "the estimator is wrong" and "the estimator
   refuses a setup it does not model" are very different findings.

CONVENTION, STATED ONCE
-----------------------
Every signed quantity in this file follows the simulator's own convention,
`observed_error = loaded - truth`, from `truth = loaded - observed_error`.  A
positive reading therefore means the value currently in the control is too HIGH.
This is the direction that cost a long debugging session, and it is the direction
several assertions below depend on, so do not flip a sign here to make a test
pass without re-reading step 2 of `machine.py`'s `_station_reading`.
"""

from __future__ import annotations

import math
import unittest
from typing import Dict, List, Tuple

from src.calibration.estimator import (
    PARAMETERS,
    decompose_readings,
    estimate_master_data,
    pooled_sigma,
    predict_readings,
)
from src.calibration.metrics import derive
from src.calibration.models import Trial, ValidationError
from src.calibration.solver import solve_correction
from tests.simulation.harness import build_trials
from tests.simulation.machine import (
    NOMINAL_STATIONS,
    MachineErrors,
    MachineSimulator,
    MachineTruth,
    ProbeSetup,
    simulate_session,
)
from tests.unit.test_real_shop_data import load_real_rows

#: The truth used throughout: the values the real sheet records for trial 1, so
#: the simulator is exercised at the same magnitudes the real machine was.
TRUTH = MachineTruth(centreline_y=280.405, centreline_z=407.518, datum_z=607.681)

#: `thermal_per_round_mm` fitted to the real ramp.  0.0887 mm/round is the mean
#: of the three real station slopes (+84.02, +85.49, +96.61 micron per trial);
#: 0.0854 is the least-squares fit when the real per-trial master data steps are
#: also loaded into the simulator.  Both are quoted because they answer different
#: questions and the tests use each where it belongs.
FITTED_THERMAL_MEAN_MM = 0.0887
FITTED_THERMAL_LS_MM = 0.0854

#: Noise off, so every effect below is attributable to the term that produced it.
#: `MachineErrors` defaults `noise_mm` to 5 microns, which would swamp the exact
#: algebraic identities these tests are pinning.
NO_ERRORS = MachineErrors(noise_mm=0.0)

#: A purely Z-sensitive dial.  NOT `ProbeSetup`'s default and NOT the setup the
#: estimator inverts -- an earlier version of this file called it "the orientation
#: the shop procedure implies", which was wrong and is what several of the
#: superseded findings below were really measuring.  It is kept because it is a
#: real alternative procedure and because it is where the setup dependence shows.
Z_DIAL = ProbeSetup(sensitive_deg=90.0)

#: The radial setup: the dial looks down the Y of the rotated frame.  This is
#: `ProbeSetup`'s default (`sensitive_deg = 0.0`), the setup the estimator's mode
#: basis inverts, and the one the vendor procedures describe -- Haas derives the Z
#: centre from the Y readings taken at +/-90.  Named `Y_DIAL` for the axis it
#: reads; `RADIAL_DIAL` is an alias so the intent is legible either way.
Y_DIAL = ProbeSetup(sensitive_deg=0.0)
RADIAL_DIAL = Y_DIAL


def ols_slope(values: List[float]) -> float:
    """Ordinary least-squares slope of `values` against round index, mm/round."""
    count = len(values)
    xs = list(range(count))
    mean_x = sum(xs) / count
    mean_y = sum(values) / count
    sxy = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, values))
    sxx = sum((x - mean_x) ** 2 for x in xs)
    return sxy / sxx


def pearson(xs: List[float], ys: List[float]) -> float:
    """Pearson r.  Used for fact (b), the R-to-common-mode correlation."""
    count = len(xs)
    mean_x = sum(xs) / count
    mean_y = sum(ys) / count
    dx = [x - mean_x for x in xs]
    dy = [y - mean_y for y in ys]
    return sum(a * b for a, b in zip(dx, dy)) / math.sqrt(
        sum(a * a for a in dx) * sum(b * b for b in dy)
    )


def mode_values(
    loaded: Dict[str, float],
    probe: ProbeSetup = Z_DIAL,
    errors: MachineErrors = NO_ERRORS,
    round_index: int = 0,
    seed: int = 0,
) -> Dict[str, float]:
    """The four orthogonal modes of one simulated round, unquantised.

    Quantisation is switched off (`resolution=0.0`) because these tests assert
    exact algebraic identities; rounding to the 1 micron dial division would turn
    an exact zero into "zero plus half a division" and make the identity
    untestable.
    """
    readings = MachineSimulator(seed=seed).round_readings(
        TRUTH, loaded, probe, errors, round_index, resolution=0.0
    )
    a1, a2, b1, b2 = readings["A1"], readings["A2"], readings["B1"], readings["B2"]
    return {
        "common": (a1 + a2 + b1 + b2) / 4.0,
        "differential": (b1 - a2) / 2.0,
        "symmetry": ((a1 + b2) - (a2 + b1)) / 4.0,
        "drift": b2 - a1,
    }


def scatter_chi2_per_dof(estimate) -> float:
    """chi2/dof as the verdict itself reports it, out of the scatter check.

    Read from the verdict rather than recomputed, so the number asserted is the
    one an operator would actually be shown.  Matches the helper of the same job
    in `test_physics_reconciliation.py`; kept local because these two files are
    meant to be readable independently.
    """
    verdict = estimate.to_dict()["validation"]["verdict"]
    for check in verdict.get("checks", []):
        if check.get("name", "").startswith("Scatter"):
            statistic = str(check.get("statistic", ""))
            if "=" in statistic:
                return float(statistic.split("=")[-1])
    raise AssertionError("the verdict did not report a scatter statistic")


def offset_loaded(**offsets: float) -> Dict[str, float]:
    """Loaded master data displaced from truth by the given per-axis offsets."""
    master = TRUTH.as_master()
    return {name: master[name] + offsets.get(name, 0.0) for name in master}


def real_station_series() -> Tuple[List[float], List[float], List[float], List[float]]:
    """The four real reading series from the shop log, in station order.

    Only three of the four station cells are populated in each trial (fact e):
    the sheet's A1 lives on the `Trial - n` row itself and the following rows
    carry A2, B1, B2 with one of them blank.  `load_real_rows` already resolves
    that layout, so this just unpacks it.
    """
    records = load_real_rows()
    a1 = [float(r["A1"]) for r in records]                       # type: ignore[arg-type]
    a2 = [float(r["rest"][0]) for r in records]                   # type: ignore[index]
    b1 = [float(r["rest"][1]) for r in records]                   # type: ignore[index]
    b2 = [float(r["rest"][2]) for r in records]                   # type: ignore[index]
    return a1, a2, b1, b2


class TestTheRealRampIsReproduced(unittest.TestCase):
    """Fact (a): the simulator must produce the real ~85 micron/round climb."""

    def test_thermal_ramp_matches_the_real_mean_station_slope(self):
        # Fact (a) measured on the fixture: OLS slopes of +84.02, +85.49 and
        # +96.61 micron per trial on the three populated stations, mean +88.71.
        # `thermal_per_round_mm` is a per-round constant on all four stations, so
        # setting it to the real mean must reproduce that mean. The tolerance is
        # 1.5 microns, which is the 1 micron indicator quantisation applied by
        # `simulate_session` plus a half-division of headroom -- not a fudge
        # factor, the dial genuinely cannot report finer.
        a1, a2, b1, b2 = real_station_series()
        real_mean_um = 1000.0 * sum(ols_slope(s) for s in (a2, b1, b2)) / 3.0
        self.assertAlmostEqual(real_mean_um, 88.706, places=2)

        loaded = [dict(TRUTH.as_master()) for _ in range(12)]
        rows = simulate_session(
            TRUTH, loaded,
            errors=MachineErrors(noise_mm=0.0,
                                 thermal_per_round_mm=FITTED_THERMAL_MEAN_MM),
            seed=7,
        )
        for index, name in ((4, "A1"), (5, "A2"), (6, "B1"), (7, "B2")):
            simulated_um = 1000.0 * ols_slope([row[index] for row in rows])
            self.assertAlmostEqual(
                simulated_um, real_mean_um, delta=1.5,
                msg=f"{name}: simulated {simulated_um:.2f} vs real mean "
                    f"{real_mean_um:.2f} micron/round",
            )

    def test_a_common_ramp_cannot_reproduce_the_spread_between_stations(self):
        # The honest limit of the thermal model, stated rather than hidden. The
        # real stations differ from each other by 12.6 microns per trial
        # (84.02 -> 96.61); a single common term makes all four slopes IDENTICAL,
        # so that spread is structure the model does not contain. Anyone tempted
        # to tune `thermal_per_round_mm` to fit a particular station should see
        # this test and understand why it cannot work.
        a1, a2, b1, b2 = real_station_series()
        real = [1000.0 * ols_slope(s) for s in (a2, b1, b2)]
        self.assertAlmostEqual(max(real) - min(real), 12.587, places=2)

        loaded = [dict(TRUTH.as_master()) for _ in range(12)]
        rows = simulate_session(
            TRUTH, loaded,
            errors=MachineErrors(noise_mm=0.0,
                                 thermal_per_round_mm=FITTED_THERMAL_MEAN_MM),
            seed=7,
        )
        slopes = [1000.0 * ols_slope([row[i] for row in rows]) for i in (4, 5, 6, 7)]
        self.assertLess(
            max(slopes) - min(slopes), 1e-9,
            "a common-mode ramp must give every station the same slope; a "
            "nonzero spread here means the term stopped being common",
        )

    def test_the_reference_tool_value_tracks_the_ramp_as_it_does_in_reality(self):
        # Fact (b): in the real sheet the reference value climbs with the
        # readings at r = 0.998, which is what identifies the ramp as tool/setup
        # common mode rather than geometry. `simulate_session` has
        # `tool_tracks_thermal=True` for exactly this reason, so the simulated
        # correlation must be just as high.
        a1, a2, b1, b2 = real_station_series()
        records = load_real_rows()
        real_reference = [float(r["commanded"]) for r in records]  # type: ignore[arg-type]
        real_common = [(w + x + y + z) / 4.0 for w, x, y, z in zip(a1, a2, b1, b2)]
        real_r = pearson(real_reference, real_common)
        self.assertGreater(real_r, 0.99)

        loaded = [{k: r["master"][k] for k in ("TZ", "AY", "AZ")}   # type: ignore[index]
                  for r in records]
        rows = simulate_session(
            TRUTH, loaded,
            errors=MachineErrors(noise_mm=0.0,
                                 thermal_per_round_mm=FITTED_THERMAL_LS_MM),
            seed=7,
        )
        simulated_r = pearson(
            [row[3] for row in rows],
            [(row[4] + row[5] + row[6] + row[7]) / 4.0 for row in rows],
        )
        self.assertGreater(simulated_r, 0.99)
        # Real 0.99783, simulated 0.99703: the same physical signature, agreeing
        # to under a thousandth in r.
        self.assertAlmostEqual(simulated_r, real_r, delta=0.005)


class TestCommonModeDoesNotLeakIntoTheDifferential(unittest.TestCase):
    """Fact (c): the shop's d hit exactly 0.0000 while the readings climbed 1 mm.

    That is only possible if a common-mode ramp is algebraically absent from
    `d = (B1 - A2)/2`.  It is the strongest constraint the fixture places on the
    simulator, so it is tested to the last bit rather than to a tolerance.
    """

    def test_the_real_differential_settles_to_exact_zero(self):
        # Restated here from the fixture so the constraint being enforced below
        # is visible in this file: -0.010, -0.015, -0.010, +0.010, +0.010,
        # +0.010, then zero (one -0.005 excursion at trial 8) as the operator
        # closed his loop.
        _, a2, b1, _ = real_station_series()
        differential = [(b - a) / 2.0 for a, b in zip(a2, b1)]
        self.assertAlmostEqual(differential[0], -0.010, places=9)
        self.assertAlmostEqual(differential[3], +0.010, places=9)
        for value in differential[8:]:
            self.assertEqual(value, 0.0)

    def test_a_thermal_ramp_leaves_the_differential_untouched(self):
        # The fact-(c) constraint. Tested at the fitted real ramp and at 5
        # mm/round -- 60x reality -- because "does not leak" must be a structural
        # property and not a small-signal approximation. Tested on top of three
        # different centreline errors too: the ramp must not disturb whatever d
        # already is, not merely leave a zero d at zero.
        #
        # Tolerance 1e-12 mm rather than bit-equality: at a 5 mm/round ramp the
        # reading carries a 250 mm common term that d then differences away, and
        # IEEE754 cancellation on numbers that size costs the last bit or two.
        # Measured worst deviation across every case below is 1.1e-13 mm -- a
        # ten-billionth of a micron, ten orders below the indicator's 1 micron
        # division. The next test pins the zero case bit-exactly, where there is
        # no large intermediate to cancel.
        for offsets in ({}, {"AZ": 0.150}, {"AY": 0.120},
                        {"TZ": 0.080, "AY": 0.120, "AZ": 0.150}):
            loaded = offset_loaded(**offsets)
            reference = mode_values(loaded)["differential"]
            for thermal in (FITTED_THERMAL_LS_MM, 1.0, 5.0):
                errors = MachineErrors(noise_mm=0.0, thermal_per_round_mm=thermal)
                for round_index in (0, 1, 6, 11):
                    got = mode_values(loaded, errors=errors,
                                      round_index=round_index)["differential"]
                    self.assertAlmostEqual(
                        got, reference, places=12,
                        msg=f"offsets={offsets} thermal={thermal} "
                            f"round={round_index}: the ramp moved d from "
                            f"{reference} to {got}; fact (c) says a 1 mm reading "
                            f"climb left d at exactly 0.0000",
                    )

    def test_the_ramp_leaves_an_already_zero_differential_bit_exactly_zero(self):
        # The real sheet's d was EXACTLY 0.0000, not 0.0000-ish, from trial 7 on.
        # Where the centreline error contributes nothing to d to begin with, the
        # ramp must leave it at literal zero with no rounding whatsoever.
        #
        # THE INVARIANT STILL HOLDS, AND IT HOLDS FOR A REASON WORTH RECORDING.
        # This test failed after the reconciliation and the failure was NOT the
        # rotating-mount blend term leaking into d. Measured directly: the blend
        # is `-(1 - |cos(theta)|) * error_y`, which depends only on |cos(theta)|,
        # and |cos(-90)| == |cos(+90)|, so it enters A2 and B1 with the SAME value
        # to the last bit and differences away in (B1 - A2)/2 identically. Checked
        # by toggling `_ROTATING_MOUNT`: d is bit-for-bit the same either way, and
        # the per-station blend contributions at A2 and B1 are equal floats.
        #
        # What actually broke was the old test's premise about WHICH offsets leave
        # d at zero. It listed AZ, because under the superseded reading model AZ
        # was invisible to d on the Z-sensitive dial. On the reconciled model the
        # radial setup the estimator inverts puts AZ wholly INTO d, and the
        # structurally-absent axes are TZ and AY. The list is corrected here.
        #
        # The ramp's own contribution is `thermal * round_index`, added after the
        # projection and identical at all four stations, so its cancellation in d
        # is exact by construction rather than by tolerance.
        for offsets in ({}, {"TZ": 0.080}, {"AY": 0.120},
                        {"TZ": 0.080, "AY": 0.120}, {"TZ": -0.500, "AY": -0.330}):
            loaded = offset_loaded(**offsets)
            self.assertEqual(mode_values(loaded, probe=RADIAL_DIAL)["differential"],
                             0.0, f"offsets={offsets} must leave d at literal zero")
            for thermal in (FITTED_THERMAL_LS_MM, 1.0, 5.0):
                errors = MachineErrors(noise_mm=0.0, thermal_per_round_mm=thermal)
                for round_index in (0, 1, 6, 11):
                    self.assertEqual(
                        mode_values(loaded, probe=RADIAL_DIAL, errors=errors,
                                    round_index=round_index)["differential"], 0.0,
                        f"offsets={offsets} thermal={thermal} round={round_index}",
                    )

    def test_the_ramp_preserves_a_nonzero_differential_bit_exactly(self):
        # The stronger form, and the one that would actually catch a leak: a ramp
        # must not disturb whatever d ALREADY is, not merely leave a zero at zero.
        # Measured bit-exact -- not to a tolerance -- at the radial setup for every
        # combination below, including a 5 mm/round ramp at round 11, which puts a
        # 55 mm common term through the subtraction.
        for offsets in ({"AZ": 0.150}, {"AY": -0.037, "AZ": -0.212},
                        {"TZ": 0.080, "AY": 0.120, "AZ": 0.150}):
            loaded = offset_loaded(**offsets)
            reference = mode_values(loaded, probe=RADIAL_DIAL)["differential"]
            self.assertNotEqual(reference, 0.0,
                                f"offsets={offsets} is meant to give a NONZERO d")
            for thermal in (FITTED_THERMAL_LS_MM, 1.0, 5.0):
                errors = MachineErrors(noise_mm=0.0, thermal_per_round_mm=thermal)
                for round_index in (0, 1, 6, 11):
                    self.assertEqual(
                        mode_values(loaded, probe=RADIAL_DIAL, errors=errors,
                                    round_index=round_index)["differential"],
                        reference,
                        f"offsets={offsets} thermal={thermal} "
                        f"round={round_index}: the ramp moved d",
                    )

    def test_on_the_z_dial_the_residual_d_is_float_dirt_not_a_leak(self):
        # The honest footnote to the two tests above, and the thing that made the
        # old test look like a leak. On the Z-sensitive dial an AZ error does not
        # reach d structurally, but the cancellation runs through
        # `cos(radians(90))`, which is 6.123e-17 rather than zero because 90
        # degrees has no exact float representation in radians. So d comes out at
        # AZ_error * 6.123e-17 -- measured 9.18e-18 mm for a 150 micron error, and
        # exactly proportional across 50 microns to 2 mm.
        #
        # That is 9.2e-12 MICRONS: eleven orders below the dial's 1 micron
        # division. Adding a ramp rounds it away entirely (d becomes literal 0.0
        # once the common term dominates), which is ordinary catastrophic
        # cancellation and not the ramp entering the differential. Pinned as a
        # bound on the whole excursion so a real leak of any physical size fails.
        trig_floor = math.cos(math.radians(90.0))
        for centreline_error in (0.050, 0.150, 0.500, 2.000):
            loaded = offset_loaded(AZ=centreline_error)
            base = mode_values(loaded, probe=Z_DIAL)["differential"]
            self.assertAlmostEqual(base, centreline_error * trig_floor, places=24)
            for thermal in (FITTED_THERMAL_LS_MM, 1.0, 5.0):
                errors = MachineErrors(noise_mm=0.0, thermal_per_round_mm=thermal)
                for round_index in (0, 1, 6, 11):
                    got = mode_values(loaded, probe=Z_DIAL, errors=errors,
                                      round_index=round_index)["differential"]
                    self.assertLess(
                        abs(got - base), 1e-15,
                        f"AZ={centreline_error} thermal={thermal} "
                        f"round={round_index}: d moved by {got - base:.3e} mm, "
                        f"which is far more than float cancellation explains -- "
                        f"the ramp has started entering the differential",
                    )

    def test_the_ramp_lands_wholly_on_the_common_mode(self):
        # The other half of the same statement: the ramp has to go SOMEWHERE, and
        # the common mode is where. `common` equals thermal * round_index
        # exactly, which is why the real sheet's commanded Z offset corrupts TZ
        # when fed in raw (see test_real_shop_data's TZ = 607.2549 finding).
        thermal = FITTED_THERMAL_LS_MM
        errors = MachineErrors(noise_mm=0.0, thermal_per_round_mm=thermal)
        loaded = dict(TRUTH.as_master())
        for round_index in (0, 1, 4, 7, 11):
            modes = mode_values(loaded, errors=errors, round_index=round_index)
            self.assertAlmostEqual(abs(modes["common"]), thermal * round_index,
                                   places=12)
            self.assertEqual(modes["differential"], 0.0)
            self.assertEqual(modes["symmetry"], 0.0)


class TestEccentricityIsNotCancelledByTheDifferencing(unittest.TestCase):
    """The +/-90 pairing does NOT cancel eccentricity, contrary to the docstring.

    machine.py's module docstring calls eccentricity "exactly what the +/-90
    differencing is designed to cancel -- so it is a good self-test".  Measured,
    the cancellation is conditional on setup phase, and the law is a quadrature
    pair: on the Z-sensitive dial the leak into `d` is `ecc * cos(phase)`, and on
    the radial dial the estimator actually inverts it is `ecc * sin(phase)`.
    Either way there is a phase at which a 50 micron eccentric feature puts a full
    50 microns into the centreline answer -- five times the 10 micron convergence
    target -- on a machine whose centreline is perfect.

    Every test in this class was measured under the reconciled model and none of
    them changed, because eccentricity is added at step 4 of `_station_reading`
    ahead of the projection and is untouched by the sign convention and the
    rotating-mount blend.  The one correction is above: an earlier version of this
    docstring called the Z-sensitive dial "the dial the procedure uses", which is
    the wrong way round -- `sensitive_deg = 0`, the radial setup, is the default
    and the one the vendor procedures describe.
    """

    def test_eccentricity_enters_the_differential_as_ecc_times_cos_phase(self):
        # Measured exactly, over two magnitudes and seven phases. The cos law is
        # the useful form: it tells an operator that the leak is worst when the
        # high spot faces the dial's insensitive direction, and it explains why
        # the cancellation claim looks true if you only ever test at phase 90.
        loaded = offset_loaded(AZ=0.150)
        without = mode_values(loaded)["differential"]
        for eccentricity in (0.050, 0.200):
            for phase in (0.0, 30.0, 45.0, 60.0, 90.0, 180.0, 270.0):
                errors = MachineErrors(
                    noise_mm=0.0,
                    eccentricity_mm=eccentricity,
                    eccentricity_phase_deg=phase,
                )
                leak = mode_values(loaded, errors=errors)["differential"] - without
                expected = eccentricity * abs(math.cos(math.radians(phase)))
                self.assertAlmostEqual(
                    abs(leak), expected, places=12,
                    msg=f"ecc={eccentricity} phase={phase}: leak into d was "
                        f"{leak:+.9f}, expected magnitude {expected:.9f}",
                )

    def test_a_fifty_micron_eccentric_feature_can_fake_the_convergence_target(self):
        # Why this is not academic. metrics.Thresholds.centerline_max is 10
        # microns. At phase 0 a 50 micron eccentric feature puts 50 microns into
        # d -- five times the target -- on a machine whose centreline is PERFECT.
        # The operator sees an error that is not there and adjusts AZ to chase it.
        perfect = dict(TRUTH.as_master())
        errors = MachineErrors(noise_mm=0.0, eccentricity_mm=0.050,
                              eccentricity_phase_deg=0.0)
        leaked = mode_values(perfect, errors=errors)["differential"]
        self.assertAlmostEqual(abs(leaked), 0.050, places=12)
        self.assertGreater(abs(leaked), 0.010)

    def test_cancellation_holds_only_at_the_two_quadrature_phases(self):
        # The docstring's claim is not wholly false, it is conditional: at phase
        # 90 and 270 the leak really is exactly zero. Pinning both halves stops a
        # future reader concluding the docstring was simply wrong and "fixing"
        # the simulator.
        perfect = dict(TRUTH.as_master())
        for phase in (90.0, 270.0):
            errors = MachineErrors(noise_mm=0.0, eccentricity_mm=0.200,
                                  eccentricity_phase_deg=phase)
            self.assertAlmostEqual(
                mode_values(perfect, errors=errors)["differential"], 0.0,
                places=12,
                msg=f"phase {phase} is quadrature to the Z-sensitive dial, so "
                    f"the +/-90 differencing must cancel the eccentricity here",
            )

    def test_on_a_y_sensitive_dial_the_leak_follows_sin_phase_instead(self):
        # The same effect rotated with the dial: the leak is ecc * sin(phase), so
        # it vanishes at phase 0/180 rather than 90/270. This is a fact about the
        # physics that the estimator's fixed four-reading algebra cannot express
        # at all, which is the whole reason an independent simulator exists.
        loaded = offset_loaded(AZ=0.150)
        without = mode_values(loaded, probe=Y_DIAL)["differential"]
        for phase in (0.0, 30.0, 90.0, 180.0):
            errors = MachineErrors(noise_mm=0.0, eccentricity_mm=0.050,
                                  eccentricity_phase_deg=phase)
            leak = mode_values(loaded, probe=Y_DIAL,
                               errors=errors)["differential"] - without
            expected = 0.050 * abs(math.sin(math.radians(phase)))
            self.assertAlmostEqual(abs(leak), expected, places=12,
                                   msg=f"phase {phase}: leak {leak:+.9f}")


class TestBacklashAndThermalOccupyDifferentModes(unittest.TestCase):
    """Backlash is in the differential AND the drift mode; thermal is in neither.

    The docstring claims backlash misses the drift mode because "a repeat of the
    same station" involves no reversal.  The station order is 0, -90, +90, 0
    (`NOMINAL_STATIONS`), so the final zero is reached by reversing back from
    +90 -- it IS a reversal, and it does pick the backlash up.
    """

    def test_the_station_order_makes_the_repeat_a_reversal(self):
        # The premise the docstring's claim rests on, checked directly. B2 is
        # approached from +90 going down; A1 was the first station with no prior
        # travel. So the two zero-station visits are NOT equivalent, and any
        # direction-dependent error separates them.
        self.assertEqual(NOMINAL_STATIONS, (0.0, -90.0, 90.0, 0.0))
        self.assertGreater(NOMINAL_STATIONS[2], NOMINAL_STATIONS[3])

    def test_backlash_puts_half_itself_into_both_the_differential_and_the_drift(self):
        # Measured: readings become A1=0, A2=-b/2, B1=+b/2, B2=-b/2, giving
        # |d| = b/2 and |B2 - A1| = b/2. The drift half is the damaging one: the
        # estimator takes drift as its per-round noise estimate
        # (decompose_readings: sigma = |drift|/sqrt(2)), so backlash inflates the
        # sigma the round is weighted by. A systematic error is thereby booked as
        # random scatter, which is precisely the error a weighted fit cannot
        # defend itself against.
        loaded = dict(TRUTH.as_master())
        for backlash in (0.010, 0.020, 0.050):
            modes = mode_values(loaded,
                                errors=MachineErrors(noise_mm=0.0,
                                                     backlash_mm=backlash))
            self.assertAlmostEqual(abs(modes["differential"]), backlash / 2.0,
                                   places=12)
            self.assertAlmostEqual(abs(modes["drift"]), backlash / 2.0, places=12,
                                   msg="the docstring says the repeat station "
                                       "misses the backlash; it does not")

    def test_backlash_is_mistaken_for_repeatability_by_the_noise_estimator(self):
        # The consequence, made concrete through the estimator's own helper. A 20
        # micron backlash is perfectly systematic -- identical every round -- yet
        # `decompose_readings` reports a sigma of 7.07 microns from it, and
        # `pooled_sigma` agrees. Nothing downstream can tell this from a shaky
        # indicator.
        loaded = dict(TRUTH.as_master())
        readings = MachineSimulator(seed=0).round_readings(
            TRUTH, loaded, Z_DIAL,
            MachineErrors(noise_mm=0.0, backlash_mm=0.020), 0, resolution=0.0,
        )
        decomposed = decompose_readings(readings["A1"], readings["A2"],
                                        readings["B1"], readings["B2"])
        self.assertAlmostEqual(decomposed.sigma, 0.010 / math.sqrt(2.0), places=12)
        self.assertAlmostEqual(pooled_sigma([decomposed.drift] * 6),
                               0.010 / math.sqrt(2.0), places=12)

    def test_thermal_drift_is_absent_from_both_within_round_modes(self):
        # The complement, and the reason the two error sources are separable at
        # all. Thermal is constant across the four stations of one round, so it
        # cancels in d and in the drift; it is only visible ACROSS rounds, in the
        # common mode. Backlash is the mirror image: fully present within a round,
        # completely flat across them.
        loaded = dict(TRUTH.as_master())
        thermal = MachineErrors(noise_mm=0.0,
                                thermal_per_round_mm=FITTED_THERMAL_LS_MM)
        commons = []
        for round_index in (0, 1, 4, 7):
            modes = mode_values(loaded, errors=thermal, round_index=round_index)
            self.assertEqual(modes["differential"], 0.0)
            self.assertEqual(modes["drift"], 0.0)
            commons.append(modes["common"])
        self.assertGreater(max(commons) - min(commons), 0.5)

        backlash = MachineErrors(noise_mm=0.0, backlash_mm=0.020)
        across = [mode_values(loaded, errors=backlash,
                              round_index=i)["differential"] for i in (0, 1, 4, 7)]
        self.assertEqual(len(set(across)), 1)


class TestTheNonCircularRoundTripDoesNotClose(unittest.TestCase):
    """The non-circular round trip CLOSES at the radial setup, and is REFUSED off it.

    THE CLASS NAME IS KEPT DELIBERATELY, and so is this history, because the class
    used to assert the opposite and the correction is the most valuable thing in
    the file.  `harness.py` generates its data from `predict_readings`, the
    estimator's own forward model, so its round trip closes by construction and
    proves nothing.  Driving the same estimator from independent kinematics used to
    leave errors of 20 microns (Z-sensitive dial) and 32 microns (Y-sensitive), and
    that was read as a mode-attribution defect in the ESTIMATOR's design matrix,
    with the note "no amount of data fixes a wrong design matrix".

    That diagnosis was wrong, and it was wrong in the interesting direction: the
    defects were all in the SIMULATOR.  `machine.py` used `(I - R(theta)) e`, a
    rotation difference that makes the theta = 0 stations blind to the centreline;
    it modelled a table-clamped dial, which cannot reverse the AY term the way the
    estimator's `A1 = c + s` / `B1 = c + d - s` pair requires; and it used
    `truth - loaded` where `truth = loaded - observed_error` requires
    `loaded - truth`.  With all three corrected the two models agree to 5.6e-17 mm
    over 300 random loaded triples and the round trip closes exactly.

    Measured, noise-free, six rounds of independent excitation:

      radial setup (sensitive_deg = 0)   0.0000 microns on all three axes,
                                         rmse 0.0, chi2/dof 0.00, `trustworthy`
      Z-sensitive dial (90)              worst axis 12.48 microns, chi2/dof
                                         1136.66, `not trustworthy` with 4 checks
                                         failing

    So the setup dependence is real and it survives the reconciliation -- but the
    estimator does not silently return the wrong answer on a setup it does not
    model, it refuses the set.  That is a much better property than the class used
    to claim, and it is what the tests below pin.
    """

    #: Six rounds with independent per-axis excitation.  Independence matters:
    #: collinear excitation cannot distinguish a correct attribution from one
    #: that mixes two axes, because both fit the data equally well.
    OFFSETS = (
        {"TZ": 0.030, "AY": -0.020, "AZ": 0.050},
        {"TZ": -0.010, "AY": 0.040, "AZ": -0.030},
        {"TZ": 0.050, "AY": 0.010, "AZ": 0.020},
        {"TZ": -0.040, "AY": -0.050, "AZ": 0.010},
        {"TZ": 0.020, "AY": 0.030, "AZ": -0.050},
        {"TZ": 0.000, "AY": -0.030, "AZ": 0.040},
    )

    def _sequence(self) -> List[Dict[str, float]]:
        return [offset_loaded(**offsets) for offsets in self.OFFSETS]

    def test_the_estimators_own_forward_model_round_trips_perfectly(self):
        # The control, and the demonstration of the circularity. Data built from
        # `predict_readings` recovers truth to machine precision -- which is why
        # 16,000 Monte Carlo fits could not see the problem the next test finds.
        master = TRUTH.as_master()
        trials = []
        for loaded in self._sequence():
            predicted = predict_readings(master, loaded)
            trials.append(Trial.from_payload({
                "machine": {"x": 0, "y": 0, "z": 0},
                "master": loaded,
                "readings": {"tool_output": 127.0, **predicted},
            }))
        estimate = estimate_master_data(trials)
        for name in PARAMETERS:
            self.assertAlmostEqual(estimate.master[name], master[name], places=9,
                                   msg=f"{name} must round trip exactly through "
                                       f"the estimator's own model")

    def test_physics_generated_perfect_data_now_recovers_truth_exactly(self):
        # REPLACES `test_physics_generated_perfect_data_misses_truth_by_twenty_
        # microns`, which asserted TZ +20.00 / AY -6.67 / AZ +10.00 microns of
        # error and a floor of "worst axis > 10 microns" on noise-free data. That
        # 20 micron miss was a defect, all three causes were in the simulator, and
        # reconciliation removed it -- so the old assertion has been inverted
        # rather than retuned. The floor is gone with it: the round trip is no
        # longer allowed to miss.
        #
        # Measured at the radial setup on this exact sequence: 0.0000 microns on
        # all three axes, rmse 0.0, max residual 0.0. Asserted at 1 micron per
        # axis -- the dial's own division, which the rows are quantised to -- so
        # the test cannot be satisfied by a fit that is merely close.
        master = TRUTH.as_master()
        rows = simulate_session(TRUTH, self._sequence(), probe=RADIAL_DIAL,
                                errors=NO_ERRORS, seed=3)
        estimate = estimate_master_data(build_trials(rows))
        errors_um = {name: 1000.0 * (estimate.master[name] - master[name])
                     for name in PARAMETERS}
        for name, error_um in errors_um.items():
            self.assertLess(
                abs(error_um), 1.0,
                f"{name} missed truth by {error_um:+.4f} microns on noise-free "
                f"independent physics; the reconciled round trip has stopped "
                f"closing -- check the sign convention and the reading model in "
                f"machine.py's `_station_reading` before touching this number",
            )
        self.assertLess(estimate.rmse, 1e-9)
        self.assertLess(estimate.max_abs_residual, 1e-9)

    def test_the_closing_round_trip_is_graded_trustworthy_not_merely_close(self):
        # The verdict half, which the old defect-asserting version could not have:
        # a fit that closes must also be BLESSED, or the estimator is useless on
        # good data. Measured on the same noise-free radial rows: chi2/dof = 0.00
        # and grade `trustworthy`, with no check failing.
        rows = simulate_session(TRUTH, self._sequence(), probe=RADIAL_DIAL,
                                errors=NO_ERRORS, seed=3)
        estimate = estimate_master_data(build_trials(rows))
        verdict = estimate.to_dict()["validation"]["verdict"]
        self.assertEqual(verdict["grade"], "trustworthy")
        self.assertEqual([c["name"] for c in verdict["checks"] if not c["pass"]], [])
        self.assertLess(scatter_chi2_per_dof(estimate), 1.5)

    def test_the_disagreement_is_in_which_mode_each_parameter_drives(self):
        # The setup dependence, isolated. Displace ONE loaded axis by 100 microns
        # and ask which mode moves. Measured, all three columns:
        #
        #   axis   radial (sensitive_deg = 0)   Z dial (90)            estimator
        #   TZ     common 0.100                 common 0.100           common 0.100
        #   AY     symmetry 0.100               differential -0.100    symmetry 0.100
        #   AZ     differential 0.100           common 0.050 +         differential
        #                                       symmetry 0.050         0.100
        #
        # The radial column matches the estimator's basis EXACTLY, mode for mode
        # and magnitude for magnitude -- which is the reconciliation, and which is
        # why the round trip above closes. It is the Z dial that disagrees, and it
        # disagrees structurally: AZ is not a pure mode there at all, it splits
        # half into common and half into symmetry, so no design matrix in the
        # estimator's fixed four-reading algebra can separate it from TZ and AY.
        #
        # An earlier version of this test compared only the Z-dial column against
        # the estimator and read the mismatch as the estimator being transposed.
        # The estimator is not transposed; it is inverting a different setup.
        master = TRUTH.as_master()

        physics_ay = mode_values(offset_loaded(AY=0.100), probe=RADIAL_DIAL)
        self.assertAlmostEqual(physics_ay["symmetry"], 0.100, places=12)
        self.assertAlmostEqual(physics_ay["differential"], 0.0, places=12)
        physics_az = mode_values(offset_loaded(AZ=0.100), probe=RADIAL_DIAL)
        self.assertAlmostEqual(physics_az["differential"], 0.100, places=12)
        self.assertAlmostEqual(physics_az["symmetry"], 0.0, places=12)
        physics_tz = mode_values(offset_loaded(TZ=0.100), probe=RADIAL_DIAL)
        self.assertAlmostEqual(physics_tz["common"], 0.100, places=12)

        # Signed, not absolute: an absolute comparison would pass on a sign flip,
        # which is exactly the defect (`truth - loaded`) reconciliation removed.
        for axis, mode in (("TZ", "common"), ("AY", "symmetry"),
                           ("AZ", "differential")):
            loaded = offset_loaded(**{axis: 0.100})
            physics = mode_values(loaded, probe=RADIAL_DIAL)
            predicted = predict_readings(master, loaded)
            estimator = {
                "common": sum(predicted[s] for s in ("A1", "A2", "B1", "B2")) / 4.0,
                "differential": (predicted["B1"] - predicted["A2"]) / 2.0,
                "symmetry": ((predicted["A1"] + predicted["B2"])
                             - (predicted["A2"] + predicted["B1"])) / 4.0,
                "drift": predicted["B2"] - predicted["A1"],
            }
            for name in ("common", "differential", "symmetry", "drift"):
                self.assertAlmostEqual(
                    physics[name], estimator[name], places=12,
                    msg=f"{axis} 100 microns: the {name} mode is "
                        f"{physics[name]:+.9f} in the kinematics and "
                        f"{estimator[name]:+.9f} in the estimator; the two models "
                        f"have diverged again",
                )
            self.assertAlmostEqual(physics[mode], 0.100, places=12)

        # The Z dial, where AZ genuinely is not a pure mode.
        z_az = mode_values(offset_loaded(AZ=0.100), probe=Z_DIAL)
        self.assertAlmostEqual(z_az["common"], 0.050, places=12)
        self.assertAlmostEqual(z_az["symmetry"], 0.050, places=12)
        self.assertAlmostEqual(z_az["differential"], 0.0, places=12)
        z_ay = mode_values(offset_loaded(AY=0.100), probe=Z_DIAL)
        self.assertAlmostEqual(z_ay["differential"], -0.100, places=12)

    def test_the_mode_map_still_depends_on_the_dial_orientation(self):
        # REPLACES `test_the_attribution_swaps_again_when_the_dial_is_turned`,
        # which asserted the OLD numbers for the old reading model -- AY landing
        # 0.050 in symmetry on the radial dial, and TZ dropping out of every mode
        # because a Y-reading dial supposedly could not see a Z datum. Both were
        # artefacts. The datum term is not projected onto the sensitive direction
        # at all (it moves the dial BODY: step 8 of `_station_reading`), so TZ is
        # fully visible at the radial setup -- and that is precisely what keeps TZ
        # observable there, since a projected datum would vanish at sin(0).
        #
        # What SURVIVES is the finding itself: the mode -> parameter map is a
        # property of the setup, not a constant of the algebra. Measured, turning
        # the dial 90 degrees moves AY out of symmetry and into the differential
        # with a sign reversal, and splits AZ across common and symmetry. A fixed
        # four-reading algebra cannot represent that, which is the reason an
        # independent simulator exists.
        radial_ay = mode_values(offset_loaded(AY=0.100), probe=RADIAL_DIAL)
        z_ay = mode_values(offset_loaded(AY=0.100), probe=Z_DIAL)
        self.assertAlmostEqual(radial_ay["symmetry"], 0.100, places=12)
        self.assertAlmostEqual(z_ay["symmetry"], 0.0, places=12)
        self.assertAlmostEqual(z_ay["differential"], -0.100, places=12)

        radial_az = mode_values(offset_loaded(AZ=0.100), probe=RADIAL_DIAL)
        z_az = mode_values(offset_loaded(AZ=0.100), probe=Z_DIAL)
        self.assertAlmostEqual(radial_az["differential"], 0.100, places=12)
        self.assertAlmostEqual(z_az["differential"], 0.0, places=12)
        self.assertGreater(abs(z_az["common"]), 0.0)
        self.assertGreater(abs(z_az["symmetry"]), 0.0)

        # TZ is the one axis whose attribution does NOT move with the dial, and
        # that is structural: the datum skips the projection entirely.
        for probe in (RADIAL_DIAL, Z_DIAL):
            physics_tz = mode_values(offset_loaded(TZ=0.100), probe=probe)
            self.assertAlmostEqual(physics_tz["common"], 0.100, places=12)
            self.assertAlmostEqual(physics_tz["differential"], 0.0, places=12)
            self.assertAlmostEqual(physics_tz["symmetry"], 0.0, places=12)

    def test_the_z_dial_round_trip_is_refused_rather_than_quietly_wrong(self):
        # REPLACES `test_the_y_dial_round_trip_misses_by_thirty_two_microns`,
        # which pinned a 31.92 micron miss at the radial setup. That miss is gone
        # -- the radial round trip now closes to 0.0000 microns -- so the old
        # assertion asserted a defect and has been replaced rather than retuned.
        #
        # The setup dependence it was really detecting survives, on the OTHER dial.
        # Measured on the Z-sensitive dial with noise off: worst axis 12.48 microns
        # (TZ -3.33, AY -12.48, AZ +3.33), which is above the 10 micron convergence
        # target. The important half is what the estimator DOES about it: chi2/dof
        # = 1136.66 and grade `not trustworthy`, with the scatter, round-agreement,
        # leave-one-out and outlier checks all failing.
        #
        # Asserted as "misses AND is refused", because a miss that is flagged is a
        # working instrument and a miss that is blessed is a dangerous one. The
        # bound on the error is a floor rather than an equality so a future change
        # that improves the Z-dial fit does not fail here spuriously -- but if the
        # refusal ever turns into a pass, that IS a regression and this catches it.
        master = TRUTH.as_master()
        rows = simulate_session(TRUTH, self._sequence(), probe=Z_DIAL,
                                errors=NO_ERRORS, seed=3)
        estimate = estimate_master_data(build_trials(rows))
        worst_um = max(abs(1000.0 * (estimate.master[n] - master[n]))
                       for n in PARAMETERS)
        self.assertGreater(worst_um, 10.0,
                           f"worst axis error {worst_um:.2f} microns")
        verdict = estimate.to_dict()["validation"]["verdict"]
        self.assertEqual(verdict["grade"], "not trustworthy")
        self.assertGreater(scatter_chi2_per_dof(estimate), 100.0)
        self.assertIn("Scatter matches repeatability",
                      [c["name"] for c in verdict["checks"] if not c["pass"]])

        # And the contrast that makes the refusal meaningful: the same code, the
        # same truth, the same offsets, the dial turned back to radial -- closes
        # exactly and grades trustworthy. The estimator is discriminating between
        # setups it models and setups it does not, not failing at random.
        radial = estimate_master_data(build_trials(
            simulate_session(TRUTH, self._sequence(), probe=RADIAL_DIAL,
                             errors=NO_ERRORS, seed=3)))
        radial_worst_um = max(abs(1000.0 * (radial.master[n] - master[n]))
                              for n in PARAMETERS)
        self.assertLess(radial_worst_um, 1.0)
        self.assertLess(radial_worst_um, worst_um)
        self.assertEqual(
            radial.to_dict()["validation"]["verdict"]["grade"], "trustworthy")


class TestTheShopControlLoop(unittest.TestCase):
    """Fact (c) says the shop iterated until d vanished.  Is that enough?

    The distinction matters commercially: if the loop can reach d = 0 with the
    centreline still wrong, the shop's own stopping criterion is insufficient and
    an absolute estimate is genuinely more informative than another round of
    iteration.  Measured answer: it can, and by a wide margin.
    """

    def _closed_loop(
        self,
        offsets: Dict[str, float],
        probe: ProbeSetup,
        errors: MachineErrors = NO_ERRORS,
        rounds: int = 20,
        step: float = 0.5,
        seed: int = 11,
    ) -> Tuple[List[float], Dict[str, float], int]:
        """Iterate the shop's correct-and-reprobe loop against the PHYSICS.

        The correction is routed through the gain the simulator itself exhibits,
        measured by central difference, rather than through an assumed sign.  That
        keeps the question this class asks -- is d = 0 a sufficient stopping
        criterion -- independent of which axis owns the differential on a given
        dial, which is a setup property (see the previous class).  On the radial
        setup the measured gain is +1.000 on AZ, matching `GAINS["AZ"] = 1.0`
        exactly; on the Z-sensitive dial it is -1.000 on AY and 6.1e-17 on AZ, so
        the loop drives AY there instead.  Routing the raw differential through
        `solve_correction` on that dial is a separate experiment, in
        `test_routing_the_differential_through_the_solver_on_the_wrong_dial_oscillates`.
        """
        def gain(axis: str) -> float:
            h = 0.010
            master = TRUTH.as_master()
            high = mode_values({**master, axis: master[axis] + h}, probe=probe)
            low = mode_values({**master, axis: master[axis] - h}, probe=probe)
            return (high["differential"] - low["differential"]) / (2.0 * h)

        driven = "AZ" if abs(gain("AZ")) > 1e-9 else "AY"
        slope = gain(driven)
        master = TRUTH.as_master()
        loaded = offset_loaded(**offsets)
        simulator = MachineSimulator(seed=seed)
        trace: List[float] = []
        converged_at = -1
        for round_index in range(rounds):
            readings = simulator.round_readings(TRUTH, loaded, probe, errors,
                                                round_index, resolution=0.001)
            differential = (readings["B1"] - readings["A2"]) / 2.0
            trace.append(differential)
            if converged_at < 0 and abs(differential) < 1e-9:
                converged_at = round_index + 1
            loaded = {**loaded,
                      driven: loaded[driven] - step * differential / slope}
        residual = {name: loaded[name] - master[name] for name in master}
        return trace, residual, converged_at

    def test_the_loop_drives_the_differential_to_zero(self):
        # Convergence trace, radial dial (the orientation on which d responds to
        # AZ), starting 150 microns out, halving each round:
        # +150, +75, +37, +19, +9, +5, +2, +1, +1, 0 microns. d reaches exact zero
        # at round 10 and stays there. Halving gives the expected factor-two decay
        # per round until the 1 micron dial resolution floors it.
        #
        # SIGN. This test previously expected trace[0] = -0.150 and now measures
        # +0.150. That is the `loaded - truth` convention: the loaded AZ was set
        # 150 microns ABOVE truth, so the differential reports +150 microns,
        # meaning "the value in the control is too high". The old expectation came
        # from the superseded `truth - loaded` simulator. Do not flip it back --
        # `machine.py` step 2 records the evidence, and a reversed convention takes
        # chi2/dof from 0.03 to 1623 on identical data.
        #
        # Asserted as a signed equality, not on the magnitude, precisely so that a
        # future convention flip fails here loudly instead of passing silently.
        trace, residual, converged_at = self._closed_loop({"AZ": 0.150},
                                                          RADIAL_DIAL)
        self.assertEqual(converged_at, 10)
        self.assertAlmostEqual(trace[0], +0.150, delta=1e-9)
        self.assertGreater(trace[0], 0.0,
                           "a loaded value ABOVE truth must give a POSITIVE "
                           "differential under the `loaded - truth` convention")
        self.assertAlmostEqual(trace[1], +0.075, delta=0.0005)
        # The sign is preserved all the way down: a halving correction approaches
        # zero from one side and never crosses it.
        for value in trace[:8]:
            self.assertGreaterEqual(value, 0.0)
        for earlier, later in zip(trace[:6], trace[1:7]):
            self.assertLess(abs(later), abs(earlier) + 1e-12)
        self.assertEqual(trace[-1], 0.0)

    def test_when_the_loop_converges_it_lands_on_the_right_axis_value(self):
        # The good case: with only the driven axis wrong, d = 0 does coincide
        # with the correct centreline. Residual AZ error after convergence is 0.5
        # microns -- half the dial's 1 micron division, i.e. the resolution floor
        # and nothing else. So the criterion is not useless; it is incomplete.
        trace, residual, converged_at = self._closed_loop({"AZ": 0.150}, Y_DIAL)
        self.assertLess(abs(residual["AZ"]), 0.001)
        self.assertLess(abs(residual["AY"]), 1e-12)

    def test_the_loop_reaches_zero_with_a_hundred_and_twenty_micron_error_left(self):
        # THE POINT. Start with BOTH AZ (+150) and AY (+120) wrong. d converges
        # to exact zero on exactly the same schedule -- round 10 again -- and the
        # AY error is still 120.0 microns, completely untouched, because AY does
        # not enter the differential on this dial at all. The operator's
        # instrument reads zero and his geometry is 120 microns out.
        #
        # This is why an absolute estimate is worth more than another iteration:
        # d = 0 is necessary but NOT sufficient, and no number of extra rounds
        # can reveal what the differential mode is structurally blind to.
        trace, residual, converged_at = self._closed_loop(
            {"AZ": 0.150, "AY": 0.120}, Y_DIAL)
        self.assertEqual(converged_at, 10)
        self.assertEqual(trace[-1], 0.0)
        self.assertAlmostEqual(residual["AY"], 0.120, delta=1e-9)
        self.assertLess(abs(residual["AZ"]), 0.001)

    def test_on_the_z_sensitive_dial_the_differential_is_blind_to_az_entirely(self):
        # Worse, and specific to the Z-sensitive dial -- which this file used to
        # call "the dial the shop procedure implies", wrongly; the radial setup is
        # the default and the one the vendor procedures describe. The finding is
        # unaffected either way: d starts at EXACTLY zero with AZ 150 microns out,
        # so the loop declares success on round 1 and never applies a single
        # correction. The stopping criterion is satisfied before any work is done,
        # on a machine that is 15x the convergence target out of position.
        trace, residual, converged_at = self._closed_loop({"AZ": 0.150}, Z_DIAL)
        self.assertEqual(converged_at, 1)
        self.assertEqual(trace[0], 0.0)
        self.assertAlmostEqual(residual["AZ"], 0.150, delta=1e-9)

    def _solver_routed_loop(
        self,
        probe: ProbeSetup,
        rounds: int,
        offsets: Dict[str, float],
    ) -> Tuple[List[float], List[float], List[float], int]:
        """Iterate `solve_correction`'s own output against the physics.

        No measured gain and no hand-chosen driven axis: this is what the shop gets
        if it keys in exactly what the solver recommends.  Returns the per-round AZ
        and AY errors in microns, the differential trace in mm, and how many rounds
        hit the `MAX_STEP` clamp.
        """
        master = TRUTH.as_master()
        loaded = offset_loaded(**offsets)
        simulator = MachineSimulator(seed=11)
        previous = None
        az_um: List[float] = []
        ay_um: List[float] = []
        differentials: List[float] = []
        clamped_rounds = 0
        for round_index in range(rounds):
            readings = simulator.round_readings(TRUTH, loaded, probe, NO_ERRORS,
                                                round_index, resolution=0.001)
            differentials.append((readings["B1"] - readings["A2"]) / 2.0)
            trial = Trial.from_payload({
                "machine": {"x": 0, "y": 0, "z": 0},
                "master": dict(loaded),
                "readings": {"tool_output": 127.0, "A1": readings["A1"],
                             "A2": readings["A2"], "B1": readings["B1"],
                             "B2": readings["B2"]},
            })
            derived = derive(trial.readings)
            if previous is not None:
                derived["tool_output_delta"] = 0.0
            correction = solve_correction(trial, derived, previous=previous)
            if correction.clamped:
                clamped_rounds += 1
            az_um.append(1000.0 * (loaded["AZ"] - master["AZ"]))
            ay_um.append(1000.0 * (loaded["AY"] - master["AY"]))
            loaded = dict(correction.next_master)
            previous = trial
        return az_um, ay_um, differentials, clamped_rounds

    def test_routing_the_differential_through_the_solver_now_converges(self):
        # REPLACES `test_routing_the_differential_through_the_solver_diverges`,
        # which pinned the AZ error growing past 1000 microns with the step clamped
        # at MAX_STEP round after round, and explicitly said "fixing the
        # attribution shows up here as a failure to diverge". It has: the
        # divergence was the simulator's `truth - loaded` sign convention feeding
        # the solver a correction that pointed the wrong way, and reconciliation
        # removed it. The old assertion is inverted rather than retuned.
        #
        # Measured at the radial setup from AZ +150 microns, taking the solver's
        # own recommendation with no measured gain and no hand-picked axis:
        # 150.0, 75.0, 37.5, 19.0, 9.5 microns, then flat at 9.5. It halves cleanly
        # -- `GAINS["AZ"] = 1.0` matches the measured kinematic gain of +1.000 --
        # and stops inside the 10 micron `centerline_max` threshold, where the
        # solver's own deadband stops recommending changes. Nothing is ever
        # clamped, and AY is never touched, because on this dial AY does not enter
        # the differential.
        az_um, ay_um, differentials, clamped_rounds = self._solver_routed_loop(
            RADIAL_DIAL, 12, {"AZ": 0.150})
        self.assertAlmostEqual(az_um[0], 150.0, delta=0.5)
        self.assertAlmostEqual(az_um[1], 75.0, delta=0.5)
        # Strictly decreasing for the four rounds it takes to reach the deadband
        # (150 -> 75 -> 37.5 -> 19 -> 9.5), then flat: once |d| is inside
        # `centerline_max` the solver stops recommending an AZ move, which is the
        # deadband working rather than the loop stalling.
        for earlier, later in zip(az_um[:4], az_um[1:5]):
            self.assertLess(abs(later), abs(earlier),
                            "each solver-recommended round must reduce the error")
        self.assertEqual(set(round(v, 6) for v in az_um[4:]),
                         {round(az_um[4], 6)},
                         "inside the deadband the loop must hold still, not drift")
        self.assertLess(abs(az_um[-1]), 10.0,
                        f"the solver-routed loop settled at {az_um[-1]:.2f} "
                        f"microns, outside the 10 micron convergence target")
        self.assertEqual(clamped_rounds, 0,
                         "a converging loop should never need the MAX_STEP clamp")
        self.assertEqual(set(ay_um), {0.0},
                         "AZ-only error must not move AY on the radial dial")
        # The error approaches zero from one side: the correction never overshoots
        # into the opposite sign, which is what divergence looked like before.
        for value in az_um:
            self.assertGreater(value, 0.0)
        for value in differentials:
            self.assertGreaterEqual(value, 0.0)

    def test_routing_the_solver_at_the_wrong_setup_oscillates_without_clamping_help(self):
        # The failure mode that is REAL, kept and re-measured. `solve_correction`
        # hard-codes AZ as the owner of the differential; on the Z-sensitive dial
        # the differential is owned by AY (measured gain -1.000, with AZ at
        # 6.1e-17), so the solver corrects an axis the reading does not come from
        # and the loop never settles.
        #
        # Measured over 24 rounds from AZ +150 microns: AZ swings 150 -> -296 ->
        # +478 -> -0.5 and AY swings 0 -> -206 -> +378 -> -579, with 20 of the 24
        # rounds pinned to the MAX_STEP 0.1 mm clamp. The envelope GROWS with round
        # count rather than settling -- |d| max 0.379 mm at 12 rounds, 0.580 mm at
        # 24 -- so this is not a slow convergence, and more iteration makes it
        # worse. Note the shape differs from the old pre-reconciliation trace
        # (a monotone runaway): with the sign convention corrected the loop
        # oscillates under the clamp instead of running away in one direction.
        #
        # Asserted structurally -- sign reversals, a growing envelope, clamping --
        # rather than on the exact swing values, because the individual numbers are
        # an artefact of the clamp interacting with the dial quantisation while the
        # instability is the finding.
        az_short, ay_short, d_short, clamped_short = self._solver_routed_loop(
            Z_DIAL, 12, {"AZ": 0.150})
        az_long, ay_long, d_long, clamped_long = self._solver_routed_loop(
            Z_DIAL, 24, {"AZ": 0.150})

        self.assertAlmostEqual(az_long[0], 150.0, delta=0.5)
        self.assertGreater(clamped_long, 12,
                           f"only {clamped_long} of 24 rounds hit the MAX_STEP "
                           f"clamp; the loop is no longer being held back by it")
        # The solver moves AY, which on this dial is the axis the reading really
        # carries -- but it moves it in the wrong sense and by clamped steps.
        self.assertGreater(max(abs(v) for v in ay_long), 100.0)
        # Sign reversals on both axes: an oscillation, not a convergence.
        self.assertLess(min(az_long), 0.0)
        self.assertGreater(max(az_long), 0.0)
        self.assertLess(min(ay_long), 0.0)
        self.assertGreater(max(ay_long), 0.0)
        # The envelope grows with more iteration instead of shrinking.
        self.assertGreater(max(abs(v) for v in d_long),
                           max(abs(v) for v in d_short),
                           "more rounds must make the wrong-setup loop worse, "
                           "otherwise it is converging and this finding is stale")
        self.assertGreater(max(abs(v) for v in az_long),
                           max(abs(v) for v in az_short))
        # And it ends far outside the convergence target it started inside.
        self.assertGreater(abs(d_long[-1]), 0.010)


class TestOnlyThreeOfFourStationsArePopulated(unittest.TestCase):
    """Fact (e): every real trial has one blank station cell.  100% of them.

    The estimator needs four readings to form its four orthogonal modes, so this
    is a real shop condition the pipeline has to have an answer for.  It does:
    `Trial.from_payload` REJECTS the round rather than imputing.  That is the
    right default -- but it means the only real dataset in existence cannot be
    submitted as recorded, and the imputation the tests below measure shows why
    silently filling the gap would be worse.
    """

    def _payload(self, **overrides) -> Dict[str, object]:
        readings: Dict[str, object] = {"tool_output": 127.0, "A1": 0.0,
                                       "A2": 0.15, "B1": 0.13, "B2": 0.02}
        readings.update(overrides)
        return {"machine": {"x": 0, "y": 0, "z": 0},
                "master": dict(TRUTH.as_master()), "readings": readings}

    def test_every_real_trial_is_missing_one_station(self):
        # The condition, restated from the fixture: 12 of 12 trials carry an A1
        # plus exactly three further station values, one of the four cells blank.
        records = load_real_rows()
        self.assertEqual(len(records), 12)
        for record in records:
            self.assertIsNotNone(record["A1"])
            self.assertEqual(len(record["rest"]), 3,   # type: ignore[arg-type]
                             f"{record['name']}: expected 3 of 4 populated")

    def test_a_missing_station_is_rejected_and_never_imputed(self):
        # Traced through `Readings.from_payload`: `_coerce_float` maps a missing
        # key, None and empty string alike to "required", and `from_payload`
        # raises rather than guessing. Good -- an imputed reading would enter the
        # mode algebra indistinguishable from a measured one. Pinned so nobody
        # "helpfully" defaults it to zero later.
        for label, mutate in (("absent", "delete"), ("none", None), ("blank", "")):
            payload = self._payload()
            if mutate == "delete":
                del payload["readings"]["B2"]           # type: ignore[index]
            else:
                payload["readings"]["B2"] = mutate      # type: ignore[index]
            with self.assertRaises(ValidationError, msg=f"B2 {label}") as caught:
                Trial.from_payload(payload)
            self.assertEqual(caught.exception.fields, {"readings.B2": "required"})

    def test_imputing_the_repeat_station_destroys_the_noise_estimate(self):
        # The tempting imputation: B2 is nominally the same station as A1, so set
        # B2 := A1. It makes the drift mode identically zero, and drift is the
        # estimator's ONLY per-round noise measurement (decompose_readings:
        # sigma = |B2 - A1|/sqrt(2)). Measured: pooled_sigma collapses to the 1
        # micron SIGMA_FLOOR on data whose real scatter is unknown, so every
        # round claims instrument-limited precision it has not demonstrated.
        rows = simulate_session(
            TRUTH,
            [offset_loaded(**o) for o in TestTheNonCircularRoundTripDoesNotClose.OFFSETS],
            probe=Z_DIAL, errors=NO_ERRORS, seed=3,
        )
        trials = []
        for tz, ay, az, tool, a1, a2, b1, _ in rows:
            trials.append(Trial.from_payload({
                "machine": {"x": tz, "y": ay, "z": az},
                "master": {"TZ": tz, "AY": ay, "AZ": az},
                "readings": {"tool_output": tool, "A1": a1, "A2": a2,
                             "B1": b1, "B2": a1},
            }))
        drifts = [t.readings.B2 - t.readings.A1 for t in trials]
        self.assertEqual(set(drifts), {0.0})
        self.assertAlmostEqual(pooled_sigma(drifts), 0.001, places=12)

    def _fit_with_imputation(self, rows, fill) -> Dict[str, float]:
        """Per-axis error in microns when the blank B2 cell is filled by `fill`."""
        master = TRUTH.as_master()
        trials = []
        for tz, ay, az, tool, a1, a2, b1, _ in rows:
            trials.append(Trial.from_payload({
                "machine": {"x": tz, "y": ay, "z": az},
                "master": {"TZ": tz, "AY": ay, "AZ": az},
                "readings": {"tool_output": tool, "A1": a1, "A2": a2,
                             "B1": b1, "B2": fill(a1)},
            }))
        estimate = estimate_master_data(trials)
        return {n: 1000.0 * (estimate.master[n] - master[n]) for n in PARAMETERS}

    def test_imputing_zero_moves_the_answer_in_proportion_to_the_readings(self):
        # THIS FINDING SURVIVED RECONCILIATION; ONLY THE NUMBERS MOVED. The old
        # version asserted `as_repeat["TZ"] = +20.00` and `as_zero["TZ"] = +4.11`
        # on the Z-sensitive dial and a 15 micron floor on the disagreement. The
        # +20.00 was the round-trip defect, not the imputation -- with the model
        # reconciled, imputing B2 := A1 recovers truth EXACTLY (0.0000 on all three
        # axes) at the radial setup, so the whole shift is now attributable to the
        # imputation instead of being tangled up with a broken forward model. That
        # makes the finding cleaner, not weaker.
        #
        # Re-measured at the radial setup on the same six rounds: imputing
        # B2 := 0.0 shifts TZ and AY by +2.2409 microns each and leaves AZ exactly
        # alone. Small on THIS sequence -- but it is proportional to reading
        # magnitude, not a fixed offset, because setting B2 := 0 injects a spurious
        # drift of exactly -A1 into every round. Measured across scaled sequences:
        #
        #   offsets x1   mean |A1| 0.045 mm   shift 2.2409 um   graded provisional
        #   offsets x2   mean |A1| 0.090 mm   shift 4.4817 um   graded provisional
        #   offsets x4   mean |A1| 0.180 mm   shift 8.9635 um   graded NOT trustworthy
        #   offsets x8   mean |A1| 0.360 mm   shift 17.9270 um  graded NOT trustworthy
        #
        # Exactly linear, doubling with the readings, so on the real 2014 sheet --
        # where the readings climb through a full millimetre -- it passes the 10
        # micron convergence target comfortably. That is why rejection rather than
        # imputation is the only defensible behaviour, and it is asserted as the
        # LAW (linear, TZ and AY only, AZ untouched) rather than as one number.
        base_offsets = TestTheNonCircularRoundTripDoesNotClose.OFFSETS
        shifts = {}
        for scale in (1.0, 2.0, 4.0):
            rows = simulate_session(
                TRUTH,
                [offset_loaded(**{axis: value * scale
                                  for axis, value in offsets.items()})
                 for offsets in base_offsets],
                probe=RADIAL_DIAL, errors=NO_ERRORS, seed=3,
            )
            as_repeat = self._fit_with_imputation(rows, lambda a1: a1)
            as_zero = self._fit_with_imputation(rows, lambda a1: 0.0)

            # The repeat imputation is exact now, so the whole shift belongs to
            # the zero imputation and nothing else.
            for name, error_um in as_repeat.items():
                self.assertLess(abs(error_um), 1.0,
                                f"scale {scale}: B2 := A1 should recover {name} "
                                f"exactly, got {error_um:+.4f} microns")
            # AZ rides the differential, which a B2 substitution cannot reach.
            self.assertAlmostEqual(as_zero["AZ"], 0.0, places=9)
            # TZ and AY move together, because the injected drift is common to
            # the two modes they own.
            self.assertAlmostEqual(as_zero["TZ"], as_zero["AY"], places=6)
            self.assertGreater(abs(as_zero["TZ"]), 1.0)
            shifts[scale] = as_zero["TZ"]

        # The law: linear in reading magnitude. Doubling the readings doubles the
        # damage, which is what makes this dangerous on the real sheet.
        self.assertAlmostEqual(shifts[2.0] / shifts[1.0], 2.0, places=6)
        self.assertAlmostEqual(shifts[4.0] / shifts[1.0], 4.0, places=6)
        self.assertAlmostEqual(shifts[1.0], 2.2409, delta=0.001)

    def test_imputing_zero_pushes_realistic_readings_past_the_target(self):
        # The consequence spelled out at shop magnitudes, since the x1 shift above
        # is only 2.2 microns and could be dismissed. `Thresholds.centerline_max`
        # is 10 microns. Measured, imputing B2 := 0.0 crosses it once the readings
        # reach roughly 4x this sequence -- 8.96 microns at x4, 11.20 at x5 -- and
        # the estimator's verdict degrades with it: `provisional` at x1 and x2,
        # `not trustworthy` from x4 on, driven by the spurious drift inflating the
        # pooled sigma from the 1 micron floor to 0.1465 mm.
        #
        # So the imputation is caught by the verdict at large magnitudes, but at
        # small ones it merely quietly biases the answer while still grading
        # `provisional`. That combination -- biased and not obviously refused -- is
        # the reason rejection has to happen at parse time.
        rows = simulate_session(
            TRUTH,
            [offset_loaded(**{axis: value * 5.0 for axis, value in offsets.items()})
             for offsets in TestTheNonCircularRoundTripDoesNotClose.OFFSETS],
            probe=RADIAL_DIAL, errors=NO_ERRORS, seed=3,
        )
        as_zero = self._fit_with_imputation(rows, lambda a1: 0.0)
        worst_um = max(abs(value) for value in as_zero.values())
        self.assertGreater(
            worst_um, 10.0,
            f"zero-imputation only moved the answer {worst_um:.2f} microns at 5x "
            f"the reference readings; the finding that it exceeds the 10 micron "
            f"target needs re-measuring",
        )
        # And the honest scatter estimate is destroyed in the same stroke: the
        # spurious drift of -A1 per round is read as repeatability.
        spurious_drifts = [0.0 - row[4] for row in rows]
        self.assertGreater(pooled_sigma(spurious_drifts), 0.100,
                           "the injected drift must be visible as inflated sigma")


class TestTheSimulatorIsReproducible(unittest.TestCase):
    """Housekeeping: a simulator whose output drifts cannot pin anything."""

    def test_the_same_seed_gives_byte_identical_rounds(self):
        # Every numeric expectation in this file was computed by running the
        # simulator. If seeding were not deterministic, all of them would be
        # meaningless, so this guards the premise of the file.
        sequence = [offset_loaded(TZ=0.010 * i, AY=-0.005 * i, AZ=0.020 * i)
                    for i in range(6)]
        errors = MachineErrors(noise_mm=0.010, noise_rho=0.5,
                               thermal_per_round_mm=FITTED_THERMAL_LS_MM)
        first = simulate_session(TRUTH, sequence, errors=errors, seed=99)
        second = simulate_session(TRUTH, sequence, errors=errors, seed=99)
        self.assertEqual(first, second)
        different = simulate_session(TRUTH, sequence, errors=errors, seed=100)
        self.assertNotEqual(first, different)

    def test_readings_are_quantised_to_the_dial_division(self):
        # The default 1 micron resolution is why several tolerances above are
        # 1.5 microns rather than exact: a dial cannot report a number it has no
        # division for, and the simulator honours that.
        rows = simulate_session(
            TRUTH, [offset_loaded(AZ=0.017 * i) for i in range(5)],
            errors=MachineErrors(noise_mm=0.007), seed=4,
        )
        for row in rows:
            for reading in row[4:8]:
                scaled = reading / 0.001
                self.assertLess(abs(scaled - round(scaled)), 1e-9,
                                f"{reading} is not a whole micron")


if __name__ == "__main__":
    unittest.main()
