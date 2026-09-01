# Angular Station Error: What Assuming Exactly 0/−90/+90/0 Actually Costs

**Investigation date:** 2026-09-01
**Method:** independent rigid-body physics (`tests/simulation/machine.py`) fitted with `estimate_master_data` via `tests/simulation/harness.py::build_trials`. The simulator never imports the estimator.
**Seed:** 20260901, incremented per repetition. **Repetitions:** 240 per cell. **Fits scored:** 23,520 across the five studies (grid studies are paired, so each cell is 240 defect fits plus 240 baseline fits on identical seeds).
**Reproduction:** [Reproducing these numbers](#reproducing-these-numbers).

---

## Why this document exists

`MASTER_DATA_ESTIMATION.md` lists the station angles under "What is not modelled": the recorded angle is warned about past `models.ANGLE_TOLERANCE_DEG = 0.1`, but the mode basis never corrects for it. Nobody had measured what that costs, because the old harness could not express an angular error at all — the ±90° geometry was baked into a fixed four-reading algebra, never a number.

`machine.py` can now express it. `MachineErrors.angle_error_deg` is a per-station stop error, `angle_jitter_deg` is random scatter, and `ProbeSetup.lever_arm_mm` scales both, because an angular error moves the probed feature by `lever_arm × sin(error)`.

**The headline: a repeatable stop error is invisible to every statistic the estimator computes.** At a 100 mm lever arm, 0.01° — a tenth of the current warning threshold — puts 17.5 µm into AZ, which is 1.75× the 10 µm convergence target, while χ²/dof stays at 1.50 against a baseline of 1.49 and the set is still graded `trustworthy` 69% of the time. Random jitter of the same size is caught immediately. **The dangerous angular error is the repeatable one**, which is the opposite of the usual intuition about systematic versus random error.

---

## Setup and the baseline it rests on

| Quantity | Value |
| --- | --- |
| Truth | TZ 607.681, AY 280.405, AZ 407.518 mm (`MachineTruth()` defaults) |
| Rounds per fit | 8 |
| Loaded master data | drawn **independently per axis**, uniform ±0.030 mm about truth |
| Indicator noise | 5 µm, 1σ; readings quantised to 1 µm |
| Probe | `sensitive_deg = 0` (radial), `phase_deg = 0`, rotating mount |
| Stations | 0°, −90°, +90°, 0° except in [Study 4](#study-4--the-vendor-guard-shrinking-the-probing-span) |

Loaded values are drawn per axis rather than off one scalar deliberately. The `harness.py` generator moves all three axes off a single offset (`offset`, `0.5·offset`, `−0.3·offset`), which is perfectly collinear and cannot distinguish a correct mode→parameter mapping from one that swaps two axes. Independent draws remove that hiding place, and they keep the convention-leverage gate satisfied (measured loaded spread ≈ 56× the reading noise).

**The baseline is exact, which is what makes everything below attributable.** With no angular error and no noise, the simulator's readings match `predict_readings` to 6.9 × 10⁻¹⁸ mm over 8 rounds × 4 stations — floating-point cancellation on numbers of order 600 mm, not model disagreement — and the fit returns TZ, AY and AZ to 0.0000 µm with χ²/dof = 0.0 and a grade of `trustworthy`. This matters: the reconciliation described in [`reading-model.md`](reading-model.md) had to be honoured first (dial zeroed once, rotating mount, radial dial), or a basis mismatch would swamp the angular effect being measured. With 5 µm of noise and no angular error the baseline is median |error| 0.6 / 0.7 / 1.0 µm in TZ / AY / AZ, χ²/dof 1.49, and 164/240 `trustworthy`.

Two stop-error patterns are used throughout, because they excite different modes:

| Pattern | `angle_error_deg` | Physical meaning |
| --- | --- | --- |
| **OFFSET** | `(0, +a, +a, 0)` | both 90° stations stop the same way — the index is offset |
| **SPAN** | `(0, −a, +a, 0)` | they stop opposite ways — the measuring span is wrong |

---

## Study 1 — systematic stop error versus lever arm

240 repetitions per cell, OFFSET pattern. The figure reported is the **paired** median |error|: the same seed and the same loaded sequence are fitted twice, once with the stop error and once without, and the difference isolates the angular contribution from ordinary noise.

### Median AZ error, µm (paired increment)

| lever ↓ / angle → | 0° | 0.01° | 0.02° | 0.05° | 0.1° | 0.2° | 0.5° |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 25 mm | 0.0 | 4.4 | 8.7 | 21.8 | 43.6 | 87.3 | 218.2 |
| 50 mm | 0.0 | 8.7 | 17.5 | 43.6 | 87.3 | 174.5 | 436.3 |
| 100 mm | 0.0 | 17.5 | 34.9 | 87.3 | 174.5 | 349.0 | 872.7 |
| 150 mm | 0.0 | 26.2 | 52.4 | 130.9 | 261.8 | 523.6 | 1309.0 |
| 200 mm | 0.0 | 34.9 | 69.8 | 174.5 | 349.0 | 698.1 | 1745.3 |

### Median TZ and AY error, µm (paired increment)

**Both are 0.0–0.1 µm in every one of the 35 cells.** The OFFSET stop error lands entirely on AZ. That is not a coincidence of the fit; it is the mode algebra. Measured noiselessly, an OFFSET error of `a` at lever `L` shifts the differential mode by exactly `−L·sin(a)` and leaves common and symmetry at 0.000 µm, so the estimator books all of it as AZ and nothing as TZ or AY.

The 0.1 µm floor is the 1 µm dial quantisation interacting with the paired difference, not a real effect.

### Absolute median |AZ error|, µm (not paired)

| lever ↓ / angle → | 0° | 0.01° | 0.02° | 0.05° | 0.1° | 0.2° | 0.5° |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 25 mm | 1.0 | 4.6 | 9.0 | 22.1 | 43.9 | 87.5 | 218.4 |
| 50 mm | 1.0 | 9.0 | 17.7 | 43.9 | 87.5 | 174.8 | 436.6 |
| 100 mm | 1.0 | 17.7 | 35.1 | 87.5 | 174.8 | 349.3 | 872.9 |
| 150 mm | 1.0 | 26.5 | 52.6 | 131.1 | 262.1 | 523.8 | 1309.2 |
| 200 mm | 1.0 | 35.1 | 70.1 | 174.8 | 349.3 | 698.4 | 1745.6 |

The angular term dominates the 1.0 µm noise floor from 0.01° at a 50 mm arm upward, so for anything past the smallest cell the absolute and paired numbers agree to within the noise.

### Is it linear in the angle? In the lever arm?

**Yes to both, to measurement precision.** The ratio of the measured AZ increment to `lever × sin(angle)` over all 30 non-zero cells:

| n | min | max | mean |
| --- | --- | --- | --- |
| 30 | 0.9982 | 1.0025 | 1.0002 |

Doubling the angle doubles the error (4.4 → 8.7 → 21.8 at 25 mm tracks 0.01 → 0.02 → 0.05 exactly); doubling the lever arm doubles it (4.4 → 8.7 → 17.5 → 26.2 → 34.9 across the lever column at 0.01°). Over the range studied `sin(a) ≈ a` to better than 0.002%, so the law is indistinguishable from bilinear in (angle × lever).

### The rule of thumb

Fitting `AZ_error = K · (angle/0.01°) · (lever/100 mm)` by least squares over 29 of the 30 cells, deliberately **holding out** lever = 150 mm at 0.05°:

> **K = 17.45 µm of AZ error per 0.01° of stop error per 100 mm of lever arm.**

Round it to **17.5 µm**, or for mental arithmetic: **at a 100 mm arm, every 0.01° costs about 17 µm; at 50 mm, about 9 µm.**

**Held-out verification.** The fit never saw lever = 150 mm, angle = 0.05°. Predicted `17.453 × 5 × 1.5 = 130.9 µm`; measured **130.9 µm**; error **−0.02%**.

The coefficient is not empirical in origin — it is `1000 × 100 × sin(0.01°) = 17.4533 µm`, i.e. the exact geometric term `L·sin(a)`. The measurement confirms the estimator passes it through with unit gain rather than attenuating it.

### The SPAN pattern moves the other two axes instead

Same grid, `(0, −a, +a, 0)`:

| lever | angle | TZ µm | AY µm | AZ µm | χ²/dof | trustworthy |
| --- | --- | --- | --- | --- | --- | --- |
| 100 mm | 0.01° | 8.7 | 8.7 | 0.1 | 1.51 | 70% |
| 100 mm | 0.02° | 17.5 | 17.5 | 0.1 | 1.48 | 68% |
| 100 mm | 0.05° | 43.6 | 43.6 | 0.1 | 1.50 | 70% |
| 100 mm | 0.1° | 87.3 | 87.3 | 0.1 | 1.51 | 70% |
| 100 mm | 0.2° | 174.5 | 174.5 | 0.0 | 1.50 | 69% |
| 100 mm | 0.5° | 436.3 | 436.3 | 0.1 | 1.51 | 69% |
| 25 mm | 0.1° | 21.8 | 21.8 | 0.1 | 1.51 | 69% |
| 200 mm | 0.1° | 174.5 | 174.5 | 0.0 | 1.50 | 69% |

Exactly half the magnitude of the OFFSET case, split equally and in opposite senses between TZ and AY, with AZ untouched — the noiseless mode decomposition gives `common = −L·sin(a)/2`, `symmetry = +L·sin(a)/2`, `differential = 0`. **So the two patterns between them corrupt all three parameters, and neither is detected.** A real rotary has both.

### Phase matters, and it is the one escape

The rule of thumb above is the worst case, `phase_deg = 0`, where the feature sits on the axis the dial looks down. Measured at lever 100 mm, 0.05° OFFSET:

| phase | AZ increment µm | `L·sin(a)·abs(cos(phase))` |
| --- | --- | --- |
| 0° | 87.3 | 87.3 |
| 15° | 84.3 | 84.3 |
| 30° | 75.6 | 75.6 |
| 45° | 61.7 | 61.7 |
| 60° | 43.6 | 43.6 |
| 75° | 22.5 | 22.6 |
| **90°** | **0.0** | **0.0** |
| 135° | 61.7 | 61.7 |
| 180° | 87.3 | 87.3 |

The full law is therefore `AZ_error = L · sin(a) · |cos(phase)|`. At phase 90° the stop error moves the feature perpendicular to the dial's sensitive direction and costs nothing. This is a real mitigation but a fragile one: it requires the feature to be set at 90° to the indicator axis to within a few degrees, and nothing in the tool asks for or records the phase. Treat the `|cos(phase)| = 1` figure as the number to design against.

---

## Study 2 — does the estimator notice? (the important one)

Same grid. Each cell reports the fraction graded `trustworthy` and the median χ²/dof.

### trustworthy % / median χ²/dof

| lever ↓ / angle → | 0° | 0.01° | 0.02° | 0.05° | 0.1° | 0.2° | 0.5° |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 25 mm | 68 / 1.49 | 70 / 1.50 | 69 / 1.49 | 67 / 1.50 | 69 / 1.50 | 70 / 1.49 | 69 / 1.49 |
| 50 mm | 68 / 1.49 | 69 / 1.49 | 69 / 1.50 | 69 / 1.50 | 70 / 1.49 | 70 / 1.51 | 70 / 1.48 |
| 100 mm | 68 / 1.49 | 69 / 1.50 | 68 / 1.48 | 70 / 1.49 | 70 / 1.51 | 70 / 1.50 | 70 / 1.51 |
| 150 mm | 68 / 1.49 | 69 / 1.49 | 70 / 1.50 | 68 / 1.48 | 67 / 1.49 | 69 / 1.50 | 68 / 1.50 |
| 200 mm | 68 / 1.49 | 68 / 1.48 | 67 / 1.50 | 70 / 1.51 | 70 / 1.50 | 69 / 1.49 | 70 / 1.51 |

**Read the rows across.** Nothing moves. χ²/dof sits in 1.48–1.51 in all 35 cells against a no-angle baseline of 1.49, and the trustworthy fraction sits in 67–70% against a baseline of 68% — while AZ error in the same table runs from 0 to 1745 µm. The residual scatter is unchanged because a repeatable stop error is a **constant** added to two of four stations: it shifts the fitted AZ and leaves every residual about that fitted value exactly as it was. There is nothing for χ² to see.

The verdict-check breakdown confirms the mechanism. Over 240 sets at lever 100 mm:

| | baseline (0°) | 0.05° (AZ off 87 µm) |
| --- | --- | --- |
| grades | 164 trustworthy / 66 provisional / 10 not trustworthy | 167 / 63 / 10 |
| "No round contradicts the rest" failed | 49 (20%) | 46 (19%) |
| "Scatter matches repeatability" failed | 29 (12%) | 30 (12%) |
| "Rounds are independent of each other" failed | 8 (3%) | 7 (3%) |

The failure counts are statistically identical. The 32% of sets not graded `trustworthy` fail for reasons unrelated to the angle — they are the ordinary false-flag rate on clean data documented in [`SIMULATION_SUMMARY.md`](SIMULATION_SUMMARY.md).

### The one statistic that does react: interval coverage

The 95% interval's coverage of AZ collapses to **0%** in every silent-failure cell, against 92% at baseline. That is the correct behaviour of an interval facing an uncorrected bias — the bias is many standard errors wide (SE(AZ) ≈ 1.1 µm against a 17.5 µm bias at the smallest silent cell) — but **the operator cannot see coverage.** It is a Monte Carlo quantity, computable only when the truth is known. On the shop floor the operator sees the error bar, and the error bar is 1.1 µm on an answer that is 17.5 µm wrong.

### The silent-failure region, quantified

Definition: median AZ error above 10 µm (the `metrics.Thresholds.centerline_max` convergence target) while a majority of sets are still graded `trustworthy`.

**27 of the 35 grid cells (77%) are silent failures.** Every single cell whose AZ error exceeds 10 µm is majority-`trustworthy`; the trustworthy fraction in those 27 cells ranges 67–70%, indistinguishable from the 68% baseline. The 8 cells that are not silent failures are only excluded because their error is *below* 10 µm — the 5 zero-angle cells, plus (25 mm, 0.01°) at 4.4 µm, (25 mm, 0.02°) at 8.7 µm and (50 mm, 0.01°) at 8.7 µm.

The boundary of the region is the hyperbola `angle × lever = 0.0573 °·mm`:

| lever | smallest angle that exceeds 10 µm of AZ error |
| --- | --- |
| 25 mm | 0.023° |
| 50 mm | 0.0115° |
| 100 mm | 0.0057° |
| 150 mm | 0.0038° |
| 200 mm | 0.0029° |

Above that line, and all the way to the largest error measured (1745 µm — 1.7 mm of AZ error at 200 mm and 0.5°), the tool says `trustworthy` with a ±1.1 µm error bar. **There is no upper bound to the region.** The error grows without limit and the statistics never notice, because a constant offset has no residual signature. This is structurally the same failure as the A2/B1 station swap documented in [`SIMULATION_SUMMARY.md`](SIMULATION_SUMMARY.md) §5, and it has the same cause: a whole-set reorientation fits a constant perfectly.

---

## Study 3 — random jitter versus systematic offset

Lever 100 mm, 240 repetitions per row. `angle_error_deg` is a fixed stop error, identical every round; `angle_jitter_deg` is a fresh Gaussian draw per station per round of the same 1σ magnitude. AZ figures:

| angle | mode | bias µm | scatter µm | SE µm | SE_ext µm | χ²/dof | trustworthy | coverage |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| — | none | +0.2 | 1.47 | 1.11 | 1.11 | 1.49 | 68% | 92% |
| 0.01° | OFFSET | **+17.7** | 1.46 | 1.12 | 1.12 | **1.50** | **69%** | **0%** |
| 0.01° | SPAN | +0.2 | 1.46 | 1.11 | 1.11 | 1.51 | 70% | 92% |
| 0.01° | JITTER | −0.2 | **5.70** | **3.25** | 3.25 | **11.54** | **6%** | 81% |
| 0.02° | OFFSET | **+35.1** | 1.47 | 1.11 | 1.11 | **1.48** | **68%** | **0%** |
| 0.02° | JITTER | −0.2 | **11.00** | **6.08** | 6.08 | **42.12** | **0%** | 79% |
| 0.05° | OFFSET | **+87.5** | 1.47 | 1.12 | 1.12 | **1.49** | **70%** | **0%** |
| 0.05° | JITTER | −0.4 | **27.34** | **15.00** | 15.00 | **254.64** | **0%** | 78% |
| 0.1° | OFFSET | **+174.8** | 1.46 | 1.09 | 1.09 | **1.51** | **70%** | **0%** |
| 0.1° | JITTER | −0.8 | **54.22** | **29.99** | 29.99 | **1034.62** | **0%** | 78% |
| 0.2° | OFFSET | **+349.3** | 1.48 | 1.11 | 1.11 | **1.50** | **70%** | **0%** |
| 0.2° | JITTER | −1.8 | **108.47** | **59.43** | 59.43 | **4062.44** | **0%** | 78% |

**The prediction is confirmed on every count.**

1. **A systematic offset biases without touching scatter.** Bias grows 17.7 → 349.3 µm while the standard deviation of the fitted AZ stays at 1.46–1.48 µm — identical to the 1.47 µm no-defect value. χ² is computed on residuals about the fitted value, so it cannot see a shift of that fitted value. Confirmed.
2. **Jitter inflates scatter, and χ² sees it immediately.** At 0.01° jitter, χ²/dof rises from 1.49 to 11.54 and the trustworthy fraction falls from 68% to 6%. At 0.02° it is 0%. Confirmed.
3. **The intervals widen honestly under jitter.** Reported SE tracks the true scatter closely: 3.25 vs 5.70, 6.08 vs 11.00, 15.00 vs 27.34, 29.99 vs 54.22, 59.43 vs 108.47 µm. The ratio of true scatter to reported SE is 1.75–1.83 throughout, so the interval is somewhat too narrow but grows in proportion, and coverage holds at 78–81% rather than collapsing. Under OFFSET, coverage is 0%. Confirmed.
4. **Jitter leaves essentially no bias**: −0.2 to −1.8 µm, versus up to +349 µm for the systematic case.

Two caveats stated honestly. The Birge inflation does no work here — `SE_ext` equals `SE` to three digits in every row, because χ²/dof under jitter is far above the band where the Birge ratio is applied smoothly, and the sets are rejected outright instead. And the small negative jitter bias (−1.8 µm at 0.2°) is a second-order `E[sin] < sin[E]` effect, not a fit defect; it is under the 10 µm target even at the largest jitter tested.

> **The key insight: the estimator's entire self-check apparatus is built on residual scatter, so it detects the angular error that scatters and is blind to the angular error that repeats.** A well-maintained rotary that stops consistently 0.02° off station is more dangerous to this tool than a sloppy one that scatters ±0.02°. The sloppy machine gets refused; the good machine gets certified wrong.

---

## Study 4 — the vendor guard: shrinking the probing span

The ±90° pair is replaced by ±60, ±45, ±30, ±20 and ±10° via the `stations` argument to `MachineSimulator.round_readings`; the zero stations are unchanged. Lever 100 mm, 240 repetitions. Heidenhain forbids probing at 0/360°, and Siemens CYCLE996 rejects a measuring triangle whose smallest inside angle is under 20° — this is the analogous test.

| stations | AZ err µm (no angle error) | ratio to ±90 | SE(AZ) µm | SE ratio | χ²/dof | trustworthy | coverage | AZ err at 0.05° |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ±90° | 1.04 | 1.00 | 1.11 | 1.00 | 1.49 | 68% | 92% | 87.5 |
| ±60° | 1.21 | 1.16 | 2.76 | 2.50 | 10.36 | 8% | 100% | 75.8 |
| ±45° | 1.59 | 1.53 | 3.84 | 3.46 | 21.73 | 2% | 100% | 61.9 |
| ±30° | 2.61 | 2.51 | 4.94 | 4.46 | 37.19 | 0% | 100% | 43.7 |
| ±20° | 3.42 | 3.29 | 5.59 | 5.05 | 49.79 | 0% | 98% | 29.7 |
| ±10° | 4.45 | 4.27 | 6.20 | 5.59 | 59.30 | 0% | 95% | 14.7 |

### Does the reported uncertainty grow to match? Yes — and it over-delivers

This is the opposite of the Study 2 result, and the contrast is the point. Accuracy degrades by 4.3× from ±90° to ±10°, **the reported standard error grows by 5.6× to cover it, coverage rises to 95–100% rather than falling, and χ²/dof climbs from 1.5 to 59 so the trustworthy fraction collapses to 0% by ±30°.** A short span is caught four different ways at once.

The reason it is caught while a stop error is not: a short span is a **scale** error, not an offset. Measured noiselessly, the differential mode responds to a loaded AZ displacement as `sin(half_span)` — 1.000, 0.866, 0.707, 0.500, 0.342, 0.174 for the six spans — while the estimator assumes 1.000. Because the loaded AZ *varies between rounds*, a wrong scale cannot fit every round with one constant, so it leaves residuals. That is exactly the mechanism by which the convention-leverage check catches a reversed station order, and it is why varying the loaded values matters.

### Comparison with the documented 1/(2 sin(θ/2)) amplification

`rotation_center.py` documents `σ_C = σ / (√2 · sin(θ/2))` for the two-pose construction, i.e. amplification `1/sin(half-span)` relative to ±90°. The measured degradation is **substantially milder**:

| half-span | theory `1/sin(h)` | measured accuracy ratio | measured SE ratio |
| --- | --- | --- | --- |
| 90° | 1.00 | 1.00 | 1.00 |
| 60° | 1.15 | 1.16 | 2.50 |
| 45° | 1.41 | 1.53 | 3.46 |
| 30° | 2.00 | 2.51 | 4.46 |
| 20° | 2.92 | 3.29 | 5.05 |
| 10° | 5.76 | 4.27 | 5.59 |

**Partial agreement, and the disagreement is instructive.** From 90° down to 20° the measured accuracy ratio tracks `1/sin(h)` to within 25% (1.16 vs 1.15, 1.53 vs 1.41, 2.51 vs 2.00, 3.29 vs 2.92) — the same functional form, running slightly pessimistic. At 10° the measurement comes in *better* than theory (4.27 vs 5.76). Two reasons, both real: the estimator averages 8 rounds where the two-pose formula uses one, and the `sin(half_span)` scale error is partly absorbed by the fit rather than appearing wholly as noise. The reported SE grows faster than either (5.59× at 10°), which is why coverage improves as the span shrinks — the tool becomes conservative, not optimistic.

So the two are consistent in form but should not be quoted interchangeably. `1/(2 sin(θ/2))` is the right guide for a two-pose absolute construction; the deflection estimator on 8 rounds degrades along the same curve with a factor of roughly 0.75–1.25 on it, and reports uncertainty that comfortably covers the gap.

**On the vendor guard: the measurement supports it, for a different reason than the vendors give.** Siemens' 20° floor sits where χ²/dof has already reached 49.79 and the tool refuses 100% of sets. The refusal is driven by the scale error, not by noise amplification, but the practical advice coincides: below about ±60° this procedure stops producing usable answers, and the tool says so. Note the corollary in the last column — shrinking the span *reduces* the angular error's effect on AZ (87.5 → 14.7 µm), because that term also carries `sin(half_span)`. A short span trades a silent bias for a loud refusal. That is a good trade, but not one to rely on.

---

## Study 5 — is 0.1° the right shop tolerance?

`models.ANGLE_TOLERANCE_DEG = 0.1`, and its comment reads: "Rotary indexers position to a few arc-seconds, so a whole tenth of a degree is a generous allowance that only catches real mistakes." The measurement says generous is the wrong target.

### What 0.1° actually produces

| lever arm | AZ error at 0.1° | multiple of the 10 µm `centerline_max` target |
| --- | --- | --- |
| 25 mm | 43.6 µm | 4.4× |
| 50 mm | 87.3 µm | 8.7× |
| 100 mm | 174.5 µm | 17.5× |
| 150 mm | 261.8 µm | 26.2× |
| 200 mm | 349.0 µm | 34.9× |

At the 50–100 mm arms named in `ProbeSetup` as typical ("50 mm is a typical ground pin"), **0.1° produces 87–175 µm of AZ error — 9 to 17 times the convergence target the rest of the package treats as "good enough to key in".** The threshold permits an error an order of magnitude larger than the quantity being converged, and because the error is silent (Study 2), passing the check conveys no information about the answer.

### The angle that actually costs 10 µm

Bisection on the paired AZ increment, 60 repetitions per evaluation:

| lever arm | measured angle for 10 µm | analytic `asin(0.010/L)` | `0.573/L` |
| --- | --- | --- | --- |
| 25 mm | 0.0230° | 0.0229° | 0.0229° |
| 50 mm | 0.0115° | 0.0115° | 0.0115° |
| 100 mm | 0.0057° | 0.0057° | 0.0057° |
| 150 mm | 0.0038° | 0.0038° | 0.0038° |
| 200 mm | 0.0029° | 0.0029° | 0.0029° |

Measured and analytic agree to the last digit shown, which is the expected result of a bilinear law and a clean baseline.

### Recommendation

**Yes, the tolerance should depend on the lever arm, and the measurement supports that directly** — the effect is exactly proportional to it (Study 1, ratio 1.0002 over 30 cells), so a single angular number cannot express one error budget. Recommended form:

> **`ANGLE_TOLERANCE_DEG = 0.573° · (target_mm / lever_arm_mm)`**, i.e. **0.0057° per 100 mm of lever arm for a 10 µm target.**

The constant is `degrees(0.001)·10 = 0.5730`, so the rule is exact rather than fitted: it is `asin(target/L)` linearised. Worked values at the 10 µm target: **0.023° at 25 mm, 0.0115° at 50 mm, 0.0057° at 100 mm, 0.0029° at 200 mm.**

A shop that wants one fixed number instead should use **0.01°**, which is 17.5 µm at 100 mm and 8.7 µm at 50 mm — the tightest defensible single value, a factor of 10 below the present threshold, and still well inside what an indexer positioning to "a few arc-seconds" (1 arc-second = 0.00028°) can hold. The present 0.1° is not defensible at any lever arm above 25 mm.

Three things must accompany the change, or it will not help:

1. **The lever arm has to be captured.** Nothing in `models.Readings`, the request schema or the UI records it. Without it, no lever-scaled tolerance can be evaluated. This is a source change and is out of scope here.
2. **The warning has to be evaluated on the true angle.** `Readings.angles` defaults to `NOMINAL_ANGLES`, so the deviation is zero by construction unless the operator types the real stop position. Verified: `build_trials` supplies no `angles` key, `angle_deviations()` returns all zeros, and no angle note fires even on the data set whose AZ is 87 µm wrong. When the true angle *is* supplied, the check works as written — it stays silent at 0.05° (inside 0.1°) and fires at 0.2°.
3. **The threshold must be re-tested at the tighter value.** A dial-indicator operator reading a rotary DRO to 0.001° can satisfy 0.0057°; one reading to 0.01° cannot, and would be warned on every round. That trade has not been measured here.

---

## What this study does NOT settle

- **No real machine was measured.** Every number is simulated. The only external data, `tests/fixtures/Centerline_Hurco_4th_AXIS.csv` (12 trials, Hurco VMX SR, February 2014), records no station angles and no lever arm, so the actual angular error of the one machine this tool has ever seen is unknown. The rule of thumb is a geometric identity confirmed to pass through the estimator with unit gain; whether real rotaries sit at 0.001° or 0.05° off station is not addressed.
- **The lever arm and phase are unknown for all real data**, and the effect is proportional to lever × |cos(phase)|. Every figure here assumes the worst-case phase 0. A shop that happens to set features near phase 90° pays far less, and neither this study nor the tool can tell which.
- **One noise level, one round count, one truth.** All cells use 5 µm noise, 8 rounds, ±0.030 mm of independent per-axis loaded spread, and the default truth. The bias results are insensitive to these by construction (a constant offset does not interact with noise), but the *grade* fractions are not: 68% trustworthy at baseline is specific to this configuration, and [`SIMULATION_SUMMARY.md`](SIMULATION_SUMMARY.md) records that grade rates move substantially with N and σ.
- **Only two stop-error patterns.** OFFSET and SPAN span the space for the ±90° pair, but errors on the *zero* stations were not studied, nor were per-station patterns with all four distinct, nor drift in the stop error across rounds. A stop error that changes between rounds would behave like jitter (detected) rather than like an offset (silent); where the boundary lies is unmeasured.
- **Interaction with other defects is untested.** Every cell has angular error as the only defect besides indicator noise. Backlash in particular is a reversal-dependent error that also lands on the ±90° pair, and the two could partly cancel or compound. `physics_sweep.py`'s COMBINED profile mixes them but does not attribute.
- **The `sin(half_span)` scale error at short spans is not a defect of the angle study** — it is a property of the estimator's basis that Study 4 exposed while varying the span. Whether the estimator should correct for a known non-90° span (it has the information; `Readings.angles` records it) has not been designed or tested.
- **Grade fractions carry ±5 points of Monte Carlo uncertainty.** Split-half over the 240 seeds gives 65.8% / 70.8% at the baseline cell, 68.3% / 70.8% at (100 mm, 0.05°). Differences of a few points between cells in the Study 2 table are noise; the *absence* of any trend across three orders of magnitude of AZ error is the robust finding. The AZ error medians themselves are far tighter — the paired construction removes the seed variance, and measured/predicted agrees to 0.25% worst case over 30 cells.
- **Nothing external anchors the answer.** `src/calibration/rotation_center.py` measures the same geometry from absolute coordinates and is consumed by nothing. An absolute cross-check is the only way to detect a silent angular bias in the field, since by construction no internal statistic can.

---

## Reproducing these numbers

Python 3.12 from Homebrew is required — the system `python3` on this machine produces no stdout, so a failing run can look like a silent pass.

The study driver used for this document is not checked in (the repo's `physics_sweep.py` randomises rather than gridding). Every result is reproducible from the primitives below; the paired-seed construction is the part that matters.

Baseline exactness — the precondition for everything else:

```python
import random
from src.calibration.estimator import predict_readings, estimate_master_data, PARAMETERS
from tests.simulation.harness import build_trials
from tests.simulation.machine import (
    MachineErrors, MachineSimulator, MachineTruth, ProbeSetup)

T = MachineTruth(); M = T.as_master()
rng = random.Random(20260901)
loaded = [{k: M[k] + rng.uniform(-0.03, 0.03) for k in ("TZ", "AY", "AZ")}
          for _ in range(8)]

sim = MachineSimulator(seed=1); rows = []
for i, L in enumerate(loaded):
    # resolution=0.0 disables the 1 um dial quantisation so exact identities stay exact
    r = sim.round_readings(T, L, ProbeSetup(lever_arm_mm=100.0),
                           MachineErrors(noise_mm=0.0), i, resolution=0.0)
    # agreement is floating-point exact to cancellation: worst 6.9e-18 mm
    assert max(abs(r[k] - predict_readings(M, L)[k]) for k in r) < 1e-15
    rows.append((L["TZ"], L["AY"], L["AZ"], 127.0, r["A1"], r["A2"], r["B1"], r["B2"]))

e = estimate_master_data(build_trials(rows))
# TZ/AY/AZ error 0.0000 um, chi2/dof 0.0, grade trustworthy
```

One Study 1/2 cell, paired against its own baseline:

```python
LEVER, ANGLE, REPS, SEED = 100.0, 0.05, 240, 20260901
probe  = ProbeSetup(lever_arm_mm=LEVER, phase_deg=0.0)      # sensitive_deg=0 default
defect = MachineErrors(noise_mm=0.005, angle_error_deg=(0.0, ANGLE, ANGLE, 0.0))
clean  = MachineErrors(noise_mm=0.005)

def fit(loaded, errors, seed, stations=(0.0, -90.0, 90.0, 0.0)):
    sim = MachineSimulator(seed=seed); rows = []
    for i, L in enumerate(loaded):
        r = sim.round_readings(T, L, probe, errors, i,
                               stations=stations, resolution=0.001)
        rows.append((L["TZ"], L["AY"], L["AZ"], 127.0,
                     r["A1"], r["A2"], r["B1"], r["B2"]))
    est = estimate_master_data(build_trials(rows))
    return est, {p: est.master[p] - M[p] for p in PARAMETERS}

for i in range(REPS):
    s = SEED + i
    rng = random.Random(s)                    # same loaded sequence for both arms
    loaded = [{k: M[k] + rng.uniform(-0.03, 0.03) for k in ("TZ","AY","AZ")}
              for _ in range(8)]
    got, ge = fit(loaded, defect, s)
    ref, re = fit(loaded, clean,  s)
    # paired increment: abs(ge[p] - re[p]); grade: got.validation["verdict"]["grade"];
    # chi2: got.validation["consistency"]["reduced_chi_square"]
```

Study 3 swaps `angle_error_deg=(0, a, a, 0)` for `angle_jitter_deg=a`. Study 4 passes `stations=(0.0, -half, half, 0.0)`. Study 5 bisects the angle on the paired AZ median.

The repo's own randomised non-circular sweep covers the same ground more coarsely and has two angle profiles built in:

```bash
PYTHONPATH=. /opt/homebrew/bin/python3.12 tests/simulation/physics_sweep.py \
    --cases 300 --profiles IDEAL,ANGLE_ERROR,ANGLE_ERROR_BAD --seed 20260901
```

Note when comparing: `physics_sweep.draw_case` draws `sensitive_deg` from `(90, 90, 90, 85, 80, 70)` and never the radial 0° the estimator's basis requires, so its accuracy figures are dominated by the mis-set-dial effect documented in [`reading-model.md`](reading-model.md) rather than by angular error. Its `ANGLE_ERROR` profile also uses the SPAN pattern `(0, −0.05, +0.05, 0)`, which per Study 1b corrupts TZ and AY rather than AZ.

---

*Measured 2026-09-01 against the working tree, seed 20260901, 240 repetitions per cell, 23,520 estimator fits. `machine.py` and `estimator.py` were verified byte-identical (md5) immediately before and after the authoritative run; an earlier run discarded because `machine.py` changed mid-flight is not reported here.*
