"""
Least-squares best-fit of a circle (2D) and a sphere (3D), pure stdlib.

This is the vendor-endorsed method for finding a rotary-axis center of rotation:
probe the calibration-sphere center at MANY rotary angles, fit a circle to those
points, and the fitted center is the axis pivot / centerline. It averages out
random probing error, unlike the two-point difference-and-halve shortcut.

No numpy. The algebraic (Kasa) fit reduces to a small normal-equation system
solved by Gaussian elimination in `_solve`.

References (see ROTARY_CENTERLINE.md):
  - Coope 1993; Gander/Golub/Strebel 1996 (least-squares circle/ellipse)
  - Ahn/Rau/Warnecke 2001 (orthogonal-distance circle & sphere)
"""

from __future__ import annotations

import math
from typing import List, Sequence, Tuple


def _solve(A: List[List[float]], b: List[float]) -> List[float]:
    """Solve A x = b by Gaussian elimination with partial pivoting."""
    n = len(A)
    # augmented matrix
    M = [row[:] + [b[i]] for i, row in enumerate(A)]
    for col in range(n):
        # pivot
        piv = max(range(col, n), key=lambda r: abs(M[r][col]))
        if abs(M[piv][col]) < 1e-15:
            raise ValueError("singular system: points may be collinear/coplanar")
        M[col], M[piv] = M[piv], M[col]
        # eliminate
        for r in range(n):
            if r == col:
                continue
            f = M[r][col] / M[col][col]
            for c in range(col, n + 1):
                M[r][c] -= f * M[col][c]
    return [M[i][n] / M[i][i] for i in range(n)]


def fit_circle(points: Sequence[Tuple[float, float]]) -> Tuple[float, float, float, float]:
    """Algebraic (Kasa) least-squares circle fit.

    points: iterable of (u, v) in the rotation plane.
    returns: (center_u, center_v, radius, rms_residual)

    Model: (u-a)^2 + (v-b)^2 = r^2  ->  2*a*u + 2*b*v + c = u^2+v^2,
    with c = r^2 - a^2 - b^2. Linear in (a, b, c).
    """
    pts = [(float(u), float(v)) for u, v in points]
    n = len(pts)
    if n < 3:
        raise ValueError("need at least 3 points to fit a circle")

    # Standard Kasa reduction in CENTERED coordinates for numerical stability.
    ubar = sum(u for u, _ in pts) / n
    vbar = sum(v for _, v in pts) / n

    Suu = Suv = Svv = Suuu = Svvv = Suvv = Svuu = 0.0
    for u0, v0 in pts:
        u, v = u0 - ubar, v0 - vbar
        Suu += u * u
        Svv += v * v
        Suv += u * v
        Suuu += u * u * u
        Svvv += v * v * v
        Suvv += u * v * v
        Svuu += v * u * u

    # 2x2 normal equations for the center offset in centered coords.
    A = [[Suu, Suv],
         [Suv, Svv]]
    rhs = [0.5 * (Suuu + Suvv),
           0.5 * (Svvv + Svuu)]
    uc, vc = _solve(A, rhs)
    a = uc + ubar
    b = vc + vbar
    r = math.sqrt(max(uc * uc + vc * vc + (Suu + Svv) / n, 0.0))

    # rms orthogonal residual
    ss = 0.0
    for u, v in pts:
        d = math.hypot(u - a, v - b) - r
        ss += d * d
    rms = math.sqrt(ss / n)
    return a, b, r, rms


def fit_sphere(points: Sequence[Tuple[float, float, float]]
               ) -> Tuple[float, float, float, float, float]:
    """Algebraic least-squares sphere fit.

    points: iterable of (x, y, z).
    returns: (center_x, center_y, center_z, radius, rms_residual)

    Model: x^2+y^2+z^2 = 2*a*x + 2*b*y + 2*c*z + d, linear in (a,b,c,d),
    with d = r^2 - a^2 - b^2 - c^2.
    """
    pts = [(float(x), float(y), float(z)) for x, y, z in points]
    n = len(pts)
    if n < 4:
        raise ValueError("need at least 4 points to fit a sphere")

    # Build normal equations for [2a, 2b, 2c, d] against f = x^2+y^2+z^2.
    # Design row g = [x, y, z, 1]; solve (G^T G) p = G^T f.
    GtG = [[0.0] * 4 for _ in range(4)]
    Gtf = [0.0] * 4
    for x, y, z in pts:
        g = [x, y, z, 1.0]
        f = x * x + y * y + z * z
        for i in range(4):
            Gtf[i] += g[i] * f
            for j in range(4):
                GtG[i][j] += g[i] * g[j]
    p = _solve(GtG, Gtf)          # p = [2a, 2b, 2c, d]
    a, b, c = p[0] / 2.0, p[1] / 2.0, p[2] / 2.0
    d = p[3]
    r = math.sqrt(max(d + a * a + b * b + c * c, 0.0))

    ss = 0.0
    for x, y, z in pts:
        dist = math.sqrt((x - a) ** 2 + (y - b) ** 2 + (z - c) ** 2) - r
        ss += dist * dist
    rms = math.sqrt(ss / n)
    return a, b, c, r, rms


def rotary_center_from_angles(
    samples: Sequence[Tuple[float, float, float]],
    plane: str,
) -> Tuple[float, float, float]:
    """Fit a rotary-axis center from sphere-center positions at several angles.

    samples: list of measured sphere centers (X, Y, Z) at different rotary angles.
    plane:   'XZ' for a B/tilt axis (rotation plane X-Z),
             'XY' for a C/rotary axis (rotation plane X-Y).
    returns: (center_along_1, center_along_2, rms) in that plane's two axes.

      plane 'XZ' -> (center_X, center_Z, rms)
      plane 'XY' -> (center_X, center_Y, rms)

    This is the many-angle least-squares equivalent of difference-and-halve.
    """
    if plane == "XZ":
        proj = [(x, z) for (x, _y, z) in samples]
    elif plane == "XY":
        proj = [(x, y) for (x, y, _z) in samples]
    else:
        raise ValueError("plane must be 'XZ' (B axis) or 'XY' (C axis)")
    a, b, _r, rms = fit_circle(proj)
    return a, b, rms


if __name__ == "__main__":
    # Self-check: recover a known center from synthetic noise-free points.
    import math as _m
    cx, cy, cz, R = 50.0165, 0.0, 241.30492, 30.0
    # B/tilt axis: sphere center sweeps a circle in the X-Z plane.
    samples = []
    for deg in range(-90, 91, 15):
        t = _m.radians(deg)
        x = cx + R * _m.cos(t)
        z = cz + R * _m.sin(t)
        samples.append((x, 0.0, z))
    gx, gz, rms = rotary_center_from_angles(samples, "XZ")
    print("=== LS circle fit — recover known B-axis center (X-Z plane) ===")
    print(f"  center_X: got={gx:.6f}  expected={cx:.6f}  d={gx-cx:+.2e}")
    print(f"  center_Z: got={gz:.6f}  expected={cz:.6f}  d={gz-cz:+.2e}")
    print(f"  rms residual = {rms:.2e} mm (should be ~0 for noise-free)")

    # Sphere fit self-check.
    sx, sy, sz, sr = 574.359, 328.757, -120.185, 12.7
    spts = []
    for i, (u, v) in enumerate([(0, 0), (1, 0), (0, 1), (-1, 0), (0, -1), (1, 1)]):
        # points on the sphere surface
        theta = _m.radians(30 * i)
        phi = _m.radians(20 * i)
        spts.append((
            sx + sr * _m.sin(phi) * _m.cos(theta),
            sy + sr * _m.sin(phi) * _m.sin(theta),
            sz + sr * _m.cos(phi),
        ))
    ax, ay, az, ar, srms = fit_sphere(spts)
    print("\n=== LS sphere fit — recover known sphere center ===")
    print(f"  center: got=({ax:.4f},{ay:.4f},{az:.4f})  expected=({sx},{sy},{sz})")
    print(f"  radius: got={ar:.5f}  expected={sr}  rms={srms:.2e}")
