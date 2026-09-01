# Estimating master data (TZ, AY, AZ) from N test cases

<!--
TUNING 2026-08-11 — 100-trial Monte Carlo (seed 42, 160 configs ×100 = 16 000 fits, truth TZ607.681 AY280.405 AZ407.518)
Fresh coverage (current CHI2 0.6,5.0 / OUTLIER 4.5): 89.8% mean (N5 92.7% / N8 93.0% / N12 92.0% / N20 89.0%).
Interval still honest at small N where operators work; N=20 shortfall 1.36× is 1µm quantisation + pooled floor (GUM §4.2), not t-table.
chi2 200×8×15µm: median CLEAN 1.37 ONE 0.59 TWO 0.41 POOR 0.28 DRIFT 4.06; clean inside 86% (0.6,5.0) vs 74% (0.3,2.2 study) — study band worse (clean -17pts, one-outlier -39pts).
Outlier sigma sweep N8σ15: 3.5 FP46% TP27%, 4.0 FP30% TP14%, 4.5 FP20% TP8% (current), 6.0 FP7% TP0% — 4.5 optimal (Huber protects fit).
Decision: KEEP CHI2 (0.6,5.0) and OUTLIER 4.5. Alternative 92% chi2 is (0.40,5.0) at cost ONE 50→82% FN. Repro: PYTHONPATH=. /opt/homebrew/bin/python3.12 -u tests/simulation/run_study.py --trials 100 --seed 42

LEVERAGE SWEEP 2026-09-01 — 60-trial Monte Carlo (seed 11), CONVENTION_LEVERAGE_MIN swept 4.0 → 3.0 / 2.5 / 2.0.
Question: does letting the dual-fit sign gate assess lower-leverage sets reduce the SIGN_FLIPPED blind rate?
Answer: NO. SIGN_FLIPPED trustworthy% at σ=15µm is IDENTICAL at 2.0/2.5/3.0 (N5 38.3, N6 40.0, N8 53.3, N12 63.3, N20 70.0)
because at that spread the AZ leverage is ~1.7 and the gate declines to assess regardless of a 4.0/3.0/2.0 threshold.
Cost is real though: CLEAN trustworthy% falls 65.0 (lev 2.0) → 64.6 (2.5) → 62.2 (3.0), and ONE_OUTLIER 23.8 → 16.2.
Mean coverage unchanged at 86.59% across all three. Decision: KEEP CONVENTION_LEVERAGE_MIN 4.0 — lowering it buys
nothing and costs false alarms. The blind spot is closed by VARYING LOADED AZ ~50µm across rounds (a shop procedure
change, not a threshold change), which raises leverage above the gate and drives SIGN_FLIPPED to 0/30.
Repro: PYTHONPATH=. /opt/homebrew/bin/python3.12 -u tests/simulation/run_study.py --trials 60 --seed 11

DUAL-FIT GATE FIX 2026-09-01 — the gate was reading max-over-axes leverage, so a set with large TZ spread and
IDENTICAL loaded AZ passed the gate and ran both flag arms on an untestable differential. Now gated on AZ leverage only.
SIGN_FLIPPED blind rate (% graded trustworthy) at seed 11, 40 trials: was N5 36.7 / N6 38.3 / N8 53.3 / N12 63.3 /
N20 70.0 at sigma=15um; now 0.0 in EVERY N x sigma cell (one 2.5% cell at N5/sigma5). IDENTICAL_LOADED stays 0.0.
READ THIS BEFORE CELEBRATING: the blind rate went to zero because the gate now WITHHOLDS the trustworthy grade when it
cannot test the sign, not because it detects the flip. The cost is real and visible: CLEAN trustworthy% at sigma>=15um
went 61.7-73.3 -> 0.0. At sigma>=15um the harness varies loaded AZ by only ~1.1x its noise, so NOTHING is certified
there any more -- a shop at that noise level now always gets "provisional, the loaded AZ does not vary enough".
That is the correct answer to an untestable set, but it means the trustworthy grade is now reserved for sets that
actually earn it. On sets where loaded AZ genuinely varies (sigma<=5um here) flagged/clean separate with no overlap:
0 false flags in 856 assessed CLEAN sets, 284 of 286 assessed SIGN_FLIPPED sets flagged.
The AZ-only SSR ratio is 2-3x sharper than the old all-rows ratio (SIGN_FLIPPED sigma5 median 0.088 vs 0.275) and
costs CLEAN 0.0 points -- measured by reverting that change alone.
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

**The one-to-one mode&rarr;parameter mapping is a property of the setup, not of the
algebra.** It holds exactly &mdash; TZ&rarr;common, AY&rarr;symmetry,
AZ&rarr;differential, each 1:1 with zero cross-terms &mdash; for a *radial*
indicator carried by the *rotary*. Measured against independent rigid-body
physics on noise-free data at that setup: &chi;&sup2;/&nu; = 0.03, worst-axis error
under 0.2 &micro;m across 200 randomised cases, graded trustworthy. Turn the dial
to read Z instead and the same truth gives &chi;&sup2;/&nu; in the hundreds to
low thousands (664 median at &plusmn;50 &micro;m of loaded spread, 1137 on the
six-round fixture set), because AY and AZ swap modes and AZ splits half into the
common mode. Clamp the
dial to the table and AY splits half into common. The design matrix cannot express
either case, and no amount of data repairs a wrong design matrix. See
`docs/research/reading-model.md` for the full response matrix per setup, and
`## What is not modelled` above for what the operator has to do about it.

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
- **How the indicator is mounted.** The mode basis requires a dial carried by the
  rotary, sweeping around with the assembly. That is what makes the AY term
  *reverse* sign between the zero stations and the &plusmn;90&deg; pair
  (`A1 = e_TZ + e_AY` against `B1 = e_TZ + e_AZ &minus; e_AY`). A dial clamped to
  the table cannot do that &mdash; swing the part to 90&deg; and the Y component
  of a fixed error fades to zero, because cos(90&deg;) = 0, rather than
  reversing. Both setups are ordinary shop practice; this one inverts only the
  rotating mount, and nothing in the request schema asks which the operator has.
- **Which way the dial points.** The basis assumes a *radial* indicator, reading
  along Y of the rotated frame. With a purely Z-sensitive dial the same truth and
  the same rounds give &chi;&sup2;/&nu; in the hundreds instead of 0.03,
  because AY and AZ swap modes and AZ stops being a pure mode at all. This is the
  setup the vendor procedures describe, not an arbitrary pick: Haas derives the
  Z centre from the *Y* readings at &plusmn;90&deg;.
- **Whether the dial was re-zeroed between stations.** Readings must be absolute,
  with the bezel zeroed once and read at every station after. Re-zeroing makes
  each reading a rotation difference `(I &minus; R(theta)) e`, and since
  `(I &minus; R(0)) = 0` the two zero stations then carry no centreline
  information whatever.

  None of the three is a bug &mdash; the estimator is self-consistent and correct
  given them, and reproduces independent rigid-body physics to
  1.4&times;10&#8315;&#185;&#8311;&nbsp;mm when they hold. But each one changes
  what an operator does at the machine, and each was previously written down
  nowhere. Measured costs, the response matrix for every mount and orientation,
  and the safety result &mdash; 800 violated cases, 800 graded `not trustworthy`,
  **zero certified wrong** &mdash; are in
  `docs/research/reading-model.md`. The estimator refuses rather than lying, so a
  mis-set indicator costs an hour, not a part.

## The sign convention, settled

This was the repository's longest-standing open question: no published *standard*
fixes a sign or station-order convention for dial-indicator rotary centerline
work, so the convention check measures whether a data set can self-verify rather
than assuming one. That remains the right design. But the *vendor* convention is
now documented, and it is worth recording because it decides what an operator
should type.

**Hurco's own procedure works the example negative.** The "Alternate 5-Axis
Trunnion Centerline Procedure" contains a filled-in case with
`PART KINEMATICS Z REFERENCE = -23.9851 in` (about &minus;609 mm) and derives
`ROTARY CENTERLINE Z` from it by subtracting an edge-find offset
(`-23.9851 - .004 = -23.9891`). The WinMax field glossary defines
**Rotary Centerline X/Y/Z** as "the machine coordinate for the center of
rotation", and **Part Kinematics Z Reference** as "the Z-axis position for the
Part Kinematics Z Reference location". Those are *absolute machine coordinates*,
not errors and not corrections. On a VMC the table sits far below Z home, so the
coordinate is a large negative number, and &minus;609 mm is the same quantity on
the same class of machine as the 607.681 in our own shop log.

**The 2014 shop sheet is therefore not a counter-example.** It records
`607.681 / 280.405 / 407.518` with no minus signs, because it is a hand-written
form logging magnitudes. That is ordinary practice, and it is why the fixture
tests in `tests/unit/test_real_shop_data.py` assert what the sheet literally
contains while the UI placeholders show the negative form the control displays.

**Independent confirmation of the formula, from Haas.** Setting 302
(MRZP Z Offset Master) is documented as
`G57 Z - ((G57 Y - G58 Y) / 2)`, where G57 is probed at A = +90&deg; and G58 at
A = &minus;90&deg;. The `(plus90 - minus90) / 2` term is exactly this estimator's
differential mode `d = (B1 - A2)/2`, and it is *subtracted from* the A = 0&deg;
position &mdash; the same direction as `truth = loaded - observed_error`. Note
also that Haas takes the Y centre as the *mean* of the &plusmn;90&deg; readings
and the Z centre from their *difference*, which matches the symmetry/differential
split used here.

**What the estimator does about all this: nothing, deliberately.** It is
sign-agnostic. `_sign_consistency` requires only that one batch be *internally*
consistent, and a wholly-negative batch passes identically to a wholly-positive
one. That is the correct posture given no standard fixes the convention. The real
hazard is a *partial* flip &mdash; keying master data negative while reading the
indicator values as logged &mdash; which applies the correction in the wrong
direction by twice the offset and which no check can catch, because the batch is
still internally consistent. Hence the mixed-sign check, and hence placeholders
that show the sign rather than leaving the operator to guess.

## How this relates to the vendor two-point centre-of-rotation procedure

BobCAD-CAM publishes a procedure for a table-mounted tilt-rotary unit that finds
the *centre of rotation* geometrically: touch the same physical point (the centre
of the platter face) at two tilt positions, record `(X1, Z1)` and `(X2, Z2)`,
construct a 1.000 inch reference line in each orientation, join the corresponding
endpoints, and intersect the two perpendicular bisectors. The intersection is the
centre, reported as X and Z relative to point 1. Every vendor has a version of
this quantity: Fanuc parameters 19700&ndash;19702, Heidenhain Cycle 451
(`KinematicsOpt`), Siemens `CYCLE996` swivel-data vectors, Haas MRZP settings
255&ndash;257, and Renishaw AxiSet's "pivot point".

**The construction is exact, not an approximation.** It is the classical pole of a
planar displacement: both the point pair and the reference-line endpoint pair are
chords of circles centred on the pivot, and a chord's perpendicular bisector
passes through its centre, so the intersection is the centre. In closed form, with
`M` the midpoint, `d = P2 - P1`, and `J` a +90&deg; rotation:

```
C = M + (1/2)cot(theta/2) * J d
r = |d| / (2 sin(theta/2))
```

At theta = 90&deg;, cot(45&deg;) = 1, which is exactly the vendor's picture. The
sensitivity to coordinate noise is a pure similarity of scale `1/(2 sin(theta/2))`,
so `sigma_C = sigma / (sqrt(2) sin(theta/2))`: 1.00 sigma at 90&deg;, 2.7 sigma at
30&deg;, 8.1 sigma at 10&deg;. Ninety degrees is the sweet spot only because it is
the largest span a tilt axis normally reaches &mdash; a range limit, not a
mathematical optimum, since the error falls monotonically toward 180&deg;. Angle
error propagates as `r / (2 sin(theta/2))`, about 1.2 &micro;m per 0.001&deg; at
r = 100 mm, which is why every vendor guards the span: Heidenhain forbids measuring
at 0&deg;/360&deg;, and Siemens' `TVL` rejects a triangle whose inside angle is
under 20&deg;.

**What this estimator shares with it, and what it does not.** Our four readings are
indicator *deflections* taken while master data is loaded &mdash; residuals of an
already-compensated machine &mdash; whereas the vendor procedure reads absolute
machine coordinates of an uncompensated pose pair. Mapping the modes:

| Mode | Parameter | Relation to the two-point method |
| --- | --- | --- |
| differential `(B1-A2)/2` | AZ | the same in-plane centre component, in null form: the &plusmn;90&deg; pair puts one feature on opposite sides of the axis, and halving is the chord-midpoint step |
| symmetry `((A1+B2)-(A2+B1))/4` | AY | the in-plane component the indicator cannot see at &plusmn;90&deg;, rotated into the sensitive direction at 0&deg; |
| common `(A1+A2+B1+B2)/4` | TZ | a Z **datum**, which the vendor's "relative to point 1" differencing deliberately cancels |

So AY and AZ together span the same two in-plane centre coordinates the vendor
reports, expressed in a different basis; TZ is extra information the vendor method
structurally cannot see, and is why `R` is perfectly aliased with TZ here.
**Neither method observes axis *direction*** (Siemens `V1`/`V2`, Heidenhain's
mode-2 angle compensation) or radial error motions &mdash; both are position-only.

Two honest limitations follow. The vendor construction has **zero degrees of
freedom**: four numbers determine two unknowns, so a bad touch cannot be detected
at all. Multi-pose circle fitting is strictly better &mdash; it averages as
sqrt(M/2) and yields a residual (Renishaw's "form error", Heidenhain's log
dispersion) that a two-pose construction cannot produce. This estimator has the
opposite problem: it has redundancy and reports it honestly, but it has **no
absolute anchor**, which is precisely why the station-order and sign convention
remains unverified (see `docs/research/hurco-shop-practice.md`) and why the
convention check measures whether *this* data set can self-verify rather than
assuming a convention. A two-point absolute measurement is the cheapest way to
settle that question, because it never touches loaded master data.

That cross-check is implemented in `src/calibration/rotation_center.py`, stdlib
only. `solve_two_pose` is the closed form above, `fit_circle_center` is the
Kasa algebraic fit refined geometrically, and `recover_angle_from_references`
measures the span from the vendor's reference lines instead of assuming 90&deg;.
Nothing in the estimator consumes it yet &mdash; it exists so the sign convention
can be settled by measurement rather than argument.

One result there is worth stating because it contradicts the usual advice. More
poses are *not* automatically more accurate. Measured at 10 &micro;m coordinate
noise on a 100 mm radius with 6 poses:

| Arc span | two-pose, span known | 6-pose circle fit |
| --- | --- | --- |
| 90&deg; | 12.2 &micro;m | 30.8 &micro;m |
| 180&deg; | 12.2 &micro;m | 10.2 &micro;m |
| 270&deg; | 12.2 &micro;m | 7.2 &micro;m |

Below about 180&deg; the circle fit is worse, because it spends information
estimating the radius as a third unknown while the two-pose construction is handed
the angle and solves for two. On the roughly 90&deg; arc a tilt axis actually
reaches, a known-angle two-pose measurement is the more accurate of the two. The
circle fit earns its place by being *checkable* &mdash; it produces a form error,
and a leave-one-out refit over it finds a fouled touch that the plain deviations
hide. Least squares absorbs an outlier by moving the circle toward it: one
50 &micro;m bad touch in five spread out as 4.5 / 17.1 / 25.3 / 17.1 / 4.5
&micro;m, only 2.0&times; the RMS of the others, which is why the check drops each
point and refits rather than thresholding a deviation.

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
error bar is believable. Nine checks run on every fit, each answering one question
in the operator's own terms, and the panel leads with the verdict rather than the
value: **trustworthy**, **provisional**, or **not trustworthy**.

| Check | Question | Statistic | Fails when |
| --- | --- | --- | --- |
| Signs agree across the set | Did one axis change sign between rounds? | raw spread / magnitude spread | opposite signs at the same magnitude |
| Enough spare data to judge the fit | Is there independent spare information? | effective degrees of freedom | no distinct spare rounds |
| Convention self-checkable | Could this set catch a reversed station order? | loaded spread / measurement noise | spread below 4&times; noise |
| Differential sign not inverted | Would the readings fit better with the stations swapped? | weighted SSR of a refit with the differential reflected, and the correlation of loaded AZ with the differential | SSR ratio &lt; 0.6 or r &lt; &minus;0.85 |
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

**Differential sign not inverted.** Knowing a set *could* catch a reversed station
order is not the same as checking whether it *did* happen, so the estimator also
tests the reversal directly. It refits the whole set with the differential mode
reflected &mdash; for every `AZ` row, `target_flipped = 2 * loaded_AZ -
target_normal`, which is exactly what a swap of `A2` and `B1` does to that mode
&mdash; and compares the weighted sum of squared residuals of the two fits. Under
the correct convention the flipped model explains the data no better and the ratio
`SSR_flipped / SSR_normal` sits near 1; under a real swap it collapses, because the
reversed reading order has to contradict itself once the loaded values move. A
second, independent tell comes free: with the differential inverted, the loaded
`AZ` values *anti*-correlate with the observed differential, where normal geometry
correlates positively.

The check fails when the SSR ratio falls below 0.6 or that correlation falls below
&minus;0.85. Both are set clear of the measured populations rather than at the
midpoint: clean sets measure a ratio of 0.85&ndash;1.15 and `r` of +0.8 to +0.99,
swapped sets a ratio of 0.15&ndash;0.35 and `r` near &minus;0.99. Either condition
alone is enough, since one of the two can be undefined on an exact fit.

It only runs when the set has the leverage to see the flip at all &mdash; loaded
spread at least `CONVENTION_LEVERAGE_MIN = 4` times the measurement noise, and no
sign disagreement inflating that spread. Below that the refit has nothing to
discriminate on and the check would be manufacturing a verdict out of noise, so it
reports itself as not assessed instead. That is also why a set whose convention is
not self-verifying is capped at **provisional** however clean it looks: an
unchecked convention is not a passed one, and this is the one failure that prints a
300&nbsp;&micro;m error as exact.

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
| Centre of rotation from probed poses (the absolute cross-check) | `src/calibration/rotation_center.py` |
| Workflow layer, lock parsing, toolkit conventions | `src/calibration/service.py` |
| HTTP (`POST /api/v2/estimate`, `POST /api/v2/adjust`) | `src/calibration/routes.py` |
| Batch table UI | `web/index.html`, `web/js/app.js` |
| Charts (inline SVG, no library) | `web/js/charts.js` |
| Verdict, statistics, agreement charts | `web/js/validation.js` |
| Adjust panel (nudge a candidate, see the miss) | `web/js/adjust.js` |
| Measurement toolkit | `web/js/toolkit.js` |
| Independent physics model (rigid-body kinematics, never imports the estimator) | `tests/simulation/machine.py` |
| Non-circular sweep driven by that model rather than by `predict_readings` | `tests/simulation/physics_sweep.py` |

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
`tests/integration/test_calibration_api.py` (HTTP contract),
`tests/integration/test_calibrator_ui.mjs` (real modules in a DOM stub against the
live API), `tests/integration/smoke_browser.mjs` (manual headless-browser smoke check, not
part of the automated suite).
