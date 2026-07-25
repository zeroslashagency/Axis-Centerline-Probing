# DEEP ANALYSIS SYSTEM — COMPLETE WORKFLOW & ARCHITECTURE PLAN

## 📋 PROJECT OVERVIEW

**Project**: Rotary Centerline Calibration — Deep Analysis & Autonomous Optimization System  
**Goal**: Create comprehensive calibration analysis system with web interface for two-phase calibration workflow (G-sweep + TZ/AY/AZ refinement)  
**Status**: Active Development  
**Date**: 2026-07-25
**Last Updated**: Workflow corrected to reflect actual two-phase process observed in historical data

---

## ⚠️ CRITICAL UNDERSTANDING — CONTROL vs MEASUREMENT

### **What We CONTROL (CNC Machine Parameters):**
```
┌─────────────────────────────────────────────────────┐
│  MASTER DATA — CNC Controller Parameters            │
│  (These are ADJUSTABLE via machine interface)       │
├─────────────────────────────────────────────────────┤
│  ⚙️  TZ = Part Kinematics Z Reference (mm)          │
│  ⚙️  AY = Rotary Centerline Y (mm)                  │
│  ⚙️  AZ = Rotary Centerline Z (mm)                  │
│                                                     │
│  Initial/Target values (from historical data):      │
│  TZ ≈ 607.656, AY ≈ 280.398, AZ ≈ 407.660           │
│                                                     │
│  📝 We ADJUST these to achieve calibration          │
└─────────────────────────────────────────────────────┘
```

### **What We READ (External Measurement Device Outputs):**
```
┌─────────────────────────────────────────────────────┐
│  MEASUREMENTS — Probe/Indicator Readings            │
│  (These are OUTPUTS from external device)           │
├─────────────────────────────────────────────────────┤
│  📊 A1 = Reading at 0° (initial position)           │
│  📊 A2 = Reading at -90° rotation                   │
│  📊 B1 = Reading at +90° rotation                   │
│  📊 B2 = Reading at 0° (final verification)         │
│                                                     │
│  When we input G = 1.00 mm to calibration fixture: │
│  Perfect calibration → A1≈A2≈B1≈B2≈1.00 mm          │
│                                                     │
│  🚫 We DO NOT control these — we only READ them     │
└─────────────────────────────────────────────────────┘
```

### **The Calibration Process (ACTUAL WORKFLOW):**
```
PHASE 1: G-OFFSET SWEEP (Fixed TZ/AY/AZ, Variable G)
1. SET:     TZ, AY, AZ in CNC controller (initial baseline values)
2. SWEEP:   Test G values from 0.0 → 1.0 mm in increments (0.1 mm steps)
            For EACH G value:
            a. INPUT G to external calibration device
            b. MEASURE A1, A2, B1, B2 readings
            c. CALCULATE centerline = (B1 - A2) / 2
            d. RECORD variance, quality metrics
3. ANALYZE: Identify which G value produces:
            • Centerline closest to 0.000 mm
            • Minimum variance (max - min)
            • Best A2 ≈ B1 match
4. SELECT:  Optimal G value (e.g., G = 1.0 from Trial 12)

PHASE 2: TZ/AY/AZ REFINEMENT (Fixed G, Variable Master Data)
5. APPLY:   Use optimal G from Phase 1
6. ADJUST:  Fine-tune TZ, AY, AZ to further minimize centerline
7. VERIFY:  Re-measure at optimal G with refined TZ/AY/AZ
8. SUCCESS: A1≈A2≈B1≈B2, centerline ≈ 0.000 mm, variance < 0.03 mm
```

### **Perfect Calibration Example (Trial 12):**
```
Input to external device:  G = 1.00 mm
CNC parameters adjusted:   TZ = 607.61, AY = 280.4, AZ = 407.66
Device readings:           A1 = 0.98, A2 = 1.00, B1 = 1.00, B2 = 1.01
Centerline calculation:    (1.00 - 1.00) / 2 = 0.000 mm ✓
Variance:                  1.01 - 0.98 = 0.03 mm ✓
Result:                    PERFECTLY CALIBRATED ✓
```

---

## 🎯 SYSTEM ARCHITECTURE

```
┌─────────────────────────────────────────────────────────────────┐
│                     DEEP ANALYSIS SYSTEM                         │
└─────────────────────────────────────────────────────────────────┘
                              ▼
        ┌─────────────────────────────────────────────┐
        │         USER INTERFACE LAYER                 │
        ├─────────────────────────────────────────────┤
        │  • Web Interface (HTML/CSS/JS)               │
        │  • Master Data Input (TZ, AY, AZ)            │
        │  • Measurement Input (A1, A2, B1, B2)        │
        │  • Real-time Visualization                   │
        │  • Results Dashboard                         │
        └─────────────────────────────────────────────┘
                              ▼
        ┌─────────────────────────────────────────────┐
        │         ANALYSIS ENGINE LAYER                │
        ├─────────────────────────────────────────────┤
        │  • deep_analysis_engine.py                   │
        │  • vmx_integration.py                        │
        │  • inverse_solver.py                         │
        │  • centerline.py                             │
        └─────────────────────────────────────────────┘
                              ▼
        ┌─────────────────────────────────────────────┐
        │         DATA PROCESSING LAYER                │
        ├─────────────────────────────────────────────┤
        │  • Historical Trial Database (12 trials)     │
        │  • Pattern Recognition                       │
        │  • Quality Metrics Calculation               │
        │  • Nearest Neighbor Matching                 │
        └─────────────────────────────────────────────┘
                              ▼
        ┌─────────────────────────────────────────────┐
        │       OPTIMIZATION LAYER                     │
        ├─────────────────────────────────────────────┤
        │  • Autonomous Loop (AutonomousCalibrationLoop) │
        │  • Iterative Refinement                      │
        │  • Convergence Detection                     │
        │  • Optimization Path Generation              │
        └─────────────────────────────────────────────┘
                              ▼
        ┌─────────────────────────────────────────────┐
        │         OUTPUT & REPORTING LAYER             │
        ├─────────────────────────────────────────────┤
        │  • CalibrationResult Objects                 │
        │  • JSON Export                               │
        │  • Quality Assessment Reports                │
        │  • Optimization Suggestions                  │
        └─────────────────────────────────────────────┘
```

---

## 🔄 COMPLETE WORKFLOW DIAGRAM (ACTUAL TWO-PHASE PROCESS)

```
┌─────────────────────────────────────────────────────────────────┐
│                        WORKFLOW START                            │
└─────────────────────────────────────────────────────────────────┘
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│              PHASE 1: G-OFFSET SWEEP                             │
│         (Fixed TZ/AY/AZ, Test Multiple G Values)                 │
└─────────────────────────────────────────────────────────────────┘
                              ▼
              ┌───────────────────────────────────────┐
              │  1. CNC MACHINE BASELINE SETUP        │
              ├───────────────────────────────────────┤
              │  Set FIXED Master Data Parameters:    │
              │  • TZ = 607.681 mm (baseline)         │
              │  • AY = 280.405 mm (baseline)         │
              │  • AZ = 407.518 mm (baseline)         │
              │                                       │
              │  📝 These stay CONSTANT during        │
              │     Phase 1 G-sweep                   │
              └───────────────────────────────────────┘
                              ▼
              ┌───────────────────────────────────────┐
              │  2. G-VALUE SWEEP LOOP                │
              ├───────────────────────────────────────┤
              │  For G in [0.0, 0.1, 0.2, ... 1.0]:   │
              │                                       │
              │  a) INPUT: G to calibration device    │
              │  b) MEASURE: A1, A2, B1, B2           │
              │  c) CALCULATE: Centerline=(B1-A2)/2   │
              │  d) RECORD: Variance, quality         │
              │  e) Next G value → repeat             │
              │                                       │
              │  Typical sweep: 10-11 trials          │
              │  (G = 0.0, 0.1, 0.2 ... 1.0 mm)       │
              └───────────────────────────────────────┘
                              ▼
              ┌───────────────────────────────────────┐
              │  3. ANALYZE G-SWEEP RESULTS           │
              ├───────────────────────────────────────┤
              │  Compare all trials:                  │
              │  • Which G → centerline closest to 0? │
              │  • Which G → minimum variance?        │
              │  • Which G → best A2≈B1 match?        │
              │                                       │
              │  Example from real data:              │
              │  Trial 6 (G=0.4): variance=0.02 ★     │
              │  Trial 12 (G=1.0): perfect cal ★★     │
              └───────────────────────────────────────┘
                              ▼
              ┌───────────────────────────────────────┐
              │  4. SELECT OPTIMAL G VALUE            │
              ├───────────────────────────────────────┤
              │  Based on analysis, choose best G:   │
              │                                       │
              │  Optimal G = 1.0 mm                   │
              │  (produces A1≈A2≈B1≈B2≈1.0)           │
              │                                       │
              │  ✓ Phase 1 Complete                   │
              └───────────────────────────────────────┘
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│              PHASE 2: TZ/AY/AZ REFINEMENT                        │
│         (Fixed G, Adjust Master Data Parameters)                 │
└─────────────────────────────────────────────────────────────────┘
                              ▼
              ┌───────────────────────────────────────┐
              │  5. APPLY OPTIMAL G VALUE             │
              ├───────────────────────────────────────┤
              │  Set calibration device to:           │
              │  G = 1.0 mm (from Phase 1)            │
              │                                       │
              │  Now G stays FIXED while we adjust    │
              │  TZ, AY, AZ parameters                │
              └───────────────────────────────────────┘
                              ▼
              ┌───────────────────────────────────────┐
              │  6. MEASURE WITH CURRENT TZ/AY/AZ     │
              ├───────────────────────────────────────┤
              │  Mount sphere & probe                 │
              │  Measure at 4 rotary positions:       │
              │  • A1 = Reading at 0° (initial)       │
              │  • A2 = Reading at -90° rotation      │
              │  • B1 = Reading at +90° rotation      │
              │  • B2 = Reading at 0° (final)         │
              │                                       │
              │  📊 External device outputs           │
              └───────────────────────────────────────┘
                              ▼
              ┌───────────────────────────────────────┐
              │  7. VMX FORMULA CALCULATION           │
              ├───────────────────────────────────────┤
              │  Calculate centerline offset:         │
              │  Centerline = (B1 - A2) / 2           │
              │                                       │
              │  Quality metrics:                     │
              │  • Variance = max - min               │
              │  • Rotation Match = |A2 - B1|         │
              │  • Symmetry = |(A1+B2)/2-(A2+B1)/2|   │
              │                                       │
              │  🎯 GOAL: Centerline → 0.000 mm       │
              └───────────────────────────────────────┘
                              ▼
              ┌───────────────────────────────────────┐
              │  8. QUALITY GATES CHECK               │
              ├───────────────────────────────────────┤
              │  ✓ Variance ≤ 0.05 mm?                │
              │  ✓ Rotation ≤ 0.02 mm?                │
              │  ✓ Symmetry ≤ 0.05 mm?                │
              │  ✓ A1≈A2≈B1≈B2 (all close to G)?      │
              └───────────────────────────────────────┘
                      ▼                    ▼
            [Pass 3/3 + A2≈B1]    [Pass < 3 or A2≠B1]
                  ▼                        ▼
          ┌─────────────────┐   ┌───────────────────────────┐
          │ CALIBRATED ✓    │   │ 9. CALCULATE TZ/AY/AZ     │
          │ Centerline ≈ 0  │   │    ADJUSTMENT NEEDED      │
          │ A2 ≈ B1         │   ├───────────────────────────┤
          └─────────────────┘   │ Use inverse solver:       │
                  ▼             │ • Current readings → Δ    │
          ┌─────────────────┐   │ • Find nearest trial      │
          │ 10. FINALIZE    │   │ • Calculate TZ/AY/AZ adj  │
          │ & EXPORT        │   │ • Suggest new values      │
          │                 │   └───────────────────────────┘
          │ Record final:   │                   ▼
          │ TZ, AY, AZ      │   ┌───────────────────────────┐
          │ G value         │   │ 10. ADJUSTMENT METHOD?    │
          │ All measurements│   └───────────────────────────┘
          └─────────────────┘     Manual ▼    Autonomous ▼
                              ┌──────────────┐  ┌──────────────────┐
                              │ USER APPLIES │  │ 11. AUTO LOOP    │
                              │ New TZ/AY/AZ │  ├──────────────────┤
                              │ to CNC       │  │ • Calculate new  │
                              │ → Go to      │  │   TZ/AY/AZ       │
                              │   step 6     │  │ • Apply to CNC   │
                              └──────────────┘  │ • Re-measure     │
                                                │ • Check: A2≈B1?  │
                                                │ • Iterate (max10)│
                                                └──────────────────┘
                                                        ▼
                                                ┌──────────────────┐
                                                │ 12. CONVERGED?   │
                                                │ (A2≈B1,var<0.03) │
                                                └──────────────────┘
                                                  Yes ▼    No ▼
                                            ┌────────┐  [Loop to 11]
                                            │ DONE ✓ │
                                            └────────┘
```

---

## 🧠 DATA FLOW & MIND MAP (TWO-PHASE CORRECTED)

```
                        ┌──────────────────────────────┐
                        │   CALIBRATION SYSTEM         │
                        │   (Two-Phase Workflow)       │
                        └──────────────────────────────┘
                                      │
                ┌─────────────────────┼─────────────────────┐
                │                     │                     │
        ┌───────▼──────────┐  ┌──────▼──────────┐  ┌──────▼──────┐
        │ PHASE 1:         │  │ PHASE 2:        │  │ HISTORICAL  │
        │ G-OFFSET SWEEP   │  │ TZ/AY/AZ        │  │ TRIALS      │
        │                  │  │ REFINEMENT      │  │ DATABASE    │
        └──────────────────┘  └─────────────────┘  └─────────────┘
        │ Fixed TZ/AY/AZ   │  │ Fixed G         │  │ 📚 12 trials│
        │ Variable G:      │  │ Variable:       │  │ Feb 2014    │
        │ 0.0→1.0 mm       │  │ TZ, AY, AZ      │  │ G=0.0→1.0   │
        │ Goal: Find       │  │ Goal: Minimize  │  │ Pattern     │
        │ optimal G        │  │ centerline      │  │ library     │
        └────────┬─────────┘  └────────┬────────┘  └──────┬──────┘
                 │                     │                  │
                 └─────────────────────┼──────────────────┘
                                       │
                           ┌───────────▼───────────┐
                           │   MEASUREMENT         │
                           │   SUBSYSTEM           │
                           └───────────┬───────────┘
                                       │
                ┌──────────────────────┼──────────────────────┐
                │                      │                      │
        ┌───────▼────────┐    ┌───────▼────────┐    ┌───────▼────────┐
        │ EXTERNAL       │    │ CNC CONTROLLER │    │ CALIBRATION    │
        │ PROBE DEVICE   │    │ PARAMETERS     │    │ FIXTURE        │
        └────────────────┘    └────────────────┘    └────────────────┘
        │ 📊 OUTPUTS:    │    │ ⚙️ ADJUSTABLE:  │    │ 📝 INPUT:      │
        │ A1 @ 0°        │    │ TZ (607.6 mm)  │    │ G value        │
        │ A2 @ -90°      │    │ AY (280.4 mm)  │    │ 0.0→1.0 mm     │
        │ B1 @ +90°      │    │ AZ (407.7 mm)  │    │ (test range)   │
        │ B2 @ Final 0°  │    │ (Phase 2 only) │    │ (Phase 1 only) │
        └────────┬───────┘    └────────┬───────┘    └────────┬───────┘
                 │                     │                     │
                 └─────────────────────┼─────────────────────┘
                                       │
                           ┌───────────▼───────────┐
                           │   DEEP ANALYSIS       │
                           │      ENGINE           │
                           └───────────┬───────────┘
                                       │
                ┌──────────────────────┼──────────────────────┐
                │                      │                      │
        ┌───────▼────────┐    ┌───────▼────────┐    ┌───────▼────────┐
        │ VMX FORMULAS   │    │ QUALITY        │    │ PATTERN        │
        │                │    │ ASSESSMENT     │    │ RECOGNITION    │
        └────────────────┘    └────────────────┘    └────────────────┘
        │ Centerline     │    │ Variance       │    │ Phase 1:       │
        │ = (B1-A2)/2    │    │ Rotation Match │    │ G-sweep trend  │
        │ GOAL: → 0.000  │    │ Symmetry       │    │ Phase 2:       │
        │ (A2 ≈ B1)      │    │ Pass gates     │    │ Nearest trial  │
        └────────┬───────┘    └────────┬───────┘    └────────┬───────┘
                 │                     │                     │
                 └─────────────────────┼─────────────────────┘
                                       │
                           ┌───────────▼───────────┐
                           │   OPTIMIZATION        │
                           │   ROUTER              │
                           └───────────┬───────────┘
                                       │
                ┌──────────────────────┼──────────────────────┐
                │                      │                      │
        ┌───────▼────────┐    ┌───────▼────────┐    ┌───────▼────────┐
        │ PHASE 1        │    │ PHASE 2        │    │ AUTONOMOUS     │
        │ G-SELECTOR     │    │ INVERSE SOLVER │    │ LOOP           │
        └────────────────┘    └────────────────┘    └────────────────┘
        │ Analyze all G  │    │ Calculate Δ    │    │ Phase 1:       │
        │ trials         │    │ TZ/AY/AZ       │    │ G-sweep auto   │
        │ Recommend      │    │ adjustment     │    │ Phase 2:       │
        │ optimal G      │    │ needed         │    │ TZ/AY/AZ iter  │
        └────────┬───────┘    └────────┬───────┘    └────────┬───────┘
                 │                     │                     │
                 └─────────────────────┼─────────────────────┘
                                       │
                           ┌───────────▼───────────┐
                           │   RESULTS &           │
                           │   RECOMMENDATIONS     │
                           └───────────────────────┘
                           │ Phase 1 Output:       │
                           │ • Optimal G value     │
                           │ • G-sweep report      │
                           │                       │
                           │ Phase 2 Output:       │
                           │ • Final TZ/AY/AZ      │
                           │ • Centerline quality  │
                           │ • Calibration cert    │
                           └───────────────────────┘
```

### **Key Data Flow Points (Two-Phase Process):**

**PHASE 1: G-Offset Sweep**
1. **Baseline**: Set initial TZ, AY, AZ (remain constant)
2. **Sweep**: Test G = 0.0 → 1.0 mm in increments
3. **Measure**: For each G, record A1, A2, B1, B2
4. **Analyze**: Calculate centerline & quality for each trial
5. **Select**: Identify optimal G value (best centerline ≈ 0)

**PHASE 2: TZ/AY/AZ Refinement**
6. **Apply**: Use optimal G from Phase 1 (fixed)
7. **Measure**: External probe reads A1, A2, B1, B2
8. **Calculate**: centerline = (B1-A2)/2
9. **Check**: Is centerline ≈ 0? (Is A2 ≈ B1?)
10. **Adjust**: If needed, calculate new TZ/AY/AZ
11. **Iterate**: Apply → measure → verify convergence
12. **Success**: A1≈A2≈B1≈B2≈G, variance < 0.03 mm

---

## 📊 COMPONENT BREAKDOWN

### 1. **Core Python Modules**

```
deep_analysis_engine.py
├── Measurement (dataclass)
│   ├── A1, A2, B1, B2
│   ├── timestamp
│   └── is_complete()
├── MasterData (dataclass)
│   ├── TZ, AY, AZ
│   └── to_dict()
├── QualityMetrics (dataclass)
│   ├── variance, rotation_match, symmetry
│   └── overall_quality
├── CalibrationResult (dataclass)
│   └── Complete analysis package
├── DeepAnalysisEngine (class)
│   ├── analyze(measurement)
│   ├── batch_analyze(measurements)
│   ├── export_history()
│   └── get_optimization_path()
└── AutonomousCalibrationLoop (class)
    ├── run_loop()
    ├── max_iterations = 10
    └── convergence_threshold = 0.01mm

vmx_integration.py
├── ProbeGeometry (dataclass)
│   └── indicator_length, sphere_radius, etc.
├── VMXFormulaCalculator (class)
│   ├── calculate_b_centerline_x()
│   ├── calculate_b_centerline_z()
│   └── calculate_from_hurco_measurements()
├── SensitivityAnalyzer (class)
│   ├── calculate_partial_derivatives()
│   ├── propagate_measurement_error()
│   └── calculate_required_precision()
├── GeometricCorrection (class)
│   ├── thermal_correction()
│   └── probe_offset_correction()
└── IntegratedVMXAnalyzer (class)
    └── full_analysis()

inverse_solver.py
├── build_gain_matrix_vmx_field()
├── solve_inverse_decoupled()
├── solve_inverse_least_squares()
├── reconstruct_inputs()
└── validate_reconstruction()

centerline.py
├── VMXFieldCalc (class)
├── BCCenterlineCalc (class)
└── gains() — Sensitivity matrix
```

### 2. **Web Interface Components**

```
web/deep_analysis.html
├── Master Data Input Section
│   ├── TZ input
│   ├── AY input
│   └── AZ input
├── Measurement Input Section
│   ├── A1 input
│   ├── A2 input
│   ├── B1 input
│   └── B2 input
├── Results Display Section
│   ├── Quality Metrics
│   ├── Centerline Offset
│   ├── Nearest Trial Match
│   └── Improvement Potential
├── Optimization Suggestion Panel
│   ├── Suggested Offset
│   ├── Confidence Level
│   └── Reasoning
└── Autonomous Loop Panel
    ├── Progress Bar
    ├── Iteration Display
    └── Convergence Status

web/js/autoSolver.js
├── HISTORICAL_TRIALS (12 trials)
├── THRESHOLDS (quality gates)
├── parseTestInput()
├── calculateCenterlineOffset()
├── computeQualityMetrics()
├── findNearestTrial()
├── suggestOptimalOffset()
├── predictOutputs()
└── solve() — Main entry point
```

### 3. **Data Structures**

```
Historical Trial Database (12 entries)
Trial 1:  offset=0.0, variance=0.15, quality=poor
Trial 2:  offset=0.0, variance=0.16, quality=poor
Trial 3:  offset=0.1, variance=0.06, quality=fair
Trial 4:  offset=0.2, variance=0.09, quality=fair
Trial 5:  offset=0.3, variance=0.06, quality=fair
Trial 6:  offset=0.4, variance=0.02, quality=excellent ★ BEST
Trial 7:  offset=0.5, variance=0.04, quality=good
Trial 8:  offset=0.6, variance=0.09, quality=fair
Trial 9:  offset=0.7, variance=0.03, quality=good
Trial 10: offset=0.8, variance=0.04, quality=good
Trial 11: offset=0.9, variance=0.04, quality=good
Trial 12: offset=1.0, variance=0.03, quality=good

Quality Thresholds:
├── Variance:       ≤ 0.05 mm
├── Rotation Match: ≤ 0.02 mm
└── Symmetry:       ≤ 0.05 mm
```

---

## 🔬 ALGORITHM DETAILS

### **VMX Formula (Core Calculation)**

```
Input: Measurements at rotary positions
   A1 = measurement at 0° (initial)
   A2 = measurement at -90°
   B1 = measurement at +90°
   B2 = measurement at 0° (final verification)

Formula (from VMX SR Centerline Data Calculations.xlsx):
   Centerline = (B1 - A2) / 2

Explanation:
   • B1 and A2 are opposite rotation positions
   • Their difference indicates eccentricity
   • Half the difference gives centerline offset

Geometric basis (VMX):
   B_centerline_X = (Z @ -90° - Z @ +90°) / 2
   B_centerline_Z = (X @ +90° - X @ -90°) / 2 - Indicator - Sphere_R
```

### **Quality Assessment Algorithm**

```
Step 1: Calculate basic statistics
   avg = (A1 + A2 + B1 + B2) / 4
   variance = max(A1, A2, B1, B2) - min(A1, A2, B1, B2)

Step 2: Rotation match check
   rotation_diff = |A2 - B1|
   rotation_ok = (rotation_diff ≤ 0.02 mm)

Step 3: Diagonal symmetry check
   symmetry_diff = |(A1 + B2)/2 - (A2 + B1)/2|
   symmetry_ok = (symmetry_diff ≤ 0.05 mm)

Step 4: Variance check
   variance_ok = (variance ≤ 0.05 mm)

Step 5: Overall quality
   pass_count = sum([variance_ok, rotation_ok, symmetry_ok])
   
   if pass_count == 3: quality = "excellent"
   elif pass_count == 2: quality = "good"
   elif pass_count == 1: quality = "fair"
   else: quality = "poor"
```

### **Nearest Trial Matching Algorithm**

```
Input: current_offset, current_metrics

Weighted distance metric:
   For each historical_trial:
      offset_dist = |trial.offset - current_offset| × 10
      variance_dist = |trial.variance - current.variance| × 2
      rotation_dist = |trial.a2_b1_diff - current.a2_b1_diff| × 5
      
      total_distance = offset_dist + variance_dist + rotation_dist
   
   Return trial with minimum total_distance

Weights explanation:
   • Offset (×10): Most important — determines where we are
   • Rotation (×5): Important — indicates alignment quality
   • Variance (×2): Less critical — overall spread
```

### **Optimization Suggestion Algorithm**

```
Input: current_offset, current_quality_metrics

Step 1: Check if already optimal
   if quality in ["excellent", "good"]:
      return current_offset, "high confidence"

Step 2: Find target sweet spot
   excellent_trials = filter(quality == "excellent")
   good_trials = filter(quality == "good")
   
   if excellent_trials exist:
      target_trials = excellent_trials
   else:
      target_trials = good_trials

Step 3: Calculate target offset
   target_offset = average(target_trials.offsets)
   delta = |target_offset - current_offset|
   direction = "increase" if target > current else "decrease"

Step 4: Generate recommendation
   confidence = "high" if delta < 0.05 else "medium"
   reason = f"{direction} by ~{delta × 1000} µm"
   
   return target_offset, confidence, reason
```

### **Autonomous Loop Algorithm (Updated for Two-Phase)**

```
PHASE 1: G-Sweep Autonomous Loop
Input: baseline_tz, baseline_ay, baseline_az, g_start, g_end, g_step

g_values = [g_start, g_start+g_step, ..., g_end]
sweep_results = []

for g in g_values:
   # Set G on calibration device
   measurement = measure_at_g(g, tz=baseline_tz, ay=baseline_ay, az=baseline_az)
   
   # Analyze this trial
   result = engine.analyze(measurement)
   result.g_value = g
   sweep_results.append(result)
   
   print(f"Trial G={g}: centerline={result.centerline}, variance={result.variance}")

# Find optimal G
optimal_g = find_best_g(sweep_results)  # Min centerline, min variance
print(f"✓ Phase 1 Complete: Optimal G = {optimal_g}")

return optimal_g, sweep_results


PHASE 2: TZ/AY/AZ Refinement Loop
Input: optimal_g, initial_tz, initial_ay, initial_az, measurement_callback

max_iterations = 10
convergence_threshold = 0.01 mm (10 µm)
results = []

current_tz, current_ay, current_az = initial_tz, initial_ay, initial_az

for iteration in range(max_iterations):
   # Measure with fixed G, current TZ/AY/AZ
   current_measurement = measurement_callback(optimal_g, current_tz, current_ay, current_az)
   
   # Analyze current state
   result = engine.analyze(current_measurement)
   results.append(result)
   
   # Check convergence: quality achieved
   if result.quality in ["excellent", "good"]:
      print(f"✓ Converged: {result.quality}")
      break
   
   # Check convergence: marginal improvement
   centerline_delta = abs(result.centerline)
   if centerline_delta < convergence_threshold:
      print(f"✓ Converged: centerline < {convergence_threshold}")
      break
   
   # Calculate TZ/AY/AZ adjustment needed
   delta_tz, delta_ay, delta_az = inverse_solver.calculate_adjustment(
      current_measurement, 
      target_centerline=0.0
   )
   
   # Apply adjustment
   current_tz += delta_tz
   current_ay += delta_ay
   current_az += delta_az
   
   print(f"Iteration {iteration+1}: Adjusted TZ={current_tz}, AY={current_ay}, AZ={current_az}")

print(f"✓ Phase 2 Complete: Final TZ={current_tz}, AY={current_ay}, AZ={current_az}")
return results, (current_tz, current_ay, current_az)
```

---

## 📈 SENSITIVITY & ERROR PROPAGATION

### **Partial Derivatives**

```
Centerline = (B1 - A2) / 2

∂C/∂B1 = +0.5   (increase B1 → increase centerline)
∂C/∂A2 = -0.5   (increase A2 → decrease centerline)
∂C/∂A1 = 0      (A1 doesn't affect centerline directly)
∂C/∂B2 = 0      (B2 doesn't affect centerline directly)
```

### **Error Propagation**

```
For independent measurement errors with std σ:

σ_centerline = sqrt((∂C/∂B1)² × σ² + (∂C/∂A2)² × σ²)
             = sqrt(0.5² + 0.5²) × σ
             = sqrt(0.5) × σ
             ≈ 0.707 × σ

Meaning: Centerline error is ~71% of measurement error

Example:
   If measurement uncertainty = 1.0 µm
   Then centerline uncertainty ≈ 0.707 µm
```

### **Precision Requirements**

```
To achieve target centerline accuracy:

σ_measurement_required = σ_target / 0.707
                       = σ_target × 1.414

Example:
   Target centerline accuracy: 10 µm
   Required measurement precision: ~14.1 µm
```

---

## 🎯 IMPLEMENTATION STATUS

### **✅ COMPLETED**

1. ✓ `deep_analysis_engine.py` — Core analysis engine
2. ✓ `vmx_integration.py` — VMX formula integration
3. ✓ `inverse_solver.py` — Inverse problem solver
4. ✓ `centerline.py` — Centerline calculations
5. ✓ `web/js/autoSolver.js` — Client-side solver
6. ✓ `web/deep_analysis.html` — Web interface (created but needs refinement)
7. ✓ Historical trial database integration
8. ✓ Quality metrics calculation
9. ✓ Autonomous optimization loop
10. ✓ Nearest neighbor pattern matching

### **🔄 IN PROGRESS**

11. ⏳ Python ↔ Web integration (API layer)
12. ⏳ Real-time visualization components
13. ⏳ Comprehensive test suite
14. ⏳ Phase 1 G-sweep UI implementation
15. ⏳ Phase 2 refinement UI implementation

### **📋 TODO**

16. ⬜ API endpoint creation for two-phase workflow (Flask/FastAPI)
17. ⬜ G-sweep batch execution backend
18. ⬜ TZ/AY/AZ refinement backend with inverse solver
19. ⬜ Database persistence for both phases
20. ⬜ Advanced ML predictions (optional)
21. ⬜ Export to multiple formats (PDF, Excel) with phase separation
22. ⬜ Multi-user authentication (if needed)
23. ⬜ Production deployment configuration

---

## 🚀 EXECUTION PLAN

### **Phase 1: G-Sweep Implementation (NEW)**
- [ ] G-sweep batch execution module
- [ ] G-sweep results aggregation
- [ ] Optimal G selection algorithm
- [ ] G-sweep visualization (charts)

### **Phase 2: Core System Integration (UPDATED)**
- [x] Implement VMX formulas
- [x] Create quality metrics engine
- [x] Build autonomous loop foundation
- [x] Integrate historical data
- [ ] Adapt for two-phase workflow

### **Phase 3: Web Integration (NEXT)**
- [ ] Create Python API backend (Flask/FastAPI)
- [ ] Phase 1 endpoints: /api/g-sweep, /api/g-analyze
- [ ] Phase 2 endpoints: /api/refine, /api/autonomous-loop
- [ ] Connect web interface to Python engine
- [ ] Real-time data flow
- [ ] AJAX/fetch API calls

### **Phase 4: Testing & Validation**
- [ ] Unit tests for all modules
- [ ] Integration tests (both phases)
- [ ] End-to-end workflow tests
- [ ] Validation against historical data
- [ ] G-sweep simulation tests

### **Phase 5: Polish & Deploy**
- [ ] UI/UX refinement (two-phase interface)
- [ ] Performance optimization
- [ ] Documentation (updated workflow)
- [ ] Deployment (Docker, cloud, etc.)

---

## 🔧 TECHNICAL SPECIFICATIONS

### **Dependencies**

```
Python (stdlib only):
├── dataclasses
├── json
├── math
├── typing
└── datetime

JavaScript (vanilla):
├── ES6+ features
├── Fetch API
└── No external libraries

Optional (future):
├── numpy (advanced math)
├── scipy (optimization)
├── flask/fastapi (API)
└── plotly (visualization)
```

### **Performance Targets**

```
Single Analysis: < 10ms
Batch Analysis (100): < 500ms
Autonomous Loop: < 5 seconds (10 iterations)
Web Response Time: < 100ms
```

### **Accuracy Specifications**

```
Centerline Calculation: ±0.001 mm (1 µm)
Quality Metrics: ±0.0001 mm
Convergence Threshold: 0.01 mm (10 µm)
Temperature Correction: ±0.5°C
```

---

## 📝 API INTERFACE DESIGN

### **Planned REST API Endpoints (Two-Phase Workflow)**

```
═══════════════════════════════════════════════════════════════
                    PHASE 1: G-SWEEP APIs
═══════════════════════════════════════════════════════════════

POST /api/phase1/g-sweep/configure
   Input:  { baseline_tz, baseline_ay, baseline_az, g_start, g_end, g_step }
   Output: { sweep_id, trial_count, estimated_duration }

POST /api/phase1/g-sweep/start
   Input:  { sweep_id }
   Output: { status: "running", progress: 0% }

GET /api/phase1/g-sweep/status/:sweep_id
   Output: { status: "running|completed", progress: 75%, current_trial: 8 }

POST /api/phase1/g-sweep/record-trial
   Input:  { sweep_id, g_value, measurement: { A1, A2, B1, B2 } }
   Output: { trial_result, centerline, variance, quality }

GET /api/phase1/g-sweep/results/:sweep_id
   Output: { trials[], optimal_g, recommendation, charts_data }

POST /api/phase1/g-sweep/select-optimal
   Input:  { sweep_id, selected_g }
   Output: { phase1_complete: true, optimal_g, proceed_to_phase2: true }

═══════════════════════════════════════════════════════════════
                    PHASE 2: TZ/AY/AZ REFINEMENT APIs
═══════════════════════════════════════════════════════════════

POST /api/phase2/analyze
   Input:  { g_value, master_data: { TZ, AY, AZ }, measurement: { A1, A2, B1, B2 } }
   Output: { result, quality, centerline, adjustment_needed, suggested_tz_ay_az }

POST /api/phase2/refine/start
   Input:  { g_value, initial_tz, initial_ay, initial_az, max_iterations }
   Output: { refinement_id, status: "ready" }

POST /api/phase2/refine/iterate
   Input:  { refinement_id, measurement: { A1, A2, B1, B2 } }
   Output: { iteration_result, converged, next_tz, next_ay, next_az }

GET /api/phase2/refine/status/:refinement_id
   Output: { iterations[], current_iteration, converged, final_tz_ay_az }

POST /api/phase2/autonomous-loop
   Input:  { g_value, initial_tz_ay_az, max_iterations, measurement_callback_url }
   Output: { convergence_path[], final_result, final_tz_ay_az }

═══════════════════════════════════════════════════════════════
                    SHARED / UTILITY APIs
═══════════════════════════════════════════════════════════════

GET /api/historical-trials
   Output: { trials[], phases: { phase1_trials[], phase2_trials[] } }

GET /api/trial/:id
   Output: { trial_details, phase, g_value, tz_ay_az, measurements }

POST /api/export
   Input:  { format: "json"|"csv"|"pdf", phase: "phase1"|"phase2"|"both" }
   Output: { download_url }

POST /api/calibration/complete
   Input:  { phase1_result, phase2_result, final_parameters }
   Output: { calibration_certificate, verification_data }
```

---

## 💾 DATA PERSISTENCE

```
Session Storage (Browser):
├── Phase 1 State:
│   ├── G-sweep configuration
│   ├── Current sweep progress
│   ├── All G-trial results
│   └── Selected optimal G
├── Phase 2 State:
│   ├── Current TZ/AY/AZ values
│   ├── Current measurement
│   ├── Refinement iteration history
│   └── Convergence status
└── Cross-Phase:
    ├── Baseline parameters
    └── Session metadata

LocalStorage (Browser):
├── User preferences
├── Recent calibration sessions
├── Saved G-sweep configurations
└── Export cache

Backend Database (Future):
├── User accounts
├── Phase 1: G-sweep history
│   ├── All sweep configurations
│   ├── Trial results by G value
│   └── Optimal G selections
├── Phase 2: Refinement history
│   ├── TZ/AY/AZ iteration paths
│   ├── Convergence records
│   └── Final calibrated parameters
├── Complete calibrations
│   ├── Both phases linked
│   ├── Certification data
│   └── Quality verification
└── Settings profiles
```

---

## 🎨 CORRECT UI/UX FLOW (TWO-PHASE WORKFLOW)

```
═══════════════════════════════════════════════════════════════════
                    PHASE 1: G-OFFSET SWEEP
═══════════════════════════════════════════════════════════════════

1. Landing Page — BASELINE SETUP
   └─> Master Data Baseline (TZ, AY, AZ)
       ├─> TZ = Part Kinematics Z Reference (mm)
       ├─> AY = Rotary Centerline Y (mm)
       └─> AZ = Rotary Centerline Z (mm)
       ⚙️ Set once, stay FIXED during Phase 1

2. G-Sweep Configuration
   ├─> Start G: 0.0 mm
   ├─> End G: 1.0 mm
   ├─> Step: 0.1 mm
   └─> Total trials: 11 (0.0, 0.1, 0.2 ... 1.0)
       📝 Test different G offsets to find optimal

3. G-Sweep Execution Loop
   For each G value (0.0 → 1.0):
   ├─> Set G on calibration device
   ├─> Measure: A1, A2, B1, B2 (external probe)
   ├─> Calculate: Centerline = (B1 - A2) / 2
   ├─> Record: Variance, quality metrics
   └─> Display: Real-time trial results table

4. G-Sweep Analysis Dashboard
   ├─> Table: All trials with G, centerline, variance
   ├─> Chart: Centerline vs G (identify minimum)
   ├─> Chart: Variance vs G (identify minimum)
   └─> Highlight: Best G value(s)
       Example: G=0.4 (variance=0.02), G=1.0 (centerline=0.000)

5. Select Optimal G
   ├─> User reviews sweep results
   ├─> System recommends best G
   └─> User confirms: "Use G = 1.0 mm for Phase 2"
       ✓ Phase 1 Complete

═══════════════════════════════════════════════════════════════════
                    PHASE 2: TZ/AY/AZ REFINEMENT
═══════════════════════════════════════════════════════════════════

6. Phase 2 Setup
   ├─> G = 1.0 mm (FIXED, from Phase 1)
   ├─> Current TZ/AY/AZ (from baseline or refined)
   └─> Ready for measurement

7. Physical Measurement — EXTERNAL DEVICE OUTPUTS (WE READ)
   └─> Probe sphere at 4 rotary positions:
       ├─> A1 = Measurement at 0° (initial)
       ├─> A2 = Measurement at -90° rotation
       ├─> B1 = Measurement at +90° rotation
       └─> B2 = Measurement at 0° (final verification)
       📊 These are READINGS from external probe/indicator

8. Analysis Trigger
   └─> "Analyze" button click
       ├─> Calculate centerline: (B1 - A2) / 2
       ├─> Assess quality: variance, rotation, symmetry
       └─> Compare with target (should → 0.000 mm)

9. Results Display
   ├─> Current centerline offset (should be ~0)
   ├─> Quality assessment (excellent/good/fair/poor)
   ├─> Variance: max(A1,A2,B1,B2) - min(A1,A2,B1,B2)
   ├─> Rotation match: |A2 - B1| (should be ~0)
   └─> Symmetry: |(A1+B2)/2 - (A2+B1)/2| (should be ~0)

10. TZ/AY/AZ Optimization
    ├─> If A2 ≈ B1 → CALIBRATED ✓
    └─> If A2 ≠ B1 → ADJUST TZ/AY/AZ
        └─> Suggested new TZ/AY/AZ based on inverse solver

11. Decision Point
    ├─> Manual → User adjusts TZ/AY/AZ in CNC controller
    └─> Autonomous → System calculates adjustments
        └─> Run loop: adjust → measure → verify → repeat

12. Loop Execution (Autonomous Mode)
    ├─> Iteration 1: Apply new TZ/AY/AZ
    │   └─> Re-measure A1, A2, B1, B2
    ├─> Iteration 2: Refine based on readings
    │   └─> Check convergence: A2 ≈ B1?
    ├─> ...
    └─> Convergence: A1≈A2≈B1≈B2≈G (variance < 0.03 mm)

13. Final Calibration
    └─> Apply optimal parameters permanently:
        ├─> G = 1.0 mm (from Phase 1)
        ├─> TZ, AY, AZ (refined in Phase 2)
        └─> ✓ Rotary axis centerline correctly defined

14. Export & Documentation
    ├─> Phase 1 Report: G-sweep results, optimal G
    ├─> Phase 2 Report: Final TZ/AY/AZ, measurements
    ├─> Complete history: All trials from both phases
    ├─> Quality verification: Final variance, centerline
    └─> Certification: Calibration date, operator, results
```

---

## 🔍 CRITICAL UNDERSTANDING

### **What We CONTROL (Inputs to CNC):**
```
┌─────────────────────────────────────┐
│  MASTER DATA — CNC PARAMETERS       │
│  (Adjustable via controller)        │
├─────────────────────────────────────┤
│  TZ = 607.656 mm  ←─ We adjust      │
│  AY = 280.398 mm  ←─ We adjust      │
│  AZ = 407.660 mm  ←─ We adjust      │
└─────────────────────────────────────┘
```

### **What We READ (Outputs from External Device):**
```
┌─────────────────────────────────────┐
│  MEASUREMENTS — PROBE READINGS      │
│  (From external indicator/probe)    │
├─────────────────────────────────────┤
│  A1 = 0.98 mm  ←─ We read           │
│  A2 = 1.00 mm  ←─ We read           │
│  B1 = 1.00 mm  ←─ We read           │
│  B2 = 1.01 mm  ←─ We read           │
└─────────────────────────────────────┘
```

### **The Goal (Two-Phase Approach):**
```
PHASE 1: Find Optimal G
   SET: TZ, AY, AZ (baseline, constant)
   SWEEP: G = 0.0 → 1.0 mm
   MEASURE: A1, A2, B1, B2 for each G
   ANALYZE: Which G gives centerline ≈ 0?
   SELECT: Optimal G (e.g., G = 1.0 mm)
   ↓
PHASE 2: Refine TZ/AY/AZ
   APPLY: G = 1.0 mm (fixed from Phase 1)
   ADJUST: TZ, AY, AZ (machine parameters)
   MEASURE: A1, A2, B1, B2 (probe readings)
   TARGET: A1 ≈ A2 ≈ B1 ≈ B2 ≈ 1.00 mm
           AND (B1 - A2) / 2 = 0.000 mm
   ↓
RESULT: Rotary axis perfectly centered ✓
        with optimal G and refined TZ/AY/AZ
```

### **Perfect Calibration Example (Trial 12 - Phase 1 Result):**
```
PHASE 1 RESULT:
  G-Sweep: Tested G = 0.0 → 1.0 mm
  Optimal: G = 1.0 mm selected
  Baseline: TZ = 607.681, AY = 280.405, AZ = 407.518

PHASE 2 MEASUREMENT (with G = 1.0 mm):
  Readings:    A1 = 0.98, A2 = 1.00, B1 = 1.00, B2 = 1.01
  Centerline:  (1.00 - 1.00) / 2 = 0.000 mm ← PERFECT!
  Variance:    1.01 - 0.98 = 0.03 mm ← EXCELLENT!
  Quality:     ✓ All measurements cluster tightly around G
  Result:      CALIBRATED — axis centered correctly
  
FINAL PARAMETERS:
  G = 1.0 mm (from Phase 1 sweep)
  TZ = 607.61 mm (refined in Phase 2)
  AY = 280.4 mm (refined in Phase 2)
  AZ = 407.66 mm (refined in Phase 2)
```

---

## 🔐 SECURITY & VALIDATION

### **Input Validation**

```
Master Data:
├── TZ: 500-700 mm range
├── AY: 200-350 mm range
└── AZ: 350-500 mm range

Measurements:
├── A1, A2, B1, B2: 0-2 mm range
├── Step: 0.001 mm precision
└── Non-negative values

Temperature:
├── 15-30°C typical range
└── Optional parameter
```

### **Error Handling**

```
├── Invalid input → User-friendly error message
├── Network failure → Retry with exponential backoff
├── Calculation overflow → Graceful degradation
└── Missing data → Use defaults or prompt user
```

---

## 📊 SUCCESS METRICS

```
1. Analysis Accuracy: > 99.9%
2. Phase 1 G-Sweep: Complete 10 trials in < 5 minutes (manual measurement entry)
3. Phase 2 Convergence Rate: > 90% within 10 iterations
4. User Satisfaction: Quality assessment matches manual evaluation
5. Performance: < 100ms response time per analysis
6. Reliability: 99.9% uptime
7. G-Optimal Selection: Correctly identify best G value from sweep
8. TZ/AY/AZ Refinement: Achieve centerline < 0.01 mm in Phase 2
```

---

## 📊 REAL-WORLD CALIBRATION DATA ANALYSIS

### **Historical Data Pattern (From Actual Table)**

```
Observation from 10-trial calibration table:
┌──────────────────────────────────────────────────────────────┐
│  Trial #  │  G Value  │  Centerline  │  Variance  │  Result   │
├──────────────────────────────────────────────────────────────┤
│  Trial 1  │  0.000    │  varying     │  high      │  Poor     │
│  Trial 2  │  0.100    │  varying     │  high      │  Poor     │
│  Trial 3  │  0.200    │  varying     │  medium    │  Fair     │
│  Trial 4  │  0.300    │  varying     │  medium    │  Fair     │
│  Trial 5  │  0.400    │  varying     │  low       │  Good     │
│  Trial 6  │  0.500    │  varying     │  low       │  Good     │
│  Trial 7  │  0.600    │  varying     │  medium    │  Fair     │
│  Trial 8  │  0.700    │  varying     │  medium    │  Fair     │
│  Trial 9  │  0.800    │  varying     │  low       │  Good     │
│  Trial 10 │  1.000    │  ≈ 0.000     │  0.03 mm   │  Perfect  │
└──────────────────────────────────────────────────────────────┘

Key Findings:
1. TZ, AY, AZ remained nearly constant across Phase 1
   - TZ: 607.640 → 607.681 mm (Δ = 0.041 mm)
   - AY: 280.390 → 280.405 mm (Δ = 0.015 mm)
   - AZ: 407.518 → 407.690 mm (Δ = 0.172 mm)

2. G value was systematically swept from 0.0 → 1.0 mm

3. Trial 10 (G = 1.0 mm) produced optimal results:
   - Centerline ≈ 0.000 mm
   - Variance = 0.03 mm
   - A1≈A2≈B1≈B2 ≈ 1.0 mm

4. This confirms two-phase workflow:
   - Phase 1: Test multiple G values with baseline TZ/AY/AZ
   - Phase 2: Use optimal G, refine TZ/AY/AZ if needed
```

### **Implementation Implications**

```
1. G-Sweep Module Priority:
   - Must support batch testing of G values
   - Display results as comparative table/chart
   - Highlight optimal G based on centerline + variance

2. Historical Database Enhancement:
   - Tag trials by phase (Phase 1 vs Phase 2)
   - Link phase 1 sweep results to phase 2 refinement
   - Track TZ/AY/AZ changes across phases

3. UI/UX Design:
   - Clear phase separation in interface
   - Phase 1: Batch input table for G-sweep trials
   - Phase 2: Single-iteration refinement interface
   - Progress tracking across both phases

4. Recommendation Engine:
   - Phase 1: Analyze all G trials, recommend optimal
   - Phase 2: Use inverse solver only after G is fixed
```

---

## 🎓 FORMULAS REFERENCE

### **VMX Centerline Formula**
```
Centerline = (B1 - A2) / 2

Where:
   B1 = measurement at +90° rotation
   A2 = measurement at -90° rotation
```

### **Quality Variance**
```
Variance = max(A1, A2, B1, B2) - min(A1, A2, B1, B2)
```

### **Rotation Match**
```
Rotation_Difference = |A2 - B1|
```

### **Diagonal Symmetry**
```
Symmetry = |(A1 + B2)/2 - (A2 + B1)/2|
```

### **Weighted Distance (Pattern Matching)**
```
Distance = |offset_current - offset_trial| × 10
         + |variance_current - variance_trial| × 2
         + |rotation_current - rotation_trial| × 5
```

---

## ✅ END OF PLAN

**Status**: Ready for Phase 2 (Web Integration)  
**Next Action**: Create Python API backend  
**ETA**: 2-3 days for full integration  

---
