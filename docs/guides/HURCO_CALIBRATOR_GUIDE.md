# Hurco Calibrator User Guide
## Complete Guide to the Inverse Solver Tab

**Version:** 1.0  
**Last Updated:** 2026-07-24  
**Tool Location:** Web interface → "Inverse solver" tab

---

## Table of Contents

1. [Overview](#overview)
2. [What the Hurco Calibrator Does](#what-the-hurco-calibrator-does)
3. [Understanding Input Fields](#understanding-input-fields)
4. [Understanding Output Results](#understanding-output-results)
5. [Quality Metrics Explained](#quality-metrics-explained)
6. [How to Read Nearest-Match Results](#how-to-read-nearest-match-results)
7. [Step-by-Step Workflow](#step-by-step-workflow)
8. [Example Scenarios](#example-scenarios)
9. [Troubleshooting](#troubleshooting)
10. [Mathematical Background](#mathematical-background)
11. [FAQ](#faq)

---

## Overview

The **Hurco Calibrator** (also called the "Inverse solver" tab) is a diagnostic tool that helps you understand what's causing deviations in your rotary axis centerline measurements.

### What Problem Does It Solve?

When you calibrate a 4-axis or 5-axis CNC machine's rotary table, you measure the centerline position (the center of rotation). If your measured centerline differs from a known reference, this tool tells you **which probe measurements are most likely causing the deviation**.

### Key Concept

This is the **inverse problem**: instead of calculating outputs from inputs (normal direction), you're working backward from observed outputs to figure out which inputs are wrong.

```
Normal (Forward):     Probe readings → Calculate → Centerline position
Inverse (This tool):  Centerline deviation → Predict → Which probe is wrong
```

---

## What the Hurco Calibrator Does

### Primary Functions

1. **Identifies suspect measurements** — Tells you which of the four probe readings (at B-90°, B+90°) is most likely incorrect
2. **Provides diagnostic scenarios** — Shows you "if ONLY this one reading is wrong, it would need to be off by X microns"
3. **Calculates minimum-change solution** — Finds the smallest adjustment that would explain the observed deviation
4. **Validates solutions** — Confirms that suggested changes would actually fix the problem

### What It Cannot Do

⚠️ **Important Limitation:** Due to the mathematical nature of the problem (2 outputs, 4 inputs), there is **no unique solution**. The tool provides multiple possible explanations, not one definitive answer.

Think of it like this: if someone tells you `x + y = 10`, you can't determine the exact values of `x` and `y` — there are infinitely many pairs that work (5+5, 3+7, 0+10, etc.). The same is true here.

**For a unique answer:** Measure at 3 or more angles (B-90°, 0°, +90°) and use the least-squares fit method instead.

---

## Understanding Input Fields

The Hurco Calibrator has two input fields at the top of the "Inverse solver" tab:

### 1. ΔB_centerline_X (mm)

**Label:** `Δ B_centerline_X (mm)`  
**Default value:** `0.001`

**What it means:**  
The **difference** between your measured B-axis centerline X-coordinate and your reference value.

**Calculation:**
```
ΔB_centerline_X = Measured_X - Reference_X
```

**Example:**
- Reference X: `50.0165 mm` (from a known good calibration)
- Your measurement: `50.020 mm`
- **Enter:** `+0.0035` (or `0.0035`)

**Unit:** Millimeters (mm)  
**Typical range:** ±0.010 mm (±10 microns)

**Sign convention:**
- **Positive (+):** Your measurement is higher than reference
- **Negative (-):** Your measurement is lower than reference

---

### 2. ΔB_centerline_Z (mm)

**Label:** `Δ B_centerline_Z (mm)`  
**Default value:** `-0.00075`

**What it means:**  
The **difference** between your measured B-axis centerline Z-coordinate and your reference value.

**Calculation:**
```
ΔB_centerline_Z = Measured_Z - Reference_Z
```

**Example:**
- Reference Z: `241.30492 mm`
- Your measurement: `241.300 mm`
- **Enter:** `-0.00492` (negative because measurement is lower)

**Unit:** Millimeters (mm)  
**Typical range:** ±0.010 mm (±10 microns)

---

### Where Do Reference Values Come From?

Reference values come from a known good calibration. You need to establish these first:

**Option 1: Use spreadsheet defaults**  
The tool uses validated reference values from the VMX field calculation spreadsheet:
- Reference X: `50.0165 mm`
- Reference Z: `241.30492 mm`

**Option 2: Your machine's baseline**  
Run a full calibration when your machine is known to be accurate, and record those values as your reference.

---

## Understanding Output Results

When you click "Solve", the tool displays two sections:

### Section 1: Minimum-Norm Solution

This shows the **smallest total change** across all four probe measurements that would explain your observed deviation.

**Display format:**
```
Z @ B-90 to gauge        +1.500 μm
Z @ B+90 to gauge        -1.500 μm
X @ B-90 to sphere       +2.100 μm
X @ B+90 to sphere       -2.100 μm
```

**What the values mean:**
- Each line shows one of the four probe measurements
- The value is the **predicted error** in that measurement (in microns, μm)
- Positive (+) means the probe reading was too high
- Negative (-) means the probe reading was too low

**Key insight:**  
This solution **spreads the error equally** across related measurements. It's mathematically optimal (smallest change) but doesn't tell you which single reading is actually wrong.

**Validation badge:**
- 🟢 **forward OK** — Solution mathematically correct (reproduces your observed deviation)
- 🔴 **forward FAIL** — Internal error (should never happen; contact support)

---

### Section 2: Single-Fault-Per-Axis Scenarios

This shows **diagnostic scenarios** where only ONE measurement per axis is wrong.

**Display format:**
```
1. Z @ B-90 to gauge +3.000 μm [reproduces outputs]
2. Z @ B+90 to gauge -3.000 μm [reproduces outputs]
3. X @ B-90 to sphere +4.200 μm [reproduces outputs]
4. X @ B+90 to sphere -4.200 μm [reproduces outputs]
```

**How to read this:**

**Scenario 1:** "If ONLY the Z-measurement at B-90° is wrong, it would need to be +3.000 μm too high to cause the observed deviation"

**Scenario 2:** "If ONLY the Z-measurement at B+90° is wrong, it would need to be -3.000 μm too low"

And so on for X-measurements at both angles.

**Combination scenarios:**  
Since the system decouples (X and Z are independent), each X-scenario can combine with each Z-scenario. If you see 4 scenarios, it means:
- 2 possible Z-faults (scenarios 1 & 2)
- 2 possible X-faults (scenarios 3 & 4)

Any **combination** of one Z-scenario with one X-scenario is valid.

---

## Quality Metrics Explained

### Forward Check Error

**Display:** `reproduces observed outputs to 1.23e-12 mm`

**What it means:**  
This is the mathematical precision of the solution. It shows how accurately the predicted input changes reproduce your observed centerline deviation when run through the forward calculation.

**Quality thresholds:**
- ✅ **< 1e-9 mm (1 nanometer):** Excellent — machine precision
- ⚠️ **1e-9 to 1e-6 mm:** Acceptable
- ❌ **> 1e-6 mm (1 micron):** Poor — check inputs

**Why it matters:**  
This validates that the math is correct. For properly entered data, this should always be near machine precision (1e-12 to 1e-14 mm).

---

### Badge Indicators

**🟢 reproduces outputs** — Solution is mathematically valid  
**🔴 FAIL** — Solution failed validation (data entry error or software bug)

---

## How to Read Nearest-Match Results

The "Single-fault-per-axis scenarios" section lists possible faults in order. Here's how to interpret them:

### 1. Look at the Magnitude

**Small deviations (< 5 μm):**
- Could be normal measurement noise
- Check probe calibration and cleanliness
- Consider environmental factors (temperature)

**Medium deviations (5-20 μm):**
- Likely a real issue
- Re-probe at suggested station(s)
- Check for sphere contamination

**Large deviations (> 20 μm):**
- Significant problem
- Check physical setup (sphere mounting, indicator)
- Verify correct rotary angle positioning
- Consider mechanical issues

---

### 2. Identify the Suspect Measurement

The tool gives you 4 scenarios. To narrow down which is most likely:

**Step 1:** Look at which scenarios require the **smallest deviation**  
→ These are more likely than scenarios requiring large deviations

**Step 2:** Consider which probe station is most error-prone  
→ If you noticed any issue during measurement (probe slip, poor contact), that station is suspect

**Step 3:** Re-measure the suspect station(s)  
→ Compare to reference and see if the predicted error matches actual difference

---

### Example Interpretation

```
Output:
1. Z @ B-90 to gauge +7.0 μm
2. Z @ B+90 to gauge -7.0 μm
3. X @ B-90 to sphere +3.5 μm
4. X @ B+90 to sphere -3.5 μm
```

**Analysis:**
- Scenarios 3 and 4 show smaller deviations (±3.5 μm) than 1 and 2 (±7.0 μm)
- **Most likely:** The X-measurement (sphere probing) is the issue
- **Action:** Re-probe the sphere at B-90° and B+90° to check X-measurements
- **Less likely:** The Z-measurements (gauge block) are wrong, but check them if X looks correct

---

## Step-by-Step Workflow

### Prerequisites

Before using the Hurco Calibrator, you need:

1. ✅ A **reference calibration** (known good centerline values)
2. ✅ **New measurements** from the machine you're diagnosing
3. ✅ Both sets of measurements taken with the same:
   - Sphere/test piece
   - Probe/indicator
   - Gauge blocks
   - Calibration parameters

---

### Complete Workflow

#### Step 1: Establish Your Reference

**Option A: Use default reference**
```
Reference X = 50.0165 mm (from VMX spreadsheet)
Reference Z = 241.30492 mm
```

**Option B: Create custom reference**
1. Run full calibration on a known-good machine
2. Record B_centerline_X and B_centerline_Z
3. Document all input measurements (for future comparison)
4. Save as your baseline

---

#### Step 2: Perform New Calibration

On the machine you're diagnosing:

1. Mount test sphere on rotary table
2. Zero all axes (X, Y, Z, B)
3. Probe sphere at **B = -90°**, record X, Y, Z
4. Probe sphere at **B = +90°**, record X, Y, Z
5. Calculate centerline using forward calculator:
   - Go to "Forward calc" tab
   - Enter all measurements
   - Note B_centerline_X and B_centerline_Z outputs

---

#### Step 3: Calculate Deviations

```
ΔX = New_X - Reference_X
ΔZ = New_Z - Reference_Z
```

**Example:**
```
New: X = 50.020 mm, Z = 241.300 mm
Ref: X = 50.0165 mm, Z = 241.30492 mm

ΔX = 50.020 - 50.0165 = +0.0035 mm
ΔZ = 241.300 - 241.30492 = -0.00492 mm
```

---

#### Step 4: Use the Inverse Solver

1. Navigate to **"Inverse solver"** tab
2. Enter `ΔB_centerline_X`: `0.0035`
3. Enter `ΔB_centerline_Z`: `-0.00492`
4. Click **"Solve"**

---

#### Step 5: Interpret Results

**Read minimum-norm solution:**
- Shows overall error distribution
- Note which measurements have largest deviations

**Review single-fault scenarios:**
- Identify scenarios with smallest required errors
- These are most likely causes
- Note which measurement stations are suspect

---

#### Step 6: Take Action

**Diagnostic actions:**

1. **Re-probe suspect stations**
   - Go back to machine
   - Re-probe at the stations identified as suspect
   - Compare to original readings

2. **Check physical setup**
   - Clean sphere surface
   - Verify indicator calibration
   - Check gauge block heights
   - Ensure probe contact is solid

3. **Compare predictions to reality**
   - If re-probe shows different reading, you found the issue
   - If predicted error matches actual difference, scenario confirmed
   - If nothing matches, check reference validity

---

#### Step 7: Correct and Verify

1. Correct the identified issue (re-probe, clean, adjust)
2. Run full calibration again
3. Compare new centerline to reference
4. If deviation is now < 2-3 μm, you're done
5. If deviation persists, repeat workflow

---

## Example Scenarios

### Example 1: Small Deviation (Acceptable)

**Situation:**  
Your measured centerline is very close to reference, small difference within measurement noise.

**Inputs:**
```
ΔX = +0.001 mm (+1 μm)
ΔZ = -0.00075 mm (-0.75 μm)
```

**Results:**
```
Minimum-norm:
  Z @ B-90:  +1.0 μm
  Z @ B+90:  -1.0 μm
  X @ B-90:  +0.75 μm
  X @ B+90:  -0.75 μm

Single-fault:
  1. Z @ B-90:  +2.0 μm
  2. Z @ B+90:  -2.0 μm
  3. X @ B-90:  +1.5 μm
  4. X @ B+90:  -1.5 μm
```

**Interpretation:**  
All predicted errors are < 2 μm. This is within normal measurement noise.

**Action:**  
✅ **No action required.** Machine is properly calibrated.

---

### Example 2: Medium Deviation (Re-probe Recommended)

**Situation:**  
Noticeable deviation that exceeds measurement noise but isn't extreme.

**Inputs:**
```
ΔX = +0.0035 mm (+3.5 μm)
ΔZ = -0.005 mm (-5 μm)
```

**Results:**
```
Single-fault:
  1. Z @ B-90:  +7.0 μm
  2. Z @ B+90:  -7.0 μm
  3. X @ B-90:  +10.0 μm
  4. X @ B+90:  -10.0 μm
```

**Interpretation:**
- X-scenarios require 10 μm error (moderate)
- Z-scenarios require 7 μm error (moderate)
- Both are plausible, but 7 μm is more likely than 10 μm

**Action:**
1. ✅ Re-probe **Z-measurements** (gauge block) at both B angles
2. Compare to reference readings
3. Check gauge block seating and height
4. If Z looks correct, re-probe X-measurements (sphere)

---

### Example 3: Large Deviation (Setup Issue)

**Situation:**  
Large deviation indicating a significant problem.

**Inputs:**
```
ΔX = +0.025 mm (+25 μm)
ΔZ = -0.018 mm (-18 μm)
```

**Results:**
```
Single-fault:
  1. Z @ B-90:  +50.0 μm
  2. Z @ B+90:  -50.0 μm
  3. X @ B-90:  +36.0 μm
  4. X @ B+90:  -36.0 μm
```

**Interpretation:**  
All scenarios require very large errors (> 30 μm). This suggests:
- Multiple measurements are wrong, OR
- Physical setup issue, OR
- Reference is invalid

**Action:**
1. ⚠️ **Check physical setup first:**
   - Sphere properly mounted?
   - Indicator calibrated?
   - Correct gauge blocks?
   - Probe making solid contact?

2. ✅ **Verify reference validity:**
   - Is reference from same machine configuration?
   - Same sphere size?
   - Same gauge blocks?

3. ✅ **Re-measure everything:**
   - Start from scratch
   - Carefully measure at both B angles
   - Recalculate

4. ✅ **Consider multi-angle method:**
   - Measure at B = -90°, 0°, +90° (3 angles)
   - Use least-squares fit instead
   - Gives unique solution

---

### Example 4: Zero Deviation

**Inputs:**
```
ΔX = 0.000 mm
ΔZ = 0.000 mm
```

**Results:**
```
No change entered.
```

**Interpretation:**  
Your measurement matches reference exactly.

**Action:**  
✅ Machine is perfectly calibrated. No action needed.

---

## Troubleshooting

### Problem: Results Don't Make Sense

**Symptoms:**
- All scenarios show unrealistic values (> 100 μm)
- Forward check shows large error
- Results seem random

**Possible causes:**
1. ❌ Wrong reference values
2. ❌ Input sign flipped (entered +0.005 instead of -0.005)
3. ❌ Unit confusion (entered microns instead of millimeters)
4. ❌ Used measurements from different setup (different sphere, gauges)

**Solution:**
1. Double-check calculation: `ΔX = Measured - Reference`
2. Verify units are millimeters (0.001 mm = 1 μm)
3. Confirm reference and measurement used same physical setup
4. Re-enter values carefully

---

### Problem: Forward Check Shows "FAIL"

**Symptoms:**
- Red "FAIL" badge appears
- Forward error > 1e-6 mm

**Possible causes:**
1. ❌ Software bug (rare)
2. ❌ Data entry error
3. ❌ Browser/numerical precision issue

**Solution:**
1. Refresh page and try again
2. Check browser console for errors (F12 → Console)
3. Try different browser
4. Report bug if persistent

---

### Problem: Can't Decide Which Scenario is Correct

**Symptoms:**
- Multiple scenarios show similar magnitudes
- Unclear which measurement to re-probe

**Solution:**
1. **Re-probe ALL suspect stations** — When in doubt, re-measure everything
2. **Look at your field notes** — Did you notice any issues during measurement?
3. **Check history** — Has one station been problematic before?
4. **Upgrade to 3-angle method** — Measure at B = -90°, 0°, +90° for unique solution

---

### Problem: Re-probing Doesn't Fix It

**Symptoms:**
- Re-measured suspect station
- Deviation still exists
- Predicted error doesn't match actual difference

**Possible causes:**
1. ❌ Multiple measurements are wrong (not single-fault)
2. ❌ Reference is incorrect
3. ❌ Physical/mechanical issue (not measurement error)

**Solution:**
1. **Check other measurements** — Problem might be elsewhere
2. **Validate reference** — Confirm reference calibration is correct
3. **Inspect hardware:**
   - Rotary axis repeatability
   - Sphere mounting rigidity
   - Indicator condition
   - Backlash or play in rotary axis
4. **Use 3-angle method** for definitive answer

---

## Mathematical Background

### Why Is There No Unique Solution?

The Hurco calibrator solves an **underdetermined system**:

```
2 equations:  B_centerline_X, B_centerline_Z
4 unknowns:   z@B-90, z@B+90, x@B-90, x@B+90
```

More unknowns than equations → infinitely many solutions.

**Analogy:**  
If I tell you `x + y = 10`, you can't determine unique values for `x` and `y`. Any pair that sums to 10 works: (5,5), (3,7), (0,10), etc.

The same happens here: many different combinations of input errors produce the same centerline deviation.

---

### What the Solver Provides

Since no unique solution exists, the tool provides two useful answers:

**1. Minimum-norm solution**  
Among infinitely many solutions, this picks the one with the **smallest total change** (minimum ||Δx||²). It spreads the error equally across related measurements.

**Formula (simplified):**
```
Δz_neg = Δz_pos = ΔX    (split ΔX equally)
Δx_neg = Δx_pos = ΔZ    (split ΔZ equally)
```

**2. Single-fault scenarios**  
These assume **only ONE measurement is wrong**. They're useful for diagnostics: "if only this one reading is wrong, by how much?"

**Formula (simplified):**
```
If only z@B-90 is wrong:  Δz_neg = 2 × ΔX
If only z@B+90 is wrong:  Δz_pos = -2 × ΔX
If only x@B-90 is wrong:  Δx_neg = -2 × ΔZ
If only x@B+90 is wrong:  Δx_pos = 2 × ΔZ
```

---

### The Decoupling Property

The system has a special structure:

- **B_centerline_X** depends only on **Z-measurements** (at B-90° and B+90°)
- **B_centerline_Z** depends only on **X-measurements** (at B-90° and B+90°)

They're **independent** — X doesn't affect Z, Z doesn't affect X.

This is why scenarios come in pairs:
- 2 Z-scenarios (explain ΔX)
- 2 X-scenarios (explain ΔZ)
- Any combination of one Z + one X is valid

---

### How to Get a Unique Solution

**Measure at 3 or more angles:**

Instead of just B = -90° and B+90°, add B = 0°:

```
3 measurements:  (X,Y,Z) at B = -90°, 0°, +90°
2 unknowns:      centerline_X, centerline_Z
```

Now you have **more equations than unknowns** (overdetermined system) → unique solution via least-squares fit.

**Use the "Least-squares fit" tab** in the web tool for this method.

---

## FAQ

### Q1: What's the difference between "Inverse solver" and "Least-squares fit"?

**Inverse solver:**
- Uses 2 angles (B-90° and B+90°)
- Underdetermined → no unique solution
- Provides diagnostic scenarios
- Good for troubleshooting known reference

**Least-squares fit:**
- Uses 3+ angles (B-90°, 0°, +90°, ...)
- Overdetermined → unique solution
- Fits best circle through all points
- Gold standard for calibration

**When to use each:**
- Use **Inverse** when you have a reference and want to diagnose deviations
- Use **Least-squares** when calibrating from scratch or need definitive answer

---

### Q2: Can I use this without a reference?

No. The inverse solver requires a reference calibration to compare against. If you don't have a reference, use the **Least-squares fit** method instead (3+ angles).

---

### Q3: My scenario predictions are negative. What does that mean?

**Negative value:** The measurement was too **low** (probe reading less than it should be)

**Example:**
```
Z @ B+90 to gauge: -5.0 μm
```

**Interpretation:** Your Z-measurement at B+90° is 5 microns **lower** than it should be. The probe reading was short.

**Positive value:** Measurement was too **high** (probe reading more than it should be)

---

### Q4: How accurate is this tool?

The tool is **mathematically perfect** — it will correctly identify all valid solutions that reproduce your observed deviation.

**However:**
- It cannot tell you which solution is the actual physical reality
- It assumes your reference is correct
- It assumes only measurement errors (not mechanical issues)

**Accuracy depends on:**
- ✅ Valid reference calibration
- ✅ Correct data entry
- ✅ Measurements taken with same setup as reference

---

### Q5: Should I trust the minimum-norm or single-fault scenarios?

**Minimum-norm:** Best when you have no other information. It's the "safest" guess because it assumes errors are distributed.

**Single-fault:** Best for diagnostics. Real-world errors are often caused by one specific issue, so single-fault scenarios are often closer to reality.

**Best practice:** Look at single-fault scenarios first. If they suggest small deviations (< 5 μm), it's probably noise. If they suggest one measurement is off by 10-20 μm, that's your culprit.

---

### Q6: Can this tool tell me if my machine has mechanical problems?

Not directly. This tool assumes **measurement errors**, not mechanical issues.

**If you see:**
- ✅ Small deviations (< 5 μm) → Likely measurement noise
- ⚠️ Moderate deviations (5-20 μm) → Likely measurement error
- ❌ Large deviations (> 20 μm) → Could be mechanical issue

**For mechanical diagnosis:**
- Check rotary axis repeatability
- Test for backlash
- Inspect sphere mounting
- Verify axis orthogonality

---

### Q7: What units should I use?

**Always millimeters (mm).**

The tool expects:
- Input: mm (e.g., 0.0035 mm)
- Output: μm (e.g., +3.5 μm)

**Conversion:**
```
1 mm = 1000 μm
0.001 mm = 1 μm
```

---

### Q8: Can I use this for C-axis (5-axis)?

The current web interface supports **B-axis only** (4-axis).

For full 5-axis (B + C), use the Python implementation:
```bash
python3 inverse_solver.py
```

(Future versions may add C-axis support to web interface)

---

### Q9: How often should I calibrate?

**Typical schedule:**
- 🗓️ **Weekly:** Quick check against reference (if high precision required)
- 🗓️ **Monthly:** Full calibration with 3+ angles
- 🗓️ **After maintenance:** Any time rotary axis is adjusted, repaired, or moved
- 🗓️ **When in doubt:** If parts are coming out wrong, calibrate

**Use inverse solver:**
- For quick checks between full calibrations
- To diagnose specific deviations
- To verify that calibration hasn't drifted

---

### Q10: What do I do if nothing makes sense?

**Checklist:**

1. ✅ Verify reference is correct
2. ✅ Check calculation: ΔX = Measured - Reference (not reversed)
3. ✅ Confirm units are millimeters
4. ✅ Ensure same physical setup (sphere, gauges, indicator)
5. ✅ Check rotary angle positioning (B-90° vs B+90°)
6. ✅ Try re-measuring everything from scratch
7. ✅ Use 3-angle least-squares method for definitive answer

**Still stuck?**
- Review the forward calculation in "Forward calc" tab
- Check your probe readings are in reasonable range
- Consult machine documentation for expected centerline values
- Consider bringing in calibration specialist

---

## Quick Reference Card

### Input Fields

| Field | What to Enter | Example |
|-------|---------------|---------|
| ΔB_centerline_X | Measured_X - Reference_X | `+0.0035` |
| ΔB_centerline_Z | Measured_Z - Reference_Z | `-0.0049` |

### Output Sections

| Section | What It Shows | Use For |
|---------|---------------|---------|
| Minimum-norm | Smallest total change | General understanding |
| Single-fault | One measurement wrong | Diagnostics |

### Action Thresholds

| Deviation | Action |
|-----------|--------|
| < 2 μm | ✅ OK, no action |
| 2-5 μm | ⚠️ Monitor, consider re-probe |
| 5-20 μm | 🔧 Re-probe suspect stations |
| > 20 μm | ❌ Check setup, use 3-angle method |

### Workflow

1. Establish reference calibration
2. Measure new machine
3. Calculate ΔX and ΔZ
4. Enter into inverse solver
5. Review scenarios
6. Re-probe suspect stations
7. Correct and verify

---

## Additional Resources

### Related Documentation

- **`CALIBRATION_WORKFLOW_COMPLETE.md`** — Full manual calibration process
- **`INVERSE_MATH.md`** — Mathematical details of underdetermined systems
- **`COSINE.md`** — Python API reference for programmatic use
- **`ROTARY_CENTERLINE.md`** — Forward calculation methods

### Web Interface Tabs

- **Forward calc** — Calculate centerline from probe readings
- **Least-squares fit** — 3+ angle method for unique solution
- **Sensitivity** — Understand gain factors (how inputs affect outputs)
- **Inverse solver** — This tool (diagnostic inverse problem)

---

## Support

**Found an issue?**  
Check the browser console (F12 → Console) for error messages.

**Need help?**  
Review the example scenarios in this guide or consult the related documentation.

**Mathematical questions?**  
See `INVERSE_MATH.md` for detailed explanation of why no unique solution exists.

---

**Document Version:** 1.0  
**Last Updated:** 2026-07-24  
**Tool Version:** Web interface (JavaScript implementation)  
**Related Python Version:** `inverse_solver.py` (for programmatic use)

---

*This guide was created to help CNC operators and calibration technicians effectively use the Hurco Calibrator diagnostic tool.*
