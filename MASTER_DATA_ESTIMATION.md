# Estimating master data (TZ, AY, AZ) from N test cases

This documents the maths behind `src/calibration/estimator.py`. It exists so the
numbers the calibrator prints can be checked by someone who did not write it.

## What the operator does

Each test case is eight numbers:

| Group | Values | Meaning |
| --- | --- | --- |
| Loaded master data | TZ, AY, AZ | what was keyed into the control for this round |
| Tool input | R | the master reference tool / probe value used |
| Tool output | A1, A2, B1, B2 | indicator readings at 0&deg;, &minus;90&deg;, +90&deg;, 0&deg; repeat |

Three or more test cases go in; one set of estimated master data comes out, with
error bars.

## Why a reading is a residual, not a measurement

A reading is taken *while* particular master data are loaded. It reports how far
the machine still is from aligned under those values. So each round is an
independent estimate of the same unknown truth:

```
truth = loaded_value - observed_error
```

Different rounds load different values and see different errors. Averaging those
estimates is the entire reason for taking more than one test case, and it is why
a round with no loaded master data cannot contribute: it can say what *changed*,
but not where the truth *is*.

## Four readings decompose into three physical modes plus noise

The reading vector `r = (A1, A2, B1, B2)` is projected onto an orthogonal basis:

| Mode | Expression | Physical meaning | Drives |
| --- | --- | --- | --- |
| common | `(A1 + A2 + B1 + B2) / 4` | all stations offset together &mdash; a Z datum shift | TZ |
| differential | `(B1 &minus; A2) / 2` | the halved difference between opposite stations | AZ |
| symmetry | `((A1 + B2) &minus; (A2 + B1)) / 4` | zero stations against 90&deg; stations | AY |
| drift | `B2 &minus; A1` | same station probed twice &mdash; pure noise | nothing |

The differential mode is exactly the expression in cell B20 of
`VMX SR Centerline Data Calculations.xlsx`, so the estimator's centerline term is
the shop's own formula, not a reinvention.

As vectors over `(A1, A2, B1, B2)`:

```
common       = ( 1,  1,  1,  1)/4
differential = ( 0, -1,  1,  0)/2
symmetry     = ( 1, -1, -1,  1)/4
drift        = (-1,  0,  0,  1)
```

Every pairwise dot product is zero, and four orthogonal vectors span R&sup4;. The
decomposition is therefore complete and non-overlapping: attributing a mode to a
parameter does not double-count another mode's information. `test_estimator.py`
asserts this rather than trusting the algebra above.

Why a rotary centerline error cannot appear in the common mode: it enters the two
90&deg; stations with opposite sign, so it cancels in the sum. Why the drift mode
carries no geometry: A1 and B2 are the *same* station, so any difference between
them is setup shift, a loose indicator, or thermal creep.

## The fit

Stacking every test case gives `3N` observation equations in 3 unknowns, solved
as weighted least squares:

```
x = (H' W H)^-1 H' W y,    x = (TZ, AY, AZ)
```

Four properties matter more than the algebra:

**Inverse-variance weights.** Each round's `sigma` comes from its own drift mode
(`|B2 - A1| / sqrt(2)`, floored at 1 &micro;m &mdash; the indicator resolution). A
sloppy round is not discarded, it is trusted less. This is what a machinist does
by instinct and what Gauss&ndash;Markov says is optimal.

**Huber robust reweighting (IRLS).** One mis-keyed cell in a table of three
should not quietly move the answer. Residuals beyond `1.345 sigma` are
down-weighted linearly instead of quadratically, so a bad row loses influence
rather than dominating. The scale is estimated by median absolute deviation, not
standard deviation &mdash; otherwise the outlier inflates the very scale it is
judged against.

**Honest uncertainty.** The parameter covariance yields a standard error and a
Student-*t* 95% interval per parameter. `AZ = 407.664` is not an answer;
`AZ = 407.664 &plusmn; 0.008` tells the operator whether to take more rounds.

**Observability check.** The normal-matrix conditioning says whether the supplied
rounds actually constrain all three parameters. Rounds that never moved AY cannot
determine AY, and the estimator says so instead of returning a confident number.

## How many test cases

The default minimum is **five** (`MIN_TEST_CASES`). Three is the bare algebraic
minimum for three unknowns, but a fit with no spare information cannot separate
real geometry from measurement scatter and cannot judge any row as bad. Five is
where every safeguard is actually live. There is no upper limit; more rounds
tighten the intervals. This matches the practice in the procedure research, which
recommends 5&ndash;12 probing positions precisely to average probe noise.

## Blaming a row is harder than down-weighting it

Down-weighting is always on. *Naming* a row to the operator has to clear three
independent gates, and each one exists because of a real wrong answer this
produced:

**A majority to disagree with** (`MIN_CASES_FOR_OUTLIER_FLAG`). Outlier detection
is a claim about a minority. Below the threshold there is no majority, and the
robust scale is estimated from the same few rows being judged.

**Physical significance, not just statistical** (`OUTLIER_FLOOR_MM`, 2 &micro;m).
When repeatability is tight the robust scale becomes very small, so a row
differing by two microns can exceed the sigma threshold. Two microns is one dial
indicator division. A row must be both statistically unusual *and* wrong by more
than the instrument can resolve. Either test alone gives a bad answer: sigma alone
flags indicator noise, millimetres alone ignores how repeatable the set is.

**A strict minority** (`MAX_OUTLIER_FRACTION`). If half the rows or more exceed
the threshold, there is no majority left to appeal to. Listing most of the table
tells the operator nothing actionable, so the estimator sets `inconsistent`
instead and reports a set-level problem: usually the loaded master data moved
between rounds by more than the readings did, meaning the readings are not
responding to the parameter being adjusted. That diagnosis is useful; a list of
four accused rows is not.

Note that `outliers == []` and `inconsistent == True` are different states, and
the panel renders them differently. Silence is never mistaken for a clean bill of
health.

### A bug worth recording

The first version standardised residuals by dividing by the robust scale without
subtracting the robust centre. When one bad row drags the fit, the good rows all
share the same nonzero residual &mdash; so judging them against zero penalised the
majority for the minority's error, and with six identical rows plus one bad one,
*all seven* were flagged. The centre and the scale both have to be robust.
`_robust_centre_and_scale` also handles MAD collapsing to zero, which happens
whenever more than half the rows are identical.

## What is not modelled

- **Rotary angle deviation.** The estimator assumes A2 and B1 are exactly
  opposite and the zero stations are at zero. Angles are recorded and warned
  about elsewhere (`metrics.evaluate`), but the mode basis does not correct for
  them. Probing off-nominal invalidates the halved difference.
- **Thermal drift within a round.** Captured only as noise via the drift mode.
- **Tool-length change between rounds.** Recorded per test case, surfaced to the
  operator, but not yet a fitted parameter.

## Locking an axis

An operator who has verified an axis another way can hold it at an exact value.
A locked axis is removed from the estimation by elimination:

    H_f x_f = y - H_c c

where `c` is the locked value. The reduced normal equations are solved for the
free parameters only, so the locked axis has zero variance, contributes no degree
of freedom, and the remaining axes each gain one. This is the standard treatment
(Bjorck 1996 sec. 2.6; Golub & Van Loan 2013 sec. 12.1). The alternatives were
considered and rejected: a Lagrange/KKT block system computes multipliers with no
physical meaning here, and a Tikhonov prior would be a soft constraint when the
operator asked for an exact one.

Because the design is block diagonal — one orthogonal mode per parameter — a lock
on one axis provably cannot move another. There is a test asserting exactly that.

**Locking never hides a disagreement.** The unconstrained fit is always computed,
so the lock can be tested against the data:

    t = (free_estimate - locked_value) / SE(free_estimate)

with a joint F test across all locks (Draper & Smith 1998 sec. 3.3):

    F = ((SSR_locked - SSR_free) / q) / (SSR_free / dof_free)

Beyond three sigma the UI reports the disagreement in sigma rather than returning
a fit that quietly absorbed the error. Residual rows belonging to a locked mode
are also excluded from the robust scale and from outlier blame: every round shares
that residual, so including it would either accuse the whole table or inflate the
yardstick until a genuinely bad round became invisible.

## Tool geometry

A change in the reference tool reading `R` is **perfectly aliased with TZ**: a
tool 5 µm longer shifts all four readings equally, which is exactly the common
mode. No amount of data separates the two inside one test case (ISO 230-1:2012
sec. 6.1.3; Weikert, CIRP Annals 53(1) 2004). So `R` is never fitted. Locking the
tool geometry declares a nominal and reports:

* per-round deviation from that nominal against a tolerance, naming the exact
  round whose tool moved; and
* the correlation between `R` and the common mode across rounds, with its t
  statistic — the signature of tool geometry leaking into TZ. This check needs no
  declared nominal, so it always runs.

## Charts

Every plotted value is computed server-side in `estimator._chart_diagnostics` and
drawn as hand-built inline SVG. Nothing is re-derived in the browser, because a
chart that recomputes what the table above it shows will eventually disagree with
it. No charting library is loaded; there is a browser check asserting that.

| Chart | What the machinist reads |
| --- | --- |
| Parameter error bars | Is the answer tight enough to key in? Locked axes draw as a pin with no interval. |
| Residual scatter | Which round disagrees with the fit, in microns, against the same threshold the estimator flags on. |
| Drift run chart | Did the setup move while measuring? Robust ±2σ/±3σ control limits from the drift's own scatter. |
| Mode bars | Which physical mode carries the error, round by round. |
| Normal probability | Are the 95% intervals trustworthy at all? Blom positions, `(i − 3/8)/(n + 1/4)`. |

## Method references

The method, not the constants: ISO 230-7:2015 (rotary axis geometric accuracy),
ISO 230-1:2012 (reference artefact uncertainty), ASME B5.54-2005 (R2020) on data
reduction, the Weikert R-test (CIRP 2004) for fitting axis-of-rotation parameters
from redundant probing rounds, Huber (1964) for the robust loss, Bjorck (1996) and
Golub & Van Loan (2013) for the constrained solve, Draper & Smith (1998) for the
constraint F test, Blom (1958) for the normal plotting positions, and the GUM
(JCGM 100:2008) for the toolkit's combined uncertainty.

Per ASME B5.54, conformance limits "shall be the subject of contractual
agreement", which is why every threshold in `metrics.Thresholds` is configurable
rather than a hard-coded micron figure.

## Where the code lives

| Concern | File |
| --- | --- |
| Mode decomposition, the fit, uncertainty, locks, chart data | `src/calibration/estimator.py` |
| Validation and data shapes | `src/calibration/models.py` |
| Quality gates (single source of truth) | `src/calibration/metrics.py` |
| Single-round correction control law | `src/calibration/solver.py` |
| Workflow layer, lock parsing, toolkit conventions | `src/calibration/service.py` |
| HTTP (`POST /api/v2/estimate`) | `src/calibration/api.py` |
| Batch table UI | `web/index.html`, `web/js/app.js` |
| Charts (inline SVG, no library) | `web/js/charts.js` |
| Measurement toolkit | `web/js/toolkit.js` |

Request shape for a locked fit:

```json
{
  "test_cases": [ ... ],
  "locks": { "TZ": 607.6810, "AY": null, "AZ": null },
  "tool_lock": { "nominal": 127.0050, "tolerance": 0.005 }
}
```

`null`, absent, or an empty string all mean "free". An empty input box is never
read as a lock at zero — that would pin an axis hundreds of millimetres from the
truth and present it as exact.

Tests: `tests/unit/test_estimator.py` (structural properties, exact recovery,
robustness, historical workbook data), `tests/unit/test_locks.py` (locking,
degrees of freedom, lock diagnostics, tool geometry, chart payload, lock parsing),
`tests/integration/test_estimate_api.py` (HTTP contract),
`tests/integration/test_calibrator_ui.mjs` (real modules in a DOM stub against the
live API), `tests/integration/visual_check.mjs` (headless browser, screenshots to
`.verify/`).
