"""
Test suite for the rotary-centerline toolkit. Pure stdlib unittest, no deps.

Run:  .venv/bin/python -m unittest -v test_centerline
"""

import copy
import math
import unittest

from src.core.centerline import VMXFieldCalc, BCCenterlineCalc
from src.core.fit import fit_circle, fit_sphere, rotary_center_from_angles


TOL = 1e-6   # 1 nanometre in mm — tighter than any real measurement


class TestVMXFieldCalc(unittest.TestCase):
    """Reproduce the spreadsheet's cached worked example exactly."""

    def setUp(self):
        self.c = VMXFieldCalc()

    def test_b_centerline_x(self):
        self.assertAlmostEqual(self.c.b_centerline_x, 50.0165, places=6)

    def test_b_centerline_z(self):
        self.assertAlmostEqual(self.c.b_centerline_z, 241.30492, places=6)

    def test_intermediates(self):
        self.assertAlmostEqual(self.c.E5, 174.71308, places=6)
        self.assertAlmostEqual(self.c.B14, -634.67, places=6)
        self.assertAlmostEqual(self.c.B18, -734.703, places=6)


class TestBCCenterlineCalc(unittest.TestCase):
    """Reproduce the full BC calculator's cached worked example exactly."""

    def setUp(self):
        self.m = BCCenterlineCalc()

    def test_outputs(self):
        self.assertAlmostEqual(self.m.b_centerline_x, 49.908, places=6)
        self.assertAlmostEqual(self.m.b_centerline_z, 241.995, places=6)
        self.assertAlmostEqual(self.m.c_centerline_x, 728.431, places=6)
        self.assertAlmostEqual(self.m.c_centerline_y, 305.9635, places=6)

    def test_intermediates(self):
        self.assertAlmostEqual(self.m.part_kinematics_z, -499.362, places=6)
        self.assertAlmostEqual(self.m.sphere_centre_z, -282.54, places=6)
        self.assertAlmostEqual(self.m.height_on_sphere, 6.072, places=6)

    def test_tool_length_cancels_in_bz(self):
        """B centerline Z must not depend on indicator tool length C192."""
        m2 = copy.copy(self.m)
        m2.ind_tool_len = self.m.ind_tool_len + 5.0
        self.assertAlmostEqual(m2.b_centerline_z, self.m.b_centerline_z, places=9)


class TestSensitivityGains(unittest.TestCase):
    """Closed-form linear gains must equal the actual recomputed deltas."""

    def test_gains_match_recompute(self):
        base = VMXFieldCalc()
        gains = VMXFieldCalc.gains()
        for output, gmap in gains.items():
            for input_name, gain in gmap.items():
                delta = 1e-4  # 100 nm
                pert = copy.copy(base)
                setattr(pert, input_name, getattr(base, input_name) + delta)
                actual = pert.results()[output] - base.results()[output]
                predicted = gain * delta
                self.assertAlmostEqual(
                    actual, predicted, places=12,
                    msg=f"{output} d/d {input_name}: gain {gain} != recompute")

    def test_exact_correction(self):
        """Solving gain*move = -error lands the output on target exactly."""
        base = VMXFieldCalc()
        target = 50.0000
        err = base.b_centerline_x - target
        gain = VMXFieldCalc.gains()["B_centerline_X"]["z_at_bpos90_to_gauge"]
        move = -err / gain
        fixed = copy.copy(base)
        fixed.z_at_bpos90_to_gauge = base.z_at_bpos90_to_gauge + move
        self.assertAlmostEqual(fixed.b_centerline_x, target, places=9)


class TestCircleFit(unittest.TestCase):

    def test_recovers_known_center(self):
        cx, cz, R = 50.0165, 241.30492, 30.0
        pts = []
        for deg in range(-90, 91, 15):
            t = math.radians(deg)
            pts.append((cx + R * math.cos(t), cz + R * math.sin(t)))
        a, b, r, rms = fit_circle(pts)
        self.assertAlmostEqual(a, cx, places=6)
        self.assertAlmostEqual(b, cz, places=6)
        self.assertAlmostEqual(r, R, places=6)
        self.assertLess(rms, 1e-9)

    def test_too_few_points(self):
        with self.assertRaises(ValueError):
            fit_circle([(0, 0), (1, 1)])


class TestSphereFit(unittest.TestCase):

    def test_recovers_known_sphere(self):
        sx, sy, sz, sr = 574.359, 328.757, -120.185, 12.7
        pts = []
        for i in range(8):
            theta = math.radians(30 * i)
            phi = math.radians(20 * i + 10)
            pts.append((
                sx + sr * math.sin(phi) * math.cos(theta),
                sy + sr * math.sin(phi) * math.sin(theta),
                sz + sr * math.cos(phi),
            ))
        ax, ay, az, ar, rms = fit_sphere(pts)
        self.assertAlmostEqual(ax, sx, places=5)
        self.assertAlmostEqual(ay, sy, places=5)
        self.assertAlmostEqual(az, sz, places=5)
        self.assertAlmostEqual(ar, sr, places=5)
        self.assertLess(rms, 1e-6)


class TestLSvsDifferenceAndHalve(unittest.TestCase):
    """The many-angle LS fit must agree with the 2-point shortcut when the
    2 points are diametrically opposite and noise-free."""

    def test_agreement(self):
        cx, cz, R = 12.34, -56.78, 40.0
        # difference-and-halve on two opposite points along X at +/-90 deg-ish:
        # place two opposite points across the center in the X-Z plane.
        p_plus = (cx + R, 0.0, cz)
        p_minus = (cx - R, 0.0, cz)
        dah_center_x = (p_plus[0] + p_minus[0]) / 2.0  # = cx
        # full LS fit over many angles
        pts3d = []
        for deg in range(0, 360, 20):
            t = math.radians(deg)
            pts3d.append((cx + R * math.cos(t), 0.0, cz + R * math.sin(t)))
        gx, gz, rms = rotary_center_from_angles(pts3d, "XZ")
        self.assertAlmostEqual(gx, dah_center_x, places=6)
        self.assertAlmostEqual(gx, cx, places=6)
        self.assertAlmostEqual(gz, cz, places=6)


if __name__ == "__main__":
    unittest.main(verbosity=2)
