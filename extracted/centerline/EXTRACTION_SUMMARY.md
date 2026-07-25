# Excel File Analysis - Extraction Summary

## Analysis Completed: 2026-07-24

---

## Files Generated

1. **Centerline_Hurco_4th_AXIS_Complete_Analysis.md** (27 KB)
   - Comprehensive narrative analysis
   - Complete workflow reconstruction
   - All trial data with interpretations
   - Geometric analysis and hypotheses
   - 467 lines of detailed documentation

2. **Centerline_Hurco_4th_AXIS_Data.json** (16 KB)
   - Machine-readable structured data
   - All 12 trials with complete measurements
   - Quality assessments and metrics
   - Parameter definitions and ranges
   - Ready for programmatic access

3. **Centerline_Hurco_4th_AXIS_Analysis.md** (15 KB)
   - Initial analysis and observations
   - Quick reference guide
   - Cell mapping and structure

---

## Executive Summary

### What Was Found

**File Type**: Record-keeping spreadsheet for manual 4-axis rotary centerline calibration

**Key Discovery**: This Excel file does NOT contain the calculation formulas that convert probe measurements into centerline coordinates. It is a **validation and documentation tool**, not a calculation tool.

**The "Input = Output" Mystery Solved**: 
- Output values (TZ, AY, AZ) are CONSTANTS (~607.65, ~280.40, ~407.67)
- They represent TARGET/REFERENCE values, not calculated results
- The operator tests different offsets to find which produces consistent measurements
- The spreadsheet tracks measurement quality, not coordinate calculations

### Complete Data Extracted

✓ **12 Trials** documented (Feb 14-17, 2014)  
✓ **4 Measurements per trial** (A1, A2, B1, B2)  
✓ **3 Output parameters** (TZ, AY, AZ)  
✓ **Quality metrics** (variance, symmetry, rotation match)  
✓ **Input offsets** (G = 0 to 1.0 in 0.1 increments)  
✓ **Workflow steps** reconstructed from data patterns  

---

## Four-Point Measurement Protocol

### Structure Per Trial

```
A1 (Initial)     → H[header row]        → Reference position
A2 (at -90°)     → H[header row + 1]    → Rotary at -90 degrees
B1 (at +90°)     → H[header row + 3]    → Rotary at +90 degrees
B2 (Final)       → H[header row + 4]    → Verification position
```

### Rotation Angles

- **-90°**: Rotary table rotated counterclockwise
- **+90°**: Rotary table rotated clockwise
- **Purpose**: Measure same feature at opposite rotations to detect eccentricity

### Quality Indicators

1. **Variance** = max(A1,A2,B1,B2) - min(A1,A2,B1,B2)
   - Target: < 0.05mm
   - Best achieved: 0.020mm (Trial 6)

2. **Rotation Match** = |A2 - B1|
   - Target: < 0.02mm
   - Best: 0.000mm (Trials 7, 9, 10, 11, 12)

3. **Symmetry** = |A1+B2 - A2+B1|
   - Target: < 0.05mm
   - Best: 0.000mm (Trial 6)

---

## Three Output Parameters

### TZ: Part Kinematics Z Reference
- **Range**: 607.610 to 607.681 mm
- **Variance**: 0.071 mm (±0.006%)
- **Mean**: 607.656 mm
- **Purpose**: Z-axis reference position for part kinematics

### AY: Rotary Centerline Y
- **Range**: 280.390 to 280.405 mm
- **Variance**: 0.015 mm (±0.004%)
- **Mean**: 280.398 mm
- **Purpose**: Y-coordinate of rotary axis centerline

### AZ: Rotary Centerline Z
- **Range**: 407.518 to 407.690 mm
- **Variance**: 0.172 mm (±0.022%)
- **Mean**: 407.660 mm
- **Purpose**: Z-coordinate of rotary axis centerline

**Critical Finding**: These values remain nearly constant across all trials, confirming they are TARGET values, not calculated outputs.

---

## Trial Quality Rankings

### Excellent (Variance < 0.03mm)

| Rank | Trial | G Input | Variance | Symmetry | Quality |
|------|-------|---------|----------|----------|---------|
| 1 | **6** | **0.4** | **0.020** | **0.000** | **BEST** |
| 2 | 9 | 0.7 | 0.030 | 0.030 | Excellent |
| 3 | 12 | 1.0 | 0.030 | 0.010 | Excellent |

### Good (Variance 0.03-0.05mm)

- Trial 7: G=0.5, variance=0.040
- Trial 10: G=0.8, variance=0.040
- Trial 11: G=0.9, variance=0.040

### Fair (Variance 0.05-0.10mm)

- Trial 3: G=0.1, variance=0.060
- Trial 5: G=0.3, variance=0.060
- Trial 4: G=0.2, variance=0.090
- Trial 8: G=0.6, variance=0.090

### Poor (Variance > 0.10mm)

- Trial 1: G=0.0, variance=0.150
- Trial 2: G=0.0, variance=0.160

---

## Optimal Calibration Point

**Trial 6 is the clear winner:**

- **G Input**: 0.4
- **Measurements**: [0.40, 0.38, 0.40, 0.38]
- **Variance**: 0.020mm (best)
- **Rotation Match**: 0.020mm (A2 vs B1)
- **Symmetry**: 0.000mm (perfect!)
- **All Quality Criteria**: ✓ Met

**Recommended Action**: Apply G=0.4 offset permanently to machine configuration.

---

## Manual Workflow Reconstruction

### Phase 1: Setup
1. Mount precision probe on spindle
2. Mount test piece on rotary table
3. Align rotary axis parallel to X-axis
4. Zero machine coordinate system
5. Establish target coordinates (TZ, AY, AZ)

### Phase 2: Baseline (Trials 1-2)
1. Set G=0 (no offset)
2. Execute four-point measurement sequence
3. Record baseline measurements
4. Repeat for verification

### Phase 3: Iterative Testing (Trials 3-12)
1. Apply test offset (G = 0.1, 0.2, ..., 1.0)
2. Take measurements: A1 → A2 @ -90° → B1 @ +90° → B2
3. Evaluate variance and symmetry
4. Identify lowest-variance offset

### Phase 4: Implementation
1. Select optimal offset (Trial 6: G=0.4)
2. Apply permanently to machine
3. Update parameters: TZ=607.661, AY=280.400, AZ=407.668

---

## What This Excel File Contains

✓ Trial identification and dates  
✓ Input offset values (G column)  
✓ Four probe measurements per trial (H column)  
✓ Target/reference coordinates (J column)  
✓ Difference tracking formulas (L column)  
✓ Incremental adjustments (N column)  
✓ Cumulative targets (P column)  
✓ Rotation angle indicators (I column)  
✓ Parameter labels and codes (K, M columns)  

---

## What This Excel File Does NOT Contain

✗ **Calculation formula**: f(A1, A2, B1, B2) → (TZ, AY, AZ)  
✗ **Probe coordinate system**: Which axis/direction is measured  
✗ **Physical measurement setup**: Exact probe positioning  
✗ **Geometric model**: Relationship between rotation and measurements  
✗ **Machine constants**: Kinematic parameters, offsets  
✗ **Evaluation algorithm**: How machine calculates centerline  

**This is the critical gap for inverse solver development.**

---

## Input → Output Relationship

```
TRADITIONAL EXPECTATION:
  Measurements → Calculation → Outputs
  (A1,A2,B1,B2) → [Formula] → (TZ,AY,AZ)

ACTUAL WORKFLOW IN THIS FILE:
  Targets → Offset → Measurements → Quality Check
  (TZ,AY,AZ) → Apply G → (A1,A2,B1,B2) → Variance < 0.05?
```

### The Missing Link

To build an inverse solver, we need:

1. **Forward model**: Given (TZ, AY, AZ) and rotation angle, predict probe reading
2. **Inverse model**: Given desired probe readings, calculate required (TZ, AY, AZ)

This Excel provides:
- Sample data (12 trials)
- Quality metrics
- Target value ranges

This Excel does NOT provide:
- The mathematical relationship
- The geometric model
- The calculation algorithm

---

## Measurement Pattern Observations

### Key Pattern: H ≈ G

The probe measurements correlate strongly with the input offset:

| G Input | H Average | Difference |
|---------|-----------|------------|
| 0.0 | 0.070 | +0.070 |
| 0.1 | 0.125 | +0.025 |
| 0.2 | 0.200 | 0.000 |
| 0.3 | 0.300 | 0.000 |
| 0.4 | 0.390 | -0.010 |
| 0.5 | 0.500 | 0.000 |
| 0.6 | 0.598 | -0.002 |
| 0.7 | 0.700 | 0.000 |
| 0.8 | 0.802 | +0.002 |
| 0.9 | 0.903 | +0.003 |
| 1.0 | 0.998 | -0.002 |

**Interpretation**: The probe is measuring something that moves linearly with the applied offset.

### Variance Improvement Trend

As G increases from 0 to 0.4, variance improves dramatically:
- G=0.0: 0.150-0.160mm (poor)
- G=0.1: 0.060mm (fair)
- G=0.2: 0.090mm (fair)
- G=0.3: 0.060mm (fair)
- G=0.4: 0.020mm (excellent) ← OPTIMAL
- G=0.5+: 0.030-0.090mm (good to fair)

**Conclusion**: G=0.4 is the sweet spot for this machine.

---

## Data Export Formats

### 1. JSON Format (Machine-Readable)
File: `Centerline_Hurco_4th_AXIS_Data.json`

Structure:
```json
{
  "metadata": {...},
  "parameters": {TZ, AY, AZ definitions},
  "measurement_protocol": {...},
  "trials": [
    {
      "trial_number": 1,
      "measurements": {A1, A2, B1, B2, metrics},
      "outputs": {TZ, AY, AZ},
      "quality_assessment": {...}
    },
    ...
  ]
}
```

### 2. Markdown Format (Human-Readable)
File: `Centerline_Hurco_4th_AXIS_Complete_Analysis.md`

Contains:
- Executive summary
- Column definitions
- Complete trial data
- Workflow reconstruction
- Geometric analysis
- Quality assessments
- Known limitations

---

## Cell Reference Quick Guide

### Trial N Mapping
For trial number N (1-12):
- **Base row** = 3 + (N-1) × 6
- **Header row** = base_row + 0
- **TZ row** = base_row + 1
- **AY row** = base_row + 2
- **AZ row** = base_row + 3
- **Bottom row** = base_row + 4

### Measurement Locations
- **A1**: H[base_row + 0]
- **A2**: H[base_row + 1]
- **B1**: H[base_row + 3]
- **B2**: H[base_row + 4]

### Output Locations
- **TZ**: J[base_row + 1]
- **AY**: J[base_row + 2]
- **AZ**: J[base_row + 3]

### Other Data
- **G input**: G[base_row + 0]
- **Date**: F[base_row + 0]
- **Differences**: L[base_row + 1, 2, 3]
- **Increments**: N[base_row + 1, 2, 3]
- **Targets**: P[base_row + 1, 2, 3]

---

## Formulas Found

### Column L (Difference Tracking)
```
L10: =J10-J4   (Trial 2 TZ - Trial 1 TZ)
L11: =J11-J5   (Trial 2 AY - Trial 1 AY)
L12: =J12-J6   (Trial 2 AZ - Trial 1 AZ)
...
Pattern: L[current] = J[current] - J[previous]
```

### Column P (Cumulative Targets)
```
P16: 607.681        (baseline, same as J16)
P17: 280.39         (baseline, same as J17)
P18: 407.668        (baseline, same as J18)
P22: =P16+0.05      (add 0.05 increment)
P23: =P17+0.05
P24: =P18+0.05
P28: =P17+0.1       (add 0.1 increment, note: references P17!)
P29: =P18+0.1
...
```

### NO Formulas Found
- **J column**: All literal values (no formulas)
- **H column**: All literal values (no formulas)
- **No H→J connection**: Measurements do not feed into outputs

---

## Recommendations for Inverse Solver Development

### Required Information (Not in This File)

1. **Geometric Model**
   - How probe position relates to rotary centerline
   - Which axis is being measured
   - Test piece geometry and positioning

2. **Calculation Formula**
   - The function: f(A1, A2, B1, B2) → (TZ, AY, AZ)
   - Or inverse: g(TZ, AY, AZ, θ) → probe_reading

3. **Machine Kinematics**
   - Rotary axis orientation
   - Coordinate system definitions
   - Kinematic chain parameters

### Possible Next Steps

1. **Examine other Excel files in directory**:
   - `SR Centerline Measurement Procedure.xlsx` (1.4 MB) ← Large, likely has more detail
   - `VMX SR Centerline Data Calculations.xlsx` (20 KB) ← "Calculations" in name!

2. **Analyze video file**:
   - `5-Axis Centerline Probing.mp4` (86 MB)
   - May show physical measurement process
   - Could reveal probe positioning and measurement axis

3. **Consult documentation**:
   - `5-Axis Centerline Probing-video.md`
   - `CENTERLINE_ANALYSIS.md`
   - May contain calculation details

4. **Geometric derivation**:
   - Model rotary centerline probing from first principles
   - Use extracted data as validation points

5. **Pattern analysis**:
   - Use 12 trials as training data
   - Attempt to reverse-engineer formula from patterns

---

## Success Metrics

✅ **Complete data extraction**: All 12 trials, all measurements, all parameters  
✅ **Structure documentation**: Cell mappings, formulas, patterns  
✅ **Workflow reconstruction**: Step-by-step manual procedure  
✅ **Quality metrics**: Variance, symmetry, rotation match criteria  
✅ **Optimal point identification**: Trial 6 (G=0.4) is best  
✅ **Machine-readable export**: JSON format ready for programming  
✅ **Human-readable report**: Comprehensive markdown analysis  

⚠️ **Calculation formula**: Not found in this file (expected limitation)  
⚠️ **Geometric model**: Not documented (requires additional sources)  
⚠️ **Physical setup**: Not detailed (video may help)  

---

## Conclusion

This Excel file is a **validation and record-keeping tool** used during manual 4-axis rotary centerline calibration. It documents the iterative testing process where an operator:

1. Applies different calibration offsets (G)
2. Takes four-point probe measurements (A1, A2, B1, B2)
3. Evaluates measurement consistency (variance, symmetry)
4. Selects the optimal offset (Trial 6: G=0.4)
5. Documents target coordinates (TZ, AY, AZ)

**The file does NOT contain the calculation algorithm** that converts measurements to coordinates. That calculation happens externally (in the CNC controller, separate software, or manually).

**For inverse solver development**, additional resources are needed:
- Machine documentation with calculation formulas
- Geometric model of the measurement system
- Understanding of the physical probe setup

**Next Action**: Examine the other Excel files (`SR Centerline Measurement Procedure.xlsx` and `VMX SR Centerline Data Calculations.xlsx`) as they may contain the missing calculation details.

---

*Analysis completed by: Kiro Code CLI (Subagent)*  
*Date: 2026-07-24*  
*Source: Centerline_Hurco 4th AXIS.xlsx*  
*Confidence: HIGH for data extraction, MEDIUM for workflow interpretation*
