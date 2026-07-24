# SR Centerline Measurement - Deep Analysis

## Overview
This directory contains documentation and procedures for 5-axis machine (B-axis and C-axis) centerline calibration and verification for Hurco SR series machines.

## Files
1. **5-Axis Centerline Probing.mp4** - Video instruction guide
2. **SR Centerline Measurement Procedure.xlsx** - Complete measurement procedure with 7 sheets
3. **VMX SR Centerline Data Calculations.xlsx** - Simplified field calculation spreadsheet

---

## VMX SR Centerline Data Calculations (Field Tool)

### Purpose
Simplified spreadsheet for field engineers to calculate B-axis centerline offsets using reference tool and traveling indicator measurements.

### Input Data Required

#### Reference Tool Setup (columns A-B)
- **Master Ref Tool Length** (B2): 127.00508 mm
- **Reference Tool Radius** (B3): 6.35635 mm  
- **Compression Gauge** (B4): 50 mm
- **Master Ref Tool Z Calc** (B5): -322.72 mm

#### Traveling Indicator Setup (columns D-E)
- **Taveling Indicator Z-Cal to Table/Gauge Block** (E2): -325.012 mm
- **Gauge Block addition** (E3): 0 mm (if used)
- **Sphere radius** (E6): 12.7 mm

### Calculation Formulas

#### Intermediate Calculations
```
B6 (With Compression Gauge added) = B5 - B4
   = -322.72 - 50 = -372.72 mm

B7 (Z Table Top Position) = B6 - B2  
   = -372.72 - 127.00508 = -499.72508 mm

E4 (Taveling Indicator Z-cal to Table Top) = E2 - E3
   = -325.012 - 0 = -325.012 mm

E5 (Taveling Indicator Gauge Length) = E4 - B7
   = -325.012 - (-499.72508) = 174.71308 mm
```

#### B Centerline X Calculation (using Master Reference Tool)

**Measurements at B-90° and B+90°:**
```
B12: Z @ -90° to Compression Gauge = -482.27 mm
B13: Gauge Block Height = 152.4 mm
B14: Z to Table Top = B12 - B13 = -634.67 mm

B16: Z @ +90° to Compression Gauge = -582.303 mm
B17: Gauge Block Height = 152.4 mm  
B18: Z to Table Top = B16 - B17 = -734.703 mm
```

**Formula (B20):**
```
B Centerline X = (B14 - B18) / 2
               = (-634.67 - (-734.703)) / 2
               = 100.033 / 2
               = 50.0165 mm
```

**Interpretation:** The B-axis rotation centerline is offset 50.0165 mm from the reference measurement axis in the X direction.

#### B Centerline Z Calculation (using Sphere and Traveling Indicator)

**Measurements:**
```
B25: Machine X @ -90° to Sphere = 188.124 mm
B26: Machine X @ +90° to Sphere = 1045.56 mm
```

**Formula (B28):**
```
B Centerline Z = (B26 - B25) / 2 - E5 - E6
               = (1045.56 - 188.124) / 2 - 174.71308 - 12.7
               = 857.436 / 2 - 187.41308
               = 428.718 - 187.41308
               = 241.30492 mm
```

**Interpretation:** The B-axis rotation centerline is at Z = 241.305 mm in machine coordinate system, accounting for:
- Sphere center position (half the travel between ±90°)
- Traveling indicator gauge length offset (E5)
- Sphere radius (E6)

---

## SR Centerline Measurement Procedure (Complete Document)

### Sheet Structure
1. **Cover Page** - Document control, approvals, ECN tracking
2. **Revisions** - Change history
3. **BC Centerline Calculator** - Main calculation sheet with measurement workflow (382 rows)
4. **C-Axis Verification Test** - C-axis centerline verification program execution
5. **B-Axis Verification Test** - B-axis centerline verification program execution  
6. **3+2 Accuracy Cutting Test** - Positional accuracy validation
7. **5-Axis Cutting Test** - Simultaneous 5-axis accuracy validation

### BC Centerline Calculator Sheet (Key Sections)

#### Prerequisites (Rows 1-10)
- Control must run v8.1.4 or newer
- Set {INTEGRATOR CONFIG→CNC CONFIG→GENERAL Parameters→ Rotary Production Mode} to ISO
- Set machine to Metric mode for higher DRO resolution
- Backup tool library and machine configuration

#### Required Tools and Equipment (Rows 15-35)
1. **Precision Sphere** - Reference artifact for centerline probing
2. **Master Reference Tool** - CAT 40 mounted tool with known length/radius
3. **Test Indicator** - 0.0001" (0.00254 mm) resolution, mounted in CAT 40 holder
4. **Compression Gauge or Tool Setter** - Height reference device
5. **50mm/2" micrometer** - For sphere diameter verification
6. **Renishaw probe** (optional, #-2253-0954)

#### Device Dimensions (Row 6-7, 29-32)
```
Precision Sphere Diameter: 25.4 mm (1 inch) → Radius: 12.7 mm
Master Reference Tool Length: 127 mm (from Tool Setup Page)
Sphere Centre Z-Location: 304.8 mm (12 * 25.4)
Test Indicator absolute tool length: (measured during procedure)
```

#### Machine Parameter Setup (Rows 11-13, 17-18)
Key formula relationships discovered:
```
Row 11: Unit conversion check - IF(ISNUMBER(F11), F11*25.4, "")
        Converts inch input to mm automatically

Row 30-32: Interpolation formula for sphere center
I30 = 12 * 25.4  (reference distance)
J32 = IF(ISNUMBER(I31), J30 + ((J31-J30)/(I30-I29) * (I31-I29)), "")
      Linear interpolation between known points
```

#### Measurement Workflow

**Part Kinematics Z Reference (Rows 17-62)**
1. Insert Test Indicator and adjust stylus to ~45° orientation
2. Fix indicator to Z-axis (non-rotating)
3. Jog to top of Precision Sphere
4. Indicate along X, then Y, then Z until zero at all high spots
5. Record Machine Z Position → becomes Part Setup Z location

**B-90 Measurement (Row 18)**
Referenced in sphere center calculations

**Indicator Runout Check (Row 33)**
```
Row 35-36: Runout validation
J35 = IF(AND(ISNUMBER(F36), NOT(ISBLANK(G36)), ISNUMBER(J32)),
         IF(G36="inch", F36*25.4, F36), "")

C36 = IF(AND(ISNUMBER(F36), ISNUMBER(J35)),
         IF((J35>J34), "Warning: Check spindle for out of spec runout",
                       "Spindle Runout within spec"),
         "Enter runout (A8) and Master reference tool length (C2)")
```

**Sphere Center Z-Location Calculation (Rows 51-53)**
```
J51: Precision Sphere centre Machine Z Position
Formula uses interpolation based on:
- Known sphere diameter
- Indicator readings at multiple points
- Tool length offsets
```

**Tool #1 Verification Program Setup (Rows 144-148)**
```
C145 = 239.71 mm  (computed reference value)
C146 = -30.13 mm  (measured position)
C148 = IF(AND(ISNUMBER(C146), ISNUMBER(C145), ISNUMBER(C72)),
          C146 - C145 - C72, "")
     = Verification offset calculation
```

#### C-Axis Centerline Verification (Sheet 4)

**Setup Requirements (Rows 1-3):**
- Set {Auxiliary→User Preferences→Rotary Axes Parameters→C Axis→ Machine Coordinate Relative} to YES
- Verify Rapid Override is set to 100% during measurement
- Turn OFF integral term when clamp on: {INTEGRATOR CONFIG→CNC CONFIG→Integral Term when Clamp On} = OFF

**Test Data Collection (Rows 11-35):**
```
Row 11: Out of rotation error tracking
        Position: 574.359 mm

Row 12: Error: 328.757 mm
Row 13: 3D Position: -282.54 mm

Row 15-16: Part Setup coordinates
Part Setup Y: 6.072 mm  
Part Setup Z: 156.283 mm

Row 23-25: Verification coordinates
Row 25: Z offset = 156.283 mm (computed)
```

**Measurement Protocol:**
1. Manual rapid move to B0 C0
2. Load "SR C-Axis Centerline Verification Program.fnc"
3. Execute program with #100 parameter set to computed value
4. Record XYZ Machine Positions at each C-axis angle
5. Spreadsheet calculates C-axis XY centerline from recorded positions
6. Observe indicator follows sphere ~10mm away along tool axis

#### B-Axis Centerline Verification (Sheet 5)

**Setup (Similar to C-Axis):**
- Set {Auxiliary→User Preferences→Rotary Axes Parameters→B Axis→ Machine Coordinate Relative} to YES
- Same safety and parameter settings as C-axis

**Test Data (Rows 11-35):**
```
Computed Centerlines displayed in header
Out of rotation: 574.359 mm
Error: 328.757 mm  
3D Position: -282.54 mm

Part Setup Y: 6.072 mm
Part Setup Z: 156.283 mm
```

**Measurement Protocol:**
1. Manual rapid move to B-90 C0
2. Load "SR B-Axis Centerline Verification Program.fnc"  
3. Execute at multiple B-angles
4. Record indicator runout (Max and Min) at each position
5. Calculate B-axis centerline from position data
6. Enter computed values into control: {Auxiliary→User Preferences→Rotary Axes Parameters→B Axis→ Centerline X and Z fields}

#### 3+2 Accuracy Cutting Test (Sheet 6)

**Purpose:** Validate positioning accuracy in 3+2 mode (table locked at fixed angles)

**Setup (Rows 1-21):**
```
Row 1: Set clamp/unclamp delays
       {INTEGRATOR CONFIG→N95:352-357 (ms delay)} Set 353,355,357 to 5ms

Row 4: Enter B-axis centerline values from Step G7 into control
Row 6: Enter C-axis centerline values from Step H7 into control

Row 12: Manual rapid move to B-90 C0
Row 13: Set B Axis Machine Coordinate Relative to YES
Row 15: Load "SR C-Axis Centerline Verification Program.fnc"
Row 16: Set Tool Calibration Mode to ABSOLUTE TOOL LENGTH
Row 17: Set NC Display Type to TILT B, ROTARY C
Row 18: Set NC Dialect to INDUSTRY STANDARD
Row 19: Enter Part Kinematics Z Reference location
Row 20: Restore Zero Calibration mode if not using Absolute Tool Length
```

**Test Execution:**
- Position table at specific B/C angle combinations
- Run cutting test program
- Measure resulting part geometry
- Compare to nominal dimensions

#### 5-Axis Cutting Test (Sheet 7)

**Purpose:** Validate simultaneous 5-axis interpolation accuracy

**Setup (Same as Sheet 6):**
- Same parameter configuration
- Same centerline entry requirements
- Focuses on continuous interpolation rather than indexed positioning

---

## Key Parameter Entry Locations

### Control Parameters to Update After Measurement

1. **B-Axis Centerline:**
   - Path: {Auxiliary → User Preferences → Rotary Axes Parameters → B Axis}
   - **Centerline X:** Value from VMX calc B20 (50.0165 mm example)
   - **Centerline Z:** Value from VMX calc B28 (241.305 mm example)
   - **Machine Coordinate Relative:** YES during measurement

2. **C-Axis Centerline:**
   - Path: {Auxiliary → User Preferences → Rotary Axes Parameters → C Axis}
   - **Centerline X:** Calculated from C-axis verification test
   - **Centerline Y:** Calculated from C-axis verification test  
   - **Machine Coordinate Relative:** YES during measurement

3. **Part Kinematics Z Reference:**
   - Path: {Auxiliary → User Preferences → Rotary Axes Parameters → Part Kinematics Z Reference}
   - Use "Store Machine Position" after sphere center measurement
   - Critical for transformation calculations

4. **Rotary Production Mode:**
   - Path: {INTEGRATOR CONFIG → CNC CONFIG → GENERAL Parameters}
   - **Rotary Production Mode:** ISO
   - **Rotary Operating Mode:** ISO

5. **NC Program Settings:**
   - Path: {Auxiliary → User Preferences → NC Settings}
   - **NC Display Type:** TILT B, ROTARY C
   - **NC Dialect:** INDUSTRY STANDARD

6. **Tool Calibration:**
   - Path: {Auxiliary → User Preferences → Tool Auxiliary and Settings}
   - **Tool Calibration Mode:** ABSOLUTE TOOL LENGTH (during procedure only)
   - Restore to Zero Calibration after completion if that was original mode

---

## Critical Safety Notes

### From Procedure Document:

1. **Clamp/Unclamp Timing:**
   - {INTEGRATOR CONFIG→N95:352-357}: Set unclamp delays (353,355,357) to 5ms
   - Prevents motion during clamp state transitions

2. **Servo Integral Term:**
   - {INTEGRATOR CONFIG→CNC CONFIG→Integral Term when Clamp On} Set to OFF
   - Disables servo while rotary axes are clamped
   - Prevents windup and unexpected motion

3. **Hydraulic Pressure Check:**
   - Reference FSB #1357 for proper pressure specs
   - Critical for clamp reliability during measurement

4. **Axis Balance Verification:**
   - Check all axes balances before measurement
   - Ensures consistent behavior under gravity loads

5. **Wormscrew Preload:**
   - Check and adjust B- and C-axes wormscrew preloads per machine specs
   - Affects backlash and positioning accuracy

6. **Indicator Handling:**
   - Never adjust Test Indicator between centerline measurement and verification programs
   - Stylus length should be ~1.5× sphere radius
   - Use largest diameter stylus tip available
   - Prevents stylus-to-sphere interference

7. **Tool Runout Limits:**
   - Master reference tool runout must be within spec
   - Verification includes automatic runout check (Row 36 formula)
   - Excessive runout triggers warning

8. **Backup Requirements:**
   - Backup tool library before starting
   - Backup machine configuration  
   - Backup NC States
   - Record all six Device Heights if in Absolute Tool Length mode

---

## Measurement Theory

### B-Axis Centerline X Determination

The B-axis rotates around a line parallel to the X-axis. To find its X-position:

1. At B = -90°, the table faces down. Reference tool touches table at distance D1 from spindle.
2. At B = +90°, the table faces up. Reference tool touches table at distance D2 from spindle.
3. The centerline X position is the midpoint: **X_centerline = (D1 - D2) / 2**

This measurement uses the compression gauge as a known reference height.

### B-Axis Centerline Z Determination

The B-axis centerline Z-position is found using the precision sphere:

1. Sphere is placed on the table at a known location
2. At B = -90°, traveling indicator measures X position of sphere center
3. At B = +90°, traveling indicator measures X position of sphere center  
4. The difference indicates sphere's circular path radius
5. Account for indicator gauge length and sphere radius
6. **Z_centerline = (X_+90 - X_-90) / 2 - indicator_length - sphere_radius**

### C-Axis Centerline XY Determination

The C-axis rotates around the Z-axis (spindle centerline when B=0):

1. Precision sphere placed at known table position
2. Indicator measurements taken at multiple C angles (typically C0, C90, C180, C270)
3. Sphere appears to move in a circle as C rotates
4. Circle center is the C-axis centerline XY position
5. Least-squares circle fit gives best centerline estimate

### Part Kinematics Z Reference

This defines the relationship between the part coordinate system and the machine coordinate system when rotary axes transform the part orientation:

- Measured as the Z machine position at a known feature (sphere top)
- Used by controller to calculate tool path transformations
- Critical for maintaining correct tool-to-part relationship during rotations

---

## Verification Program Logic

### Expected Program Flow

1. **Load verification program** (.fnc file)
2. **Set parameter #100** to computed centerline value from spreadsheet
3. **Program moves** indicator to probe sphere at multiple rotary positions
4. **At each position:**
   - Move to approach position
   - Probe sphere surface
   - Record actual vs. expected position
   - Calculate deviation
5. **Results analysis:**
   - Max deviation across all positions
   - Error distribution (systematic vs. random)
   - Verification pass/fail criteria

### Typical Pass/Fail Criteria (inferred)

- **B/C Centerline Position Error:** < 0.05 mm (50 microns)
- **Indicator Runout:** < 0.02 mm (20 microns)  
- **Out of Rotation Error:** < 0.1 mm (100 microns)
- **3+2 Positioning Accuracy:** Per machine specification
- **5-Axis Interpolation Accuracy:** Per machine specification

---

## Common Issues and Troubleshooting

### From Document Comments and Notes:

1. **Indicator doesn't follow sphere:**
   - Recheck calculations and parameters
   - Verify Part Kinematics Z Reference is correct
   - Check centerline values were entered correctly

2. **Large indicator runout:**
   - Check spindle for out-of-spec runout (Row 36 auto-check)
   - Inspect reference tool for damage
   - Verify retention knob is tight
   - Check for debris on tool taper

3. **Inconsistent measurements:**
   - Ensure all surfaces are clean (sphere, magnetic base, table face)
   - Check for table flatness and cleanliness
   - Verify magnetic base is secure
   - Check indicator for backlash or damage

4. **Verification program failures:**
   - Confirm tool #1 length is correctly calibrated
   - Verify all parameters entered in correct units (metric)
   - Check that rotary axes leadscrew maps are OFF during measurement
   - Ensure proper clamp/unclamp timing settings

5. **Different values between procedures:**
   - VMX sheet is simplified field tool
   - Full BC Calculator has more comprehensive workflow
   - Use full procedure for initial calibration
   - Use VMX sheet for field checks and quick recalibration

---

## Workflow Summary

### Initial Calibration (Use Full Procedure)

1. **Preparation** (30 min)
   - Backup configuration
   - Check prerequisites (software version, parameters)
   - Inspect and clean all tooling
   - Verify hydraulic pressure and axis balance

2. **Tool and Device Setup** (45 min)
   - Install master reference tool
   - Calibrate test indicator
   - Set up tool setter / compression gauge
   - Mount precision sphere on table

3. **Part Kinematics Z Reference** (20 min)
   - Indicate sphere top in X, Y, Z iteratively
   - Record Machine Z position
   - Store in control parameters

4. **B-Axis Centerline Measurement** (60 min)
   - Master reference tool measurements at B±90°
   - Traveling indicator measurements with sphere
   - Calculate centerline X and Z
   - Enter values into control

5. **C-Axis Centerline Measurement** (60 min)
   - Indicator measurements at C0, 90, 180, 270
   - Calculate centerline X and Y
   - Enter values into control

6. **Verification Programs** (90 min)
   - Run C-axis verification program
   - Run B-axis verification program
   - Analyze results
   - Iterate if needed

7. **Accuracy Tests** (120 min)
   - 3+2 accuracy cutting test
   - 5-axis cutting test
   - Measure test parts
   - Document results

**Total Time: ~8 hours**

### Field Recalibration (Use VMX Sheet)

1. **Quick Check** (15 min)
   - Verify machine warm-up
   - Check existing centerline values
   - Run abbreviated verification

2. **B-Axis Recal** (45 min)
   - Reference tool measurements
   - Sphere measurements
   - VMX spreadsheet calculations
   - Update control parameters

3. **Verification** (30 min)
   - Run verification programs
   - Confirm accuracy within spec

**Total Time: ~90 minutes**

---

## Mathematical Relationships

### Unit Conversions
```
1 inch = 25.4 mm
0.0001 inch = 0.00254 mm (indicator resolution)
```

### Centerline Formulas (from VMX sheet)

**Table Top Position Chain:**
```
Z_table_top = (Tool_Z_calc - Compression_gauge) - Tool_length
            = B6 - B2
            = (B5 - B4) - B2
```

**Traveling Indicator Chain:**
```
Indicator_gauge_length = (Indicator_Z_cal - Gauge_block) - Z_table_top
                       = E4 - B7
                       = (E2 - E3) - B7
```

**B Centerline X:**
```
B_centerline_X = (Z_table_top_at_B-90 - Z_table_top_at_B+90) / 2
               = (B14 - B18) / 2
               = ((B12 - B13) - (B16 - B17)) / 2
```

**B Centerline Z:**
```
B_centerline_Z = (X_at_B+90 - X_at_B-90) / 2 - Indicator_length - Sphere_radius
               = (B26 - B25) / 2 - E5 - E6
```

### Geometric Interpretation

The formulas implement a **two-point diameter measurement** technique:

- Measuring at opposite rotary positions (±90° or 0°/180°) gives the diameter of the circular arc
- Dividing by 2 gives the radius (centerline offset)
- Additional corrections account for tool/indicator geometry and reference offsets

This is more accurate than single-point measurements and averages out random errors.

---

## Document Control

**Original Source:** SR Centerline Measurement Procedure (Hurco Engineering Document)
**Target Machine:** VMX series with SR (Swivel Rotate) table configuration
**Software Version:** Requires WinMax control v8.1.4 or newer
**Revision Tracking:** See "Revisions" sheet in procedure file

**Analysis Created:** 2026-07-24
**Analyst:** Fox (AI Systems Developer)
**Extracted From:**
- SR Centerline Measurement Procedure.xlsx (7 sheets, 382 rows in main calculator)
- VMX SR Centerline Data Calculations.xlsx (B-Axis sheet, 28 data rows)
- Formulas and workflow reverse-engineered from XML structure
