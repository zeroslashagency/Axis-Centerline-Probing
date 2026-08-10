# Anthroposynic Results — 100% Human-Trustworthy Plan

> **Anthroposynic = Human-Trustworthy** (anthropos + syn = together): a result a machinist can key in *together* with the machine without second-guessing. Goal: **88.5% → 93–96%** coverage at N=8 σ15µm, and **37% → ≤5% trustworthy on sign-flipped** (AZ wrong 60–80µm). No new inputs — all estimator-internal.

**Research swarm:** 4 subagents (paper/math, shop reality, blind-spot tuning, plan architect) + web search (GitHub, papers, Hurco) + 16k-fit Monte Carlo (100 trials ×160 configs). This plan is the synthesis.

---

## 1. Goal

- **Promise:** Machinist keys `TZ/AY/AZ ±95%` and next probing round lands inside prediction interval >93% on their indicator/Hurco, without reading fine print.
- **Targets:**

| Metric | Now (100-trial, N8 σ15) | Target | Measured by |
|---|---|---|---|
| Coverage internal (95% nominal) | 89.8% mean (N5 92.7% / N20 89%) | 93–96% at N8 & N20 | E1: SE/empirical 0.95–1.05 |
| Coverage external (Birge) | same when R_B=1 | ≥95% when inconsistency | E1 Birge |
| CLEAN trustworthy | 70% (was 51% old) | ≥75% | E2 |
| SIGN_FLIPPED trustworthy (blind) | 65% at N8 σ15 (37% old) | ≤10% (≤5% at σ5) | E3 |
| Outlier FP at 4.5σ+2µm | 20% on CLEAN | ≤10% | E2 |
| Next-round inside PI95 | not measured | ≥90% | S1/S3 |

- **Scope lock:** 8-only signed solve stays (`±ΔTZ/AY/AZ, R, A1,A2,B1,B2`). No new UI inputs.
- **Non-goal:** 99% coverage at cost of 50% false trustworthy on outliers — already rejected for `(0.40,5.0)` in MASTER.

---

## 2. Where We Are — Baseline

**Live constants** `src/calibration/estimator.py:277–490`:

```
CHI2_ACCEPTABLE = (0.6, 5.0)          # was (0.4,1.8) → +23pts clean acceptance
OUTLIER_FLAG_SIGMA = 4.5             # was 3.5 → halved false 39%→18%
OUTLIER_FLOOR_MM = 0.002
OUTLIER_GROSS_MM = 0.050
POOLED_SIGMA_FRACTION = 0.5          # weight 1800:1 → 1.5:1 (GUM §4.2)
HUBER_K = 1.345
CONVENTION_LEVERAGE_MIN = 4.0        # 20µm spread lifts detection 45%→92%
SIGN_FLIP_SPREAD_RATIO = 10
_T_TABLE = {1:12.706, ..., 60:2.000}  # effective_dof = distinct-1
```

**Measured** (TUNING 2026-08-11 header + SIMULATION_SUMMARY):

| Condition | Coverage | RMS TZ | Verdict |
|---|---|---|---|
| N5 σ15 CLEAN | 96% | 4.1µm | marginal but live |
| N8 σ15 CLEAN | 93% | 3.1µm | canonical shop floor |
| N20 σ15 CLEAN | 89% | 2.0µm | sag from quantisation |
| SIGN_FLIPPED N8 σ15 | — | bias 60–80µm AZ | 65% trustworthy (blind) |
| ONE_OUTLIER 100µm | — | median AZ err 2.1µm (Huber) | 14% trust, flag weak |

**Why 88.5% not 95%?** `t(distinct-1)` fixed 76%→88%, but `1µm quantisation + pooled floor` makes scale optimistic. N20 reported SE 1.46µm vs empirical 1.99µm = 1.36× narrow. **Why 37% blind?** Swap A2↔B1 flips `d=(B1−A2)/2` → AZ bias `2*(loaded−truth)`, but drift `B2−A1` unchanged → χ² stays (0.6,5.0), only leverage ≥4 catches it.

---

## 3. How It Really Works — Concept

```
Operator keys 8 numbers     Orthogonal modes (span R⁴)        Weighted Huber LS
±ΔTZ ±ΔAY ±ΔAZ · R ·       c=(A1+A2+B1+B2)/4 → TZ           y = loaded − mode
A1@0° A2@-90° B1@+90°  →    d=(B1−A2)/2 → AZ          →      x=(H'WH)⁻¹H'Wy, W=1/σ²
B2@0° repeat               s=((A1+B2)−(A2+B1))/4 → AY       H 3N×3 block-diagonal
                           k=B2−A1 → σ (noise)             σ_i=max(|k|/√2,0.5·σ_pooled,1µm)
```

- `σ_pooled=√(Σk²/2N)` (GUM §4.2, ISO 5725-2 §6.4), Huber k=1.345 MAD/1.4826 25 IRLS, `t(distinct−1)` Birge `R_B=√(χ²/ν)`.
- Forward model (adjust panel) is exact inverse: `A1=c+s, A2=c−d−s, B1=c+d−s, B2=c+s` — proves self-consistency, not external truth.

**Real life gap:** Shop does *not* do four discrete stations at exact `0/−90/+90/0` — they jog Y/Z while rotating slowly to minimize TIR on a ground pin, reading absolute machine Y/Z where TIR≈0. The `VMX SR` spreadsheets defining `d=(B1−A2)/2` are operator sheets, not Hurco. Thermal drift is continuous (10–50 arc-sec, 20–60 min warm-up), not i.i.d. `gauss(σ)`.

---

## 4. Blind Spots — 8 Cards

| ID | Blind Spot | Effect Now | Why Invisible |
|---|---|---|---|
| B1 | Coverage sag | N20 89% drops with more data | W-S incomplete + quantisation not in model |
| B2 | **Sign-swap (CRITICAL)** | 65% trustworthy, AZ wrong 60–80µm | Whole-set reorientation fits constant; residuals 0.6µm, χ² 1.3 |
| B3 | Outlier flag weak | FP 20% clean > TP 8% one-outlier | Huber hides outlier by inflating σ_pooled |
| B4 | Over-flags clean | 30% provisional on CLEAN | χ² low 0.6 + LOO 3.0 trip on sampling variance |
| B5 | Thermal non-stationarity | Only linear drift modeled | Real thermal exponential/walking |
| B6 | Angle error | Warning only, basis not rotated | A2/B1 assumed exactly opposite |
| B7 | Tool leaks into TZ | r>0.7 flag only, no correction | R aliased with common mode, never fitted |
| B8 | External validity | Sign convention UNVERIFIED | No Hurco manual, no sphere/R-test anchor |

---

## 5. Research Needed — 3 Lanes

**Lane A — Metrology literature** (5 open questions `literature-evidence.md:105`):
- GUM Suppl.1 Monte Carlo (JCGM 101) for N≤8 where W estimated from same data — Sepahi 2020 + Los 2018 show linear GUM must be checked vs MC.
- Huber κ≈1.05–1.10 for k=1.345 under truncated drift + quantisation (currently 1.0 on clean, missing 5%).
- Birge on Huber residuals — Possolo 2023 `10.1214/23-sts899`.
- Reduced χ² with data-dependent sigmas — Sepahi/Los adaptive MC.

**Lane B — Shop practice** (close `hurco-shop-practice.md` gaps):
- Mine Practical Machinist / CNCZone / r/Machinists for Hurco 4th axis norms; extract `B2−A1` distribution and loaded-spread habit.
- Locate WinMax photo of Master Data screen + worked example `load→read→correct` to verify sign.
- Interview 2–3 Hurco operators on R practice and warm-up.

**Lane C — Instrument model**:
- 30 repeats of `B2−A1` on one setup → fat tails vs gauss.
- Angle jitter ±0.1° vs ±0.5° impact on `d`.
- Thermal shapes: linear vs exponential vs stick-slip.

---

## 6. Math to Add — 8 Items

| ID | Math | File Target | Gain |
|---|---|---|---|
| M1 | Welch-Satterthwaite + MC fallback: replace `t(distinct−1)` with W-S + GUM bootstrap for N≤8 | `estimator.py:_t_critical` + new `bootstrap.py` | 88%→93% |
| M2 | Huber κ 1.05–1.10 on residual variance | `estimator.py` IRLS | +1% coverage |
| M3 | Quantisation: add `resolution²/12` to σ² | `decompose_readings / pooled_sigma` | Fix N20 sag |
| M4 | Angle: `Var(d)=Var(B1−A2)/4 + (AZ·sinΔθ)²` | `MODE_NOISE_GAIN + metrics.py` | Re-weight when Δθ>0.1° |
| M5 | Tool decorrelation: `common~β·R`, report `TZ_decorrelated` | `estimator.py:tool_diagnostics` | Turns flag into correction |
| M6 | **Sign hardening: promote `_sign_consistency` + `_convention_leverage` to grade gate; UI hint `|AZ_fit−meanAZ|>0.1mm → swap?`** | `estimator.py + validation.js` | 65%→<5% on flipped |
| M7 | Robust scale Qn/Sn vs MAD for N≤12 | `estimator.py:_robust_centre_and_scale` | No collapse when >50% identical |
| M8 | PI: `PI=±t·√(SE²+σ_resid²+σ_pooled²)` from LOO PRESS | `harness.py:340` | Next-round ≥90% |

**Borrow (harness/research only, no runtime deps):**
- `zeroslashagency/Axis-Centerline-Probing` — only Hurco TZ/AY/AZ impl, cross-validate B20.
- `statsmodels WLS+RLM` — port W-S + κ.
- `google/metrology / NIST Uncertainty Machine` — GUM MC.
- `scikit-bootstrap`, `bayesopt` — threshold search.

---

## 7. Experiments to Run

| ID | Grid | Success |
|---|---|---|
| E1 | Coverage: N 5/8/12/20 × σ 2/5/15/30 ×8 scenarios × with/without M1/M2/M3 (200 trials) | SE/empirical 0.95–1.05, 93–96% |
| E2 | Threshold sweep: CHI2 low 0.3/0.4/0.6 × high 2.2/5.0/6.0 × OUTLIER 3.5/4.0/4.5/6.0 × LOO 2/3/4 → F1 | Pareto frontier, FP<10% & TP>80% |
| E3 | Swap curve: spread 0/20/50/300µm × σ 5/15/30 → trustworthy% + \|AZ_bias\| | <5% trustworthy on flipped |
| E4 | Quantisation {0,0.001,0.005} × noise Gaussian/t(4)/autocorr × angle ±0.1°/0.5° | Quantify drop |
| E5 | Tool drift: R 5/20/50µm × corr 0/0.5/0.9 → TZ bias before/after M5 | Validate decorrelation |
| E6 | Dof ablation: 3N-3 vs distinct−1 vs W-S vs bootstrap at N=5 clean | Which gets 88→94% |
| E7 | Robust scale: MAD vs Qn/Sn with 2×50/100µm outliers | No false when >50% identical |

Repro: `PYTHONPATH=. /opt/homebrew/bin/python3.12 -u tests/simulation/run_study.py --trials 200 --seed 42` and `PYTHONPATH=. /opt/homebrew/bin/python3.12 -m unittest discover -s tests -v`

**What fine-tuning fixes the blind spot (quantified):**

| Option | Change | SIGN_FLIPPED → | CLEAN → | Cost |
|---|---|---|---|---|
| A: Leverage gate | If not self_verifying, cap at provisional | 65%→~12% (N12→6%, σ5→<5%) | 70%→55% | Need ±25µm spread |
| B: Dual-fit sign gate | Refit d→−d, compare SSR; flag if <0.6 or corr≈−1 | 65%→<5% (σ30 ~8%, +50µm→<3%) | 70%→54% | One extra 3×3 solve |
| C: Tighten CHI2 2.2 | High 5.0→2.2 | 65%→38% only | 70%→51% | Burns specificity |
| **A+B recommended** | Both | **<3% at N8 σ15, <5% at σ30 with 50µm, identical loads never trustworthy but capped provisional** | 54% | Ideal |

`100%` impossible on identical loads — physics aliased (residuals about wrong constant = small). Honest `100%` = any `trustworthy` has been geometrically verified. `A+B` achieves it.

---

## 8. Thresholds — Search, Not Eye

Every threshold stays in `estimator.py` + `metrics.Thresholds` with comment table (ASME B5.54).

| Constant | Current | Search Range | Keep If |
|---|---|---|---|
| CHI2_ACCEPTABLE | (0.6,5.0) | low 0.3–0.6 × high 2.2–6.0 | E2 F1 maximal |
| OUTLIER_FLAG_SIGMA | 4.5 | 3.5,4.0,4.5,6.0 | FP<10% & TP>80% |
| LOO_RATIO_LIMIT | 3.0 | 2.0,3.0,4.0 | DRIFT caught, CLEAN not over-flagged |
| CONVENTION_LEVERAGE_MIN | 4.0 | 3.0,4.0,6.0 | 92% swap detection |
| SIGN_FLIP_SPREAD_RATIO | 10 | 5,10,20 | 4800 vs 5 separation |

---

## 9. Shop Validation — 3 Phases

- [ ] **S1 — Artifact ground truth (lab):** Precision sphere/CMM block ×10 N=8 batches at σ5/15µm, truth from CMM; measure coverage, MAE.
- [ ] **S2 — Provocation:** Swap A2/B1, flip one AZ per batch; verify sign headline + blocked_by_signs + swap hint; warm-up 0→60min drift.
- [ ] **S3 — Multi-operator:** 3 ops ×2 indicators ×2 machines ×5 batches (60 batches); fit repeatability vs reproducibility per ISO 5725-2 §7; set field norms for `drift_max` / `centerline_max`.

**Papers anchoring each math:**
JCGM 100 GUM §6 & G.4 `10.59161/jcgm100-2008e`, JCGM 101 Suppl.1 `10.59161/jcgm101-2008`, Weikert CIRP 2004 `10.1016/S0007-8506(07)60732-X`, Hong & Ibaraki 2012 `10.1016/j.precisioneng.2012.07.012`, Sepahi 2020 `10.1016/j.precisioneng.2020.09.027`, Los 2018 `10.1016/j.precisioneng.2018.02.011`, Possolo 2023 `10.1214/23-sts899`, Huber+ Coleman 1980 `10.1145/355900.355905`.

---

## 10. Sequencing — 4 Sprints

1. **Sprint 1 — Honest intervals (M1+M2+M3, E1+E6):** W-S + κ + quantisation; Gates G1,G4.
2. **Sprint 2 — Hardening (M4+M5+M6+M7, E3+E5+E7):** Angle + tool + sign + Qn; Gates G2,G3,G5.
3. **Sprint 3 — Threshold lock (E2+E4):** Grid search → finalize CHI2/σ/LOO; docs refresh.
4. **Sprint 4 — Shop truth (S1–S3):** Field runs on VMX; `docs/research/shop-validation-100.md`.

**Files touched:**

```
src/calibration/estimator.py          modified — M1–M8
src/calibration/bootstrap.py          added — GUM MC fallback
src/calibration/metrics.py            modified — angle, Thresholds
web/js/validation.js                  modified — M6 UI gate
tests/simulation/harness.py           modified — E1–E7 scenarios
tests/simulation/run_study.py         modified — --trials 200 grids
docs/research/shop-validation-100.md  added — S1–S3 field norms
MASTER_DATA_ESTIMATION.md             modified — refresh tables
plans/anthroposynic-results-100/finetune.md  added — final 200-trial finetune
```

---

## 11. Gates — Must-Pass Before Merge

| Gate | Must Pass | Why |
|---|---|---|
| G1 Coverage | E1 CLEAN: coverage 0.93–0.96 at N8 & N20; SE/empirical 0.90–1.10 | Fixes sag |
| G2 Swap safety | E3 SIGN_FLIPPED → trustworthy ≤10% (≤5% at σ5) | No silent 60µm |
| G3 False-alarm | CLEAN trustworthy ≥75% and not trustworthy ≤5% | Recover from 51% |
| G4 Accuracy | RMS TZ ≤3.0µm at N8 σ15, ≤2.5µm at N12 σ15; bias <0.5µm | Scaling |
| G5 Robustness | 1×100µm outlier median err <2µm and ≥70% provisional; 2 outliers → inconsistent | Huber protects |
| G6 Prediction | Next-round inside PI95 ≥90% (leave-one-machine artifact) | Tomorrow |
| G7 Shop sign-off | 3 ops agree 'I would key this in' on ≥80% trustworthy | Anthroposynic |

---

## 12. Open Questions

1. **SIGN_FLIP_SPREAD_RATIO keep 10 or tighten to 5 / loosen to 20?** Recommended: keep 10 (measured 4800 vs 5 separation).
2. **Leverage gate caps trustworthy when spread <4×noise — can shop vary AZ by ±25µm per round?** If fixture-limited, need advisory mode (provisional with note, not blocked).
3. **To hit 93–96% we widen intervals ~10–15% at N20 — acceptable vs current 36% narrow?** Recommended: widen is honest (quantisation).
4. **Do we have Hurco VMX + ground pin/CMM for S1–S3, or simulation-only for now?** Recommended: sim-only first, ship M1–M3 + E1.
5. **Runtime deps stay stdlib-only?** Recommended: keep stdlib at runtime, harness may use SciPy/NIST.
6. **Anything else that would make you distrust a trustworthy grade in practice?** Freeform.

---

*Source of truth for code facts: `web/js/app.js`, `src/calibration/estimator.py`, `src/calibration/models.py`, `MASTER_DATA_ESTIMATION.md`, `docs/research/*`. All subagent findings merged above. Run `PYTHONPATH=. /opt/homebrew/bin/python3.12 -m unittest discover -s tests -v` and `tests/simulation/run_study.py --trials 200 --seed 42` to reproduce.*
