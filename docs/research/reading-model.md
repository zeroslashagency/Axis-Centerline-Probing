# The Reading Model: Three Unstated Assumptions and What They Cost

**Investigation date:** 2026-09-01
**Method:** independent rigid-body physics (`tests/simulation/machine.py`) reconciled against the estimator's forward model (`src/calibration/est/forward.py::predict_readings`)
**Reproduction:** every number below was measured with `/opt/homebrew/bin/python3.12` against the working tree at the date above; the commands are in [Reproducing these numbers](#reproducing-these-numbers).

---

## Why this document exists

`tests/simulation/harness.py` generates its synthetic readings by calling `predict_readings` — the estimator's own forward model. Grader and subject therefore share every assumption, so any assumption wrong in both is invisible. The 16,000-fit Monte Carlo study in [`simulation-study.md`](simulation-study.md) could not have detected it.

`tests/simulation/machine.py` was written from kinematics instead: a feature at a lever arm from a rotation centre, rotated by a real rotation matrix, read as a projection onto one sensitive direction. It never imports the estimator. Reconciling the two took three experiments, and each one turned up a physical assumption the estimator relies on and does not state.

**None of the three is a bug.** The estimator is self-consistent and, given them, correct: with all three honoured it reproduces the independent physics to 1.4 × 10⁻¹⁷ mm and recovers truth to under 0.2 µm on noise-free data. But each one changes what an operator has to do at the machine, and each was previously recorded nowhere.

**The result that matters most is in [The safety result](#the-safety-result): when the assumptions are violated the estimator refuses rather than lying.** Across 800 violated cases, 800 graded `not trustworthy` and zero were certified wrong. Read that section before concluding from the tables below that the tool is fragile. It is not fragile; it is honest.

---

## 1. What a reading physically is

Work in the machine YZ plane, looking down the rotary axis. The rotary centreline sits at a true point `C = (cy, cz)`; the control believes it is at the loaded values `C_loaded = (AY, AZ)`. The centreline error is

```
e = C_loaded - C_true
```

That direction is the documented convention, not a preference. `truth = loaded - observed_error` rearranges to `observed_error = loaded - truth`, so **a positive reading means the loaded value is too high.** See [The sign convention](#the-sign-convention-measured-both-ways) for what the reversed choice costs.

The dial reads one component — it is a dial, not a vector instrument — along a sensitive direction that turns with the setup. With the dial zeroed once and read at each station:

```
reading(theta) = [ R(-theta) · e ]_sensitive  +  e_TZ
```

`e_TZ = TZ_loaded - TZ_true` enters at full magnitude at every station regardless of which way the dial tip points, because the datum moves the whole tool/spindle chain and therefore the dial *body*. That asymmetry against the centreline terms is physical: an earlier version of `machine.py` projected the datum like a centreline component, and TZ became unobservable at the very setup the estimator requires.

The four stations are `theta = 0, -90, +90, 0`. In the estimator's own notation the station equations are:

| | A1 (0°) | A2 (−90°) | B1 (+90°) | B2 (0° repeat) |
| --- | --- | --- | --- | --- |
| `e_TZ` | +1 | +1 | +1 | +1 |
| `e_AY` | +1 | −1 | −1 | +1 |
| `e_AZ` | 0 | −1 | +1 | 0 |

Measured identically from `predict_readings` and from the kinematic simulator (both tables printed to 4 decimals, no disagreement). Two features of that table are the whole content of this document: `e_AY` **reverses** sign at ±90° rather than fading, and `e_AZ` is **absent** from the zero stations.

---

## 2. The three assumptions

### Assumption 1 — readings are absolute, with the dial zeroed once

The estimator's forward model has `A1 = c + s`: the θ = 0 station responds to the AY error. So A1 cannot be a rotation *difference*. If the operator re-zeroes the dial at each station, the reading becomes

```
reading(theta) = [ (I - R(theta)) · e ]_sensitive
```

and since `(I − R(0)) = 0` exactly, **the two zero stations carry no centreline information at all.** They see only the Z datum and the error motions. Half the data goes blind, and the estimator has no way to know it happened.

The first version of `machine.py` used precisely this model, which is what made the reconciliation necessary.

Measured, noise-free, six rounds, radial rotating mount, same truth (TZ 607.681 / AY 280.405 / AZ 407.518):

| Loaded sequence | χ²/dof | Grade | TZ err | AY err | AZ err |
| --- | --- | --- | --- | --- | --- |
| honoured, round-micron offsets | 0.00 | provisional | +0.000 µm | +0.000 µm | +0.000 µm |
| re-zeroed, round-micron offsets | **621.7** | not trustworthy | +1.67 µm | −7.50 µm | +0.00 µm |
| honoured, irregular offsets | 0.03 | trustworthy | +0.004 µm | −0.108 µm | −0.044 µm |
| re-zeroed, irregular offsets | **123.7** | not trustworthy | +7.43 µm | −24.92 µm | −0.044 µm |

Over 200 randomised cases (random signed truth, 5–12 rounds, per-axis loaded spread 50–300 µm, zero noise): median χ²/dof **658.9**, range 3.3 to 36,444; median worst-axis error 35.4 µm, 95th percentile 173.2 µm.

Note that AZ survives untouched. `(I − R(θ))` still delivers the AZ error to the ±90° pair, so the differential mode is intact; it is AY and TZ that are corrupted. An operator who re-zeroes gets a plausible centreline Z and a wrong AY.

**What the operator must do:** zero the dial once, at the first station, and read it at every station thereafter. Do not touch the bezel between stations.

### Assumption 2 — the indicator is carried by the rotary, not clamped to the table

In the station table above, `e_AY` is +1 at the zero stations and −1 at the ±90° pair. **A table-mounted dial physically cannot produce that.** Swing the part to 90° and the Y component of a fixed error fades to zero because cos 90° = 0. It does not reverse. Sign reversal requires the dial to sweep around with the assembly, so that at ±90° it is looking back along its own Y with the opposite sense.

`machine.py` records the choice in a module-level flag, `_ROTATING_MOUNT = True`. Setting it False produces exactly the table-mounted physics (verified: identical readings to an independently written table-mount model, to the last quantised micron). The response then differs on one row only:

| Mount | `e_AY` → A1, A2, B1, B2 | common | differential | symmetry |
| --- | --- | --- | --- | --- |
| rotating (modelled) | +1, −1, −1, +1 | 0.000 | 0.000 | **1.000** |
| table (not modelled) | +1, 0, 0, +1 | **0.500** | 0.000 | **0.500** |

AY splits half into the common mode, where the estimator books it as TZ. TZ and AZ rows are unchanged, so this is a clean AY↔TZ cross-contamination.

Measured, noise-free, same six rounds:

| Loaded sequence | χ²/dof | Grade | TZ err | AY err | AZ err |
| --- | --- | --- | --- | --- | --- |
| table mount, round-micron offsets | **180.5** | not trustworthy | +1.25 µm | −1.25 µm | +0.00 µm |
| table mount, irregular offsets | **22.7** | not trustworthy | +8.26 µm | −8.41 µm | −0.13 µm |

The equal-and-opposite TZ/AY errors are the signature: the mode basis moves exactly what the split misattributes, and nothing else.

Over 200 randomised cases: median χ²/dof **237.2**, range 1.4 to 10,925; median worst-axis error 10.3 µm, p95 58.0 µm. This is the mildest of the three violations and the only one whose χ² reaches down into the acceptable band (0.6–5.0) at the low end of the range — at small loaded spread a table-mounted set can look statistically ordinary. It is still caught, but by the leverage and convention checks rather than by χ² alone.

**Both setups are real shop practice.** The estimator inverts one of them. Nothing in the UI, the request schema or the previous documentation asked which one the operator has.

**What the operator must do:** mount the indicator so it rotates with the assembly and sweeps a stationary feature. A magnetic base on the table is a different procedure and this tool does not model it.

### Assumption 3 — the dial is radial (Y-sensitive in the rotated frame), not axial

`ProbeSetup.sensitive_deg` is the dial's direction in the YZ plane: 0° looks down Y of the rotated frame (radial), 90° is purely Z-sensitive (axial). The estimator's basis inverts the radial case, and only the radial case:

| Loaded axis (per unit `e`) | common | differential | symmetry | drift |
| --- | --- | --- | --- | --- |
| **radial dial, rotating mount** | | | | |
| TZ | **1.000** | 0.000 | 0.000 | 0.000 |
| AY | 0.000 | 0.000 | **1.000** | 0.000 |
| AZ | 0.000 | **1.000** | 0.000 | 0.000 |
| **axial (Z-sensitive) dial** | | | | |
| TZ | **1.000** | 0.000 | 0.000 | 0.000 |
| AY | 0.000 | **−1.000** | 0.000 | 0.000 |
| AZ | **0.500** | 0.000 | **0.500** | 0.000 |

On the axial dial the mapping is not merely relabelled — AY and AZ swap roles *and* AZ stops being a pure mode, splitting half into common. No design matrix with a fixed mode→parameter assignment can express both setups, and no amount of data repairs a wrong design matrix.

Measured, noise-free, same six rounds:

| Loaded sequence | χ²/dof | Grade | TZ err | AY err | AZ err |
| --- | --- | --- | --- | --- | --- |
| radial (honoured), irregular | 0.03 | trustworthy | +0.004 µm | −0.108 µm | −0.044 µm |
| axial, round-micron | **1136.7** | not trustworthy | −3.33 µm | −12.48 µm | +3.33 µm |
| axial, irregular | **716.9** | not trustworthy | +3.50 µm | −11.51 µm | −25.22 µm |

Over 200 randomised cases, zero noise: median χ²/dof **6265**, range 71 to 46,755; median worst-axis error 40.1 µm, p95 139.9 µm. With 5 µm indicator noise: median χ²/dof **1437**, median error 43.3 µm.

The penalty scales with how far the loaded master data is moved, because the misattribution is proportional to the excitation. Measured over 200 cases per row:

| Dial | Loaded spread | Noise | Median χ²/dof | Median worst err | p95 | `trustworthy` | `not trustworthy` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| radial | ±5 µm | 0 | 0.03 | 0.10 µm | 0.19 µm | 148/200 | 0 |
| radial | ±50 µm | 0 | 0.03 | 0.10 µm | 0.19 µm | 137/200 | 0 |
| radial | ±300 µm | 0 | 0.03 | 0.09 µm | 0.16 µm | 148/200 | 0 |
| radial | ±50 µm | 5 µm | 1.25 | 1.50 µm | 3.08 µm | 119/200 | 17/200 |
| axial | ±5 µm | 0 | 6.6 | 1.51 µm | 3.15 µm | **0/200** | 191/200 |
| axial | ±15 µm | 0 | 59.8 | 4.51 µm | 9.42 µm | **0/200** | 200/200 |
| axial | ±50 µm | 0 | 664 | 15.1 µm | 31.4 µm | **0/200** | 200/200 |
| axial | ±100 µm | 0 | 2666 | 30.2 µm | 62.7 µm | **0/200** | 200/200 |
| axial | ±300 µm | 0 | 23,949 | 90.5 µm | 188.1 µm | **0/200** | 200/200 |
| axial | ±50 µm | 5 µm | 145 | 16.0 µm | 37.5 µm | **0/200** | 200/200 |

Two things to take from that table. First, the radial setup is flat in loaded spread — the answer does not degrade as the operator moves the master data, which is exactly what a correct design matrix looks like. Second, the axial setup never earns a `trustworthy` grade in 1,200 cases, and its error crosses the 10 µm convergence target somewhere between ±15 µm and ±50 µm of loaded spread. A shop that varies its loaded values as little as the harness does (5–100 µm) on an axial dial gets a wrong answer that is small enough to look plausible and a verdict that says so.

**Vendor practice agrees with the radial choice.** Haas builds Setting 302 (MRZP Z Offset Master) as `G57 Z − ((G57 Y − G58 Y) / 2)` with G57 probed at A = +90° and G58 at A = −90°: the Z centre is derived from the **Y** readings at ±90°, which is only meaningful for a radial dial read absolutely in the rotated frame. `(plus90 − minus90)/2` is precisely this estimator's differential mode `d = (B1 − A2)/2`.

**What the operator must do:** set the indicator to read radially — along Y of the rotated frame — not along the spindle Z. If the dial reads Z, this is a different procedure and this tool does not invert it.

---

## 3. The response matrix

Derived independently in both directions and confirmed to agree. Reading the columns as modes and the rows as loaded-value displacements, the radial rotating-mount case is the identity:

```
              common   differential   symmetry
    e_TZ        1            0            0
    e_AY        0            0            1
    e_AZ        0            1            0
```

with the drift mode `B2 − A1` identically zero for all three, as it must be — A1 and B2 are the same station.

That block-diagonal structure is what the rest of the estimator rests on. It is why a lock on one axis provably cannot move another, why the condition number of the normal matrix is 1.0 for every data set ever submitted, and why the one-to-one mode→parameter attribution in [`MASTER_DATA_ESTIMATION.md`](../../MASTER_DATA_ESTIMATION.md) is exact rather than approximate.

**It holds only for the radial rotating-mount setup.** Both other mounts and the axial dial break it, in the specific ways tabulated above:

| Setup | TZ | AY | AZ | One-to-one? |
| --- | --- | --- | --- | --- |
| radial, rotating (modelled) | common | symmetry | differential | yes |
| radial, table-mounted | common | ½ common + ½ symmetry | differential | no — AY leaks into TZ |
| axial, rotating | common | −differential | ½ common + ½ symmetry | no — AY/AZ swap, AZ splits |

### Agreement between the two models

With all three assumptions honoured, the kinematic simulator and `predict_readings` agree to floating-point noise, over 300 random rounds × 4 stations at each loaded spread:

| Loaded spread from truth | Worst \|simulator − predict_readings\| |
| --- | --- |
| ±0.05 mm | 1.4 × 10⁻¹⁷ mm |
| ±0.30 mm | 1.1 × 10⁻¹⁶ mm |
| ±1.00 mm | 2.2 × 10⁻¹⁶ mm |

That is cancellation error on numbers of order 600 mm, not model disagreement. Two independently written models of the same physics, one from rigid-body kinematics and one from an orthogonal mode basis, produce the same four numbers.

---

## 4. The sign convention, measured both ways

`observed_error = loaded − truth`. Positive reading, loaded value too high.

Reversing it while leaving the data identical:

| Loaded sequence | χ²/dof | Grade | TZ err | AY err | AZ err |
| --- | --- | --- | --- | --- | --- |
| convention as documented, round-micron | 0.00 | provisional | +0.000 | +0.000 | +0.000 |
| **reversed**, round-micron | **4876** | not trustworthy | +17.6 µm | −6.3 µm | +17.3 µm |
| convention as documented, irregular | 0.03 | trustworthy | +0.004 | −0.108 | −0.044 |
| **reversed**, irregular | **2970** | not trustworthy | +23.8 µm | −29.1 µm | −14.5 µm |

Over 200 randomised cases: median χ²/dof **20,287**, range 1,494 to 141,586; median worst-axis error 106.4 µm, p95 307.0 µm; 200/200 `not trustworthy`.

This is the loudest of the four failures by more than an order of magnitude, and it is the one the circular harness structurally could not see: `predict_readings` depends only on differences (`loaded.AZ − candidate.AZ`), so negating truth and loaded together leaves every reading, residual and χ² identical. It took an independent forward model to make the sign observable at all.

---

## 5. How this maps onto the vendor procedures

### Haas — Setting 302, MRZP Z Offset Master

Documented as `G57 Z − ((G57 Y − G58 Y) / 2)`, G57 probed at A = +90°, G58 at A = −90°.

| Haas term | This estimator |
| --- | --- |
| `(G57 Y − G58 Y) / 2` | differential mode `d = (B1 − A2)/2` |
| subtracted from the A = 0° position | `truth = loaded − observed_error` |
| Y centre as the **mean** of the ±90° readings | symmetry mode → AY |
| Z centre from their **difference** | differential mode → AZ |

Three separate confirmations fall out of one formula: the differential expression, the subtraction direction, and the mean/difference split between AY and AZ. Most importantly for this document, deriving a **Z** centre from **Y** readings only works for a radial dial read absolutely — it is direct vendor evidence for assumptions 1 and 3.

The same differential expression is cell B20 of `VMX SR Centerline Data Calculations.xlsx`, so the shop, the vendor and the estimator all use one formula.

### Hurco — Alternate 5-Axis Trunnion Centerline Procedure

The Hurco evidence bears on signs and magnitudes, not on the mount. Its worked example gives `PART KINEMATICS Z REFERENCE = −23.9851 in` (≈ −609 mm) and derives `ROTARY CENTERLINE Z` by subtracting an edge-find offset. Those are absolute machine coordinates, negative on a VMC because the table sits far below Z home, and −609 mm is the same quantity on the same class of machine as the 607.681 in the 2014 shop log. Full treatment in [`hurco-shop-practice.md`](hurco-shop-practice.md) and in the sign-convention section of [`MASTER_DATA_ESTIMATION.md`](../../MASTER_DATA_ESTIMATION.md).

What the Hurco material does **not** say is how the indicator is mounted or which way it points. Neither does the 2014 shop sheet. See [What remains unverified](#what-remains-unverified).

---

## 6. The safety result

**The estimator does not silently produce a bad answer when its assumptions are violated. It refuses.**

Measured over 200 randomised noise-free cases per row — random signed truth, 5–12 rounds, independent per-axis loaded spread 50–300 µm. "Certified wrong" means graded `trustworthy` while wrong by more than 25 µm on some axis, the same 2.5× convergence-target threshold `physics_sweep.py` uses:

| Setup | `trustworthy` | `provisional` | `not trustworthy` | **Certified wrong** |
| --- | --- | --- | --- | --- |
| all three assumptions honoured | 146/200 | 54/200 | 0/200 | **0/200** |
| A1 violated — re-zeroed each station | 0/200 | 0/200 | **200/200** | **0/200** |
| A2 violated — table-mounted dial | 0/200 | 0/200 | **200/200** | **0/200** |
| A3 violated — axial Z-sensitive dial | 0/200 | 0/200 | **200/200** | **0/200** |
| sign convention reversed | 0/200 | 0/200 | **200/200** | **0/200** |

800 violated cases, 800 refusals, zero wrong answers presented as trustworthy. Adding 5 µm of indicator noise does not change the picture: the axial dial still grades 200/200 `not trustworthy`, and the honoured setup still certifies nothing wrong (108 trustworthy, 73 provisional, 19 not trustworthy, 0 certified wrong).

**An operator with the wrong setup loses time, not a part.** That is the correct failure mode, and it is not luck — it is the χ² check, the leverage gate and the differential-sign check each firing on a design matrix that cannot explain the data. The tables in section 2 look alarming in isolation; read with this one, they say that a mis-set indicator produces a red verdict rather than a confident wrong number.

The repo's own non-circular sweep agrees on the headline metric. `physics_sweep.py --cases 200 --profiles IDEAL --seed 20260901` reports **0 of 200 dishonest**, 36.0% trustworthy, 75.5% interval coverage, median worst error 1.8 µm, p95 10.4 µm. Note the caveat in the next section about which dial that sweep actually draws.

---

## 7. What remains unverified

Marked explicitly, because none of it is settled by anything in this repository.

**Which mount the 2014 shop log used — unknown.** `tests/fixtures/Centerline_Hurco_4th_AXIS.csv` is 12 trials on a Hurco VMX SR, 14–17 February 2014, and it is the only external data in existence for this tool. It records readings, loaded master data and a reference value. It does not record how the indicator was mounted, which direction it pointed, or whether the operator re-zeroed between stations. Nobody has been asked. Until somebody is, the reconciliation in this document establishes what the estimator *requires*, not what the one real data set *did*.

**The table-mounted case has never been studied.** `_ROTATING_MOUNT` exists as a flag so a table-mounted study can be run deliberately, and this document is the first thing to flip it. The 200-case ensemble above is the entire body of evidence. What a *correct* table-mounted estimator would look like — presumably a different design matrix with AY entering the common mode at half weight — has not been derived, implemented or tested.

**The estimator does not ask about the setup, and cannot detect it.** There is no field in the request schema for dial orientation or mount, no UI prompt, and no check that infers either from the data. The refusals in section 6 are refusals to certify, not diagnoses: an operator gets `not trustworthy` with χ²/dof in the hundreds and is told the rounds disagree, which is true but does not point at the indicator. Whether a violated setup can be *distinguished* from ordinary bad data — the mount and orientation each leave a specific signature in the response matrix, so in principle yes — has not been attempted.

**`physics_sweep.py` mostly exercises the violated setup.** `draw_case` draws `sensitive_deg=rng.choice((90.0, 90.0, 90.0, 85.0, 80.0, 70.0))` — half the draws are exactly 90°, the axial dial, and none is the radial 0° that `ProbeSetup` defaults to and the estimator requires. Its in-line comment reads "Mostly Z-sensitive, as the shop procedure intends", which is the belief this document contradicts. That explains the sweep's otherwise puzzling numbers: 36% trustworthy and 75.5% coverage on the IDEAL profile are what you get when most cases have a mis-set dial, not a floor on the estimator's accuracy at its own setup. Nothing here changes the sweep's headline safety metric, which stays 0 dishonest, but its accuracy and calibration figures should not be read as characterising the radial setup. Fixing that is a source change and is out of scope for this document.

**Angle deviation remains unmodelled and interacts with all of this.** `machine.py` can inject rotary stop error and it scales with the lever arm, but the estimator's basis has no term for it. How much angle error the correct setup tolerates before the mode decomposition breaks has not been measured.

**Nothing external anchors the answer.** The two-point centre-of-rotation cross-check in `src/calibration/rotation_center.py` exists precisely to settle convention questions by absolute measurement, and nothing consumes it yet. An absolute measurement is still the cheapest way to close every gap in this section, because it never touches loaded master data.

---

## Reproducing these numbers

The estimator was under concurrent edit while this was measured; if imports fail, retry. Every figure came from short scripts against the installed tree, using the same six-round loaded sequence as `tests/unit/test_machine_simulator.py::TestTheNonCircularRoundTripDoesNotClose.OFFSETS` for the single-sequence tables, and randomised draws for the 200-case ensembles.

Response matrix and model agreement:

```python
from tests.simulation.machine import MachineSimulator, MachineTruth, MachineErrors, ProbeSetup
from src.calibration.estimator import predict_readings

TRUTH = MachineTruth(centreline_y=280.405, centreline_z=407.518, datum_z=607.681)
RADIAL = ProbeSetup(sensitive_deg=0.0)          # the setup the estimator inverts
AXIAL  = ProbeSetup(sensitive_deg=90.0)         # the setup it does not
# resolution=0.0 disables the 1 micron dial quantisation, so exact identities stay exact
MachineSimulator(seed=0).round_readings(TRUTH, loaded, RADIAL, MachineErrors(noise_mm=0.0), 0, resolution=0.0)
```

The table-mounted variant is `tests.simulation.machine._ROTATING_MOUNT = False`, set before constructing the simulator. The re-zeroed variant is not reachable through `machine.py` and was reimplemented as `(I − R(θ)) e` using the module's own `_rotate` and `_quantise`; its baseline was checked against `machine.py` reading-for-reading before the variants were trusted.

Repo sweep:

```bash
PYTHONPATH=. /opt/homebrew/bin/python3.12 -u tests/simulation/physics_sweep.py \
    --cases 200 --profiles IDEAL --seed 20260901
```

Simulator behaviour against the real 2014 fixture is pinned in `tests/unit/test_machine_simulator.py`; the mode-attribution disagreement documented here is the subject of its `TestTheNonCircularRoundTripDoesNotClose`.
