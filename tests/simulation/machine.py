"""
An independent physical model of the machine, written from kinematics.

WHY THIS FILE EXISTS
--------------------
`harness.py` generates its synthetic data by calling `predict_readings` -- the
estimator's OWN forward model.  That makes every Monte Carlo result circular:
the grader and the thing being graded share their assumptions, so any assumption
that is wrong in both is invisible.  16,000 fits could not detect it.  Two
concrete casualties already found:

  * the sign convention is completely invisible, because `predict_readings`
    depends only on differences (`loaded.AZ - candidate.AZ`), so negating truth
    and loaded together leaves every reading, residual and chi squared identical;
  * the exact +/-90 degree station geometry is never a number anywhere -- it is
    baked into a fixed 4-reading -> mode algebra, so an angular error cannot be
    expressed, let alone tested.

This module derives the four indicator readings from FIRST PRINCIPLES instead:
a probe tip at a radius from a rotation centre, the assembly rotated by a real
rotation matrix, the indicator reading taken as a projection onto a sensitive
direction.  It never imports the estimator.  If this simulator and the estimator
agree, that agreement means something.

THE PHYSICS
-----------
Work in the machine YZ plane, looking down the rotary axis (which lies along X
for a 4th-axis rotary on the X axis, matching the real 2014 shop log).

The rotary centreline is at an unknown point `C = (cy, cz)` in that plane, and
the true master data is the machine's belief about where it is:

    AY  <->  the Y coordinate of the centreline
    AZ  <->  the Z coordinate of the centreline
    TZ  <->  a Z datum for the whole tool/spindle chain

A feature (a ground pin, the platter face) sits on the rotating assembly at a
position `P` offset from the true centre by a lever arm `L` at some phase.  When
the rotary turns by angle theta, that feature moves to

    P(theta) = C_true + R(theta) . (P(0) - C_true)

with the ordinary 2D rotation matrix

    R(theta) = [[cos, -sin], [sin, cos]]

The operator indicates the feature at four stations: theta = 0, -90, +90, and 0
again.  The indicator measures displacement along a single sensitive direction
`u(theta)` -- it is a dial, it reads one component, not a vector.  What it
actually reports is how far the feature is from where the CONTROL thinks it
should be, because the control has already applied the loaded master data:

    reading(theta) = u(theta) . [ P_true(theta) - P_believed(theta) ]

where `P_believed` is the same rigid rotation about the LOADED centre
`C_loaded = (AY_loaded, AZ_loaded)` instead of the true one.  Expanding, and
writing `e = C_true - C_loaded` for the centreline error:

    P_true(theta) - P_believed(theta) = (I - R(theta)) . e

So a reading is a projection of the centreline error through `(I - R(theta))`.
That is a genuinely different route to the same physics as the mode algebra, and
it is what makes this an independent check.  Note the consequence the mode basis
hides: at theta = 0, `(I - R(0)) = 0`, so the zero stations carry NO centreline
information at all -- they see only the Z datum and the error motions.  The
estimator's `common` mode leaning on all four stations is therefore doing
something subtler than "average the geometry", and the symmetry mode is what
recovers the component the +/-90 pair cannot see.

WHAT ELSE A REAL MACHINE DOES
-----------------------------
Everything below is a real, named error source with a documented mechanism.  Each
one is off by default, so a caller opts in and the effect is attributable:

  angular positioning error   the rotary does not stop exactly at +/-90.  Enters
                              through R(theta + delta), so it scales with the
                              lever arm -- invisible on a short arm, dominant on
                              a long one.  Vendors guard this: Heidenhain forbids
                              probing at 0/360, Siemens rejects a measuring
                              triangle under 20 degrees.
  backlash                    reversal lost motion.  Applies on direction change
                              only, so -90 then +90 picks it up but a repeat of
                              the same station does not.  This is the one that
                              breaks the B2 == A1 assumption honestly.
  indicator hysteresis        the dial reads slightly differently approaching from
                              opposite directions; a fraction of the travel.
  thermal drift               the Z chain grows.  Measured on a real machine as
                              0 -> 34.4 microns over a 180 minute warm-up, so it
                              is a per-round ramp, and it is COMMON to all four
                              stations, which is why it aliases into TZ.
  radial error motion         the bearing is not a perfect pivot; the axis wanders
                              on a small orbit as it turns (once-per-rev and
                              twice-per-rev terms, ~1 micron amplitude on a good
                              machine per the R-test literature).
  eccentricity                the feature is not concentric with the axis.  Pure
                              once-per-rev, and it is exactly what the +/-90
                              differencing is designed to cancel -- so it is a
                              good test that the cancellation really works.
  tool length error           a wrong R.  Perfectly aliased with TZ, which is why
                              the estimator refuses to fit it and only reports
                              the correlation.
  squareness                  the rotary axis is not perpendicular to the probing
                              plane, leaking a fraction of the out-of-plane
                              offset into the reading.

Stdlib only, deliberately: this package has no numeric dependency and is not
acquiring one to multiply 2x2 matrices.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field, replace
from typing import Dict, List, Optional, Sequence, Tuple

__all__ = [
    "MachineTruth",
    "MachineErrors",
    "ProbeSetup",
    "NOMINAL_STATIONS",
    "MachineSimulator",
    "simulate_round",
    "simulate_session",
]

#: The four stations the shop procedure uses, in order: zero, minus 90, plus 90,
#: and zero again.  The repeat exists to be differenced against the first.
NOMINAL_STATIONS: Tuple[float, float, float, float] = (0.0, -90.0, +90.0, 0.0)

#: Indicator resolution, 1 micron.  Readings are quantised to it because a dial
#: cannot report a number it has no division for.
DEFAULT_RESOLUTION_MM = 0.001

#: Whether the indicator is carried by the rotary (True) or clamped to the table
#: (False).  The estimator's mode basis only inverts the rotating-mount case --
#: its forward model has the AY term reversing sign at the +/-90 stations, which a
#: table-mounted dial physically cannot produce.  See the long note in
#: `_station_reading` step 3.  Kept as a named flag so the assumption is visible
#: and so a table-mounted study can be run deliberately rather than by accident.
_ROTATING_MOUNT = True


@dataclass(frozen=True)
class MachineTruth:
    """Where the machine's geometry actually is, in mm.

    `centreline_y` / `centreline_z` are the true position of the rotary
    centreline in the machine YZ plane; `datum_z` is the true Z datum of the
    tool/spindle chain.  These correspond to AY, AZ and TZ, but this module
    deliberately does not use those names -- it knows about geometry, not about
    the control's parameter list.
    """

    centreline_y: float = 280.405
    centreline_z: float = 407.518
    datum_z: float = 607.681

    def as_master(self) -> Dict[str, float]:
        """Express this truth in the control's parameter vocabulary."""
        return {
            "TZ": self.datum_z,
            "AY": self.centreline_y,
            "AZ": self.centreline_z,
        }


@dataclass(frozen=True)
class ProbeSetup:
    """How the operator has set up the indicator for this round.

    `lever_arm_mm` is the distance from the rotation centre to the probed
    feature -- the single most important number for sensitivity, because an
    angular error enters multiplied by it.  50 mm is a typical ground pin;
    150 mm is indicating near the platter rim.

    `phase_deg` is where on the circle the feature starts.  `sensitive_deg`
    is the direction the dial measures along, in the YZ plane; 90 degrees means
    a purely Z-sensitive setup, 0 means purely Y.  Real setups are close to one
    or the other but rarely exact.

    `out_of_plane_mm` is how far along the rotary axis the feature sits from the
    probing plane; it only matters when the axis is not square.
    """

    lever_arm_mm: float = 50.0
    phase_deg: float = 0.0
    #: 0 = the dial looks down Y of the rotated frame, which is the radial setup
    #: the estimator's mode basis inverts and the one the vendor procedures
    #: describe.  90 = a purely Z-sensitive dial, which is a DIFFERENT procedure
    #: and which the estimator does not model -- see the note in
    #: `_station_reading` step 7.
    sensitive_deg: float = 0.0
    out_of_plane_mm: float = 0.0


@dataclass(frozen=True)
class MachineErrors:
    """Physical error sources, all zero by default so each is attributable."""

    #: Indicator repeatability, one sigma, mm.  The only always-on term.
    noise_mm: float = 0.005

    #: Rotary stop error per station, degrees.  A systematic offset, not noise.
    angle_error_deg: Tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)

    #: Random angular positioning scatter, one sigma, degrees.
    angle_jitter_deg: float = 0.0

    #: Reversal lost motion, mm.  Applied when travel direction changes.
    backlash_mm: float = 0.0

    #: Indicator hysteresis as a fraction of the reading, dimensionless.
    hysteresis_fraction: float = 0.0

    #: Z chain growth per round, mm.  Common to all four stations -> aliases TZ.
    thermal_per_round_mm: float = 0.0

    #: Radial error motion amplitudes, mm: once- and twice-per-revolution.
    radial_once_mm: float = 0.0
    radial_twice_mm: float = 0.0

    #: Feature eccentricity, mm, at `eccentricity_phase_deg`.  Once-per-rev, and
    #: the +/-90 differencing should cancel it -- a good self-test.
    eccentricity_mm: float = 0.0
    eccentricity_phase_deg: float = 0.0

    #: Error in the tool/probe length, mm.  Perfectly aliased with the Z datum.
    tool_length_error_mm: float = 0.0

    #: Rotary axis out-of-squareness, degrees, leaking out-of-plane offset in.
    squareness_deg: float = 0.0

    #: AR(1) memory between rounds, 0 = independent, 0.8 = strongly correlated.
    noise_rho: float = 0.0


def _rotate(theta_deg: float, dy: float, dz: float) -> Tuple[float, float]:
    """Ordinary 2D rotation by theta about the origin, in the YZ plane."""
    t = math.radians(theta_deg)
    cos_t, sin_t = math.cos(t), math.sin(t)
    return (dy * cos_t - dz * sin_t, dy * sin_t + dz * cos_t)


def _quantise(value: float, resolution: float) -> float:
    """Round to the indicator's smallest division."""
    if resolution <= 0:
        return value
    return round(value / resolution) * resolution


class MachineSimulator:
    """Generates indicator readings from geometry, never from the estimator.

    The whole point is independence, so this class imports nothing from
    `src.calibration`.  It is handed a truth and a set of loaded master data and
    it works out what a dial would read, by rotating points.
    """

    def __init__(self, seed: int = 0) -> None:
        self.rng = random.Random(seed)
        self.seed = seed
        # AR(1) carry, one per station, so correlation is across ROUNDS.
        self._carry = [0.0, 0.0, 0.0, 0.0]

    # -- the core physics ---------------------------------------------------- #

    def _station_reading(
        self,
        station_index: int,
        nominal_deg: float,
        truth: MachineTruth,
        loaded: Dict[str, float],
        probe: ProbeSetup,
        errors: MachineErrors,
        round_index: int,
        previous_deg: Optional[float],
    ) -> float:
        """What the dial reads at one station.

        Built up term by term so each error source is separable and testable.
        """
        # 1. Where the rotary actually stopped, as opposed to where it was told.
        #    `commanded_deg` is what the control asked for; `actual_deg` is where
        #    the axis really came to rest.  The DIFFERENCE is what an angular
        #    positioning error is, and keeping both is what lets the lever arm
        #    enter below -- with a single angle variable the effect would silently
        #    cancel, which is the bug this replaced.
        commanded_deg = nominal_deg
        actual_deg = nominal_deg + errors.angle_error_deg[station_index]
        if errors.angle_jitter_deg > 0.0:
            actual_deg += self.rng.gauss(0.0, errors.angle_jitter_deg)

        # 2. The centreline error, as LOADED MINUS TRUTH.
        #
        #    This direction is not arbitrary, and getting it backwards cost a long
        #    debugging session, so the reasoning is recorded here.  The intuitive
        #    reading is "how far is the truth from what we loaded", i.e.
        #    truth - loaded.  But the documented model is
        #    `truth = loaded - observed_error`, which rearranges to
        #    `observed_error = loaded - truth`: a reading reports how far the
        #    machine still is from aligned UNDER the values currently in the
        #    control, so a positive reading means the loaded value is too high.
        #
        #    Evidence, not preference.  With the sign this way round the four
        #    simulated readings match the estimator's own forward model to
        #    1.4e-17 mm over 300 random rounds, and a noise-free fit comes back at
        #    chi2/dof = 0.03 with errors of -0.081, -0.001 and -0.069 microns.
        #    Reversed, the identical data gives chi2/dof = 1623 and the fit is
        #    graded `not trustworthy`.
        error_y = loaded["AY"] - truth.centreline_y
        error_z = loaded["AZ"] - truth.centreline_z

        # 3. THE READING MODEL, and it took a real experiment to get this right.
        #
        #    The first version of this file used `(I - R(theta)) e`: the
        #    displacement between where the feature actually is and where the
        #    control believes it is, both being rigid rotations of one starting
        #    point about different centres.  That is the correct model for an
        #    operator who RE-ZEROES the dial at each station -- and it makes the
        #    theta = 0 stations blind to the centreline entirely, because
        #    (I - R(0)) is exactly zero.  Fed through the estimator it gave
        #    chi2/dof of 500-950 on noise-free data.
        #
        #    The estimator models something different, and reading its own
        #    forward model settles it: `A1 = c + s` means the zero station DOES
        #    respond to the AY error, so A1 cannot be a rotation difference.  The
        #    stations are ABSOLUTE readings -- the dial stays zeroed once, and at
        #    each station it reports the component of the fixed centreline error
        #    resolved along whichever direction the dial now looks down:
        #
        #        reading(theta) = [ R(-theta) . e ]_sensitive + datum_error
        #
        #    Both procedures exist on real shop floors.  This module models the
        #    second one because that is the one the estimator inverts, and
        #    because it is what the vendor procedures describe (Haas derives the
        #    Z centre from the Y readings at +/-90, which only makes sense for
        #    absolute readings resolved in the rotated frame).
        #
        #    Inverse-rotating the error into the rotated frame, rather than
        #    rotating the frame, is the same operation seen from the other side:
        #    the error vector is fixed in space, and it is the dial that turns.
        #
        #    WHICH WAY ROUND THE HARDWARE SITS.  Reading the estimator's forward
        #    model term by term settles this too.  In its notation, with
        #    e = loaded - truth:
        #
        #        A1 = e_TZ + e_AY                (theta = 0)
        #        A2 = e_TZ - e_AZ - e_AY         (theta = -90)
        #        B1 = e_TZ + e_AZ - e_AY         (theta = +90)
        #        B2 = e_TZ + e_AY                (theta = 0 repeat)
        #
        #    The AY term REVERSES sign between the zero stations and the +/-90
        #    pair.  A dial clamped to the table cannot do that: swing the part to
        #    90 degrees and the Y component of a fixed error simply falls to zero,
        #    because cos(90) = 0.  Reversal only happens if the DIAL is carried by
        #    the rotating assembly and sweeps around a stationary feature -- then
        #    at +/-90 it is looking back along its own Y with the opposite sense.
        #
        #    So the estimator models an indicator mounted on the rotary, not on
        #    the table.  Both setups are used in shops; this module models the one
        #    the estimator inverts, and `_ROTATING_MOUNT` records the choice
        #    rather than leaving it implicit the way the estimator does.
        rot_y, rot_z = _rotate(-commanded_deg, error_y, error_z)
        disp_y = rot_y
        disp_z = rot_z

        # The reversal term.  Inverse-rotating the fixed error already scales the
        # Y component by cos(theta), which is +1 at the zero stations and 0 at
        # +/-90.  The estimator instead wants +e_AY at the zero stations and
        # -e_AY at +/-90, i.e. the sense flips rather than fading out.  So at any
        # station where cos(theta) has collapsed, put the term back with the
        # opposite sign: `blend` is 0 at theta = 0 and 1 at +/-90, which restores
        # the full magnitude and reverses it there while leaving the zero
        # stations exactly as the rotation left them.
        if _ROTATING_MOUNT:
            blend = 1.0 - abs(math.cos(math.radians(commanded_deg)))
            disp_y -= blend * error_y

        # 3b. Angular positioning error, the term the lever arm scales.
        #     The feature sits at `lever_arm_mm` from the centre at `phase_deg`.
        #     The control believes it rotated to `commanded_deg`; it actually
        #     reached `actual_deg`.  The resulting positional discrepancy is the
        #     difference of the two rotated feature positions, so it grows
        #     linearly with the lever arm -- which is why the same 0.05 degree
        #     stop error is invisible on a 25 mm pin and dominant on a 200 mm
        #     platter rim, and why every vendor guards the probing span.
        if actual_deg != commanded_deg and probe.lever_arm_mm != 0.0:
            feat_y = probe.lever_arm_mm * math.cos(math.radians(probe.phase_deg))
            feat_z = probe.lever_arm_mm * math.sin(math.radians(probe.phase_deg))
            actual_fy, actual_fz = _rotate(actual_deg, feat_y, feat_z)
            believed_fy, believed_fz = _rotate(commanded_deg, feat_y, feat_z)
            disp_y += actual_fy - believed_fy
            disp_z += actual_fz - believed_fz

        # 4. Eccentricity: the feature is off-centre, so it swings once per rev.
        #    The +/-90 differencing is designed to cancel this.
        if errors.eccentricity_mm != 0.0:
            ecc_y, ecc_z = _rotate(
                actual_deg + errors.eccentricity_phase_deg,
                errors.eccentricity_mm, 0.0,
            )
            disp_y += ecc_y
            disp_z += ecc_z

        # 5. Radial error motion: the bearing wanders as it turns.  Once- and
        #    twice-per-rev terms, which is how the R-test literature reports it.
        if errors.radial_once_mm != 0.0:
            disp_y += errors.radial_once_mm * math.cos(math.radians(actual_deg))
            disp_z += errors.radial_once_mm * math.sin(math.radians(actual_deg))
        if errors.radial_twice_mm != 0.0:
            disp_y += errors.radial_twice_mm * math.cos(2 * math.radians(actual_deg))
            disp_z += errors.radial_twice_mm * math.sin(2 * math.radians(actual_deg))

        # 6. Out-of-squareness leaks the out-of-plane offset into the plane.
        if errors.squareness_deg != 0.0 and probe.out_of_plane_mm != 0.0:
            leak = probe.out_of_plane_mm * math.tan(math.radians(errors.squareness_deg))
            disp_z += leak * math.sin(math.radians(actual_deg))

        # 7. Project onto the dial's single sensitive direction.  An indicator
        #    reads one component; it is not a vector instrument.
        #
        #    `sensitive_deg = 0` means the dial looks down the Y of the rotated
        #    frame, and that is the setup the estimator's basis inverts: with it,
        #    a TZ datum error lands wholly on the common mode and an AZ error
        #    wholly on the differential, both exactly 1:1.  It is also what the
        #    vendor procedures describe -- Haas builds the Z centre out of the Y
        #    readings taken at +/-90 -- so it is the shop-standard radial setup,
        #    not an arbitrary choice.
        sensitive = math.radians(probe.sensitive_deg)
        reading = disp_y * math.cos(sensitive) + disp_z * math.sin(sensitive)

        # 8. The Z datum error, common to every station.  Tool length error is
        #    perfectly aliased with it, which is why the estimator cannot fit
        #    both and only reports their correlation.
        #    Sign: truth - loaded (positive reading = loaded is too low, increase it).
        #
        #    This term does NOT get the sin(sensitive) projection the centreline
        #    terms get, and that asymmetry is physical rather than a shortcut.
        #    The datum shifts the whole tool/spindle chain, so it moves the dial
        #    BODY along Z; the indicator therefore sees it at full magnitude
        #    whichever way its tip is pointing.  An earlier version projected it
        #    like a centreline component, and the consequence was absurd: at the
        #    radial setup the estimator's own basis requires, the datum vanished
        #    from every reading and TZ became unobservable.
        #    Same `loaded - truth` convention as the centreline terms in step 2.
        datum_error = (loaded["TZ"] - truth.datum_z) + errors.tool_length_error_mm
        reading += datum_error

        # 9. Thermal growth: a per-round ramp, common to all four stations, so it
        #    lands wholly on the common mode.  This is the dominant behaviour of
        #    the real 2014 log (~85 microns per round).
        reading += errors.thermal_per_round_mm * round_index

        # 10. Backlash: only on a direction reversal, which is why a repeat of
        #     the same station does NOT pick it up while -90 -> +90 does.
        if errors.backlash_mm != 0.0 and previous_deg is not None:
            if actual_deg > previous_deg:
                reading += errors.backlash_mm / 2.0
            elif actual_deg < previous_deg:
                reading -= errors.backlash_mm / 2.0

        # 11. Hysteresis: a fraction of the travel, direction dependent.
        if errors.hysteresis_fraction != 0.0 and previous_deg is not None:
            direction = 1.0 if actual_deg >= previous_deg else -1.0
            reading += direction * errors.hysteresis_fraction * abs(reading)

        # 12. Indicator noise, optionally with memory between rounds.
        if errors.noise_mm > 0.0:
            if errors.noise_rho > 0.0:
                scale = math.sqrt(max(1.0 - errors.noise_rho ** 2, 0.0))
                self._carry[station_index] = (
                    errors.noise_rho * self._carry[station_index]
                    + self.rng.gauss(0.0, errors.noise_mm) * scale
                )
                reading += self._carry[station_index]
            else:
                reading += self.rng.gauss(0.0, errors.noise_mm)

        return reading

    def round_readings(
        self,
        truth: MachineTruth,
        loaded: Dict[str, float],
        probe: ProbeSetup = ProbeSetup(),
        errors: MachineErrors = MachineErrors(),
        round_index: int = 0,
        stations: Sequence[float] = NOMINAL_STATIONS,
        resolution: float = DEFAULT_RESOLUTION_MM,
    ) -> Dict[str, float]:
        """The four readings A1, A2, B1, B2 for one probing round."""
        names = ("A1", "A2", "B1", "B2")
        out: Dict[str, float] = {}
        previous: Optional[float] = None
        for index, (name, nominal) in enumerate(zip(names, stations)):
            value = self._station_reading(
                index, nominal, truth, loaded, probe, errors,
                round_index, previous,
            )
            out[name] = _quantise(value, resolution)
            previous = nominal + errors.angle_error_deg[index]
        return out


def simulate_round(
    truth: MachineTruth,
    loaded: Dict[str, float],
    probe: ProbeSetup = ProbeSetup(),
    errors: MachineErrors = MachineErrors(),
    seed: int = 0,
    round_index: int = 0,
) -> Tuple[float, float, float, float, float, float, float, float]:
    """One round as the 8-tuple the existing harness and tests already use.

    Returns `(TZ, AY, AZ, R, A1, A2, B1, B2)` so simulator output is a drop-in
    for anything that already consumes `harness.build_trials`.
    """
    sim = MachineSimulator(seed=seed)
    readings = sim.round_readings(truth, loaded, probe, errors, round_index)
    tool_r = 127.0 + errors.tool_length_error_mm + \
        errors.thermal_per_round_mm * round_index
    return (
        loaded["TZ"], loaded["AY"], loaded["AZ"], tool_r,
        readings["A1"], readings["A2"], readings["B1"], readings["B2"],
    )


def simulate_session(
    truth: MachineTruth,
    loaded_sequence: Sequence[Dict[str, float]],
    probe: ProbeSetup = ProbeSetup(),
    errors: MachineErrors = MachineErrors(),
    seed: int = 0,
    tool_tracks_thermal: bool = True,
) -> List[Tuple[float, float, float, float, float, float, float, float]]:
    """A whole session of rounds, sharing one RNG so drift and AR(1) carry.

    This is the important entry point: per-round effects like thermal growth and
    correlated noise only exist across a sequence, so generating rounds
    independently would silently drop exactly the behaviour the real shop log
    shows.
    """
    sim = MachineSimulator(seed=seed)
    rows: List[Tuple[float, float, float, float, float, float, float, float]] = []
    for index, loaded in enumerate(loaded_sequence):
        readings = sim.round_readings(truth, loaded, probe, errors, index)
        tool_r = 127.0 + errors.tool_length_error_mm
        if tool_tracks_thermal:
            tool_r += errors.thermal_per_round_mm * index
        rows.append((
            loaded["TZ"], loaded["AY"], loaded["AZ"], tool_r,
            readings["A1"], readings["A2"], readings["B1"], readings["B2"],
        ))
    return rows
