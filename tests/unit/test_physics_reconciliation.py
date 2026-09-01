"""
The reconciliation between the independent simulator and the estimator.

WHY THIS FILE EXISTS
--------------------
`tests/simulation/harness.py` builds its synthetic readings by calling the
estimator's OWN `predict_readings`.  Every Monte Carlo result it ever produced was
therefore circular: the grader and the subject shared a model, so an assumption
wrong in BOTH is invisible, and 16,000 fits could not detect it.
`tests/simulation/machine.py` exists to break that circle -- it derives the four
indicator readings from rigid-body kinematics and never imports the estimator.

But an independent simulator is only worth having if the two models are actually
reconciled, and reconciling them took four experiments.  Each of the four findings
below was initially WRONG in the simulator, each was found by measurement rather
than by reading the code, and each is easy to break again by a plausible-looking
edit.  This file pins them.

FINDING 1 -- THE READING MODEL IS ABSOLUTE, NOT A ROTATION DIFFERENCE.
The first simulator used `(I - R(theta)) e`, the displacement between where the
feature is and where the control believes it is.  That is the correct model for an
operator who RE-ZEROES the dial at each station, and it makes the theta = 0
stations blind to the centreline entirely, because `(I - R(0))` is exactly the
zero matrix.  Fed through the estimator it gave chi2/dof of 500-950 on noise-free
data.  The estimator's own forward model settles it: `A1 = c + s` means the zero
station DOES respond to the AY error, so A1 cannot be a rotation difference.  The
correct model resolves a FIXED error vector into the rotated frame:

    reading(theta) = [ R(-theta) . e ]_sensitive + datum_error

Cost: a wrong model that looked physically respectable, and a chi squared 400x
too large that pointed at the estimator rather than at the simulator.

FINDING 2 -- THE INDICATOR IS CARRIED BY THE ROTARY, NOT CLAMPED TO THE TABLE.
In the estimator's forward model the AY term REVERSES sign between the zero
stations and the +/-90 pair: `A1 = e_TZ + e_AY` but `B1 = e_TZ + e_AZ - e_AY`.  A
table-mounted dial cannot do that.  Swing the part to 90 degrees and the Y
component of a fixed error FADES to zero, because cos(90) = 0; it does not
reverse.  Reversal only happens if the dial sweeps around with the assembly.
machine.py records the choice as `_ROTATING_MOUNT` instead of leaving it implicit
the way the estimator does.

FINDING 3 -- THE SIGN CONVENTION IS `loaded - truth`, NOT `truth - loaded`.
The documented model `truth = loaded - observed_error` rearranges to
`observed_error = loaded - truth`.  Evidence, not preference: with this sign the
simulator matches the estimator to 1.4e-17 mm over 300 random rounds and a
noise-free fit gives chi2/dof = 0.03 with errors of -0.081, -0.001 and -0.069
microns.  Reversed, the IDENTICAL data gives chi2/dof = 1623 and grades
`not trustworthy`.  The intuitive direction is the wrong one, which is why this
cost a long debugging session and why the failure mode is demonstrated below
rather than merely described.

FINDING 4 -- THE DATUM TERM DOES NOT GET THE SENSITIVE-DIRECTION PROJECTION.
The Z datum shifts the whole tool/spindle chain, so it moves the dial BODY.  The
indicator sees it at full magnitude whichever way its tip points.  An earlier
version projected it like a centreline component, and the consequence was absurd:
at the radial setup the estimator's own basis requires, the datum vanished from
every reading and TZ became unobservable.

TWO CLAIMS THAT DID NOT SURVIVE MEASUREMENT
-------------------------------------------
Both were part of the brief for this file and both are pinned here in their
measured form, not their assumed form.

  * ECCENTRICITY IS CANCELLED BY THE +/-90 DIFFERENCING -- only conditionally.
    On the default radial dial the leak into `d` is `eccentricity_mm * |sin(phase)|`.
    At the default phase of 0 the cancellation is exact, bit for bit, up to a
    1 mm eccentricity.  At phase 90 a 50 micron eccentric feature puts a full
    50 microns into `d`, five times the 10 micron convergence target, on a machine
    whose centreline is perfect.  And even at phase 0 the eccentricity does not
    vanish: it moves to the common and symmetry modes at `ecc/2` each, so it
    corrupts TZ and AY instead of AZ.  A self-test that passes only at one setup
    phase is not a self-test.

  * BACKLASH IS ABSENT FROM THE DRIFT MODE -- false.  The station order is
    0, -90, +90, 0, so the final zero is reached by REVERSING back from +90: it is
    a direction change and it does pick the backlash up.  Measured, a backlash of
    b puts +b/2 into the differential AND -b/2 into the drift mode, plus -b/8 into
    each of common and symmetry.  That matters because the estimator takes the
    drift mode as its honest per-round noise estimate, so backlash inflates the
    sigma each round is weighted by and a systematic error is booked as random
    scatter.  Thermal is not the mirror image either: it is absent from BOTH
    within-round modes and visible only in the common mode across rounds.

Every number asserted below was obtained by running the code and reading the
result.  Where a value is inherently noisy the assertion is a bound verified
across several seed bases, not an exact equality.
"""

from __future__ import annotations

import math
import random
import unittest
from typing import Dict, List, Tuple

from src.calibration.estimator import (
    PARAMETERS,
    estimate_master_data,
    predict_readings,
)
from src.calibration.models import Trial
from tests.simulation.machine import (
    NOMINAL_STATIONS,
    MachineErrors,
    MachineSimulator,
    MachineTruth,
    ProbeSetup,
)

#: The truth throughout: the values the real 2014 Hurco sheet records for trial 1,
#: so the reconciliation is exercised at the magnitudes the real machine ran at.
TRUTH = MachineTruth(centreline_y=280.405, centreline_z=407.518, datum_z=607.681)
MASTER = TRUTH.as_master()

STATIONS: Tuple[str, str, str, str] = ("A1", "A2", "B1", "B2")

#: Noise off, so every identity below is attributable to the term that produced
#: it.  `MachineErrors` defaults `noise_mm` to 5 microns, which would swamp
#: algebraic identities asserted at 1e-12 mm.
NO_ERRORS = MachineErrors(noise_mm=0.0)

#: The radial setup, and the DEFAULT `ProbeSetup`: the dial looks down the Y of
#: the rotated frame.  This is the setup the estimator's mode basis inverts and
#: the one the vendor procedures describe.
RADIAL = ProbeSetup(sensitive_deg=0.0)

#: A purely Z-sensitive dial.  A genuinely different shop procedure, which the
#: estimator does NOT model -- see TestAnUnmodelledSetupIsRefusedNotMiscertified.
Z_DIAL = ProbeSetup(sensitive_deg=90.0)

#: Eight rounds with independent per-axis excitation.  Independence matters: a
#: collinear excitation cannot distinguish a correct mode attribution from one
#: that mixes two axes, because both fit the data equally well.  Deterministic
#: rather than drawn from an RNG so that every fitted number below is reproducible.
SEQUENCE_OFFSETS: Tuple[Dict[str, float], ...] = (
    {"TZ": 0.030, "AY": -0.020, "AZ": 0.050},
    {"TZ": -0.010, "AY": 0.040, "AZ": -0.030},
    {"TZ": 0.050, "AY": 0.010, "AZ": 0.020},
    {"TZ": -0.040, "AY": -0.050, "AZ": 0.010},
    {"TZ": 0.020, "AY": 0.030, "AZ": -0.050},
    {"TZ": 0.000, "AY": -0.030, "AZ": 0.040},
    {"TZ": 0.045, "AY": 0.055, "AZ": -0.015},
    {"TZ": -0.025, "AY": 0.015, "AZ": 0.035},
)


def offset_loaded(**offsets: float) -> Dict[str, float]:
    """Loaded master data displaced from truth by the given per-axis offsets."""
    return {name: MASTER[name] + offsets.get(name, 0.0) for name in MASTER}


def readings(
    loaded: Dict[str, float],
    probe: ProbeSetup = RADIAL,
    errors: MachineErrors = NO_ERRORS,
    round_index: int = 0,
    seed: int = 0,
    resolution: float = 0.0,
) -> Dict[str, float]:
    """One simulated round, unquantised by default.

    `resolution=0.0` because these tests assert exact algebraic identities;
    rounding to the 1 micron dial division would turn an exact zero into "zero
    plus half a division" and make the identity untestable.
    """
    return MachineSimulator(seed=seed).round_readings(
        TRUTH, loaded, probe, errors, round_index, resolution=resolution
    )


def modes(four: Dict[str, float]) -> Dict[str, float]:
    """The estimator's four orthogonal reading modes, computed from readings."""
    a1, a2, b1, b2 = (four[name] for name in STATIONS)
    return {
        "common": (a1 + a2 + b1 + b2) / 4.0,
        "differential": (b1 - a2) / 2.0,
        "symmetry": ((a1 + b2) - (a2 + b1)) / 4.0,
        "drift": b2 - a1,
    }


def build_trials(rows: List[Tuple[float, ...]]) -> List[Trial]:
    """8-tuples `(TZ, AY, AZ, R, A1, A2, B1, B2)` into Trials."""
    return [
        Trial.from_payload({
            "machine": {"x": 0, "y": 0, "z": 0},
            "master": {"TZ": tz, "AY": ay, "AZ": az},
            "readings": {"tool_output": tool, "A1": a1, "A2": a2,
                         "B1": b1, "B2": b2},
        })
        for tz, ay, az, tool, a1, a2, b1, b2 in rows
    ]


def physics_rows(
    sequence: List[Dict[str, float]],
    probe: ProbeSetup = RADIAL,
    errors: MachineErrors = NO_ERRORS,
    seed: int = 3,
    resolution: float = 0.001,
) -> List[Tuple[float, ...]]:
    """A whole session from the INDEPENDENT simulator, as harness-shaped rows.

    One `MachineSimulator` across the session, because per-round effects (thermal
    ramp, AR(1) carry) only exist across a sequence.
    """
    simulator = MachineSimulator(seed=seed)
    rows: List[Tuple[float, ...]] = []
    for index, loaded in enumerate(sequence):
        four = simulator.round_readings(
            TRUTH, loaded, probe, errors, index, resolution=resolution
        )
        rows.append((loaded["TZ"], loaded["AY"], loaded["AZ"], 127.0,
                     four["A1"], four["A2"], four["B1"], four["B2"]))
    return rows


def chi2_per_dof(payload: Dict[str, object]) -> float:
    """chi2/dof out of the verdict's own reported statistic."""
    verdict = payload["validation"]["verdict"]        # type: ignore[index]
    for check in verdict.get("checks", []):
        if check.get("name", "").startswith("Scatter"):
            text = str(check.get("statistic", ""))
            if "=" in text:
                return float(text.split("=")[-1])
    raise AssertionError("the verdict did not report a scatter statistic")


def default_sequence() -> List[Dict[str, float]]:
    return [offset_loaded(**offsets) for offsets in SEQUENCE_OFFSETS]


class TestTheTwoModelsAgreeExactly(unittest.TestCase):
    """The anti-circularity keystone: independent kinematics == the forward model.

    If this class fails, the two models have diverged again and every result
    derived from either of them is back to being an assertion about itself.
    """

    def test_three_hundred_random_rounds_agree_to_machine_precision(self):
        # THE keystone. `MachineSimulator.round_readings` with the default
        # ProbeSetup, zero noise and resolution 0.0, against the estimator's own
        # `predict_readings`, over 300 random loaded triples spread +/-0.5 mm.
        #
        # Measured worst deviation: 1.11e-16 mm across all four stations of all
        # 300 rounds -- one part in 5e18 of the 607 mm datum, i.e. one or two
        # units in the last place of a double. The 1e-12 mm bound asserted is
        # four orders of magnitude looser than that, and is still a
        # ten-billionth of the indicator's 1 micron division.
        rng = random.Random(20260901)
        worst = 0.0
        worst_detail = ""
        for _ in range(300):
            loaded = {name: MASTER[name] + rng.uniform(-0.5, 0.5)
                      for name in MASTER}
            simulated = readings(loaded)
            predicted = predict_readings(MASTER, loaded)
            for station in STATIONS:
                deviation = abs(simulated[station] - predicted[station])
                if deviation > worst:
                    worst = deviation
                    worst_detail = (
                        f"{station}: simulator {simulated[station]!r} vs "
                        f"forward model {predicted[station]!r} at loaded={loaded}"
                    )
        self.assertLess(
            worst, 1e-12,
            f"the independent simulator and the estimator's forward model have "
            f"diverged by {worst:.3e} mm. Every non-circular result in this repo "
            f"rests on their agreement. Worst case -- {worst_detail}",
        )

    def test_agreement_survives_offsets_far_larger_than_any_real_setup(self):
        # The same identity at +/-2 mm of loaded offset, 40x a plausible shop
        # error, to show the agreement is structural rather than a small-signal
        # linearisation that happens to hold near zero. Measured worst deviation
        # 4.44e-16 mm over 300 rounds -- four ulp, no growth of consequence.
        rng = random.Random(4242)
        worst = 0.0
        for _ in range(300):
            loaded = {name: MASTER[name] + rng.uniform(-2.0, 2.0)
                      for name in MASTER}
            simulated = readings(loaded)
            predicted = predict_readings(MASTER, loaded)
            worst = max(worst, max(abs(simulated[s] - predicted[s])
                                   for s in STATIONS))
        self.assertLess(worst, 1e-12, f"worst deviation {worst:.3e} mm at 2 mm offsets")

    def test_agreement_is_station_by_station_not_merely_in_the_modes(self):
        # A weaker claim would be that the two models agree on the three fitted
        # modes. They agree on all FOUR raw stations individually, which is
        # strictly stronger: mode agreement alone would permit an arbitrary shuffle
        # inside the drift mode, and the drift mode is what the estimator uses as
        # its noise estimate.
        for offsets in ({"TZ": 0.080}, {"AY": 0.120}, {"AZ": 0.150},
                        {"TZ": -0.045, "AY": 0.030, "AZ": -0.065}):
            loaded = offset_loaded(**offsets)
            simulated = readings(loaded)
            predicted = predict_readings(MASTER, loaded)
            for station in STATIONS:
                self.assertAlmostEqual(
                    simulated[station], predicted[station], places=12,
                    msg=f"offsets={offsets} station {station}",
                )


class TestTheReadingModelIsAbsoluteNotARotationDifference(unittest.TestCase):
    """Finding 1: the zero stations DO see the centreline, so `(I - R)e` is wrong."""

    def test_the_zero_stations_respond_to_an_ay_error_at_full_magnitude(self):
        # PINS FINDING 1. The rotation-difference model `(I - R(theta)) e` gives
        # EXACTLY zero here for any AY error whatsoever, because
        # (I - R(0)) is the zero matrix -- so this single assertion is what
        # separates the two candidate models.
        #
        # Measured: an AY error of +100 microns gives A1 = B2 = +0.100 mm exactly,
        # the full magnitude with no attenuation. The estimator's `A1 = c + s`
        # says the same. `(I - R(0)) e` would give 0.000.
        for ay_error in (+0.100, -0.100, +0.050):
            loaded = offset_loaded(AY=ay_error)
            four = readings(loaded)
            self.assertAlmostEqual(
                four["A1"], ay_error, places=12,
                msg=f"AY error {ay_error:+.3f} must appear at the theta=0 station "
                    f"at full magnitude; a rotation-difference model gives 0.0",
            )
            self.assertAlmostEqual(four["B2"], ay_error, places=12)
            self.assertGreater(
                abs(four["A1"]), 1e-9,
                "a zero station blind to the centreline is the (I - R(0)) = 0 "
                "defect that gave chi2/dof of 500-950 on noise-free data",
            )

    def test_the_zero_station_response_matches_the_estimators_own_a1_term(self):
        # The evidence that settled finding 1: the estimator's forward model has
        # `A1 = common + symmetry`, and symmetry carries AY. So A1 responds to AY
        # by construction and cannot be a rotation difference. Checked against
        # `predict_readings` directly rather than restated from the docstring.
        loaded = offset_loaded(AY=0.100)
        self.assertAlmostEqual(predict_readings(MASTER, loaded)["A1"], 0.100,
                               places=12)
        self.assertAlmostEqual(readings(loaded)["A1"], 0.100, places=12)

    def test_a_centreline_error_reaches_every_one_of_the_four_stations(self):
        # The general form of the same point. Under `(I - R(theta)) e` the two
        # theta = 0 stations are identically blind, so half the data would carry
        # no centreline information at all. Measured: all four stations respond to
        # an AY error at magnitude exactly 0.100.
        four = readings(offset_loaded(AY=0.100))
        for station in STATIONS:
            self.assertAlmostEqual(abs(four[station]), 0.100, places=12,
                                   msg=f"{station} is blind to the centreline")


class TestTheIndicatorIsCarriedByTheRotary(unittest.TestCase):
    """Finding 2: the AY term reverses at +/-90, which needs a rotating mount."""

    def test_the_ay_term_reverses_sign_between_the_zero_and_ninety_stations(self):
        # PINS FINDING 2. A table-clamped dial gives the Y component of a fixed
        # error a cos(theta) factor: +1 at theta = 0 and 0 at +/-90, so the term
        # FADES OUT. It cannot go negative. Reversal requires the dial to sweep
        # around with the assembly and look back along its own Y.
        #
        # Measured for an AY error of +100 microns:
        #   A1 = +0.100   A2 = -0.100   B1 = -0.100   B2 = +0.100
        # so the sensitivity is +1 at the zero stations and -1 at both 90 degree
        # stations. A table mount would give +1, 0, 0, +1.
        ay_error = 0.100
        four = readings(offset_loaded(AY=ay_error))
        self.assertAlmostEqual(four["A1"] / ay_error, +1.0, places=10)
        self.assertAlmostEqual(four["B2"] / ay_error, +1.0, places=10)
        self.assertAlmostEqual(
            four["A2"] / ay_error, -1.0, places=10,
            msg="a table-mounted dial gives 0.0 here (cos 90 = 0), not -1.0",
        )
        self.assertAlmostEqual(four["B1"] / ay_error, -1.0, places=10)

    def test_the_reversal_is_full_magnitude_not_a_fade_to_zero(self):
        # The distinction stated as the quantity that separates the two mounts:
        # the +/-90 stations carry the FULL AY error with the opposite sign, so
        # |A2| == |A1| while their sum is zero. A fading term would give
        # |A2| == 0 and a sum of A1.
        for ay_error in (0.050, 0.100, 0.200):
            four = readings(offset_loaded(AY=ay_error))
            self.assertAlmostEqual(abs(four["A2"]), abs(four["A1"]), places=12)
            self.assertAlmostEqual(four["A1"] + four["A2"], 0.0, places=12)
            self.assertAlmostEqual(four["B2"] + four["B1"], 0.0, places=12)

    def test_the_reversal_matches_the_estimators_forward_model_term_for_term(self):
        # The estimator's model, expanded in the docstring of machine.py:
        #   A1 = e_TZ + e_AY,  A2 = e_TZ - e_AZ - e_AY,
        #   B1 = e_TZ + e_AZ - e_AY,  B2 = e_TZ + e_AY.
        # Checked against `predict_readings` so the reversal is pinned in BOTH
        # models: if a future edit removes the `_ROTATING_MOUNT` blend from the
        # simulator, this and the keystone test both fail.
        e_tz, e_ay, e_az = 0.080, 0.120, 0.150
        loaded = offset_loaded(TZ=e_tz, AY=e_ay, AZ=e_az)
        for source in (readings(loaded), predict_readings(MASTER, loaded)):
            self.assertAlmostEqual(source["A1"], e_tz + e_ay, places=12)
            self.assertAlmostEqual(source["A2"], e_tz - e_az - e_ay, places=12)
            self.assertAlmostEqual(source["B1"], e_tz + e_az - e_ay, places=12)
            self.assertAlmostEqual(source["B2"], e_tz + e_ay, places=12)


class TestTheSignConventionIsLoadedMinusTruth(unittest.TestCase):
    """Finding 3: `observed_error = loaded - truth`, and the reverse does not fit."""

    def test_a_positive_loaded_offset_gives_a_positive_reading(self):
        # PINS FINDING 3, the direction. `truth = loaded - observed_error`
        # rearranges to `observed_error = loaded - truth`: a positive reading means
        # the loaded value is too HIGH. The intuitive direction is the other one,
        # which is exactly why it was wrong first.
        #
        # Measured, loading each axis 100 microns high:
        #   TZ:  A1..B2 = +0.100, +0.100, +0.100, +0.100  (pure common)
        #   AY:  A1..B2 = +0.100, -0.100, -0.100, +0.100  (reversing)
        #   AZ:  A1..B2 =  0.000, -0.100, +0.100,  0.000  (pure differential)
        expected = {
            "TZ": {"A1": +0.100, "A2": +0.100, "B1": +0.100, "B2": +0.100},
            "AY": {"A1": +0.100, "A2": -0.100, "B1": -0.100, "B2": +0.100},
            "AZ": {"A1": 0.000, "A2": -0.100, "B1": +0.100, "B2": 0.000},
        }
        for axis, per_station in expected.items():
            four = readings(offset_loaded(**{axis: +0.100}))
            for station, value in per_station.items():
                self.assertAlmostEqual(
                    four[station], value, places=12,
                    msg=f"loading {axis} 100 microns HIGH must give "
                        f"{station} = {value:+.3f}; the opposite sign means the "
                        f"convention was reversed to truth - loaded",
                )

    def test_negating_the_loaded_offset_negates_every_reading(self):
        # The convention has to be linear and odd in the error, or "positive
        # reading = loaded too high" is not a usable statement for an operator.
        for axis in ("TZ", "AY", "AZ"):
            high = readings(offset_loaded(**{axis: +0.100}))
            low = readings(offset_loaded(**{axis: -0.100}))
            for station in STATIONS:
                self.assertAlmostEqual(high[station], -low[station], places=12,
                                       msg=f"{axis} {station}")

    def test_the_reversed_convention_does_not_match_the_forward_model(self):
        # PINS FINDING 3 BY ITS FAILURE MODE, which is the only way to pin a sign:
        # `predict_readings` depends only on differences, so the estimator alone
        # cannot see a sign error (that is the circularity proved in
        # test_real_shop_data). What CAN see it is the simulator's absolute
        # convention against the forward model.
        #
        # Measured over 50 random rounds spread +/-0.3 mm: with the correct
        # `loaded - truth` the worst mismatch is 4.4e-16 mm, and under the
        # reversed convention (every reading negated) the worst mismatch is
        # 1.4630 mm -- more than a millimetre, 1463x the indicator's division.
        # There is no tolerance at which the two are confusable.
        rng = random.Random(7)
        worst_correct = 0.0
        worst_reversed = 0.0
        for _ in range(50):
            loaded = {name: MASTER[name] + rng.uniform(-0.3, 0.3)
                      for name in MASTER}
            simulated = readings(loaded)
            predicted = predict_readings(MASTER, loaded)
            for station in STATIONS:
                worst_correct = max(
                    worst_correct, abs(simulated[station] - predicted[station]))
                # The reversed convention negates the error vector, hence every
                # reading, and leaves the data otherwise identical.
                worst_reversed = max(
                    worst_reversed, abs(simulated[station] + predicted[station]))
        self.assertLess(worst_correct, 1e-12,
                        f"loaded - truth must match: {worst_correct:.3e} mm")
        self.assertGreater(
            worst_reversed, 1.0,
            f"the reversed convention must NOT match the forward model, yet the "
            f"worst mismatch was only {worst_reversed:.3e} mm. Measured value is "
            f"1.4630 mm; if this has collapsed, the convention flipped somewhere",
        )

    def test_the_reversed_convention_wrecks_the_fit_on_identical_data(self):
        # The consequence in the currency the operator sees. Same rounds, same
        # truth, readings negated: measured chi2/dof jumps from 0.00 to a value
        # far above the acceptable band and the verdict turns to
        # `not trustworthy`. Reported as 1623 in the reconciliation notes; the
        # assertion is a floor rather than an equality because the exact ratio
        # depends on the round set, and what matters is that the estimator
        # REFUSES rather than quietly returning a mirrored answer.
        rows = physics_rows(default_sequence())
        correct = estimate_master_data(build_trials(rows)).to_dict()
        self.assertLess(chi2_per_dof(correct), 1.5)

        flipped = [(tz, ay, az, tool, -a1, -a2, -b1, -b2)
                   for tz, ay, az, tool, a1, a2, b1, b2 in rows]
        reversed_fit = estimate_master_data(build_trials(flipped)).to_dict()
        self.assertGreater(
            chi2_per_dof(reversed_fit), 100.0,
            "a reversed sign convention must blow up chi squared on data the "
            "correct convention fits perfectly",
        )
        self.assertEqual(reversed_fit["validation"]["verdict"]["grade"],
                         "not trustworthy")


class TestTheDatumIsNotProjectedOntoTheSensitiveDirection(unittest.TestCase):
    """Finding 4: a Z datum shift moves the dial BODY, so it is never attenuated."""

    def test_a_pure_datum_shift_appears_at_full_magnitude_in_all_four_readings(self):
        # PINS FINDING 4. The datum shifts the whole tool/spindle chain, moving
        # the indicator body, so the dial sees it at full magnitude whichever way
        # its tip points. Measured: a TZ error of +100 microns gives exactly
        # +0.100 mm on all four stations, unattenuated and unrotated.
        for tz_error in (+0.100, -0.040, +0.250):
            four = readings(offset_loaded(TZ=tz_error))
            for station in STATIONS:
                self.assertAlmostEqual(
                    four[station], tz_error, places=12,
                    msg=f"TZ error {tz_error:+.3f} must reach {station} "
                        f"undiminished; got {four[station]:+.6f}",
                )

    def test_the_datum_is_unprojected_at_every_dial_orientation(self):
        # The specific defect: an earlier version multiplied the datum by
        # sin(sensitive_deg) like a centreline component. At the radial setup the
        # estimator's basis requires -- sensitive_deg = 0, so sin = 0 -- that made
        # the datum vanish from every reading and TZ unobservable.
        #
        # Measured across four datum magnitudes x five dial orientations
        # (0, 30, 45, 90, 135 degrees): worst |reading - tz| = 5.27e-14 mm, which
        # is float cancellation against the 607.681 mm datum, not attenuation.
        worst = 0.0
        for tz_error in (0.100, -0.040, 0.250, 0.017):
            for sensitive in (0.0, 30.0, 45.0, 90.0, 135.0):
                four = readings(offset_loaded(TZ=tz_error),
                                probe=ProbeSetup(sensitive_deg=sensitive))
                for station in STATIONS:
                    worst = max(worst, abs(four[station] - tz_error))
        self.assertLess(
            worst, 1e-12,
            f"the datum must not be projected onto the sensitive direction; "
            f"worst deviation {worst:.3e} mm",
        )

    def test_the_radial_setup_keeps_tz_observable(self):
        # The consequence that made the earlier version absurd, asserted directly.
        # At sensitive_deg = 0 a projected datum would give sin(0) = 0 on every
        # station, so TZ would be structurally unobservable and the fit would be
        # rank deficient. Measured: TZ lands wholly on the common mode at exactly
        # 1:1, and nothing else.
        modes_seen = modes(readings(offset_loaded(TZ=0.100), probe=RADIAL))
        self.assertAlmostEqual(modes_seen["common"], 0.100, places=12)
        self.assertAlmostEqual(modes_seen["differential"], 0.0, places=12)
        self.assertAlmostEqual(modes_seen["symmetry"], 0.0, places=12)
        self.assertAlmostEqual(modes_seen["drift"], 0.0, places=12)


class TestNoiseFreePhysicsRecoversTruthAtTheRadialSetup(unittest.TestCase):
    """The round trip that had to close, and now does, through independent physics.

    `test_machine_simulator.py` records this failing by 20 microns (Z-sensitive
    dial) and 32 microns (Y-sensitive) before the four findings were applied.  At
    the radial setup with the reconciled model it closes.
    """

    def test_the_deterministic_sequence_recovers_truth_exactly(self):
        # Noise-free physics through the estimator at the radial setup, 8 rounds
        # of independent per-axis excitation, quantised to the real 1 micron dial
        # division. Measured: error of 0.0000 microns on all three axes and
        # chi2/dof = 0.00, because the offsets are whole microns and the reconciled
        # models agree to 1e-16 -- so quantisation is exact and the fit is perfect.
        # Asserted at 1 micron per axis and chi2/dof below 1.5 as the brief
        # requires, which leaves real headroom above the measured zero.
        rows = physics_rows(default_sequence())
        estimate = estimate_master_data(build_trials(rows))
        payload = estimate.to_dict()
        for name in PARAMETERS:
            error_um = 1000.0 * (estimate.master[name] - MASTER[name])
            self.assertLess(
                abs(error_um), 1.0,
                f"{name} missed truth by {error_um:+.4f} microns on noise-free "
                f"independent physics; the round trip has stopped closing",
            )
        self.assertLess(chi2_per_dof(payload), 1.5)

    def test_recovery_holds_across_thirty_random_round_sets(self):
        # A single round set could be a lucky one, so the bound is verified across
        # 30 independently drawn sets (offsets uniform on +/-60 microns, 8 rounds
        # each, 1 micron quantisation). Measured worst error over all 30 x 3
        # parameters: 0.2291 microns, worst chi2/dof: 0.0600, and 29 of the 30
        # sets graded `trustworthy`. Asserted at 1 micron and 1.5, both
        # comfortably above the measured worst.
        worst_error_um = 0.0
        worst_chi2 = 0.0
        for seed in range(30):
            rng = random.Random(9000 + seed)
            sequence = [{name: MASTER[name] + rng.uniform(-0.060, 0.060)
                         for name in MASTER} for _ in range(8)]
            estimate = estimate_master_data(
                build_trials(physics_rows(sequence, seed=seed)))
            payload = estimate.to_dict()
            worst_error_um = max(
                worst_error_um,
                max(abs(1000.0 * (estimate.master[n] - MASTER[n]))
                    for n in PARAMETERS),
            )
            worst_chi2 = max(worst_chi2, chi2_per_dof(payload))
        self.assertLess(worst_error_um, 1.0,
                        f"worst per-axis error {worst_error_um:.4f} microns")
        self.assertLess(worst_chi2, 1.5, f"worst chi2/dof {worst_chi2:.4f}")

    def test_the_radial_setup_is_graded_usable_not_refused(self):
        # The verdict half. A perfect fit must not be refused, or the estimator is
        # useless on good data. Measured on noise-free physics: `trustworthy`,
        # chi2/dof = 0.00, with no check failing and none unassessed, at every
        # round count from 5 to 8 and across six simulator seeds.
        #
        # Asserted as "not refused" rather than as `trustworthy` exactly, because
        # the grade legitimately depends on how many checks could be ASSESSED, and
        # on residuals of exactly zero some checks cannot form their statistic at
        # all -- an unassessed check caps the grade at `provisional` by design.
        # (Measured live: this set graded `provisional` for that reason while the
        # autocorrelation check was mid-change, then `trustworthy` once it could
        # be assessed. Both are correct behaviour, and neither is a refusal, which
        # is the property that actually matters here.)
        payload = estimate_master_data(
            build_trials(physics_rows(default_sequence()))).to_dict()
        verdict = payload["validation"]["verdict"]
        self.assertIn(verdict["grade"], ("trustworthy", "provisional"))
        self.assertNotEqual(verdict["grade"], "not trustworthy")
        failed = [c["name"] for c in verdict["checks"] if not c["pass"]]
        self.assertEqual(failed, [],
                         f"no check may fail on perfect data; failed: {failed}")


class TestAnUnmodelledSetupIsRefusedNotMiscertified(unittest.TestCase):
    """The most important property in this whole area: it refuses, it does not lie.

    A Z-sensitive dial (`sensitive_deg = 90`) is a DIFFERENT shop procedure, and
    the estimator's fixed four-reading algebra does not model it.  The question
    that matters commercially is not whether the estimator gets the right answer
    on a setup it cannot model -- it cannot -- but whether it SAYS so.  Measured
    over 360 trials across three seed bases: it says so every single time.
    """

    def test_the_z_sensitive_dial_is_never_graded_trustworthy(self):
        # THE test. 100 trials, 8 rounds each, realistic 5 micron indicator noise
        # and the real 1 micron quantisation, on a dial orientation the estimator
        # does not model.
        #
        # Measured: 100/100 graded `not trustworthy`, ZERO graded `trustworthy`,
        # chi2/dof min 77.8, median 236.9, max 665.2, and the underlying errors
        # run 4.6 to 34.3 microns -- so the answers really are wrong, and the
        # estimator really does refuse them. Verified across three seed bases
        # (300, 4000, 90000): 0/120 trustworthy in each, 360 trials total.
        # Runtime ~1.5 s for the 100 fits asserted here.
        grades: Dict[str, int] = {}
        worst_chi2 = 0.0
        least_chi2 = float("inf")
        for trial in range(100):
            rows = physics_rows(default_sequence(), probe=Z_DIAL,
                                errors=MachineErrors(noise_mm=0.005),
                                seed=300 + trial, resolution=0.001)
            payload = estimate_master_data(build_trials(rows)).to_dict()
            grade = payload["validation"]["verdict"]["grade"]
            grades[grade] = grades.get(grade, 0) + 1
            ratio = chi2_per_dof(payload)
            worst_chi2 = max(worst_chi2, ratio)
            least_chi2 = min(least_chi2, ratio)
        self.assertEqual(
            grades.get("trustworthy", 0), 0,
            f"the estimator certified a setup it cannot model. Grades: {grades}. "
            f"It is allowed to be wrong here; it is not allowed to be confident",
        )
        self.assertEqual(grades.get("not trustworthy", 0), 100, f"grades {grades}")
        self.assertGreater(least_chi2, 10.0,
                           f"even the mildest case must be flagged; min chi2/dof "
                           f"was {least_chi2:.2f}")

    def test_the_same_truth_and_noise_is_accepted_at_the_radial_setup(self):
        # The control that makes the refusal meaningful rather than mere pessimism.
        # Identical truth, identical noise, identical rounds -- only the dial
        # orientation differs. Measured over 100 trials at the radial setup:
        # 64 trustworthy, 34 provisional, 2 not trustworthy, chi2/dof median 1.29
        # and max 4.5, worst parameter error median 1.46 and max 4.3 microns.
        # So the estimator accepts the setup it models and refuses the one it does
        # not, on the same machine. Asserted as a majority rather than a count,
        # since the split moves with the seed base.
        accepted = 0
        for trial in range(100):
            rows = physics_rows(default_sequence(), probe=RADIAL,
                                errors=MachineErrors(noise_mm=0.005),
                                seed=300 + trial, resolution=0.001)
            grade = estimate_master_data(
                build_trials(rows)).to_dict()["validation"]["verdict"]["grade"]
            if grade != "not trustworthy":
                accepted += 1
        self.assertGreater(
            accepted, 80,
            f"only {accepted}/100 radial sets were usable; a refusal that fires "
            f"on the setup the estimator DOES model is not discrimination, it is "
            f"just pessimism",
        )

    def test_the_refusal_is_not_hiding_a_correct_answer(self):
        # Why refusing is the right behaviour and not over-caution: on the
        # Z-sensitive dial the answers genuinely are wrong. Measured on noise-free
        # Z-dial physics: TZ -3.333, AY -12.478, AZ +3.333 microns of error at
        # chi2/dof = 1136.66. AY is 12 microns out, above the 10 micron
        # convergence target, on data with no noise at all.
        estimate = estimate_master_data(
            build_trials(physics_rows(default_sequence(), probe=Z_DIAL,
                                      resolution=0.0)))
        payload = estimate.to_dict()
        errors_um = {n: 1000.0 * (estimate.master[n] - MASTER[n])
                     for n in PARAMETERS}
        self.assertGreater(max(abs(v) for v in errors_um.values()), 10.0,
                           f"errors {errors_um} -- if these are now small, the "
                           f"estimator models this setup after all")
        self.assertGreater(chi2_per_dof(payload), 100.0)
        self.assertEqual(payload["validation"]["verdict"]["grade"],
                         "not trustworthy")


class TestEccentricityCancellationIsConditional(unittest.TestCase):
    """The +/-90 differencing cancels eccentricity only at the quadrature phases.

    The brief for this file asked for the cancellation to be pinned as the
    validation of the +/-90 station pairing.  It holds at the DEFAULT phase, and
    exactly -- but it is conditional on phase, and even where it holds the
    eccentricity does not disappear, it relocates.  Both halves are pinned, since
    a self-test that passes only at one setup phase is not a self-test.
    """

    def test_default_phase_eccentricity_leaves_the_differential_bit_identical(self):
        # The cancellation, and it is exact rather than approximate: setting
        # `eccentricity_mm` at the default phase of 0 on the default radial dial
        # leaves `d = (B1 - A2)/2` bit-for-bit unchanged, tested up to a 1 mm
        # eccentricity -- 20x any plausible feature runout -- and on top of three
        # different centreline errors, so the claim is "the ramp does not disturb
        # whatever d already is", not merely "a zero d stays zero".
        for offsets in ({}, {"AZ": 0.150}, {"AY": 0.120},
                        {"TZ": 0.080, "AY": 0.120, "AZ": 0.150}):
            loaded = offset_loaded(**offsets)
            reference = modes(readings(loaded))["differential"]
            for eccentricity in (0.010, 0.050, 0.200, 1.000):
                got = modes(readings(
                    loaded,
                    errors=MachineErrors(noise_mm=0.0,
                                         eccentricity_mm=eccentricity),
                ))["differential"]
                self.assertEqual(
                    got, reference,
                    f"offsets={offsets} ecc={eccentricity}: the +/-90 "
                    f"differencing must cancel a once-per-rev term exactly, "
                    f"got d = {got!r} against {reference!r}",
                )

    def test_the_leak_into_the_differential_follows_ecc_times_sin_phase(self):
        # The condition, measured. On the radial dial the leak is
        # `eccentricity_mm * |sin(phase)|`: zero at phase 0 and 180, FULL at 90
        # and 270. Verified over two magnitudes and seven phases, exact to 1e-12.
        # (On a Z-sensitive dial the same effect follows cos instead, which is
        # what `test_machine_simulator.py` records -- the two are the same law
        # seen through a dial turned 90 degrees.)
        loaded = offset_loaded(AZ=0.150)
        without = modes(readings(loaded))["differential"]
        for eccentricity in (0.050, 0.200):
            for phase in (0.0, 30.0, 45.0, 60.0, 90.0, 180.0, 270.0):
                leak = modes(readings(loaded, errors=MachineErrors(
                    noise_mm=0.0,
                    eccentricity_mm=eccentricity,
                    eccentricity_phase_deg=phase,
                )))["differential"] - without
                expected = eccentricity * abs(math.sin(math.radians(phase)))
                self.assertAlmostEqual(
                    abs(leak), expected, places=12,
                    msg=f"ecc={eccentricity} phase={phase}: leak {leak:+.9f}, "
                        f"expected magnitude {expected:.9f}",
                )

    def test_a_fifty_micron_eccentric_feature_can_fake_the_convergence_target(self):
        # Why the conditionality is not academic. `metrics.Thresholds` puts the
        # centreline target at 10 microns. At phase 90 a 50 micron eccentric
        # feature puts a full 50 microns into d -- five times the target -- on a
        # machine whose centreline is PERFECT, and it is indistinguishable from a
        # real AZ offset. The operator chases an error that is not there.
        leaked = modes(readings(offset_loaded(), errors=MachineErrors(
            noise_mm=0.0, eccentricity_mm=0.050, eccentricity_phase_deg=90.0,
        )))["differential"]
        self.assertAlmostEqual(abs(leaked), 0.050, places=12)
        self.assertGreater(abs(leaked), 0.010)

    def test_cancelled_in_the_differential_does_not_mean_gone(self):
        # The other half, and the reason "the differencing cancels eccentricity"
        # is a misleading summary even at the phase where it is true. Measured at
        # phase 0 with ecc = 50 and 200 microns: d moves by exactly 0, but common
        # moves by ecc/2 and symmetry by ecc/2. So the eccentricity is not
        # rejected, it is REDIRECTED off AZ and onto TZ and AY.
        reference = modes(readings(offset_loaded()))
        for eccentricity in (0.050, 0.200):
            got = modes(readings(offset_loaded(), errors=MachineErrors(
                noise_mm=0.0, eccentricity_mm=eccentricity)))
            self.assertAlmostEqual(got["differential"] - reference["differential"],
                                   0.0, places=12)
            self.assertAlmostEqual(got["common"] - reference["common"],
                                   eccentricity / 2.0, places=12)
            self.assertAlmostEqual(got["symmetry"] - reference["symmetry"],
                                   eccentricity / 2.0, places=12)


class TestThermalLandsWhollyOnTheCommonMode(unittest.TestCase):
    """A per-round ramp is common to all four stations, so the differential is deaf.

    This is what makes the real 2014 sheet's "d = 0.0000 from trial 7" compatible
    with readings that climbed 1 mm over the same span, and it is the strongest
    single constraint the real fixture places on the simulator.
    """

    def test_the_ramp_equals_thermal_times_round_index_in_the_common_mode(self):
        # Measured exactly, at the fitted real ramp (0.0854 mm/round) and at 1 and
        # 5 mm/round -- the last 60x reality, to show the property is structural
        # and not a small-signal approximation. common = thermal * round_index to
        # 1e-12 mm, e.g. 0.0854 x 11 = 0.9394 mm exactly.
        for thermal in (0.0854, 1.0, 5.0):
            errors = MachineErrors(noise_mm=0.0, thermal_per_round_mm=thermal)
            for round_index in (0, 1, 6, 11):
                seen = modes(readings(offset_loaded(), errors=errors,
                                      round_index=round_index))
                self.assertAlmostEqual(seen["common"], thermal * round_index,
                                       places=12,
                                       msg=f"thermal={thermal} r={round_index}")

    def test_the_ramp_leaves_the_differential_untouched(self):
        # The fact the real sheet forces. Tested on top of three different
        # centreline errors, so the claim is that the ramp does not DISTURB
        # whatever d already is, not merely that a zero d stays zero. Measured
        # deviation: exactly 0.0 in every case -- bit-identical, no rounding at
        # all, because a common term differences away before any large
        # intermediate is formed.
        for offsets in ({}, {"AZ": 0.150}, {"AY": 0.120},
                        {"TZ": 0.080, "AY": 0.120, "AZ": 0.150}):
            loaded = offset_loaded(**offsets)
            reference = modes(readings(loaded))["differential"]
            for thermal in (0.0854, 1.0, 5.0):
                errors = MachineErrors(noise_mm=0.0,
                                       thermal_per_round_mm=thermal)
                for round_index in (0, 1, 6, 11):
                    got = modes(readings(loaded, errors=errors,
                                          round_index=round_index))["differential"]
                    self.assertAlmostEqual(
                        got, reference, places=12,
                        msg=f"offsets={offsets} thermal={thermal} "
                            f"round={round_index}: the ramp moved d from "
                            f"{reference!r} to {got!r}; the real sheet held d at "
                            f"exactly 0.0000 while the readings climbed 1 mm",
                    )

    def test_the_ramp_is_absent_from_the_symmetry_and_drift_modes_too(self):
        # The complete statement: of the four orthogonal modes a common ramp
        # occupies exactly one. Measured: differential, symmetry and drift are all
        # bit-zero at every ramp magnitude and round index tested, so the ramp
        # aliases into TZ alone -- which is precisely why feeding the real sheet's
        # commanded Z ramp in raw corrupts TZ by 0.43 mm and nothing else.
        for thermal in (0.0854, 1.0, 5.0):
            errors = MachineErrors(noise_mm=0.0, thermal_per_round_mm=thermal)
            for round_index in (0, 1, 6, 11):
                seen = modes(readings(offset_loaded(), errors=errors,
                                      round_index=round_index))
                for mode in ("differential", "symmetry", "drift"):
                    self.assertEqual(
                        seen[mode], 0.0,
                        f"thermal={thermal} r={round_index}: {mode} = {seen[mode]!r}",
                    )


class TestBacklashOccupiesTheDifferentialAndTheDriftMode(unittest.TestCase):
    """Backlash reaches the drift mode as well, because the repeat IS a reversal.

    The brief for this file expected backlash in the differential but NOT in the
    drift mode `B2 - A1`, on the grounds that a station and its repeat involve no
    reversal.  Measured, that is false, and the station order is why: the order is
    0, -90, +90, 0, so the final zero is reached by reversing back DOWN from +90.
    It is a direction change and it does pick the backlash up.  The measured
    occupancy is pinned instead, because this is the damaging case -- the
    estimator takes the drift mode as its per-round noise estimate, so backlash
    inflates the sigma each round is weighted by and a perfectly systematic error
    is booked as random scatter.
    """

    def test_the_station_order_makes_the_repeat_a_reversal(self):
        # The premise, checked rather than assumed. B2 is approached from +90
        # travelling down; A1 was the first station with no prior travel. The two
        # visits to theta = 0 are therefore NOT equivalent, and any
        # direction-dependent error separates them.
        self.assertEqual(NOMINAL_STATIONS, (0.0, -90.0, 90.0, 0.0))
        self.assertGreater(NOMINAL_STATIONS[2], NOMINAL_STATIONS[3])

    def test_backlash_puts_half_itself_into_both_the_differential_and_the_drift(self):
        # The measured occupancy, exact at three magnitudes. Readings come out
        # A1 = 0, A2 = -b/2, B1 = +b/2, B2 = -b/2, giving
        #   differential = +b/2      drift = -b/2
        #   common = -b/8            symmetry = -b/8
        # So backlash is in the differential AND the drift, contrary to the
        # expectation this file was written to check.
        for backlash in (0.010, 0.020, 0.050):
            errors = MachineErrors(noise_mm=0.0, backlash_mm=backlash)
            four = readings(offset_loaded(), errors=errors)
            self.assertAlmostEqual(four["A1"], 0.0, places=12)
            self.assertAlmostEqual(four["A2"], -backlash / 2.0, places=12)
            self.assertAlmostEqual(four["B1"], +backlash / 2.0, places=12)
            self.assertAlmostEqual(four["B2"], -backlash / 2.0, places=12)

            seen = modes(four)
            self.assertAlmostEqual(seen["differential"], +backlash / 2.0, places=12)
            self.assertAlmostEqual(
                seen["drift"], -backlash / 2.0, places=12,
                msg="backlash DOES reach the drift mode: the repeat station is "
                    "approached by reversing from +90",
            )
            self.assertAlmostEqual(seen["common"], -backlash / 8.0, places=12)
            self.assertAlmostEqual(seen["symmetry"], -backlash / 8.0, places=12)

    def test_backlash_is_flat_across_rounds_and_thermal_is_not(self):
        # What DOES separate the two error sources, since the drift mode does not.
        # Backlash is a within-round reversal effect, identical every round;
        # thermal is a between-round ramp, absent from every within-round mode.
        # Measured: backlash gives d = +0.010 and drift = -0.010 at every round
        # index tested, one distinct value each. Thermal gives d = drift = exactly
        # 0.0 at every round while the common mode marches
        # 0.0 -> 0.0854 -> 0.3416 -> 0.5978 -> 0.9394 mm.
        indices = (0, 1, 4, 7, 11)
        backlash_modes = [modes(readings(
            offset_loaded(), errors=MachineErrors(noise_mm=0.0, backlash_mm=0.020),
            round_index=index)) for index in indices]
        self.assertEqual({m["differential"] for m in backlash_modes}, {0.010})
        self.assertEqual({m["drift"] for m in backlash_modes}, {-0.010})

        thermal_modes = [modes(readings(
            offset_loaded(),
            errors=MachineErrors(noise_mm=0.0, thermal_per_round_mm=0.0854),
            round_index=index)) for index in indices]
        self.assertEqual({m["differential"] for m in thermal_modes}, {0.0})
        self.assertEqual({m["drift"] for m in thermal_modes}, {0.0})
        commons = [m["common"] for m in thermal_modes]
        self.assertAlmostEqual(max(commons) - min(commons), 0.9394, places=9)

    def test_a_systematic_backlash_is_reported_as_random_repeatability(self):
        # The consequence, in the estimator's own currency. A 20 micron backlash is
        # perfectly systematic -- identical every round, never averaging out -- yet
        # it lands in the drift mode, which is the ONLY per-round noise measurement
        # the estimator has. Measured: the drift mode reads -0.010 mm, so the
        # implied sigma is 0.010/sqrt(2) = 7.07 microns of pure fiction. Nothing
        # downstream can tell this from a shaky indicator.
        four = readings(offset_loaded(),
                        errors=MachineErrors(noise_mm=0.0, backlash_mm=0.020))
        drift = four["B2"] - four["A1"]
        self.assertAlmostEqual(drift, -0.010, places=12)
        self.assertAlmostEqual(abs(drift) / math.sqrt(2.0), 0.010 / math.sqrt(2.0),
                               places=12)


if __name__ == "__main__":
    unittest.main()
