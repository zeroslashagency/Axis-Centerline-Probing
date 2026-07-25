# Centerline Hurco 4th AXIS - Manual Calibration Workflow Analysis

## Overview

This Excel file documents a **manual iterative calibration workflow** for a Hurco CNC machine's 4th axis (rotary axis on X-axis). The calibration ensures that the rotary centerline position is accurately determined through repeated measurements and adjustments.

**Goal**: Through iterative corrections, achieve calibration where input values match output measurements (validation that the machine is properly calibrated).

---

## File Structure

### Sheet: Sheet1
- **Dimensions**: E1:P73 (Columns E through P, 73 rows)
- **12 Trials total**: Trial 1 through Trial 12
- **Each trial occupies 5 rows** plus 1 blank row separator

---

## Column Definitions

### Input/Setup Columns (Human Entry)

| Column | Name | Description |
|--------|------|-------------|
| **E** | Trial Name | Trial identifier (e.g., "Trial - 1") |
| **F** | Date | Date of the trial (e.g., 2014-02-14) |
| **G** | Expected Input | The target/expected input value for this trial (increments by 0.1) |
| **H** | Measured Values | Physical measurements taken at different rotation angles |
| **I** | Rotation Angle | Indicates rotation position: "-90 Rotation" or "+90 Rotation" |

### Master Data Columns (Reference Values)

| Column | Name | Description |
|--------|------|-------------|
| **J** | Master Data | The machine's reported position values for TZ, AY, AZ parameters |
| **K** | Parameter Description | Describes what each row represents |
| **M** | Parameter Code | Short code (TZ, AY, AZ) |

**Parameter Descriptions:**
- **TZ** = PART KINEMATICS Z REFERENCE
- **AY** = ROTARY CENTERLINE Y
- **AZ** = ROTARY CENTERLINE Z

### Calculated/Analysis Columns

| Column | Name | Description |
|--------|------|-------------|
| **L** | Difference | Formula: Current trial J value - Previous trial J value |
| **N** | Correction Amount | The adjustment/correction value applied (0, 0.05, 0.1, etc.) |
| **P** | Expected Target | Formula: Previous P value + Correction (N) |

---

## Trial Structure Pattern

Each trial consists of 5 rows:

```
Row 1 (Header):     E=Trial-X | F=Date | G=Input | H=Measurement | I=-90 Rotation
Row 2 (TZ):         H=Measurement | J=Master | K=PART KINEMATICS Z REFERENCE | M=TZ | [L=Diff] | [N=Correction] | [P=Target]
Row 3 (AY):         J=Master | K=ROTARY CENTERLINE Y | M=AY | [L=Diff] | [N=Correction] | [P=Target]
Row 4 (AZ):         H=Measurement | I=+90 Rotation | J=Master | K=ROTARY CENTERLINE Z | M=AZ | [L=Diff] | [N=Correction] | [P=Target]
Row 5 (Final):      H=Final Measurement
Row 6:              [Blank separator]
```

---

## Manual Calibration Workflow

### Phase 1: Baseline Establishment (Trial 1)

**Purpose**: Establish the initial "Master Data" baseline.

**Steps**:
1. Set machine to -90° rotation
2. Input G=0, measure and record H=0
3. Measure TZ position → Record in H (0.15), machine reports J=607.681
4. Measure AY position → Machine reports J=280.405
5. Rotate to +90°, measure and record H=0.13
6. Measure AZ position → Machine reports J=407.518
7. Final measurement H=0

**Result**: Baseline values established:
- TZ: 607.681
- AY: 280.405
- AZ: 407.518

---

### Phase 2: Verification (Trial 2)

**Purpose**: Verify repeatability by comparing to Trial 1.

**Steps**:
1. Repeat the measurement process
2. Record J values (same as Trial 1: 607.681, 280.405, 407.668)
3. Calculate differences using formulas:
   - L10: `=J10-J4` (TZ difference)
   - L11: `=J11-J5` (AY difference)
   - L12: `=J12-J6` (AZ difference)

**Result**: Small differences detected (e.g., AZ changed from 407.518 to 407.668)

---

### Phase 3: Correction Setup (Trial 3)

**Purpose**: Introduce the correction tracking system.

**Steps**:
1. Input G=0.1 (first actual input value)
2. Measure H=0.09 at -90°
3. Record measurements: TZ=607.681, AY=280.39, AZ=407.668
4. Initialize correction system:
   - N=0 (no correction yet)
   - P=J (copy J values as initial targets)
5. Calculate differences from Trial 2:
   - L16: `=J16-J10`
   - L17: `=J17-J11`
   - L18: `=J18-J12`

**Result**: 
- Target values (P column) initialized
- P16=607.681, P17=280.39, P18=407.668

---

### Phase 4: Iterative Corrections (Trials 4-12)

**Purpose**: Apply incremental corrections and verify convergence.

#### Trial 4 (First Correction)
**Input**: G=0.2, N=0.05

**Process**:
1. Measure H=0.21 at -90°
2. Record J values: TZ=607.681, AY=280.39, AZ=407.688
3. Apply correction formulas:
   - P22: `=P16+0.05` → 607.731
   - P23: `=P17+0.05` → 280.44
   - P24: `=P18+0.05` → 407.718
4. Calculate differences from Trial 3
5. Measure H=0.16, H=0.18 at measurement points
6. Final H=0.25

#### Trial 5 (Increased Correction)
**Input**: G=0.3, N=0.1

**Process**:
1. Apply N=0.1 correction
2. Update P values:
   - P27: `=P16+0.1` (references back to Trial 3)
   - P28: `=P17+0.1`
   - P29: `=P18+0.1`
3. Continue measurement cycle

#### Trials 6-12
**Progression**:
- G increases by 0.1 each trial (0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0)
- H measurements should converge to G values
- Corrections continue incrementally
- Monitor differences in column L

---

## Measurement Points

### H Column Measurements (4 per trial)

For each trial, column H contains 4 measurements:

1. **Row 1** (Header row): Measurement at -90° rotation (initial position)
2. **Row 2** (TZ row): Measurement after positioning for TZ
3. **Row 4** (AZ row): Measurement at +90° rotation
4. **Row 5** (Final row): Final verification measurement

**Example from Trial 12**:
```
Row 69: H=0.98 (-90°)
Row 70: H=1.00 (TZ position)
Row 72: H=1.00 (+90°)
Row 73: H=1.01 (final)
```

---

## Formulas Reference

### Difference Calculations (Column L)

Starting from Trial 2, each trial calculates differences from the previous trial:

```excel
Trial 2:
  L10 = J10 - J4    (Current TZ - Previous TZ)
  L11 = J11 - J5    (Current AY - Previous AY)
  L12 = J12 - J6    (Current AZ - Previous AZ)

Trial 3:
  L16 = J16 - J10   (Current TZ - Previous TZ)
  L17 = J17 - J11   (Current AY - Previous AY)
  L18 = J18 - J12   (Current AZ - Previous AZ)

[Pattern continues for all subsequent trials]
```

### Expected Target Calculations (Column P)

Starting from Trial 4, targets are calculated based on Trial 3 baseline plus corrections:

```excel
Trial 4 (N=0.05):
  P22 = P16 + 0.05  (TZ target)
  P23 = P17 + 0.05  (AY target)
  P24 = P18 + 0.05  (AZ target)

Trial 5 (N=0.1):
  P27 = P16 + 0.1   (references Trial 3 baseline)
  P28 = P17 + 0.1
  P29 = P18 + 0.1

Trial 6:
  P34 = P23 + 0.1   (references Trial 4's AY target)
  P35 = P24 + 0.1   (references Trial 4's AZ target)
  P36 = P25 + 0.1   (continues the chain)

[Pattern continues with incremental references]
```

---

## Calibration Validation Logic

### Success Criteria

The calibration is considered successful when:

1. **G ≈ H**: Input value (G) matches measured value (H)
2. **J ≈ P**: Master data (J) matches expected target (P)
3. **L ≈ 0**: Differences between trials approach zero
4. **Convergence**: Successive trials show decreasing variations

### Example Verification (Trial 12)

**Input vs Measurement**:
- G = 1.0 (expected input)
- H values: 0.98, 1.00, 1.00, 1.01
- **Result**: Close convergence, calibration successful

**Master Data**:
- TZ: J=607.61
- AY: J=280.4
- AZ: J=407.66

**Differences from Trial 11**:
- L70: 607.61 - 607.61 = 0.00 (TZ stable)
- L71: 280.4 - 280.4 = 0.00 (AY stable)
- L72: 407.66 - 407.67 = -0.01 (AZ minimal change)

---

## Human Operator Process

### Step-by-Step Manual Workflow

#### Preparation
1. Mount test piece or gauge on rotary axis
2. Zero the machine
3. Prepare measurement tools (dial indicator, probe, etc.)

#### For Each Trial

**Step 1: Setup**
- Record trial number in column E
- Record date in column F
- Set target input value in column G (increments by 0.1)

**Step 2: Measure at -90° Rotation**
- Rotate axis to -90°
- Take measurement → Record in H (header row)
- Record rotation angle "-90 Rotation" in column I

**Step 3: Measure TZ (Part Kinematics Z Reference)**
- Position for TZ measurement
- Take reading → Record in H (row 2)
- Machine reports position → Record in J (row 2)
- Note: K describes this as "PART KINEMATICS Z REFERENCE", M codes as "TZ"

**Step 4: Measure AY (Rotary Centerline Y)**
- Position for AY measurement
- Machine reports Y position → Record in J (row 3)
- Note: K describes this as "ROTARY CENTERLINE Y", M codes as "AY"

**Step 5: Measure at +90° Rotation**
- Rotate axis to +90°
- Take measurement → Record in H (row 4)
- Record rotation angle "+90 Rotation" in column I

**Step 6: Measure AZ (Rotary Centerline Z)**
- Machine reports Z position at +90° → Record in J (row 4)
- Note: K describes this as "ROTARY CENTERLINE Z", M codes as "AZ"

**Step 7: Final Verification**
- Take final measurement → Record in H (row 5)

**Step 8: Calculate (if not first trial)**
- Excel automatically calculates differences (column L)
- If applying corrections, set N value
- Excel calculates expected targets (column P)

**Step 9: Evaluate**
- Compare G (input) with H (measurements)
- Review L (differences) for trends
- Decide if more trials needed or if calibration is complete

---

## Data Example: Complete Trial Walkthrough

### Trial 1 (Baseline)

```
Row 3:  E=Trial - 1 | F=2014-02-14 | G=0 | H=0 | I=-90 Rotation
Row 4:  H=0.15 | J=607.681 | K=PART KINEMATICS Z REFERENCE | M=TZ
Row 5:  J=280.405 | K=ROTARY CENTERLINE Y | M=AY
Row 6:  H=0.13 | I=+90 Rotation | J=407.518 | K=ROTARY CENTERLINE Z | M=AZ
Row 7:  H=0
```

**Interpretation**:
- At -90°, measured H=0
- TZ position: measured H=0.15, machine reports J=607.681
- AY position: machine reports J=280.405
- At +90°, measured H=0.13, AZ position J=407.518
- Final measurement H=0

---

### Trial 4 (First Correction Applied)

```
Row 21: E=Trial - 4 | F=2014-02-15 | G=0.2 | H=0.21 | I=-90 Rotation
Row 22: H=0.16 | J=607.681 | K=PART KINEMATICS Z REFERENCE | L=(J22-J16) | M=TZ | N=0.05 | P=(P16+0.05)
Row 23: J=280.39 | K=ROTARY CENTERLINE Y | L=(J23-J17) | M=AY | N=0.05 | P=(P17+0.05)
Row 24: H=0.18 | I=+90 Rotation | J=407.688 | K=ROTARY CENTERLINE Z | L=(J24-J18) | M=AZ | N=0.05 | P=(P18+0.05)
Row 25: H=0.25
```

**Interpretation**:
- Target input G=0.2, measured H=0.21 (good convergence)
- Applying correction N=0.05 to all parameters
- TZ: J=607.681, difference from Trial 3 calculated, target P=607.731
- AY: J=280.39, difference calculated, target P=280.44
- At +90°, measured H=0.18, AZ: J=407.688, target P=407.718
- Final measurement H=0.25

---

### Trial 12 (Final Calibration)

```
Row 69: E=Trial - 12 | F=2014-02-17 | G=1.0 | H=0.98 | I=-90 Rotation
Row 70: H=1.00 | J=607.61 | K=PART KINEMATICS Z REFERENCE | L=(J70-J64) | M=TZ
Row 71: J=280.4 | K=ROTARY CENTERLINE Y | L=(J71-J65) | M=AY
Row 72: H=1.00 | I=+90 Rotation | J=407.66 | K=ROTARY CENTERLINE Z | L=(J72-J66) | M=AZ
Row 73: H=1.01
```

**Interpretation**:
- Target input G=1.0, measured H=0.98 (0.02 error, acceptable)
- At TZ position: H=1.00 (perfect match), J=607.61
- AY position: J=280.4
- At +90°: H=1.00 (perfect match), J=407.66
- Final measurement H=1.01 (1% error, acceptable)
- Differences from Trial 11 minimal, calibration converged

---

## Key Observations

### 1. Incremental Input Strategy
- G values increase by 0.1 each trial: 0 → 0.1 → 0.2 → ... → 1.0
- This systematic approach tests the full range of calibration

### 2. Measurement Convergence
- Early trials show larger discrepancies between G and H
- Later trials show H values approaching G values
- Trial 12: G=1.0, H measurements 0.98-1.01 (excellent convergence)

### 3. Master Data Stability
- TZ starts at 607.681, ends at 607.61 (0.071 drift)
- AY starts at 280.405, ends at 280.4 (0.005 change, very stable)
- AZ starts at 407.518, ends at 407.66 (0.142 drift)

### 4. Correction Strategy
- Trial 3: N=0 (baseline, no correction)
- Trial 4: N=0.05 (small correction)
- Trial 5+: N=0.1 (increased correction, but formulas reference different baselines)

### 5. Formula Chain
- L column: Always compares to the immediate previous trial
- P column: References vary (some reference Trial 3, others chain forward)
- This creates a hybrid correction strategy

---

## Calibration Philosophy

### The "Input = Output" Validation

The fundamental principle is:

**If you input a value (G), the machine should measure that exact value (H)**

This validates that:
1. The rotary axis centerline is correctly positioned
2. The machine's coordinate system is properly calibrated
3. Measurements at different rotation angles are consistent
4. The kinematics model accurately represents physical reality

### Why Multiple Rotations?

Measuring at both -90° and +90° rotation:
- Tests centerline symmetry
- Verifies rotational accuracy
- Detects any offset or tilt in the rotary axis
- Ensures bi-directional positioning consistency

### Why Iterative Trials?

Each trial:
- Provides additional data points
- Allows monitoring of trends
- Verifies repeatability
- Builds confidence in the calibration
- Identifies any systematic errors

---

## Practical Application

### When to Use This Workflow

This calibration process is necessary:
- After initial machine installation
- Following major repairs or component replacement
- When dimensional accuracy problems appear
- During periodic maintenance schedules
- After moving or releveling the machine

### Required Equipment

- Dial indicator or electronic probe
- Precision gauge blocks or master part
- Fixture to mount test piece on rotary axis
- Method to measure at multiple rotation angles

### Time Estimate

- Each trial: ~15-30 minutes
- Complete calibration (12 trials): 3-6 hours
- Can be spread over multiple days

---

## Troubleshooting Guide

### Problem: H values don't converge to G values

**Possible Causes**:
- Mechanical issues (loose bearings, worn components)
- Incorrect fixture setup
- Thermal drift during measurements
- Measurement technique inconsistencies

**Solution**: Check mechanical condition, ensure temperature stability, verify measurement procedure

---

### Problem: Large differences in column L

**Possible Causes**:
- Machine not returning to same positions
- Backlash in rotary axis
- Control system issues

**Solution**: Check for mechanical play, verify servo tuning, inspect drive system

---

### Problem: J values drifting significantly

**Possible Causes**:
- Machine warming up during calibration
- Gradual mechanical shift
- Measurement reference changing

**Solution**: Allow longer warm-up time, check fixture stability, verify reference surfaces

---

## Summary

This Excel file documents a **comprehensive manual calibration workflow** where:

1. **Operator inputs** target values (G) and takes physical measurements (H) at different rotation angles
2. **Machine reports** its position understanding (J) for three key parameters: TZ, AY, AZ
3. **Formulas calculate** differences (L) between trials to track convergence
4. **Corrections applied** (N) are tracked and expected targets (P) calculated
5. **Success measured** by how closely H matches G and how stable J values become

The workflow validates that the rotary axis centerline is accurately calibrated through systematic, repeatable measurements across the full operational range.

**Final Result**: When G ≈ H consistently across all trials, the machine is properly calibrated and ready for production use.
