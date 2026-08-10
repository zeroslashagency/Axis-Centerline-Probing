# Estimating master data (TZ, AY, AZ) from N test cases

<!--
TUNING 2026-08-11 — 100-trial Monte Carlo (seed 42, 160 configs ×100 = 16 000 fits, truth TZ607.681 AY280.405 AZ407.518)
Fresh coverage (current CHI2 0.6,5.0 / OUTLIER 4.5): 89.8% mean (N5 92.7% / N8 93.0% / N12 92.0% / N20 89.0%).
Interval still honest at small N where operators work; N=20 shortfall 1.36× is 1µm quantisation + pooled floor (GUM §4.2), not t-table.
chi2 200×8×15µm: median CLEAN 1.37 ONE 0.59 TWO 0.41 POOR 0.28 DRIFT 4.06; clean inside 86% (0.6,5.0) vs 74% (0.3,2.2 study) — study band worse (clean -17pts, one-outlier -39pts).
Outlier sigma sweep N8σ15: 3.5 FP46% TP27%, 4.0 FP30% TP14%, 4.5 FP20% TP8% (current), 6.0 FP7% TP0% — 4.5 optimal (Huber protects fit).
Decision: KEEP CHI2 (0.6,5.0) and OUTLIER 4.5. Alternative 92% chi2 is (0.40,5.0) at cost ONE 50→82% FN. Repro: PYTHONPATH=. /opt/homebrew/bin/python3.12 -u tests/simulation/run_study.py --trials 100 --seed 42
-->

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

**Inverse-variance weights, floored by the pooled scatter.** Each round's `sigma`
starts from its own drift mode (`|B2 - A1| / sqrt(2)`). A sloppy round is not
discarded, it is trusted less &mdash; what a machinist does by instinct and what
Gauss&ndash;Markov says is optimal. But one round's drift is a variance estimate on
a *single* degree of freedom, and it can legitimately come out at zero: probe the
same station twice, read the same number twice, and the round claims infinite
precision. Weights go as `1/sigma^2`, so a zero-drift round floored only at the
1 &micro;m instrument resolution outweighs a 30 &micro;m round by roughly 1000:1
and effectively decides the answer alone.

The floor is therefore the *set's* scatter, not the instrument's:

```
sigma_pooled = sqrt( sum(drift_i^2) / 2N )        pooled over every round
sigma_i      = max( |drift_i| / sqrt(2),  0.5 * sigma_pooled,  1 micron )
```

Pooling within-round variances is the standard GUM (JCGM 100:2008 &sect;4.2) and
ISO 5725-2 &sect;6.4 treatment: N rounds give N degrees of freedom instead of one,
so a lucky repeat can no longer dominate. On the five rounds that prompted this,
the weight spread collapsed from ~1800:1 to 1.5:1 and the reported standard error
went from 3.3 &micro;m to 28.5 &micro;m &mdash; the second number being the honest
one, since the rounds disagree with each other by tens of microns.

**Honest uncertainty.** The parameter covariance yields a standard error and a
Student-*t* 95% interval per parameter. `AZ = 407.664` is not an answer;
`AZ = 407.664 &plusmn; 0.008` tells the operator whether to take more rounds.

**Huber robust reweighting (IRLS).** One mis-keyed cell in a table of three
should not quietly move the answer. Residuals beyond `1.345 sigma` are
down-weighted linearly instead of quadratically, so a bad row loses influence
rather than dominating. The scale is estimated by median absolute deviation, not
standard deviation &mdash; otherwise the outlier inflates the very scale it is
judged against.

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

## Can this answer be trusted

A number with an error bar is still just a number if nothing checked whether the
error bar is believable. Eight checks run on every fit, each answering one question
in the operator's own terms, and the panel leads with the verdict rather than the
value: **trustworthy**, **provisional**, or **not trustworthy**.

| Check | Question | Statistic | Fails when |
| --- | --- | --- | --- |
| Signs agree across the set | Did one axis change sign between rounds? | raw spread / magnitude spread | opposite signs at the same magnitude |
| Enough spare data to judge the fit | Is there independent spare information? | effective degrees of freedom | no distinct spare rounds |
| Convention self-checkable | Could this set catch a reversed station order? | loaded spread / measurement noise | spread below 4&times; noise |
| Scatter matches repeatability | Do the rounds disagree by more than the indicator's own noise? | reduced &chi;&sup2; and the Birge ratio | &chi;&sup2;/&nu; outside 0.6&ndash;5.0 |
| No round contradicts the rest | Is any round arguing with the rest? | robust flags, `inconsistent` | a round is named or the set is incoherent |
| Rounds agree with each other | Does the answer move between rounds more than within one? | one-way F test | reproducibility &gt; 2&times; repeatability |
| Answer survives dropping a round | Drop a round: does the fit still predict it? | leave-one-out miss / noise | miss &gt; 3&times; what noise explains |
| Tool geometry held still | Is tool error leaking into TZ? | correlation of R with the common mode | \|r\| &gt; 0.7 or R out of tolerance |

An earlier version of this table promised an "Observable" check backed by
normal-matrix conditioning. That check could never fire: the design matrix is
identity-diagonal, so the condition number is 1.0 for every data set that has ever
been submitted, including five copies of one round. It has been replaced by the
convention check below, which is measured rather than nominal.

**Signs agree across the set.** Master data is signed, and on many machines it is
negative: the shop notebook this was checked against reads `TZ -607.681` and
`AZ -407.518`. Those values are accepted and used exactly as keyed, and the fitted
answer carries the sign back &mdash; a consistently negative six-round set recovers
its truth to 0.3&nbsp;&micro;m.

What is not legitimate is one axis carrying *opposite* signs at the same magnitude
across rounds of one setup. A rotary centerline does not travel 815&nbsp;mm between
two probings, so that is a dropped minus sign while re-keying the table. The fit
cannot absorb it, and before this check existed it did not have to: the notebook's
own rows with `AZ` positive on the first round and negative on the rest returned
&chi;&sup2;/&nu;&nbsp;=&nbsp;39709, a reproducibility ratio of 7160, and five failed
checks &mdash; every one of them blaming the indicator, the setup or the thermal
state. The operator would have gone looking at the machine.

The tell is the ratio of two spreads. With `AZ` at `-407.518` on one row and
`+407.668` on the others the raw spread is 815.186&nbsp;mm while the spread of the
magnitudes is 0.170&nbsp;mm &mdash; a ratio near 4800. An axis genuinely sitting on
zero (`AY` at `-0.002` then `+0.003`) gives a ratio of 5. The threshold is 10, and
only values above 10&nbsp;&micro;m count, so the indicator's last digit never trips
it. When the check fires it owns the verdict headline and the first operator note,
because every other red check is a symptom of the same cell.

**Convention self-checkable.** The four stations are indicated in an order the tool
cannot see. If `A2` and `B1` are read in reverse, the answer comes back wrong by
exactly twice the machine's current offset &mdash; measured: `AZ 407.8180` where the
truth was `407.5180` &mdash; with a standard error of 0.26&nbsp;&micro;m and a grade
of trustworthy. Nothing detects it, because every statistic is computed on residuals
about a fitted constant and a whole-set reorientation fits a constant perfectly.

What breaks the symmetry is variation in the loaded master data: a reversed set can
only fit one constant while the loaded values stand still. Measured detection rate
of a reversed six-round set over 40 seeds:

| Loaded spread | 5 &micro;m noise | 25 &micro;m noise |
| --- | --- | --- |
| identical | 45% | 47% |
| 20 &micro;m | 92% | 57% |
| 50 &micro;m | 100% | 65% |
| 300 &micro;m | 100% | 100% |

So the tool now reports whether *this* set is capable of catching the mistake, and
fails the check when it is not, rather than implying a verification it never did.

**Effective degrees of freedom.** Each round contributes three observation rows but
only one reading of its own noise (the drift `B2 - A1`), so the fit's `3N - 3`
overstates what the interval rests on. Intervals are drawn on the distinct-round
count instead (GUM &sect;G.4). Rounds that duplicate each other to within a micron
are reported and excluded from that count: copying a row is not measuring again.
Correcting this moved measured 95% interval coverage from 76&ndash;79% to
89&ndash;92%.

**Uncertainty floor.** A set with zero residuals used to report a standard error of
exactly zero, printing a possibly-300&nbsp;&micro;m-wrong answer as exact. No
reported error bar may now fall below what the indicator can resolve, and the axes
carrying a floor rather than a measured spread are named in the response.

**Reduced &chi;&sup2; and the Birge ratio.** `chi2/nu` compares how much the rounds
scatter against how much the readings *said* they would scatter. Near 1 the two
agree. Above 1 the model is under-explaining, and
`R_B = sqrt(chi2/nu)` (Birge 1932, still CODATA practice) is the factor the error
bars are too small by. When `R_B > 1` the estimator reports a second, *externally
consistent* interval widened by exactly that factor, and the answer cards show a
"widened for disagreement" line. Reporting only the internal error bar on rounds
that visibly disagree is the single most common way a calibration number lies.

**Repeatability against reproducibility.** A one-way random-effects decomposition
(ISO 5725-2 &sect;7, mirrored in ISO 230-2 Annex B) splits the total variance into
scatter *within* a round (`B2` against `A1`, same station twice) and scatter
*between* rounds. Within-round scatter is the indicator. Between-round scatter is
the setup: fixturing, thermal drift, an indicator that moved. If between exceeds
within by more than 2&times;, the process, not the arithmetic, is the limit, and
taking more rounds will not tighten the answer.

**Leave-one-out.** Each round is dropped in turn, the fit is redone on the rest,
and the dropped round's readings are predicted from that fit. The RMS miss (PRESS,
Allen 1974) is scored against what measurement noise alone would explain,
`sigma_pooled * sqrt(1 + 1/(N-1))`. The refits are honest &mdash; `_fit_modes` is
re-run N times &mdash; because the hat-matrix shortcut is invalid once the weights
are robust and data-dependent.

An earlier version scored this as a predictive R&sup2; and failed clean data at
&minus;0.85. The reason is instructive: R&sup2; compares the fit against the null
model "just average the rounds", and when every round measures the same unchanging
truth, averaging *is* excellent. The null model was the right answer, so beating it
was impossible. The question worth asking is not "beat the mean" but "miss by more
than noise explains".

**The prediction interval.** The 95% *confidence* interval covers where the
parameter is. The *prediction* interval covers what the next round will read, and
it is wider: `sqrt(SE^2 + sigma_residual^2)`. Operators compare against the second
one, because that is the number the machine will produce tomorrow.

A bug worth recording: the first version passed `variance_scale` &mdash; a
dimensionless quantity, residuals already divided by their sigmas &mdash; where a
millimetre sigma belonged, and printed a &plusmn;7 mm band on a 27 &micro;m
process. A regression test now asserts every half-width is under 1 mm, because a
plausible-looking wrong number is worse than an obvious one.

## The adjust module

Reading the fit is one thing; trusting it is another. The adjust panel inverts the
question. Instead of "here is the answer", it lets the machinist type or nudge any
candidate for TZ / AY / AZ and shows what the machine *would have read* under that
candidate, against what it actually read.

The forward model is the decomposition run backwards:

```
common       = TZ_loaded - TZ_candidate
symmetry     = AY_loaded - AY_candidate
differential = AZ_loaded - AZ_candidate

A1 = common + symmetry
A2 = common - differential - symmetry
B1 = common + differential - symmetry
B2 = common + symmetry
```

`POST /api/v2/adjust` scores a candidate against every round: per-station
measured-minus-predicted, RMS and worst miss, and whether each round's miss stays
inside what noise allows (`2*sigma_pooled + |B2 - A1|` for that round &mdash; the
round's own repeat, since a sloppy round is allowed to miss by more).

This is the verification the operator asked for, and it is falsifiable in both
directions. Step TZ by 50 &micro;m and the miss grows, visibly. A test asserts the
sharper claim: no hand-tuned candidate beats the fitted answer on RMS miss. If the
solver were fabricating numbers, hand-tuning would beat it, and the panel would
say so.

Because the forward model and the estimator are inverses, they are a closed loop
&mdash; feed synthetic readings generated by `predict_readings` into the estimator
and the original candidate comes back. `tests/unit/test_validation.py` checks that
round trip, which is what makes the panel evidence rather than decoration.

## Method references

The method, not the constants: ISO 230-7:2015 (rotary axis geometric accuracy),
ISO 230-1:2012 (reference artefact uncertainty), ASME B5.54-2005 (R2020) on data
reduction, the Weikert R-test (CIRP 2004) for fitting axis-of-rotation parameters
from redundant probing rounds, Huber (1964) for the robust loss, Bjorck (1996) and
Golub & Van Loan (2013) for the constrained solve, Draper & Smith (1998) for the
constraint F test, Blom (1958) for the normal plotting positions, the GUM
(JCGM 100:2008 &sect;4.2) for pooled variance and combined uncertainty, ISO 5725-2
(&sect;6.4 pooling, &sect;7 repeatability against reproducibility), Birge (1932) for
the consistency ratio and its use of externally consistent uncertainty, and Allen
(1974) for PRESS / leave-one-out prediction error, and GUM &sect;G.4 for effective
degrees of freedom.

Eighteen retrieved sources, with DOIs and an explicit list of the questions the
literature does *not* settle, are recorded in `docs/research/literature-evidence.md`.
Two findings there bear directly on the code: no published standard fixes a sign or
station-order convention for dial-indicator rotary centerline work (which is why the
convention check measures whether *this* data set can self-verify instead of assuming
a convention), and the consistency correction for Huber M-estimation is roughly
1.0&ndash;1.1 under normality &mdash; not the 1.386 that a fixed-factor implementation
briefly applied here.

The thresholds themselves are tuned against measured error rates from the Monte Carlo
harness in `tests/simulation/`, not chosen by eye; each constant in `estimator.py`
carries the measurement table that set it.

Per ASME B5.54, conformance limits "shall be the subject of contractual
agreement", which is why every threshold in `metrics.Thresholds` is configurable
rather than a hard-coded micron figure.

## Where the code lives

| Concern | File |
| --- | --- |
| Mode decomposition, the fit, uncertainty, locks, chart data | `src/calibration/estimator.py` |
| Trust checks, consistency, variance components, leave-one-out, forward model | `src/calibration/estimator.py` |
| Validation and data shapes | `src/calibration/models.py` |
| Quality gates (single source of truth) | `src/calibration/metrics.py` |
| Single-round correction control law | `src/calibration/solver.py` |
| Workflow layer, lock parsing, toolkit conventions | `src/calibration/service.py` |
| HTTP (`POST /api/v2/estimate`, `POST /api/v2/adjust`) | `src/calibration/routes.py` (`src/calibration/api.py` shim) |
| Batch table UI | `web/index.html`, `web/js/app.js` |
| Charts (inline SVG, no library) | `web/js/charts.js` |
| Verdict, statistics, agreement charts | `web/js/validation.js` |
| Adjust panel (nudge a candidate, see the miss) | `web/js/adjust.js` |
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

Request shape for scoring a candidate by hand:

```json
{
  "test_cases": [ ... ],
  "candidate": { "TZ": 607.6107, "AY": 280.4747, "AZ": 407.5284 }
}
```

All three axes are required here. A candidate is a complete alternative answer, so
a missing axis has no sensible default: falling back to the loaded value or to zero
would silently score a different candidate than the one asked about.

Tests: `tests/unit/test_estimator.py` (structural properties, exact recovery,
robustness, historical workbook data), `tests/unit/test_locks.py` (locking,
degrees of freedom, lock diagnostics, tool geometry, chart payload, lock parsing),
`tests/unit/test_validation.py` (pooled weighting, consistency, variance
components, leave-one-out, prediction interval, verdict, forward model, adjust),
`tests/integration/test_estimate_api.py` (HTTP contract),
`tests/integration/test_calibrator_ui.mjs` (real modules in a DOM stub against the
live API), `tests/integration/visual_check.mjs` (headless browser, screenshots to
`.verify/`).
