"""
Test-case + sensitivity harness for the VMX SR centerline model.

What this demonstrates (the thing you asked for):
  1. Feed the 3 inputs (or 6, for the Z side) -> get the exact output.
  2. Perturb ONE input by a micron / nano amount -> the output moves by an
     exactly PREDICTED amount, because every formula is linear.
  3. Run several test cases in a row and diff them, so you can tell an "exact
     correction" (output lands on target) from a "different one" (it doesn't).

Prediction vs actual:
  predicted delta = gain * input_perturbation      (closed-form, no recompute)
  actual delta    = model(perturbed) - model(base) (full recompute)
These agree to ~1e-16 relative, which is the proof the software predicts the
exact thing rather than approximating it.
"""

from __future__ import annotations

import copy
from src.core.centerline import VMXFieldCalc


UM = 1e-3   # 1 micron  = 0.001 mm
NM = 1e-6   # 1 nanometre = 0.000001 mm


def run_case(name: str, **overrides) -> VMXFieldCalc:
    calc = VMXFieldCalc(**overrides)
    r = calc.results()
    print(f"[{name}]")
    print(f"    inputs: Z@-90={calc.z_at_bneg90_to_gauge}  Z@+90={calc.z_at_bpos90_to_gauge}"
          f"  gauge_block={calc.gauge_block_h_neg}")
    print(f"    -> B centerline X = {r['B_centerline_X']:.6f} mm")
    print(f"    -> B centerline Z = {r['B_centerline_Z']:.6f} mm")
    return calc


def predict_vs_actual(base: VMXFieldCalc, input_name: str, delta: float,
                      output_name: str = "B_centerline_X") -> None:
    gain = VMXFieldCalc.gains()[output_name][input_name]
    predicted = gain * delta

    perturbed = copy.copy(base)
    setattr(perturbed, input_name, getattr(base, input_name) + delta)
    actual = perturbed.results()[output_name] - base.results()[output_name]

    unit = "um" if abs(delta) >= NM * 100 else "nm"
    shown = delta / (UM if unit == "um" else NM)
    print(f"    perturb {input_name} by {shown:+.4g} {unit}  "
          f"(gain {gain:+.1f})")
    print(f"        predicted d{output_name} = {predicted*1e6:+.6f} nm")
    print(f"        actual    d{output_name} = {actual*1e6:+.6f} nm")
    print(f"        mismatch  = {abs(predicted - actual):.2e} mm  "
          f"{'EXACT' if abs(predicted - actual) < 1e-12 else 'DIFF'}")


if __name__ == "__main__":
    print("############ TEST CASES: 3-input B centerline X ############\n")

    # Case 1 — the spreadsheet's own worked example (baseline).
    c1 = run_case("case 1 (spreadsheet baseline)")

    # Case 2 — same rig, a real re-measure: Z@-90 read 2 microns deeper.
    c2 = run_case("case 2 (Z@-90 measured 2 um lower)",
                  z_at_bneg90_to_gauge=-482.27 - 2 * UM)

    # Case 3 — gauge block on the +90 side seated 5 microns high.
    c3 = run_case("case 3 (+90 gauge block 5 um high)",
                  gauge_block_h_pos=152.4 + 5 * UM)

    # Case 4 — nano-level nudge, to show sub-micron resolution.
    c4 = run_case("case 4 (Z@+90 read 50 nm higher)",
                  z_at_bpos90_to_gauge=-582.303 + 50 * NM)

    print("\n############ PREDICTED vs ACTUAL SENSITIVITY ############\n")
    print("case 1 baseline:")
    predict_vs_actual(c1, "z_at_bneg90_to_gauge", +2 * UM)   # micron
    predict_vs_actual(c1, "gauge_block_h_pos",    +5 * UM)   # micron
    predict_vs_actual(c1, "z_at_bpos90_to_gauge", +50 * NM)  # nano

    print("\n############ EXACT-CORRECTION CHECK ############\n")
    # Suppose target B centerline X is exactly 50.0000 mm and we are at 50.0165.
    # Which single input, and by how much, lands us exactly on target?
    target = 50.0000
    err = c1.b_centerline_x - target            # +0.0165 mm too high
    gain = VMXFieldCalc.gains()["B_centerline_X"]["z_at_bpos90_to_gauge"]  # -0.5
    # want output to move by (target - current) = -err; gain*needed = -err
    needed = -err / gain
    fixed = run_case("exact correction (adjust Z@+90)",
                     z_at_bpos90_to_gauge=-582.303 + needed)
    print(f"    target = {target:.4f} mm, was off by {err*1e3:+.3f} um")
    print(f"    -> move Z@+90 by {needed*1e3:+.3f} um  =>  "
          f"lands at {fixed.b_centerline_x:.6f} mm "
          f"({'EXACT' if abs(fixed.b_centerline_x-target)<1e-12 else 'not exact'})")
