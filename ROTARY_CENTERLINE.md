# 5-Axis Rotary-Axis Centerline Calibration — How It Works, and Our Concept

> A vendor-neutral write-up of how rotary-axis centerline (center-of-rotation)
> calibration works on a 5-axis machine, the standard field terminology, the
> verified prior art, and our own simplified calculation model with worked
> numbers.
>
> **Evidence tags.** Every non-obvious claim is tagged:
> - **[CONFIRMED]** — checked against a primary source (URL given).
> - **[UNVERIFIED]** — plausible / widely repeated, but not confirmed from a
>   primary source this round. Treat as a claim, not a fact.
>
> Scope note: our own machine is a **Hurco VMX SR (WinMax control)**, but the
> mechanism below is general. No public Hurco procedure document could be
> located online — see [Hurco specifics](#hurco-specifics).

---

## Table of contents

1. [The vocabulary (natural collocations)](#1-the-vocabulary-natural-collocations)
2. [How it really works (mechanism)](#2-how-it-really-works-mechanism)
3. [Our input concept, placed under the mechanism](#3-our-input-concept-placed-under-the-mechanism)
4. [The calculation (with verified numbers)](#4-the-calculation-with-verified-numbers)
5. [Sensitivity: predicting micron / nano changes](#5-sensitivity-predicting-micron--nano-changes)
6. [Prior art on the internet (GitHub + commercial)](#6-prior-art-on-the-internet-github--commercial)
7. [Where an open-source release fits (the gap)](#7-where-an-open-source-release-fits-the-gap)
8. [Standards, sources, and what could not be verified](#8-standards-sources-and-what-could-not-be-verified)

---

## 1. The vocabulary (natural collocations)

These are the phrases the field actually uses, so a reader recognizes the
concept immediately.

| Collocation | One-line meaning | Evidence |
|---|---|---|
| **center of rotation** (centre of rotation) | The line/point a rotary axis turns about, expressed relative to the linear axes. | **[CONFIRMED]** Haas defines MRZP as settings that "define the centers of rotation for the rotary table relative to the home positions of the linear axes." |
| **pivot point** | The rotary-axis center location that the control stores and corrects. | **[CONFIRMED]** Renishaw AxiSet Check-Up "determin[es] rotary axis pivot points" and corrects "on-machine pivot point parameters." |
| **Machine Rotary Zero Point (MRZP)** | *Haas term* for the offsets defining the centers of rotation of the rotary/trunnion table. | **[CONFIRMED]** Haas primary how-to (AD0810). |
| **Rotational Tool Center Point (RTCP / TCPM)** | Control mode that keeps the tool tip on the programmed point while rotaries move. Vendor codes: Fanuc **G43.4**, Haas **G234**, Heidenhain **M128 / FUNCTION TCPM**, Siemens **TRAORI**. | Fanuc G43.4 / Haas G234 **[UNVERIFIED — secondary source only]**; Heidenhain/Siemens keywords real but exact definitions **[UNVERIFIED]**. |
| **kinematics / kinematic chain** | The geometric model linking spindle → tool and table → part through the axes. Configurations: **table-table** (both rotaries on the table = trunnion), **head-head** (both on the spindle), **table-head** (one each). | **[CONFIRMED]** R-test literature enumerates the three configurations. |
| **calibration sphere / reference sphere / master ball** | Precision sphere mounted on the table, used as the datum feature for probing. | **[CONFIRMED]** Heidenhain ("calibration sphere"), Renishaw ("calibration sphere"), IBS ("master ball"). |
| **least-squares circle fit / best-fit circle / best-fit sphere** | Fitting a circle/sphere to the probed points to extract center and radius. | **[CONFIRMED]** as established metrology math (Coope 1993; Gander/Golub/Strebel 1996; Ahn/Rau/Warnecke 2001). |
| **R-test** | A device/method using a master ball + 3D probe to measure 5-axis accuracy. | **[CONFIRMED]** Weikert & Knapp, *CIRP Annals* 53 (2004). |
| **rotary axis location errors** | ISO 230-7 family: how far the real axis-average-line sits from nominal. | Standard **[CONFIRMED]**; exact sub-terms "location errors"/"position of axis average line" **[UNVERIFIED — clause text not read]**. |

---

## 2. How it really works (mechanism)

### The core principle

When a rotary axis turns, a sphere fixed to the table does **not** sit still —
its center sweeps a **circle** (in 3D, an arc on a sphere). **The center of
that swept circle is the axis's center of rotation.** Probe the sphere center
at several rotary angles, fit the circle, and its center is the pivot point.

> **[CONFIRMED as principle]** This is the basis of the R-test / "chase-the-ball"
> method — the probe measures the TCP path relative to the master ball and the
> center/errors are extracted from that path (IBS Rotary Analyzer; Bringmann &
> Knapp, *CIRP Annals* 55, 2006). The one-sentence phrasing above is our
> synthesis; no single vendor sentence was found stating it verbatim.

### Step-by-step flow

```mermaid
flowchart TD
    A["Mount calibration sphere on the table"] --> B["Park rotary axis at angle #1<br/>(e.g. B -90 deg)"]
    B --> C["Probe sphere center -> record X,Y,Z"]
    C --> D["Park rotary axis at angle #2<br/>(e.g. B +90 deg)"]
    D --> E["Probe sphere center -> record X,Y,Z"]
    E --> F{"How many angles?"}
    F -->|"2 opposite angles"| G["Difference & halve<br/>offset = (m+ - m-) / 2"]
    F -->|"many angles"| H["Least-squares circle/sphere fit<br/>-> circle center = pivot"]
    G --> I["Centerline offset (destination)"]
    H --> I
    I --> J["Enter into control:<br/>Rotary Axes -> Centerline X/Z (or MRZP)"]
    J --> K["Verify: probe at more angles,<br/>measure residual error"]
```

### Two ways to get the center

**(a) Difference-and-halve (two opposite angles).** Measure at `+angle` and
`-angle`; the swept diameter is the difference, so:

```
offset = (measurement_at_+angle − measurement_at_−angle) / 2
```

> **[UNVERIFIED]** This exact two-point formula was **not** confirmed from
> Renishaw / Haas / Heidenhain / ISO this round. It is a legitimate symmetry
> argument and it is exactly what our source spreadsheets implement, but the
> vendor-endorsed method is (b).

**(b) Least-squares best-fit circle/sphere (many angles).** Probe at many
angles and fit a circle; the fitted center is the pivot. More robust — it
averages out random probing error. **[CONFIRMED as the rigorous method]**

> Implemented in `fit.py` (pure stdlib, no numpy): `fit_circle`, `fit_sphere`,
> and `rotary_center_from_angles(samples, plane)` where `plane='XZ'` for a
> B/tilt axis and `plane='XY'` for a C/rotary axis. On noise-free synthetic
> data it recovers a known center to ~1e-14 mm, and it agrees exactly with
> difference-and-halve when the points are diametrically opposite (see
> `test_centerline.py::TestLSvsDifferenceAndHalve`).

### Where each rotary axis puts its offset

```mermaid
flowchart LR
    subgraph B["B axis (tilt, about a horizontal line)"]
        B1["rotation plane = X-Z"] --> B2["gives Centerline X and Centerline Z"]
    end
    subgraph C["C axis (rotate, about the vertical/spindle line)"]
        C1["rotation plane = X-Y"] --> C2["gives Centerline X and Centerline Y"]
    end
```

- **B (tilt)** turns about a horizontal line → its center is expressed in **X and Z**.
- **C (rotate)** turns about the vertical line → its center is expressed in **X and Y**.

### The "4-axis / 3-input" clarification

This is the single most common misunderstanding, so it is stated plainly:

- The machine is **5-axis**: `X, Y, Z` (linear) + `B, C` (rotary). Not 4.
- **Each measurement is 3 numbers** — the linear position `X, Y, Z` of the
  probed sphere center.
- **The rotary axis is the station you park at, not a measured input.** You set
  `B = -90°`; you do not "measure" B.
- So the real pattern is: **3 linear inputs (X, Y, Z), indexed by 1 rotary
  angle.** Listing the rotary axis next to X/Y/Z is what makes it *look* like a
  4th input. It is not.

### Measurement vs destination

- **Measurement** = the sphere positions you record at each station (the inputs).
- **Destination** = the computed **centerline offset** you type into the control
  (`Rotary Axes → Centerline`, or MRZP settings on Haas).

---

## 3. Our input concept, placed under the mechanism

Our source is two Excel workbooks (a full BC calculator and a simplified VMX
field calculator). They sit at the **difference-and-halve** node of the flow
above. Mapping our inputs onto the mechanism:

```mermaid
flowchart TD
    subgraph INPUTS["INPUTS (measured at rotary stations)"]
        Zn["Z @ B -90 to gauge"]
        Zp["Z @ B +90 to gauge"]
        GB["gauge-block height"]
        Xn["X @ B -90 to sphere"]
        Xp["X @ B +90 to sphere"]
        CAL["calibration block:<br/>tool length, indicator z-cal,<br/>sphere radius"]
    end
    Zn --> BX["B Centerline X = (B14 - B18)/2"]
    Zp --> BX
    GB --> BX
    Xn --> BZ["B Centerline Z = (X+ - X-)/2 - E5 - E6"]
    Xp --> BZ
    CAL --> BZ
    BX --> OUT["DESTINATION:<br/>Centerline X, Centerline Z"]
    BZ --> OUT
```

- **B Centerline X** is the clean **3-input** model: `Z@-90`, `Z@+90`, and the
  gauge-block height → one output. This is the "3 inputs → precise output" case.
- **B Centerline Z** needs 2 field reads (`X@-90`, `X@+90`) plus the one-time
  calibration block (indicator gauge length + sphere radius).

---

## 4. The calculation (with verified numbers)

All lengths in **mm**. These formulas were transcribed from the workbooks and
**re-implemented in code that reproduces the spreadsheets' own cached values to
floating-point precision** (see `centerline.py`, validation below).

### Simplified VMX field calculator (B-axis)

Inputs (worked example):

| Symbol | Meaning | Value |
|---|---|---|
| B12 | Z @ B-90 to compression gauge | -482.27 |
| B13 | gauge-block height (-90 side) | 152.4 |
| B16 | Z @ B+90 to compression gauge | -582.303 |
| B17 | gauge-block height (+90 side) | 152.4 |
| B25 | X @ B-90 to sphere | 188.124 |
| B26 | X @ B+90 to sphere | 1045.56 |
| E2 | indicator Z-cal to gauge | -325.012 |
| E6 | sphere radius | 12.7 |

Formula chain:

```
E4 = E2 - E3                = -325.012 - 0        = -325.012
B6 = B5 - B4                = -322.72  - 50       = -372.72
B7 = B6 - B2                = -372.72  - 127.00508= -499.72508
E5 = E4 - B7                = -325.012 -(-499.725)=  174.71308

B14 = B12 - B13             = -482.27  - 152.4    = -634.67
B18 = B16 - B17             = -582.303 - 152.4    = -734.703

B Centerline X = (B14 - B18)/2                    =   50.0165   mm
B Centerline Z = (B26 - B25)/2 - E5 - E6          =  241.30492  mm
```

### Full BC calculator (B-axis + C-axis)

```
Part Kinematics Z  = C104 - C73 - C75             = -499.362 mm
Sphere centre Z    = C146 - C145 - C72            = -282.54  mm   (= Part Setup Z)
Height on sphere   = C182 - C148 - C192           =    6.072 mm   (verification #100)

a (C231) = 0.5*((C182-C226) + (C180-C224))        =  404.35  mm
b (C232) = (C180-C224) - a                         =   49.908 mm

B Centerline X = b                                 =   49.908  mm
B Centerline Z = a - C192 - HeightOnSphere         =  241.995  mm   (tool length cancels)
C Centerline X = (C180 + C273)/2                   =  728.431  mm
C Centerline Y = (C181 + C274)/2                   =  305.9635 mm
```

### Validation against the spreadsheets' cached values

```
=== VMX field calculator (B-axis) — worked example ===
  OK B_centerline_X     got=     50.016500  expected=     50.016500  d=+7.11e-15
  OK B_centerline_Z     got=    241.304920  expected=    241.304920  d=-8.53e-14

=== Full BC calculator — worked example ===
  OK B_centerline_X     got=     49.908000  expected=     49.908000  d=+1.42e-14
  OK B_centerline_Z     got=    241.995000  expected=    241.995000  d=+0.00e+00
  OK C_centerline_X     got=    728.431000  expected=    728.431000  d=+0.00e+00
  OK C_centerline_Y     got=    305.963500  expected=    305.963500  d=+0.00e+00
  OK PartKinematics_Z   got=   -499.362000  expected=   -499.362000  d=+5.68e-14
  OK SphereCentre_Z     got=   -282.540000  expected=   -282.540000  d=+0.00e+00
  OK HeightOnSphere_#100got=      6.072000  expected=      6.072000  d=+3.11e-14
```

> The two workbooks give slightly different B numbers (50.0165 vs 49.908;
> 241.305 vs 241.995) because they use different measurement setups — the VMX
> sheet is the simplified field tool, the BC sheet is the full procedure. Both
> reproduce their own source exactly.

---

## 5. Sensitivity: predicting micron / nano changes

Because every formula is **linear**, the change in an output for a small change
in any input is an exact constant **gain** — no numerical approximation. That is
what lets the tool predict a micron/nano-level output change exactly.

```
d(output) = gain × d(input)
```

Gains for **B Centerline X**: `Z@-90 → +0.5`, `Z@+90 → -0.5`, gauge blocks → `±0.5`.

Predicted vs actual (from `test_cases.py`):

```
perturb Z@-90 by +2 um   (gain +0.5)  predicted +1000.000 nm  actual +1000.000 nm  EXACT
perturb gauge +90 by +5 um (gain +0.5) predicted +2500.000 nm  actual +2500.000 nm  EXACT
perturb Z@+90 by +50 nm  (gain -0.5)  predicted   -25.000 nm  actual   -25.000 nm  EXACT

exact-correction: output was +16.5 um high -> move Z@+90 by +33.0 um
                  -> lands at 50.000000 mm  EXACT
```

This is the difference between an **exact correction** (output lands on target)
and a **different one** (it does not): solve `gain × move = −error` for the move.

---

## 6. Prior art on the internet (GitHub + commercial)

> Cross-checked against GitHub API + web search. GitHub landing pages are
> JS-gated, so a few repo internals are inferred from metadata/snippets and are
> flagged as such.

### Open-source (GitHub)

| Project | What it does | Closeness |
|---|---|---|
| [tsipa/mach3-rotary-axis-probe](https://github.com/tsipa/mach3-rotary-axis-probe) | Probes a test bar at two points, finds rotary offset angle, emits G68 compensation. | **Adjacent** — probe→misalignment→compensate loop, but test-bar/angular, not sphere/pivot. |
| [RISE-Armament/rise-offset-calculator](https://github.com/RISE-Armament/rise-offset-calculator) | B-axis rotation + fixture offset calculator with G-code output. | **Adjacent** — fixture offsets, not sphere-probing centerline ID. **[internals UNVERIFIED]** |
| [DwArFeng/RTCPTrain](https://github.com/DwArFeng/RTCPTrain) | RTCP training/demo tool (Java). | **Tangential** — teaching, not calibration. |
| [4r19415/5-axis-...-RTCP-](https://github.com/4r19415/5-axis-Rotation-tool-center-point-RTCP-) | Rewrites NC with RTCP-corrected positions. | **Tangential** — post-processing, not calibration. |
| Sphere-fit libs: [pajeeloy/LeastSquaresSphereFitting](https://github.com/pajeeloy/LeastSquaresSphereFitting), [Egran-Andr/SphereFind](https://github.com/Egran-Andr/SphereFind) | Least-squares sphere/circle fitting (MIT). | **Component** — the math core, reusable. |
| Pivot-calibration: [bingogome/pivot-calibration](https://github.com/bingogome/pivot-calibration) | "Rotate about an unknown pivot, solve for pivot" least-squares (MIT). | **Component** — same math family, robotics domain. |
| [jpaullee/renishaw_macros](https://github.com/jpaullee/renishaw_macros) | Renishaw-style NC macros incl. one named for A-tilt / C-rotary MRZP. | **Component** — real probing G-code, input-format reference. **[internals UNVERIFIED]** |

**Bottom line:** no open-source repo cleanly does *"probe a sphere at opposite
rotary stations → difference-and-halve (or least-squares) → B/C centerline pivot
offset."*

### Closed / commercial (the landscape to reference, not adopt)

| Product | What it is | Evidence |
|---|---|---|
| **mycncapps.com Kinematic Calculator** | Hosted app: sphere probing → least-squares rotary center → offset → PDF report, multiple configs. Closest *product* match. | Appears closed/hosted **[UNVERIFIED — JS-rendered, no repo found]** |
| **Renishaw AxiSet Check-Up** | Calibration-sphere macro package; reports/corrects rotary pivot points. | **[CONFIRMED]** |
| **Heidenhain KinematicsOpt** (Cycle 450 save / 451 measure / 452 preset) | Automated sphere-probing kinematics measurement/optimization. | **[CONFIRMED]** |
| **Haas MRZP** (VPS probing) | Probing routine computes MRZP macro vars 10300–10305 → Settings 300–305. | **[CONFIRMED]** |
| **IBS Precision R-test / Rotary Analyzer** | Master ball + spindle probe; measures TCP path to characterize 5-axis accuracy. | **[CONFIRMED]** |
| **Fanuc** 5-axis / G43.4 TCP | 5-axis machining + tool-center-point control. | 5-axis **[CONFIRMED]**; G43.4 **[UNVERIFIED — secondary]** |

---

## 7. Where an open-source release fits (the gap)

```mermaid
flowchart LR
    subgraph EXIST["Exists as OSS"]
        S["sphere-fit math (MIT)"]
        P["pivot-calibration (MIT)"]
        M["probing macros"]
    end
    subgraph CLOSED["Exists but closed"]
        MC["mycncapps"]
        R["Renishaw AxiSet"]
        H["Heidenhain KinematicsOpt"]
        HA["Haas MRZP"]
    end
    subgraph GAP["THE GAP (our release)"]
        G["vendor-neutral field calculator:<br/>sphere readings at rotary stations<br/>-> B/C centerline<br/>+ exact per-input sensitivity"]
    end
    S -.reusable.-> G
    P -.reusable.-> G
    M -.input format.-> G
```

Positioning that is genuinely unclaimed:

1. **No vendor-neutral OSS field calculator** exists for sphere-probing → B/C
   centerline. The closest full tool (mycncapps) looks closed.
2. **The difference-and-halve field method is unrepresented in OSS.**
3. **Per-input micron/nano sensitivity gains** (our `test_cases.py`) — nobody
   else exposes exact linear sensitivity per measurement.
4. **Hurco / WinMax has zero OSS tooling** — all Hurco material is PDF manuals.

**Naming cautions:** avoid **"RTCP"** (buried under the networking protocol) and
**"MRZP"** (collides with passport MRZ parsers). "AxiSet", "KinematicsOpt",
"Check-Up" are vendor trademarks — reference as "alternative to", do not adopt.
No CNC project is named "centerline" on GitHub, but check PyPI/npm before
claiming a package name. Most reusable components are **MIT** (safe);
**LinuxCNC is GPL** (reference, don't copy, to keep a permissive license).

---

## 8. Standards, sources, and what could not be verified

### Standards

- **ISO 230-1:2012** — Test code for machine tools, Part 1: geometric accuracy
  under no-load / quasi-static conditions. **[CONFIRMED]** <https://www.iso.org/standard/46449.html>
- **ISO 230-7:2015** — Part 7: geometric accuracy of **axes of rotation**;
  covers axis-of-rotation error motion and speed-induced axis shifts.
  **[CONFIRMED]** <https://www.iso.org/standard/56624.html>

### Primary sources cited above

- Haas Trunnion MRZP how-to (AD0810) — <https://www.haascnc.com/service/troubleshooting-and-how-to/how-to/trunnion-mrzp---rotary---how-to-procedure---ad0810.html>
- Renishaw AxiSet Check-Up — <https://www.renishaw.com/en/axiset-check-up--11353>
- Heidenhain KinematicsOpt (Cycles 450/451/452) — <https://www.klartext-portal.com/tips/programming/kinematicopt>
- IBS Precision Rotary Analyzer / R-test — <https://www.ibspe.com/machine-qualification/rotary-analyzer>
- R-test origin: Weikert & Knapp, *CIRP Annals* 53 (2004); "chase-the-ball":
  Bringmann & Knapp, *CIRP Annals* 55 (2006) — reference list at
  <https://link.springer.com/article/10.1007/s00170-023-12532-5>
- Least-squares circle/sphere fit — <https://en.wikipedia.org/wiki/Curve_fitting>

### Could not verify this round

1. The two-point **difference-and-halve** formula — no authoritative source; our
   workbooks implement it, but the vendor-endorsed method is best-fit circle/sphere.
2. Exact vendor sentence that "the sphere center traces a circle whose center is
   the axis of rotation" — principle confirmed via R-test literature; exact
   wording is our synthesis.
3. Vendor codes **Fanuc G43.4**, **Haas G234**, **Heidenhain M128/FUNCTION TCPM**,
   **Siemens TRAORI** — terms are real; exact definitions from primary manuals
   not reached.
4. ISO 230-7 exact sub-terms "location errors" / "position of axis average line".
5. Collocations "pivot length" / "pivot distance" / "datum sphere".
6. **Typical rotary center-of-rotation micron tolerances** — no primary
   vendor/standard number obtained; none is cited here on purpose.
7. **Hurco VMX SR / WinMax** centerline procedure — no accessible public
   document found (see below).

### Hurco specifics

Despite multiple attempts (hurco.com, the WinMax manual host, forums), **no
accessible public Hurco document describing a swivel/rotate or trunnion
centerline procedure for WinMax was found this round.** "Swivel/rotate" and
"WinMax" are genuine Hurco terms, but no citable primary source ties them to a
documented centerline-probing procedure. **[UNVERIFIED]**

---

*Generated from two source workbooks (SR Centerline Measurement Procedure.xlsx,
VMX SR Centerline Data Calculations.xlsx) and online verification. Calculation
models in `centerline.py`; least-squares circle/sphere fit in `fit.py`;
sensitivity/exact-correction demo in `test_cases.py`; test suite in
`test_centerline.py`. See `README.md` for usage.*
