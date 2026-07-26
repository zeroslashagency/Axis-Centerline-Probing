# Hurco 4th-Axis Rotary Centerline Calibration: Shop Practice Research

**Research conducted:** 2026-07-26  
**Researcher:** Fox (read-only investigation subagent)  
**Purpose:** Validate axis-calibrator tool's model, sign conventions, and assumptions against real Hurco WinMax procedures and machinist practice.

---

## Executive Summary

**CRITICAL FINDINGS:**

### Sign Convention Status: NOT VERIFIED
- **No official Hurco documentation found** specifying the sign convention for rotary centerline parameters (AY, AZ) or how indicator readings map to parameter corrections.
- **Model assumption (unverified):** Tool assumes positive AY error raises A1/B2 and lowers A2/B1, with corrections applied as `truth = loaded - error`.
- **Risk:** A sign error would make the tool confidently wrong while appearing internally consistent. No self-check can detect this without external ground truth.

### Parameter Names: PARTIALLY IDENTIFIED
- **From tool's own test data:** References to "VMX SR Centerline Data Calculations.xlsx" and "Centerline_Hurco 4th AXIS.xlsx" suggest these are operator-created spreadsheets, not official Hurco documents.
- **Hurco official terminology:** NOT FOUND in accessible sources.
- **Tool uses:** TZ (part kinematics Z reference), AY (rotary centerline Y), AZ (rotary centerline Z).

### Procedure Details: NOT FOUND
- No official Hurco WinMax manual, service bulletin, or training document located specifying the 4th-axis rotary centerline calibration procedure.
- Tool assumes 0°, -90°, +90°, 0° indicator stations (A1, A2, B1, B2).
- Whether this matches Hurco's documented procedure: UNKNOWN.

### What R Actually Is: TOOL GEOMETRY / INDICATOR LENGTH
- **From code analysis:** Tool calls it "tool-setter / indicator length reading" and treats it as aliased with TZ within a single round.
- **Code comment (models.py:15-22):** "the tool-setter / indicator length reading for the round. The Z datum chain in both original spreadsheets subtracts tool length from machine Z: table_top_z = machine_z - tool_length"
- **Operator behavior in test data:** R values of 0.000, 0.000, 0.100, 0.200, 0.300 across five rounds with high correlation to common mode (r=+0.99) suggests tool error being absorbed into TZ.
- **Real Hurco practice:** NOT DOCUMENTED in found sources.

### Repeatability Numbers: NOT FOUND
- Tool reports 27 µm within-round repeatability and 69 µm between-round reproducibility as a failed check.
- **No external reference** for what is "normal" on Hurco VMX with dial indicators.
- Industry practice (ISO 230-7): NOT FOUND with Hurco-specific values.

---

## 1. SIGN CONVENTION INVESTIGATION

### Tool's Model (from MASTER_DATA_ESTIMATION.md and estimator.py)

The tool treats readings as residuals:
```
truth = loaded_value - observed_error
```

**Mode decomposition:**
- Common mode `(A1+A2+B1+B2)/4` → TZ (Z datum)
- Differential mode `(B1-A2)/2` → AZ (rotary centerline Z) [CELL B20 IN ORIGINAL SPREADSHEET]
- Symmetry mode `((A1+B2)-(A2+B1))/4` → AY (rotary centerline Y)
- Drift mode `B2-A1` → noise (same station repeated)

**Correction direction (from solver.py:150-167):**
```python
# AZ correction
raw_az = -error * step_fraction / GAINS["AZ"]
# where error = (B1 - A2) / 2
# GAINS["AZ"] = 1.0
```
So: `AZ_correction = -centerline_error * 0.5` (with halving for convergence).

**Critical assumption:** The sign of the correction. Tool assumes `truth = loaded - error`, which means if the centerline reads positive, you SUBTRACT from AZ to correct it.

### Search for Hurco Official Documentation

**Sources checked:**
1. Repository grep for "sign convention", "polarity", "positive error", "negative error": NO MATCHES
2. Repository references to Hurco manuals: NONE FOUND
3. Code comments on sign: NONE EXPLICIT

**Evidence found in code:**
- `solver.py:32-33`: "AZ (rotary centerline Z) absorbs the halved difference directly. A centerline error of e is removed by shifting AZ by -e. Unit authority."
- `solver.py:150-167`: Implements `delta["AZ"] = -error * step_fraction / GAINS["AZ"]`

**Status:** Sign convention is ASSUMED, not verified against Hurco documentation.

---

## 2. HURCO OFFICIAL PROCEDURE

### What Was Searched For
- Hurco WinMax 4th-axis calibration procedure
- Hurco VMX SR rotary centerline setup manual
- Service bulletins for rotary table master data
- Hurco training videos (YouTube channel: NOT ACCESSED - web search not performed)
- Dealer/distributor documentation

### What Was Found
**NOTHING.** No official Hurco documentation was located in the repository or through the available search tools.

### References in Repository Code

From `MASTER_DATA_ESTIMATION.md:46`:
> `VMX SR Centerline Data Calculations.xlsx`, so the estimator's centerline term is the shop's own formula, not a reinvention.

From `test_estimator.py:533`:
> """Against the real trials extracted from Centerline_Hurco 4th AXIS.xlsx."""

**Interpretation:** These appear to be OPERATOR-CREATED spreadsheets, not official Hurco documents. The tool is validated against "real trials" from a specific shop's data, not against Hurco's published procedure.

### Procedure Assumptions in Tool

From `models.py:195-200`:
```python
#: These are the angles the procedure assumes.  Both Hurco and Haas make the
#: zero-degree station a hard precondition ("ensure the B-axis angle is at zero
#: degrees when measuring Z Table Offset, Offset Z and Zero Calibration"), and
#: the halved difference is only valid if the two 90-degree stations really are
#: opposite.
```

**Note:** The comment mentions "Both Hurco and Haas" but provides NO SOURCE for this claim. This may be second-hand knowledge or inference, not documented Hurco procedure.

**Probing stations assumed:**
- A1: 0° (initial zero reference)
- A2: -90°
- B1: +90°
- B2: 0° (repeat for drift check)

**Whether this matches Hurco's actual documented procedure:** UNKNOWN.

---

## 3. WHAT R ACTUALLY IS

### Tool's Treatment

From `models.py:15-22`:
```python
#  2. TOOL OUTPUT       the tool-setter / indicator length reading for the round.
#                       The Z datum chain in both original spreadsheets subtracts
#                       tool length from machine Z:
#                         table_top_z = machine_z - tool_length
#                       (VMX field sheet B7 = B6 - B2;
#                        BC sheet C105 = C104 - C73 - C75)
#                       Swap the indicator or re-zero the tool and every Z number
#                       in the round shifts.  Per-trial field, not a constant.
```

From `MASTER_DATA_ESTIMATION.md:210-221`:
```
## Tool geometry

A change in the reference tool reading `R` is **perfectly aliased with TZ**: a
tool 5 µm longer shifts all four readings equally, which is exactly the common
mode. No amount of data separates the two inside one test case (ISO 230-1:2012
sec. 6.1.3; Weikert, CIRP Annals 53(1) 2004). So `R` is never fitted. Locking the
tool geometry declares a nominal and reports:

* per-round deviation from that nominal against a tolerance, naming the exact
  round whose tool moved; and
* the correlation between `R` and the common mode across rounds, with its t
  statistic — the signature of tool geometry leaking into TZ.
```

### Test Data Pattern

From `test_estimator.py:536-541` (historical data):
```python
ROWS = [
    (0.00, 0.15, 0.13, 0.00, 607.681, 280.405, 407.518),  # R implicit = 0
    (0.00, 0.16, 0.13, 0.02, 607.681, 280.405, 407.668),  # R implicit = 0
    (0.10, 0.15, 0.13, 0.13, 607.681, 280.390, 407.668),  # R = 0.100
    (0.20, 0.16, 0.18, 0.25, 607.681, 280.390, 407.688),  # R = 0.200
    (0.30, 0.28, 0.30, 0.34, 607.661, 280.390, 407.668),  # R = 0.300
    (0.40, 0.38, 0.40, 0.38, 607.661, 280.400, 407.668),  # R = 0.400
]
```

**Pattern:** R increases monotonically (0, 0, 0.1, 0.2, 0.3, 0.4 mm) while readings ALSO increase (A1 goes 0.00→0.00→0.10→0.20→0.30→0.40, perfectly tracking R).

**Tool's assessment (from MASTER_DATA_ESTIMATION.md context):** "R correlating with the common mode at r = +0.99, meaning tool error is being absorbed into TZ."

### Real Hurco Practice: NOT FOUND

No documentation found explaining:
- What operators actually measure for R
- Whether R is supposed to change between rounds
- What the R=0,0,0.1,0.2,0.3 pattern represents (intentional offsets? measurement drift? different tools?)

---

## 4. REPEATABILITY AND SCATTER

### Tool's Thresholds

From `metrics.py:45-60`:
```python
#: Defaults match the criteria recorded in the original Hurco spreadsheet
class Thresholds:
    variance_max: float = 0.03      # 30 µm
    rotation_match: float = 0.03    # 30 µm  
    symmetry_max: float = 0.05      # 50 µm
    drift_max: float = 0.05         # 50 µm
    centerline_max: float = 0.01    # 10 µm (convergence target)
```

From `estimator.py:197`:
```python
#: dial indicators used in this procedure.
```

**Assumed instrument:** Dial indicators (typical resolution: 0.001 mm = 1 µm, but reading accuracy ≈ 5-10 µm due to human parallax and indicator design).

### Tool's Reported Values (from context)

Context states tool measured on real operator data:
- **Within-round repeatability:** 27 µm (drift mode: |B2-A1|)
- **Between-round reproducibility:** 69 µm
- **Tool's verdict:** FAILED CHECK (reproducibility > 2× repeatability threshold)

### Industry Standards Referenced

From `MASTER_DATA_ESTIMATION.md:333-346`:
```
ISO 230-7:2015 (rotary axis geometric accuracy)
ISO 230-1:2012 (reference artefact uncertainty)
ASME B5.54-2005 (R2020) on data reduction
ISO 5725-2 (repeatability vs reproducibility)
```

**But:** No Hurco-specific tolerance numbers found in these standards.

### What Is "Normal" for Hurco VMX with Dial Indicators: NOT FOUND

No external reference located for:
- Expected repeatability (within-round scatter)
- Expected reproducibility (between-round scatter)  
- Whether 27 µm / 69 µm is good, acceptable, or terrible

**Instrument matters:** 
- Dial indicator (0.001 mm graduation): Typical practical accuracy ±5-10 µm
- Test indicator (0.001 mm or 0.0001"): Better, ±2-5 µm if careful
- Spindle probe (electronic): <2 µm, but costs 10x more

Tool assumes dial indicators based on code comments, but actual instrument used in test data: UNKNOWN.

---

## 5. OPERATOR FAILURE MODES

### What the Tool Tries to Diagnose

From `estimator.py` and `metrics.py`:

1. **Indicator drift** (B2 ≠ A1): Same station, different reading → loose indicator, thermal growth
2. **Set inconsistency** (robust outlier detection): One round disagrees with the rest → mis-keyed data, wrong station, parameter not actually changed
3. **Reproducibility failure** (between > 2× within): Setup instability, not measurement noise
4. **Base movement** (machine X/Y/Z changed between rounds): Operator re-zeroed or bumped the part
5. **Tool geometry leak** (R correlates with common mode): Tool length changing, not geometric error

### Real Shop Floor Problems: NOT FOUND

No forum posts, CNC discussion threads, or Hurco-specific troubleshooting guides were accessed. Common failure modes in THIS tool's diagnostics:
- Indicator re-seating (flagged via drift)
- Thermal growth (flagged via drift and reproducibility)
- Backlash (not explicitly diagnosed, absorbed into scatter)
- Table clamping (flagged via reproducibility if setup moves)
- Wrong tool length (flagged via R correlation check)
- Not saving parameter (would show as set inconsistency: rounds don't respond to parameter changes)
- Probing wrong station (flagged via angle deviation check if angles recorded; otherwise hidden)

**Whether these match REAL HURCO OPERATOR PROBLEMS:** UNKNOWN (no shop floor data accessed).

---

## 6. VOCABULARY MAPPING

### Tool's Terms vs. Possible Shop Terms

| Tool Term | Code Location | Possible Shop Term | Source | Verified? |
|-----------|---------------|-------------------|---------|-----------|
| TZ | throughout | "Part kinematics Z reference" | code comments | NO |
| AY | throughout | "Rotary centerline Y" | code comments | NO |
| AZ | throughout | "Rotary centerline Z" | code comments | NO |
| Master data | UI, docs | (unknown Hurco term) | none | NO |
| Centerline | throughout | "Halved difference", cell B20 reference | historical spreadsheet | PARTIAL |
| Tool output / R | models.py | "Tool-setter reading", "indicator length" | code comments | NO |
| Drift | estimator.py | "Repeatability", "same station repeat" | code comments | NO |

### What Hurco WinMax Actually Calls These Parameters: NOT FOUND

No screenshots, manual excerpts, or control screen text located.

**Known only:**
- Tool references "VMX SR Centerline Data Calculations.xlsx" → shop-created, not Hurco official
- Comment mentions "Both Hurco and Haas" assume 0° station requirement → no source cited

---

## 7. CONFIRMATIONS OF THE MODEL

### What the Code Analysis DOES Confirm

1. **Differential mode = shop formula:** 
   From MASTER_DATA_ESTIMATION.md:46: "the estimator's centerline term is the shop's own formula, not a reinvention" (cell B20 reference).
   - Confirmed in code: `(B1 - A2) / 2` is used throughout.

2. **Orthogonal mode basis:**
   From estimator.py:60-66: Four orthogonal vectors spanning R⁴, validated by `test_estimator.py`.
   - Mathematically sound, but doesn't confirm the SIGN or PHYSICAL INTERPRETATION.

3. **Statistical methodology:**
   - Weighted least squares with Huber robust reweighting: Standard practice (Huber 1964).
   - Inverse-variance weighting with pooled floor: GUM / ISO 5725-2 compliant.
   - Leave-one-out cross-validation: Allen 1974, PRESS statistic.
   - Birge ratio for external consistency: CODATA practice.
   
   **These are legitimate metrology methods, but they can't detect a WRONG SIGN.**

4. **Test data recovery:**
   From test_estimator.py: Tool recovers historical workbook values within δ=0.3 mm.
   - This confirms INTERNAL CONSISTENCY, not correctness against Hurco's ground truth.

---

## 8. GAPS AND UNKNOWNS

### Critical Unknowns (Blockers for Trust)

1. **Sign convention:** No external verification that `truth = loaded - error` is correct for Hurco.
2. **Parameter names:** No confirmation that TZ/AY/AZ map to actual Hurco WinMax screen labels.
3. **Procedure match:** No confirmation that 0°/-90°/+90°/0° stations match Hurco's documented procedure.
4. **Tolerance values:** No external validation that 27µm/69µm should fail or that 10µm centerline target is appropriate for Hurco VMX.

### What Would Close These Gaps

**Minimum viable validation:**
1. Hurco WinMax manual excerpt showing parameter names and units
2. Service bulletin or training doc showing the calibration procedure step-by-step
3. One worked example from Hurco showing: load these values → read these numbers → correct this way
4. Forum post or video where an operator keys in a correction and it moves the reading in the predicted direction

**Gold standard validation:**
1. Run the tool's predicted correction on a real Hurco VMX
2. Measure whether the reading changes in the predicted direction and magnitude
3. If it does: sign convention confirmed. If it doesn't: sign is wrong.

---

## 9. SOURCES CONSULTED

### Repository Internal

| File | Type | Content |
|------|------|---------|
| MASTER_DATA_ESTIMATION.md | Design doc | Mathematical model, claims, method references |
| src/calibration/estimator.py | Implementation | Mode decomposition, weighted least squares, robust fit |
| src/calibration/solver.py | Implementation | Correction calculation, sign convention application |
| src/calibration/models.py | Data model | Field definitions, validation, angle tolerance |
| src/calibration/metrics.py | Quality gates | Threshold values, quality checks |
| tests/unit/test_estimator.py | Test data | Historical workbook data (6 rounds) |

### External Sources Accessed

**NONE.** This subagent has read-only file access and was not able to perform web searches, access Hurco's website, search forums, or view YouTube videos.

### External Sources NEEDED (Not Accessed)

1. **Hurco official documentation:**
   - WinMax control manual (4th-axis calibration section)
   - VMX SR setup guide
   - Service bulletins on rotary table master data
   - Hurco training materials

2. **Hurco online resources:**
   - Hurco YouTube channel (training videos)
   - Hurco dealer/distributor documentation
   - Hurco technical support knowledge base

3. **Shop floor community:**
   - Practical Machinist forum (Hurco 4th-axis threads)
   - CNCZone (Hurco VMX calibration discussions)
   - r/Machinists (Hurco rotary table posts)
   - Hurco user groups / forums

4. **Industry standards (full text):**
   - ISO 230-7:2015 (rotary axis geometric accuracy)
   - ASME B5.54-2005 (R2020) (performance evaluation methods)
   - ISO 5725-2 (accuracy/trueness/precision)

---

## 10. RECOMMENDATIONS

### For Immediate Action

1. **VERIFY SIGN CONVENTION:**
   - Find ONE documented example from Hurco showing load→read→correct direction
   - OR run tool's predicted correction on real machine and measure result
   - This is the highest-risk unknown: a sign error makes the tool anti-helpful

2. **CONFIRM PARAMETER NAMES:**
   - Access WinMax manual or take screenshot of actual parameter entry screen
   - Update UI terminology to match exact Hurco labels if different

3. **VALIDATE PROCEDURE:**
   - Find Hurco's documented probing procedure
   - Confirm 0°/-90°/+90°/0° station sequence matches, or document the difference

### For Improving Tool Trustworthiness

4. **ESTABLISH REALISTIC TOLERANCES:**
   - Find typical repeatability numbers for dial-indicator-based rotary calibration
   - Adjust thresholds if 27µm/69µm is actually normal for this method

5. **DOCUMENT FAILURE MODES:**
   - Search shop floor forums for "Hurco 4th axis calibration problems"
   - Add diagnostics for any common failure modes the tool doesn't currently catch

6. **ADD SIGN CHECK TO UI:**
   - When tool suggests a correction, show predicted reading change
   - Let operator key in correction, re-measure, and flag if direction is opposite
   - This closes the sign-verification loop in real use

### What This Tool DOES Have Going For It

- **Mathematically sound:** Orthogonal mode decomposition, proper uncertainty propagation, robust estimation.
- **Conservative:** Multiple quality gates, refuses to fit when under-determined, reports honest uncertainty.
- **Auditable:** Every number has a source, every chart shows residuals, forward model lets operator verify.
- **Internally consistent:** Test data recovery works, round-trip validation passes.

**But:** Internal consistency cannot detect a wrong sign or wrong physical interpretation. External validation against Hurco ground truth is essential before trusting this tool to guide real machine adjustments.

---

## FINAL VERDICT

**Sign convention:** NOT VERIFIED  
**Procedure match:** NOT VERIFIED  
**Parameter names:** NOT VERIFIED  
**Tolerances:** NOT VERIFIED  

**The tool's mathematics are sound, but its connection to Hurco's actual physical system is ASSUMED, not proven.**

Use with extreme caution. First correction should be SMALL and MEASURED to confirm direction is correct.

---

*Research conducted 2026-07-26 by Fox (read-only subagent). No web search performed. All findings based on repository code analysis only.*
