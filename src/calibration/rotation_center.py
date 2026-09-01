"""
Centre of rotation from probed poses: the independent, absolute cross-check.

WHY THIS MODULE EXISTS
----------------------
Everything else in this package estimates TZ/AY/AZ from indicator *deflections*
taken while master data is already loaded.  That is a null measurement: it reads
how far a compensated machine still is from aligned.  It has real redundancy and
it reports honest error bars, but it has no absolute anchor, and one consequence
is recorded in `docs/research/hurco-shop-practice.md` -- the station-order and
sign convention has never been verified against a vendor document, because no
published standard fixes one for dial-indicator rotary centerline work.

This module measures the same geometry the opposite way: from absolute machine
coordinates of the SAME physical point captured at two or more tilt positions.
It never touches loaded master data, so it can settle the sign question that the
deflection method structurally cannot.

It is the procedure every control vendor ships in some form -- BobCAD-CAM's
"finding the center of rotation for a tilt rotary unit", Fanuc parameters
19700-19702, Heidenhain Cycle 451 (KinematicsOpt), Siemens CYCLE996 swivel data,
Haas MRZP settings 255-257, Renishaw AxiSet's pivot point.

THE TWO-POSE CONSTRUCTION IS EXACT, NOT AN APPROXIMATION
--------------------------------------------------------
BobCAD's paper construction is: plot the point at each pose, attach a unit
reference line to each, join the corresponding endpoints, and intersect the two
perpendicular bisectors.  That returns the centre exactly, and here is why.

Let the tilt rotate by theta about an unknown centre C, so P2 = C + R(theta)(P1 - C).
Attach a body-fixed unit vector u to the point; because the body is rigid, the
same rotation carries it, so u2 = R(theta) u1 and Q_i = P_i + u_i.  Then

    |P1 - C| = |P2 - C|        the point is on a circle about C
    |Q1 - C| = |Q2 - C|        so is the reference endpoint, on a larger circle

Both pairs are therefore chords of circles centred on C, and the perpendicular
bisector of any chord passes through its circle's centre.  Two such bisectors
meet at C.  The construction fails only when the bisectors are parallel, which
happens only at theta = 0 or 180 degrees -- the pure-translation case, where the
pole is at infinity and det(I - R) = 2(1 - cos theta) goes to zero.

Closed form, with M the midpoint of P1P2, d = P2 - P1, and J a +90 degree
rotation (x, z) -> (-z, x):

    C = M + (1/2) cot(theta/2) * J d
    r = |d| / (2 sin(theta/2))

At theta = 90 degrees, cot(45) = 1 exactly, which is the vendor's picture: half
the chord, turned a quarter turn.  Verified against a random centre at
theta = 30, 90 and 150 degrees to 1e-14 mm in `tests/unit/test_rotation_center.py`.

WHY 90 DEGREES, AND WHAT IT COSTS TO USE LESS
---------------------------------------------
The Jacobian d C / d P is (1/2) I +/- (1/2) cot(theta/2) J, a pure similarity of
scale 1 / (2 sin(theta/2)).  With independent coordinate noise sigma on each
measured value, the centre inherits

    sigma_C = sigma / (sqrt(2) * sin(theta/2))

    theta     amplification
    180 deg   0.71 x
     90 deg   1.00 x
     45 deg   1.85 x
     30 deg   2.70 x
     10 deg   8.11 x

So 90 degrees is not a mathematical optimum -- error falls monotonically all the
way to 180 degrees.  It is a *range limit*: a tilt axis rarely reaches further.
Below about 30 degrees the measurement stops being worth taking, which is exactly
why Heidenhain forbids probing at 0/360 degrees and Siemens' TVL parameter
rejects a triangle whose smallest inside angle is under 20 degrees.  This module
reports the amplification instead of hiding it, so a short span refuses rather
than quietly returning a number with eight times the noise.

ASSUMING 90 WHEN IT IS NOT 90
-----------------------------
The angle enters through cot(theta/2), so a small angle error e biases the centre
by roughly

    |dC/dtheta| = r / (2 sin(theta/2))     ~= |d| / 2  at theta = 90 deg

which is about 1.2 um per 0.001 degree at r = 100 mm, or 87 um for a 0.1 degree
error on a 100 mm chord.  That is large enough to matter, and it is the reason
`solve_two_pose` takes theta explicitly and `recover_angle_from_references`
exists: BobCAD's unit reference lines actually *recover* theta from the data
rather than assuming it, and doing the same here removes the dominant bias term.

WHAT MORE POSES BUY, AND WHAT THEY DO NOT
-----------------------------------------
Four numbers determining two unknowns leaves zero degrees of freedom: a fouled
touch cannot be detected, only believed.  Three or more poses give a residual --
Renishaw calls it form error, Heidenhain reads it as log dispersion -- so a bad
touch becomes findable.  That is the real reason to take more poses.

It is tempting to also claim more poses are always more accurate.  Measured here,
that is FALSE on a short arc, and the difference matters enough to record.  With
6 poses at 10 um coordinate noise on a 100 mm radius:

    arc span    two-pose (theta known)    6-pose circle fit
     90 deg           12.2 um                  30.8 um
    180 deg           12.2 um                  10.2 um
    270 deg           12.2 um                   7.2 um

The circle fit is worse below about 180 degrees because it spends its information
estimating the RADIUS as a third unknown, while the two-pose construction is
handed the angle and solves for two.  On the roughly 90 degree arc a tilt axis
actually reaches, a known-angle two-pose measurement is the more accurate of the
two, and the circle fit earns its place by being checkable, not by being tighter.
So: use `solve_two_pose` when the span is known and trustworthy, and
`fit_circle_center` when you need the residual to catch a bad touch or when the
axis can swing well past 180 degrees.

`fit_circle_center` does the algebraic (Kasa) fit, which reduces to a 3x3 normal
equation solvable with the standard library alone, then refines geometrically so
the answer is the maximum-likelihood one rather than carrying the
bias-toward-small-circles the algebraic fit is known for.

Stdlib only, deliberately: this package has no numeric dependency and is not
acquiring one for a 3x3 solve.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, asdict
from typing import Any, Dict, List, Optional, Sequence, Tuple

from src.calibration.models import ValidationError

__all__ = [
    "Pose",
    "CenterResult",
    "MIN_SPAN_DEG",
    "GOOD_SPAN_DEG",
    "solve_two_pose",
    "recover_angle_from_references",
    "fit_circle_center",
    "noise_amplification",
    "angle_bias_per_degree",
]


#: Below this span the two-pose construction amplifies coordinate noise by more
#: than 2.7x and the answer stops being worth keying in.  Chosen to match the
#: guards the controls already ship: Siemens CYCLE996 rejects a measuring
#: triangle whose smallest inside angle is under 20 degrees, and Heidenhain
#: Cycle 451 refuses points at 0/360 degrees for the same reason.
MIN_SPAN_DEG = 20.0

#: At or above this span the amplification is under 1.4x and the measurement is
#: as good as the vendor procedure intends.  Purely advisory.
GOOD_SPAN_DEG = 60.0

#: Coordinates further from the origin than this are a keying error, not a
#: machine position.  Matches models._COORD_LIMIT.
_COORD_LIMIT = 10_000.0

#: Below this the two poses are the same point and carry no information.
_MIN_CHORD_MM = 1e-9

#: A form error under this is at or below what a careful touch achieves, so no
#: amount of leave-one-out ratio should call it a fouled touch.  10 um is the
#: `metrics.Thresholds.centerline_max` convergence target -- the same figure the
#: rest of this package already treats as "good enough to key in".
_FOULED_TOUCH_FLOOR_MM = 0.010


@dataclass(frozen=True)
class Pose:
    """One probed position of one physical point, in absolute machine mm.

    `x` and `z` are what the DRO read when the point was touched.  `angle_deg`
    is the tilt-axis position that pose was taken at; it is optional because the
    two-pose solver can be handed an explicit span instead, but supplying it is
    strictly better -- it lets the span be measured rather than assumed, which
    removes the dominant bias term (see module docstring).
    """

    x: float
    z: float
    angle_deg: Optional[float] = None
    label: str = ""

    def __post_init__(self) -> None:
        for name in ("x", "z"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValidationError(
                    f"pose {name} must be a number",
                    {f"pose.{name}": "expected a number"},
                )
            if not math.isfinite(float(value)):
                raise ValidationError(
                    f"pose {name} must be finite",
                    {f"pose.{name}": "not a finite number"},
                )
            if abs(float(value)) > _COORD_LIMIT:
                raise ValidationError(
                    f"pose {name} outside +/-{_COORD_LIMIT:.0f} mm",
                    {f"pose.{name}": f"outside +/-{_COORD_LIMIT:.0f} mm"},
                )
        if self.angle_deg is not None:
            if isinstance(self.angle_deg, bool) or not isinstance(
                    self.angle_deg, (int, float)):
                raise ValidationError(
                    "pose angle must be a number",
                    {"pose.angle_deg": "expected a number"},
                )
            if not math.isfinite(float(self.angle_deg)):
                raise ValidationError(
                    "pose angle must be finite",
                    {"pose.angle_deg": "not a finite number"},
                )

    def as_tuple(self) -> Tuple[float, float]:
        return (float(self.x), float(self.z))


@dataclass(frozen=True)
class CenterResult:
    """A located centre of rotation, with the uncertainty it actually earned.

    `x`/`z` are absolute machine mm when absolute poses went in.  `x_relative`
    and `z_relative` are the same point expressed against the first pose, which
    is the form the vendor procedures ask for ("Center Point Values relative to
    1st point").

    `sigma_x`/`sigma_z` are None unless a per-coordinate noise figure was
    supplied -- this module will not invent an uncertainty it was not given.
    `residual_mm` is None for the two-pose case *by construction*: two poses fix
    two unknowns exactly, so there is nothing left over to check.  That absence
    is the honest signal that a two-pose result cannot be validated internally.
    """

    x: float
    z: float
    x_relative: float
    z_relative: float
    radius_mm: float
    span_deg: float
    method: str
    poses_used: int
    amplification: float
    sigma_x: Optional[float] = None
    sigma_z: Optional[float] = None
    residual_mm: Optional[float] = None
    max_deviation_mm: Optional[float] = None
    span_ok: bool = True
    notes: Tuple[str, ...] = ()

    def to_dict(self) -> Dict[str, Any]:
        payload = asdict(self)
        payload["notes"] = list(self.notes)
        return payload


def noise_amplification(span_deg: float) -> float:
    """How much a coordinate noise sigma is multiplied on its way to the centre.

    `1 / (sqrt(2) * sin(theta/2))`, from the Jacobian in the module docstring.
    Returns `inf` for a zero span rather than raising, so a caller can report
    "unusable" instead of crashing.
    """
    half = math.radians(float(span_deg)) / 2.0
    s = math.sin(half)
    if abs(s) < 1e-12:
        return float("inf")
    return 1.0 / (math.sqrt(2.0) * abs(s))


def angle_bias_per_degree(chord_mm: float, span_deg: float) -> float:
    """Centre error in mm caused by a one-degree error in the assumed span.

    `|dC/dtheta| = |d| / (4 sin^2(theta/2))`, converted to per-degree.  This is
    the term that makes assuming 90 degrees expensive: at a 100 mm chord it is
    roughly 87 um per 0.1 degree.
    """
    half = math.radians(float(span_deg)) / 2.0
    s = math.sin(half)
    if abs(s) < 1e-12:
        return float("inf")
    per_radian = abs(float(chord_mm)) / (4.0 * s * s)
    return per_radian * math.radians(1.0)


def _rotate90(dx: float, dz: float) -> Tuple[float, float]:
    """+90 degree rotation in the XZ plane: (x, z) -> (-z, x).

    Fixing this convention here, once, is what makes the sign of the result
    reproducible.  A caller who gets a mirrored centre has a span whose sign is
    opposite to their machine's positive tilt direction -- see `solve_two_pose`.
    """
    return (-dz, dx)


def solve_two_pose(
    first: Pose,
    second: Pose,
    span_deg: Optional[float] = None,
    sigma_mm: Optional[float] = None,
) -> CenterResult:
    """Locate the centre from two poses of one point.

    This is the vendor construction in closed form:

        C = midpoint + (1/2) cot(theta/2) * J (P2 - P1)

    `span_deg` may be omitted when both poses carry `angle_deg`, in which case
    the span is *measured* as `second.angle_deg - first.angle_deg`.  Prefer that:
    an assumed 90 that is really 90.1 puts about 87 um of bias into a 100 mm
    chord, which dwarfs the coordinate noise the procedure is trying to average.

    Sign convention: a POSITIVE span means the tilt rotated in the direction that
    carries +X toward +Z (counter-clockwise in the XZ plane as drawn, using
    J: (x, z) -> (-z, x)).  If a machine's positive tilt goes the other way, pass
    a negative span; the result mirrors about the chord, which is exactly the
    "same numbers, wrong side" failure this convention exists to make explicit.

    `sigma_mm`, if given, is the standard uncertainty of ONE measured coordinate.
    Because the Jacobian is a similarity, it propagates isotropically:
    `sigma_C = sigma * amplification`, identical in x and z.
    """
    if span_deg is None:
        if first.angle_deg is None or second.angle_deg is None:
            raise ValidationError(
                "span_deg is required unless both poses carry angle_deg",
                {"span_deg": "missing, and the poses do not state their angles"},
            )
        span_deg = float(second.angle_deg) - float(first.angle_deg)

    span = float(span_deg)
    if not math.isfinite(span):
        raise ValidationError(
            "span must be finite",
            {"span_deg": "not a finite number"},
        )

    # Fold into (-180, 180]: a 350 degree tilt is a -10 degree one, and the
    # construction only ever sees the displacement, not the path taken.
    folded = math.fmod(span, 360.0)
    if folded > 180.0:
        folded -= 360.0
    elif folded <= -180.0:
        folded += 360.0

    half = math.radians(folded) / 2.0
    if abs(math.sin(half)) < 1e-12:
        # Only a span of 0 (or a multiple of 360) is degenerate: sin(theta/2) = 0
        # makes det(I - R) vanish, the bisectors are parallel and the pole is at
        # infinity -- the pure-translation case.  A span of 180 degrees is NOT
        # degenerate, which is easy to get wrong: there cot(theta/2) = cot(90) = 0,
        # so C lands exactly on the midpoint of the chord.  That is the
        # best-conditioned span there is, not the worst.
        raise ValidationError(
            "a span of 0 degrees has no unique centre: the poses differ by a pure "
            "translation, the perpendicular bisectors are parallel, and the pole "
            "lies at infinity",
            {"span_deg": f"degenerate span {folded:.6g} deg"},
        )

    x1, z1 = first.as_tuple()
    x2, z2 = second.as_tuple()
    dx, dz = x2 - x1, z2 - z1
    chord = math.hypot(dx, dz)
    if chord < _MIN_CHORD_MM:
        raise ValidationError(
            "both poses are the same point, so it lies on the axis and carries "
            "no information about where the axis is",
            {"poses": "zero chord between pose 1 and pose 2"},
        )

    k = 0.5 / math.tan(half)          # (1/2) cot(theta/2)
    jx, jz = _rotate90(dx, dz)
    cx = (x1 + x2) / 2.0 + k * jx
    cz = (z1 + z2) / 2.0 + k * jz
    radius = chord / (2.0 * abs(math.sin(half)))

    amp = noise_amplification(folded)
    span_abs = abs(folded)
    notes: List[str] = []
    span_ok = span_abs >= MIN_SPAN_DEG
    if not span_ok:
        notes.append(
            f"span {span_abs:.3g} deg is under {MIN_SPAN_DEG:.0f} deg, which "
            f"multiplies coordinate noise by {amp:.1f}x -- take the second pose "
            f"further round before trusting this"
        )
    elif span_abs < GOOD_SPAN_DEG:
        notes.append(
            f"span {span_abs:.3g} deg multiplies coordinate noise by {amp:.2f}x; "
            f"{GOOD_SPAN_DEG:.0f} deg or more keeps it under 1.4x"
        )
    notes.append(
        f"two poses fix two unknowns exactly, so there is no residual to check: "
        f"a fouled touch cannot be detected. Three or more poses give a form "
        f"error and average as sqrt(M/2)"
    )
    bias = angle_bias_per_degree(chord, folded)
    notes.append(
        f"a 0.1 deg error in the {span_abs:.3g} deg span moves this centre by "
        f"{abs(bias) * 0.1 * 1000.0:.1f} um"
    )

    sigma = None
    if sigma_mm is not None:
        sigma_value = float(sigma_mm)
        if not math.isfinite(sigma_value) or sigma_value < 0:
            raise ValidationError(
                "sigma_mm must be a finite, non-negative number",
                {"sigma_mm": "expected a finite value >= 0"},
            )
        sigma = sigma_value * amp

    return CenterResult(
        x=cx,
        z=cz,
        x_relative=cx - x1,
        z_relative=cz - z1,
        radius_mm=radius,
        span_deg=folded,
        method="two_pose_perpendicular_bisector",
        poses_used=2,
        amplification=amp,
        sigma_x=sigma,
        sigma_z=sigma,
        residual_mm=None,
        max_deviation_mm=None,
        span_ok=span_ok,
        notes=tuple(notes),
    )


def recover_angle_from_references(
    first_dx: float,
    first_dz: float,
    second_dx: float,
    second_dz: float,
) -> float:
    """Measure the tilt span from two body-fixed reference directions.

    This is what BobCAD's 1.000 inch reference lines are actually for.  They are
    not a second measured point -- they are a way to read the rotation angle off
    the data, because a body-fixed direction rotates with the body:

        u2 = R(theta) u1   =>   theta = atan2(u1 x u2, u1 . u2)

    Assumes rigid motion (no scale change) and that the two directions are the
    same body feature in both poses.  Returns degrees in (-180, 180].
    """
    n1 = math.hypot(float(first_dx), float(first_dz))
    n2 = math.hypot(float(second_dx), float(second_dz))
    if n1 < _MIN_CHORD_MM or n2 < _MIN_CHORD_MM:
        raise ValidationError(
            "a reference direction of zero length states no direction",
            {"reference": "zero-length reference vector"},
        )
    cross = float(first_dx) * float(second_dz) - float(first_dz) * float(second_dx)
    dot = float(first_dx) * float(second_dx) + float(first_dz) * float(second_dz)
    return math.degrees(math.atan2(cross, dot))


def _solve3(
    matrix: List[List[float]],
    rhs: List[float],
) -> Optional[List[float]]:
    """Gaussian elimination with partial pivoting on a 3x3 system.

    Returns None when the system is singular, which for the Kasa fit means the
    poses are collinear -- no circle passes through them.
    """
    n = 3
    a = [row[:] + [rhs[i]] for i, row in enumerate(matrix)]
    for col in range(n):
        pivot_row = max(range(col, n), key=lambda r: abs(a[r][col]))
        if abs(a[pivot_row][col]) < 1e-14:
            return None
        a[col], a[pivot_row] = a[pivot_row], a[col]
        pivot = a[col][col]
        for r in range(col + 1, n):
            factor = a[r][col] / pivot
            if factor == 0.0:
                continue
            for c in range(col, n + 1):
                a[r][c] -= factor * a[col][c]
    out = [0.0] * n
    for r in range(n - 1, -1, -1):
        acc = a[r][n]
        for c in range(r + 1, n):
            acc -= a[r][c] * out[c]
        out[r] = acc / a[r][r]
    return out


def fit_circle_center(
    poses: Sequence[Pose],
    sigma_mm: Optional[float] = None,
    refine: bool = True,
) -> CenterResult:
    """Locate the centre from three or more poses, with a residual to check it.

    Two stages, which is the standard recommendation:

    1. **Algebraic (Kasa) fit.**  Substituting `k = r^2 - cx^2 - cz^2` turns the
       circle condition into a linear system, because

           x^2 + z^2 = 2 cx x + 2 cz z + k

       so the normal equations are the ordinary least-squares ones for the design
       `[2x, 2z, 1]` against `x^2 + z^2` -- a 3x3 solve.  Fast and needs no
       starting guess, but it is known to be biased toward smaller circles on
       short arcs, which is exactly the regime a tilt axis works in.

    2. **Geometric refinement (Gauss-Newton).**  Minimises the physically
       meaningful `sum (|P_i - C| - r)^2`, whose solution is the maximum
       likelihood estimate under Gaussian coordinate noise.  Seeded from stage 1,
       it converges in a handful of iterations.

    The residual this produces is the whole point: it is Renishaw's "form error",
    the thing a two-pose construction cannot give you.  `max_deviation_mm` names
    the worst single touch, so a fouled one can be found and re-taken.
    """
    pts = [p.as_tuple() for p in poses]
    if len(pts) < 3:
        raise ValidationError(
            "a circle fit needs at least three poses; use solve_two_pose for two",
            {"poses": f"at least 3 required, got {len(pts)}"},
        )

    n = float(len(pts))
    sx = sum(p[0] for p in pts)
    sz = sum(p[1] for p in pts)
    sxx = sum(p[0] * p[0] for p in pts)
    szz = sum(p[1] * p[1] for p in pts)
    sxz = sum(p[0] * p[1] for p in pts)
    sxxx = sum(p[0] ** 3 for p in pts)
    szzz = sum(p[1] ** 3 for p in pts)
    sxzz = sum(p[0] * p[1] * p[1] for p in pts)
    szxx = sum(p[1] * p[0] * p[0] for p in pts)

    # Normal equations for the design [2x, 2z, 1] against (x^2 + z^2).
    matrix = [
        [4.0 * sxx, 4.0 * sxz, 2.0 * sx],
        [4.0 * sxz, 4.0 * szz, 2.0 * sz],
        [2.0 * sx, 2.0 * sz, n],
    ]
    rhs = [
        2.0 * (sxxx + sxzz),
        2.0 * (szzz + szxx),
        sxx + szz,
    ]
    solution = _solve3(matrix, rhs)
    if solution is None:
        raise ValidationError(
            "the poses are collinear, so no circle passes through them and the "
            "centre is undefined",
            {"poses": "collinear or coincident"},
        )
    cx, cz, k = solution
    inner = k + cx * cx + cz * cz
    radius = math.sqrt(inner) if inner > 0 else 0.0
    method = "kasa_algebraic"

    if refine and radius > 0:
        for _ in range(50):
            gx = gz = 0.0
            hxx = hxz = hzz = 0.0
            distances = []
            for px, pz in pts:
                ddx, ddz = px - cx, pz - cz
                dist = math.hypot(ddx, ddz)
                distances.append(dist)
                if dist < 1e-12:
                    continue
                ux, uz = ddx / dist, ddz / dist
                resid = dist - radius
                gx += -resid * ux
                gz += -resid * uz
                hxx += ux * ux
                hxz += ux * uz
                hzz += uz * uz
            radius = sum(distances) / len(distances)
            det = hxx * hzz - hxz * hxz
            if abs(det) < 1e-14:
                break
            step_x = (hzz * gx - hxz * gz) / det
            step_z = (hxx * gz - hxz * gx) / det
            cx -= step_x
            cz -= step_z
            if math.hypot(step_x, step_z) < 1e-12:
                break
        method = "geometric_least_squares"

    deviations = [abs(math.hypot(px - cx, pz - cz) - radius) for px, pz in pts]
    residual = math.sqrt(sum(d * d for d in deviations) / len(deviations))
    worst = max(deviations)

    angles = [p.angle_deg for p in poses if p.angle_deg is not None]
    if len(angles) >= 2:
        span = max(angles) - min(angles)
    else:
        # No stated angles: infer the arc actually covered from the geometry.
        bearings = [math.atan2(pz - cz, px - cx) for px, pz in pts]
        bearings.sort()
        gaps = [bearings[i + 1] - bearings[i] for i in range(len(bearings) - 1)]
        gaps.append(bearings[0] + 2.0 * math.pi - bearings[-1])
        span = math.degrees(2.0 * math.pi - max(gaps))

    amp = noise_amplification(span) / math.sqrt(len(pts) / 2.0)
    span_abs = abs(span)
    notes: List[str] = [
        f"{len(pts)} poses leave {len(pts) - 2} degree(s) of freedom, so the "
        f"{residual * 1000.0:.2f} um form error below is a real check on the "
        f"touches, not a fitted artefact"
    ]
    # Finding a fouled touch needs a leave-one-out REFIT, not a ratio test on the
    # deviations.  Least squares absorbs an outlier by moving the circle toward
    # it, which smears the error across every point: one 50 um bad touch in five
    # produced deviations of 4.5 / 17.1 / 25.3 / 17.1 / 4.5 um, so the worst point
    # was only 2.0x the RMS of the others and any threshold test stayed silent on
    # exactly the case it was written for.  That is textbook masking, and the
    # standard answer is to drop each point, refit the rest, and watch whether the
    # form error collapses.  If leaving one touch out makes the remaining ones
    # agree several times better, that touch is the problem.
    loo_worst_index: Optional[int] = None
    loo_ratio = 1.0
    if len(pts) >= 4 and residual > 0:
        for drop in range(len(pts)):
            kept = [poses[i] for i in range(len(pts)) if i != drop]
            try:
                trial = fit_circle_center(kept, refine=refine)
            except ValidationError:
                continue
            if trial.residual_mm is None:
                continue
            ratio = residual / trial.residual_mm if trial.residual_mm > 1e-12 \
                else float("inf")
            if ratio > loo_ratio:
                loo_ratio = ratio
                loo_worst_index = drop
    # A ratio alone is not enough, and the false-positive test proved it: dropping
    # one of five poses leaves three, which a circle fits EXACTLY, so the form
    # error collapses toward zero and the ratio blows up on clean data (measured
    # 4.6x on 2 um noise).  The ratio only means something if the form error it
    # started from is itself larger than the touch-to-touch scatter the operator
    # can actually achieve.  So require both: a big relative drop AND an absolute
    # form error worth worrying about.
    if (loo_worst_index is not None
            and loo_ratio >= 3.0
            and residual >= _FOULED_TOUCH_FLOOR_MM):
        label = poses[loo_worst_index].label or f"pose {loo_worst_index + 1}"
        notes.append(
            f"leaving {label} out drops the form error {loo_ratio:.1f}x, from "
            f"{residual * 1000.0:.2f} um to {residual * 1000.0 / loo_ratio:.2f} um "
            f"-- re-take that touch before keying anything in"
        )
    span_ok = span_abs >= MIN_SPAN_DEG
    if not span_ok:
        notes.append(
            f"arc span {span_abs:.3g} deg is under {MIN_SPAN_DEG:.0f} deg; the "
            f"centre is poorly conditioned however many points are on it"
        )

    sigma = None
    if sigma_mm is not None:
        sigma_value = float(sigma_mm)
        if not math.isfinite(sigma_value) or sigma_value < 0:
            raise ValidationError(
                "sigma_mm must be a finite, non-negative number",
                {"sigma_mm": "expected a finite value >= 0"},
            )
        sigma = sigma_value * amp

    first_x, first_z = pts[0]
    return CenterResult(
        x=cx,
        z=cz,
        x_relative=cx - first_x,
        z_relative=cz - first_z,
        radius_mm=radius,
        span_deg=span,
        method=method,
        poses_used=len(pts),
        amplification=amp,
        sigma_x=sigma,
        sigma_z=sigma,
        residual_mm=residual,
        max_deviation_mm=worst,
        span_ok=span_ok,
        notes=tuple(notes),
    )
