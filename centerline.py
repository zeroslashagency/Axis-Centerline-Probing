"""
Hurco VMX SR 5-axis centerline calculator.

Machine axes: X, Y, Z (linear) + B, C (rotary).  5 axes total.
A "measurement" is a position = 3 linear numbers (X, Y, Z) recorded while the
table is parked at a rotary station (B or C angle).  The rotary axis is the
STATION you set, not a measured input.

The centerline offset is found by DIFFERENCING two opposite-angle measurements
and halving:  offset = (meas_at_+angle - meas_at_-angle) / 2.
That halved difference is the "differentiation" the machine finds automatically.

Two independent models are implemented and cross-checked against the cached
values found inside the original spreadsheets:

  * VMXFieldCalc      -> simplified B-axis field tool
                         (VMX SR Centerline Data Calculations.xlsx, sheet "B-Axis")
  * BCCenterlineCalc  -> full B + C model
                         (SR Centerline Measurement Procedure.xlsx,
                          sheet "BC Centerline Calculator")

All lengths are in millimetres.  Every formula here is LINEAR, so each output's
sensitivity to each input is an exact constant gain (see .gains()).  That is what
lets the tool predict a micron/nano change in the output for a micron change in
any input.
"""

from __future__ import annotations

from dataclasses import dataclass, field, fields
from typing import Dict


# --------------------------------------------------------------------------- #
# Model A: VMX SR field calculator  (B-axis only)
# --------------------------------------------------------------------------- #
@dataclass
class VMXFieldCalc:
    """Simplified field tool. B-axis centerline X and Z.

    Inputs split into a one-time setup/calibration block and a per-machine
    field-measurement block. Defaults reproduce the worked example baked into
    the spreadsheet (B20 = 50.0165 mm, B28 = 241.30492 mm).
    """

    # --- setup / calibration block (entered once for the tool + indicator rig)
    master_ref_tool_len: float = 127.00508   # B2  master reference tool length
    ref_tool_radius: float = 6.35635         # B3  reference tool radius (UNUSED by sheet)
    compression_gauge: float = 50.0          # B4  compression gauge height
    master_ref_tool_z_calc: float = -322.72  # B5  DRO Z when MRT touches comp. gauge
    ind_zcal_to_gauge: float = -325.012      # E2  traveling indicator Z-cal to table/gauge
    gauge_block_under_ind: float = 0.0       # E3  gauge block under indicator (0 if none)
    sphere_radius: float = 12.7              # E6  precision sphere radius

    # --- field-measurement block (re-entered per production machine) ----------
    z_at_bneg90_to_gauge: float = -482.27    # B12 Machine Z @ B-90 touching comp. gauge
    gauge_block_h_neg: float = 152.4         # B13 gauge block height, -90 side
    z_at_bpos90_to_gauge: float = -582.303   # B16 Machine Z @ B+90 touching comp. gauge
    gauge_block_h_pos: float = 152.4         # B17 gauge block height, +90 side
    x_at_bneg90_to_sphere: float = 188.124   # B25 Machine X @ B-90 to sphere
    x_at_bpos90_to_sphere: float = 1045.56   # B26 Machine X @ B+90 to sphere

    # -- intermediates (grey "for you to see" cells) --------------------------
    @property
    def E4(self) -> float:                    # indicator Z-cal to table top
        return self.ind_zcal_to_gauge - self.gauge_block_under_ind

    @property
    def B6(self) -> float:                    # MRT Z with compression gauge added
        return self.master_ref_tool_z_calc - self.compression_gauge

    @property
    def B7(self) -> float:                    # Z table top position
        return self.B6 - self.master_ref_tool_len

    @property
    def E5(self) -> float:                    # traveling indicator gauge length
        return self.E4 - self.B7

    @property
    def B14(self) -> float:                   # Z to table top, -90
        return self.z_at_bneg90_to_gauge - self.gauge_block_h_neg

    @property
    def B18(self) -> float:                   # Z to table top, +90
        return self.z_at_bpos90_to_gauge - self.gauge_block_h_pos

    # -- final outputs (orange cells) -----------------------------------------
    @property
    def b_centerline_x(self) -> float:        # B20 = (B14 - B18) / 2
        return (self.B14 - self.B18) / 2.0

    @property
    def b_centerline_z(self) -> float:        # B28 = (B26 - B25)/2 - E5 - E6
        return (self.x_at_bpos90_to_sphere - self.x_at_bneg90_to_sphere) / 2.0 \
            - self.E5 - self.sphere_radius

    def results(self) -> Dict[str, float]:
        return {
            "B_centerline_X": self.b_centerline_x,
            "B_centerline_Z": self.b_centerline_z,
            # intermediates, handy for auditing
            "E4": self.E4, "B6": self.B6, "B7": self.B7, "E5": self.E5,
            "B14": self.B14, "B18": self.B18,
        }

    # Exact linear gains d(output)/d(input). Because the model is linear these
    # are constants -- feed a 1 micron perturbation, multiply by the gain, get
    # the exact micron change in the output. No numerical differencing needed.
    @staticmethod
    def gains() -> Dict[str, Dict[str, float]]:
        return {
            "B_centerline_X": {
                "z_at_bneg90_to_gauge": +0.5,
                "gauge_block_h_neg":    -0.5,
                "z_at_bpos90_to_gauge": -0.5,
                "gauge_block_h_pos":    +0.5,
            },
            "B_centerline_Z": {
                "x_at_bpos90_to_sphere": +0.5,
                "x_at_bneg90_to_sphere": -0.5,
                # -E5 = -(E4 - B7) = -(E2 - E3) + (B6 - B2) = -(E2-E3) + (B5-B4) - B2
                "ind_zcal_to_gauge":     -1.0,   # E2
                "gauge_block_under_ind": +1.0,   # E3
                "master_ref_tool_z_calc": +1.0,  # B5 (through B6)
                "compression_gauge":     -1.0,   # B4 (through B6)
                "master_ref_tool_len":   -1.0,   # B2 (through B7)
                "sphere_radius":         -1.0,   # E6
            },
        }


# --------------------------------------------------------------------------- #
# Model B: full BC Centerline Calculator  (B-axis + C-axis)
# --------------------------------------------------------------------------- #
@dataclass
class BCCenterlineCalc:
    """Full model. B centerline (X,Z) + C centerline (X,Y).

    Defaults reproduce the worked example baked into the spreadsheet:
        B centerline X = 49.908,  B centerline Z = 241.995
        C centerline X = 728.431, C centerline Y = 305.9635
    """

    # fixed device dimensions (entered, change only with hardware)
    sphere_radius: float = 12.7        # C72
    master_ref_tool_len: float = 127.0 # C73
    tool_setter_height: float = 50.022 # C75

    # part-kinematics Z reference
    ref_tool_machine_z: float = -322.34   # C104

    # sphere-centre Z location (test indicator)
    ind_abs_tool_len: float = 239.71      # C145
    ind_machine_z_top: float = -30.13     # C146

    # B0/C0 sphere machine position + indicator tool length
    b0c0_x: float = 574.359   # C180
    b0c0_y: float = 328.757   # C181
    b0c0_z: float = -120.185  # C182
    ind_tool_len: float = 156.283  # C192

    # B-90 sphere machine position
    bneg90_x: float = 120.101   # C224
    bneg90_y: float = 328.785   # C225
    bneg90_z: float = -474.627  # C226

    # C180 sphere machine position
    c180_x: float = 882.503   # C273
    c180_y: float = 283.17    # C274
    c180_z: float = -120.181  # C275

    # -- intermediates ---------------------------------------------------------
    @property
    def part_kinematics_z(self) -> float:     # C105 = C104 - C73 - C75
        return self.ref_tool_machine_z - self.master_ref_tool_len - self.tool_setter_height

    @property
    def sphere_centre_z(self) -> float:       # C148 = C146 - C145 - C72  (= Part Setup Z)
        return self.ind_machine_z_top - self.ind_abs_tool_len - self.sphere_radius

    @property
    def height_on_sphere(self) -> float:      # C193 = C182 - C148 - C192  (verification #100)
        return self.b0c0_z - self.sphere_centre_z - self.ind_tool_len

    @property
    def a_segment(self) -> float:             # C231 = 0.5*((C182-C226)+(C180-C224))
        return 0.5 * ((self.b0c0_z - self.bneg90_z) + (self.b0c0_x - self.bneg90_x))

    @property
    def b_segment(self) -> float:             # C232 = (C180-C224) - C231
        return (self.b0c0_x - self.bneg90_x) - self.a_segment

    # -- final outputs ---------------------------------------------------------
    @property
    def b_centerline_x(self) -> float:        # D240 = C232
        return self.b_segment

    @property
    def b_centerline_z(self) -> float:        # F240 = C231 - C192 - C193 (C192 cancels)
        return self.a_segment - self.ind_tool_len - self.height_on_sphere

    @property
    def c_centerline_x(self) -> float:        # D280 = (C180 + C273)/2
        return (self.b0c0_x + self.c180_x) / 2.0

    @property
    def c_centerline_y(self) -> float:        # F280 = (C181 + C274)/2
        return (self.b0c0_y + self.c180_y) / 2.0

    def results(self) -> Dict[str, float]:
        return {
            "B_centerline_X": self.b_centerline_x,
            "B_centerline_Z": self.b_centerline_z,
            "C_centerline_X": self.c_centerline_x,
            "C_centerline_Y": self.c_centerline_y,
            "PartKinematics_Z": self.part_kinematics_z,
            "SphereCentre_Z": self.sphere_centre_z,
            "HeightOnSphere_#100": self.height_on_sphere,
        }


def compare(label: str, got: float, expected: float, tol: float = 5e-4) -> str:
    diff = got - expected
    ok = "OK " if abs(diff) <= tol else "XX "
    return f"  {ok}{label:22s} got={got:14.6f}  expected={expected:14.6f}  d={diff:+.2e}"


if __name__ == "__main__":
    print("=== VMX field calculator (B-axis) — worked example ===")
    v = VMXFieldCalc()
    print(compare("B_centerline_X", v.b_centerline_x, 50.0165))
    print(compare("B_centerline_Z", v.b_centerline_z, 241.30492))

    print("\n=== Full BC calculator — worked example ===")
    m = BCCenterlineCalc()
    print(compare("B_centerline_X", m.b_centerline_x, 49.908))
    print(compare("B_centerline_Z", m.b_centerline_z, 241.995))
    print(compare("C_centerline_X", m.c_centerline_x, 728.431))
    print(compare("C_centerline_Y", m.c_centerline_y, 305.9635))
    print(compare("PartKinematics_Z", m.part_kinematics_z, -499.362))
    print(compare("SphereCentre_Z", m.sphere_centre_z, -282.54))
    print(compare("HeightOnSphere_#100", m.height_on_sphere, 6.072))
