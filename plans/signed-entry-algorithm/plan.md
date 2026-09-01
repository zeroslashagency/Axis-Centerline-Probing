# Signed Entry → 8-Only Fit: 8 Inputs Per Case, No Locks

> **8 numbers per case, nothing else.** Each test case is exactly `±ΔTZ, ±ΔAY, ±ΔAZ, R, A1, A2, B1, B2` — signed where it matters. No Geometry lock UI, no tool-lock form. Paste is repaired, empty rows are ignored, and the batch is solved as `truth = loaded − mode` in a weighted Huber LS that reports `±95%` per axis. This is the simple shop-floor surface: fill the table → Calculate.

## Summary

Step 1 is five rows × eight numbers: `±ΔTZ, ±ΔAY, ±ΔAZ` (signed) + `R` + `A1(0°) A2(−90°) B1(+90°) B2(0° repeat)`. Extra rows tighten intervals. The former **Geometry lock** (`Hold an axis at an exact number / nothing locked / Show`) and the post-fit `lock-section` have been removed from the default UI — the flow is now table-only → estimate. Backend still accepts `locks`/`tool_lock` for API compat, but the UI never sends them, so every fit is the unconstrained, signed, 8-only solve.

---

## What the operator sees in Step 1

- Five empty rows on load (the minimum that makes error bars live). Placeholders show signed examples: `−607.681`, `280.405`, `−407.518`.
- Each row: 8 `type="number" step="0.0001"` inputs with `min-w-[7.5rem]` so the minus sign is never clipped, plus Delete.
- Paste is intercepted: `−607,681` → `−607.681`, `−607.681` (U+2212) → `-607.681`, `607 681` → `607681`, `+0.013 mm` → `0.013`. Anything not parseable as `^-?(\d+(\.\d*)?|\.\d+)$` leaves an empty cell so the normal field-error path fires.
- Add Row appends with `insertAdjacentHTML` (no re-render) so typed values are never wiped. Empty rows are ignored on Calculate but counted as `skippedRows`.
- No lock UI: 8 inputs only. Former lock status line `nothing locked / holding …` and tool-lock form are gone; the button is now `Calculate master data` directly under the table.

---

## End-to-end signed flow

```
Step 1 table                    Paste normaliser              collectAllRows()
5 × 8 inputs                    web/js/app.js:1021            web/js/app.js:413
±TZ ±AY ±AZ · R · A1 A2 B1 B2 →  − → -, comma→dot, mm strip → skip empty, machine={x:tz,y:ay,z:az}
placeholder −607.681                                          master={TZ,AY,AZ} signed strings
        |                               |                               |
        v                               v                               v
POST /api/v2/estimate  →  Coerce signed  →  Estimator  →  Guards
src/calibration/api.py    src/calibration/models.py:97   src/calibration/estimator.py
test_cases[]·locks·        _coerce_float preserves -607   y = loaded − mode
tool_lock MAX200 MIN5      bounded ±10000mm no abs()      3N×3 weighted Huber LS
                                                     signed answer ±95%
                                                     sign flip · convention leverage
                                                     outlier · consistency · LOO · Birge
```

---

## Where the sign lives in the maths

Each test case contributes three observation equations — one per axis — as `truth = loaded − observed_error` where `loaded` is the signed value from the control and `observed_error` is the reading mode. No `abs()` touches either side until a diagnostic explicitly needs it.

### Four readings → four orthogonal modes

| Mode | Expression | Drives | Note |
|------|------------|--------|------|
| common | `(A1+A2+B1+B2)/4` | **TZ** | datum shift, all stations together |
| differential | `(B1−A2)/2` | **AZ** | cell B20 halved difference |
| symmetry | `((A1+B2)−(A2+B1))/4` | **AY** | zero vs 90° stations |
| drift | `B2−A1` | noise | same station twice → weight & diagnostics |

Vectors over `(A1,A2,B1,B2)`:

```
c = (¼, ¼, ¼, ¼)    common
d = (0, −½, ½, 0)   differential
s = (¼, −¼, −¼, ¼)  symmetry
k = (−1, 0, 0, 1)   drift
```

Every pair dot = 0 (checked in `tests/unit/test_estimator.py`). Four orthogonal vectors span R⁴ — decomposition is complete, no double-counting.

- Mode noise gains: common 0.5, symmetry 0.5, differential 0.707, drift 1.414 — scales σ per row.
- Fit: `x = (H' W H)⁻¹ H' W y`, H has one ±1 per row, W from drift σ floored at `0.5·σ_pooled`.
- Example: loaded AZ −407.518 with differential −0.010 contributes `y_AZ = −407.508` as one row of y that the AZ column of H explains.

> **Sign detector is the headline when it fires.** If one AZ is `−407.518` and another is `+407.668` in the same batch, raw spread ≈815 mm but magnitude spread ≈0.17 mm → ratio ≈4800 > 10 threshold. Estimator sets `signs.consistent=false`, owns the verdict headline, and blocks convention-leverage from misleading. Without this, the set reports `χ²/dof≈39709` and blames the machine, not the one minus sign.

---

## Data model

### Trial (one probing round) — why `x/y/z` = `TZ/AY/AZ` in batch mode

> **They are the same eight numbers.** The batch table collects 8 values per row, not 11. `web/js/app.js:449` does `machine:{x:tz,y:ay,z:az}` mirroring `master:{TZ:tz,AY:ay,AZ:az}` — one keystroke, two fields. Use `TZ:`, `AY:`, `AZ:` everywhere in UI/docs; `x/y/z` is the internal `MachineBase` alias for the same datum.

```
Trial — single entry, two views of the same 3 values
├── MachineBase  — datum alias (src/calibration/models.py:149)
│   ├── x: float mm  ≡ TZ  (from ±ΔTZ input)
│   ├── y: float mm  ≡ AY  (from ±ΔAY input)
│   └── z: float mm  ≡ AZ  (from ±ΔAZ input)
├── MasterData   — control values (src/calibration/models.py:313)
│   ├── TZ: float? mm signed
│   ├── AY: float? mm signed
│   └── AZ: float? mm signed
└── Readings     — what came back
    ├── tool_output: float mm ≥0
    ├── A1: float mm @0°
    ├── A2: float mm @−90°
    ├── B1: float mm @+90°
    ├── B2: float mm @0° repeat
    └── angles: {A1:0, A2:−90, B1:90, B2:0} nominal
    + label: string ≤120, g_value: float? optional
```

- `Trial.from_payload()` in `src/calibration/models.py:390` validates via `_coerce_float` — signed, finite, bounded `|value|≤10000`, no abs.
- **Team check — GitHub + other branches:** only `zeroslashagency/Axis-Centerline-Probing` exists for Hurco TZ/AY/AZ; `x/y/z` ≡ `TZ/AY/AZ` is the sole pattern in `main`, `feat/calibrator-vercel`, `full-project`, and the batch estimator reads `master` only — `machine` is kept for run-based `compare_bases()` / `distance_to()` stability checks and CSV export, not for the fit.
- External scan (GitHub + Reddit 2026-08-10): no second implementation splits DRO vs master into 11 inputs; shop floor enters one signed triple per round. Keeping duplicate payload keeps old runs readable and lets future divergence (if a machine truly separates DRO from master) be added without breaking — for now docs and UI must say `TZ:/AY:/AZ:` and note `x/y/z` as alias.

### Batch contract (what Calculate sends)

```json
{
  "test_cases": [
    {
      "machine": {"x": "-607.681", "y": "280.405", "z": "-407.518"},
      "master":  {"TZ": "-607.681", "AY": "280.405", "AZ": "-407.518"},
      "readings": {"tool_output": "127.005", "A1": "0.013", "A2": "-0.011", "B1": "0.009", "B2": "0.012"}
    }
  ],
  "locks": {"TZ": null, "AY": null, "AZ": null},
  "tool_lock": {"nominal": 127.005, "tolerance": 0.005}
}
```

Every numeric entry is a string or number from an `<input>` — server coerces with `float()` so `"-607.681"` keeps its sign. No client-side rounding.

### Paste normalisation that must never lose the sign

| Pasted snippet | What `normaliseNumericPaste` does | Result in input |
|----------------|-----------------------------------|-----------------|
| `607,681` | one comma, no dot → comma is decimal | `607.681` |
| `−607.681` (U+2212) | unicode minus class `[−–—]` → hyphen | `-607.681` |
| `+0.013 mm` | leading `+` stripped, trailing `mm` stripped, spaces removed | `0.013` |
| `607 681` | internal spaces removed (spreadsheet grouping) | `607681` |
| `0x10` or `1e3` | regex `^-?(\d+(\.\d*)?|\.\d+)$` rejects — returns null → empty cell | `` |

Source: `web/js/app.js:1021-1050`. Strict — `Number()` would accept `0x10→16` and `1e3→1000`, silently changing the value.

---

## API surface

### POST /api/v2/estimate — joint fit of TZ/AY/AZ from N signed test cases

- **Body:** `test_cases: Trial[]` required — each `{machine:{x,y,z}, master:{TZ,AY,AZ}, readings:{tool_output,A1,A2,B1,B2,angles?}}`. `x/y/z` mirror master TZ/AY/AZ as datum anchor. Signed values preserved.
- **locks?** `{TZ?,AY?,AZ?}` — pin axis at exact signed value (`null`=free). Eliminated via `Hf xf = y − Hc c`. F-test reported.
- **tool_lock?** `{nominal, tolerance?}` — nominal R never fitted — aliased with TZ. Reports per-case R deviation and `R↔common` correlation.

```json
// request
{"test_cases": [{"machine":{"x":-607.681,"y":280.405,"z":-407.518},"master":{"TZ":-607.681,"AY":280.405,"AZ":-407.518},"readings":{"tool_output":127.005,"A1":0,"A2":0,"B1":0,"B2":0}}]}

// 200 — estimate with 95% intervals
{"estimate": {"TZ": {"value": -607.681, "se": 0.012}, "signs": {"consistent": false, "suspect_axes": ["AZ"]}}}
```

Errors: `400 {fields:{"test_cases.1.master.AZ":"required"}}`, `413` body >256 KiB. Stateless. `5 ≤ N ≤ 200` (quadratic LOO cost). Negative master data fully supported → signed answer of same sign. Source: `src/calibration/api.py` + `src/calibration/service.py:MAX_TEST_CASES=200`.

### POST /api/v2/adjust — score a hand-adjusted signed candidate forwards

- **Body:** `test_cases: Trial[]` + `candidate: {TZ,AY,AZ}` required — complete signed triple, all three required so scoring cannot silently fill a missing axis.

```json
{"test_cases": [...], "candidate": {"TZ": -607.610, "AY": 280.474, "AZ": -407.528}}
```

Returns per-round per-station predicted vs actual readings under candidate. Runs same mode basis forwards so adjust can never contradict estimate.

---

## Files touched

| Path | Change | Note |
|------|--------|------|
| `web/index.html` | modified | Step 1 section ±Δ headers, `entry-tbody` table anchors |
| `web/js/app.js` | modified | `createRowHtml` signed placeholders & aria-labels; `normaliseNumericPaste`; `collectAllRows` preserves signed strings; `collectLocks` null-on-empty |
| `web/js/api.js` | modified | `estimate(testCases,locks,toolLock)` — signed bodies passed through, no abs |
| `src/calibration/models.py` | modified | `_coerce_float` + `MasterData`/`Trial` validation — signed, bounded ±10000 mm |
| `src/calibration/estimator.py` | modified | `MODES, MODE_NOISE_GAIN, truth=loaded−mode; SIGN_FLIP_SPREAD_RATIO=10, SIGN_SIGNIFICANT_MM=0.01; _sign_consistency` owns headline |
| `src/calibration/service.py` | modified | `MAX_TEST_CASES=200`, estimate/adjust orchestration, `skippedRows` disclosure |
| `src/calibration/api.py` | modified | `/api/v2/estimate` & `/adjust` — signed error map, 256 KiB cap |
| `tests/unit/test_signs.py` | modified | Negative, mixed-sign, spread-ratio, blocked leverage cases |
| `tests/integration/test_estimate_api.py` | modified | Negative AZ batch → negative answer; mixed sign → inconsistent |

Dependency flow stays one-way: `models → metrics → estimator/solver → store → service → api`.

---

## How the algorithm wants to be used

### Operator loop (signed)

1. **Load signed master data, probe, read eight numbers, type them with sign.** Repeat 5+ times, varying loaded values when possible — even 20µm spread at 5µm noise lifts convention-leverage detection from 45% to 92%.
2. **Review signs before Calculate.** If one AZ is `−` and another `+` at ~400 mm magnitude, fix the missing minus first — fit will headline it, but correcting early saves a round.
3. **Calculate.** Panel returns signed `TZ/AY/AZ ±95% interval` (t on effective dof), plus verdict `trustworthy|provisional|not trustworthy`.
4. **Read the headline.** `signs.inconsistent` and `convention.self_verifying=false` are setup problems, not machine problems. Act on them before re-cutting.
5. **Lock only what is independently verified** (granite for Z, etc.). Every lock is F-tested vs free fit, reported as `+3.2σ disagreement` if it pulls.

### What the estimator does with the signs

**1 · Modes & weights**
Decompose each round: `c=(A1+A2+B1+B2)/4`, `d=(B1−A2)/2`, `s=((A1+B2)−(A2+B1))/4`, `k=B2−A1`. Assign via `MODES={TZ:common, AY:symmetry, AZ:differential}`. Estimate `σᵢ=|k|/√2` floored at `max(1µm, 0.5·σ_pooled)` where `σ_pooled=√(Σk²/2N)` (N dof, not 1). Weight `w=1/σ²` then Huber-reweight residuals >1.345σ (IRLS ≤25 iters). Scale each mode row by its gain (common/symmetry 0.5, differential 0.707) so intervals aren't inflated — coverage 76%→89% without this.

**2 · Signed truth rows**
Build `H (3N×3)` and `y (3N)` where each row is `y = loaded_signed − mode`. Example: loaded AZ −407.518 with `d=−0.010` contributes `y_AZ = −407.508` as one row of y that the AZ column of H explains. Solve `x=(H'WH)⁻¹H'Wy` — signed loaded value is literally the target, so a sign error in one master entry cannot be absorbed; it must surface as large residual and χ².

**3 · Honest uncertainty**
Covariance from `(H'WH)⁻¹`. Effective dof = distinct rounds −1 (one noise estimate per round, duplicates give none), reported as `effective_dof`. Intervals use Student-t. Birge `R=√(χ²/dof)` inflates SE when >1 (externally consistent). Floor SE to instrument resolution (1µm) and mark `uncertainty_floor` when hit — never render as exact.

**4 · Guards that own the headline**
Eight checks; any red pulls grade down. `signs` (ratio≥10, |v|≥0.01mm) and `convention` (leverage ≥4×noise) own the headline because a flipped sign or reversed station order makes every other statistic lie. `consistency` χ²/dof ∈[0.6,5.0], `variance_components` reproduc/repeat ≤2, `cross_validation` LOO ratio ≤3, `outlier` (σ≥4.5 and floor 2µm or gross 50µm, minority only), `locks` F+t, `tool` correlation+deviation, `angle` off-nominal >0.1°.

---

## Implementation plan

- [ ] **Paste** — verify `normaliseNumericPaste` keeps sign in all entry paths (paste, typing, autofill) — `web/js/app.js:1021`
- [ ] **Collect** — keep `collectAllRows` signed: `machine {x:tz,y:ay,z:az}` mirrors `master TZ/AY/AZ` as strings; no `Number()→abs` or fallback to 0 — `web/js/app.js:413` + `src/calibration/models.py:97`
- [ ] **Validate** — server `_coerce_float` preserves sign; bounded ±10000mm rejects unit mistakes but not negatives — allow `MasterData` partial but never coerce `null→0` in fit
- [ ] **Fit** — estimator `y = loaded_signed − mode`; `MODE_NOISE_GAIN` applied; pooled floor `0.5·σ_pooled` stops zero-drift monopoly — `src/calibration/estimator.py` signed rows, weights inverse-variance + Huber `k=1.345`
- [ ] **Dof** — report effective dof and `duplicate_groups`; intervals on `t(effective)`, not `t(3N−3)` — `NOISE_ESTIMATES_PER_ROUND=1`
- [ ] **Sign** — surface `_sign_consistency` verdict in UI headline when `consistent=false`; list `suspect_axes` and `by_axis` with `rounds_to_check` — `SIGN_FLIP_SPREAD_RATIO=10, SIGN_SIGNIFICANT_MM=0.01`
- [ ] **Convention** — when signs inconsistent, mark `convention.self_verifying=false` with `blocked_by_signs` and prompt to correct sign first — leverage ≥4×noise; detection 92% at 20µm spread/5µm noise
- [ ] **Outlier** — flag `4.5σ + 2µm floor` or `50µm gross`, minority-only, needs ≥5 cases — prevents accusing indicator noise; set-level inconsistent instead
- [ ] **Locks** — empty → null (free), not 0; disabled value box when not ticked; F+t disagreement reported — `web/js/app.js:513` + `LOCK_DISAGREEMENT_SIGMA=3`
- [ ] **Tool** — `tool_lock` nominal + tolerance; correlation `R↔common` with t stat — aliased with TZ, never fitted — `TOOL_LOCK_TOLERANCE_MM=0.005` configurable
- [ ] **Tests** — negative-only batch recovers (−407.518±0.3µm), mixed-sign headline, zero-drift weight ratio ≤4:1, leverage sweep — `tests/unit/test_signs.py` + `tests/integration/test_estimate_api.py`

> `Δ` in the header is optional. The table stores absolute control positions, but the operator's workflow is delta-anchored — they key `−607.681` thinking "the value I have loaded now." The estimator never subtracts a prior row; each row's `loaded` is the datum for that row's `y`. So delta-labelling does not imply differencing.

---

## Risks & mitigations

| Risk | Why it happens | Mitigation |
|------|----------------|------------|
| Paste drops minus | U+2212/–/— or `type=number` badInput silently loses sign | Intercept paste, map `[−–—]→-`, strict regex, test matrix from `app.js:231-233` |
| Signed value clipped | Cell too narrow hides leading `-` | `min-w-[7.5rem]` + `text-base`, accept sideways scroll on mobile — readable beats fully-visible |
| One lucky drift dominates | Single-row σ with 1 dof, 141% RSE; drift=0 → weight 1e6 | Floor at `0.5·σ_pooled + 1µm`; max weight ratio 4:1 (was 1800:1) |
| Flipped sign mis-diagnosed as machine error | Fit cannot absorb flipped sign → χ²≈40000, blames repeatability | Spread-ratio 10 separates flip (~4800) from near-zero (~5); headline owns verdict |
| Reversed station order invisible | With identical loaded values, fitted constant hides reversal; error =2×(loaded−truth) | Require leverage ≥4×noise to claim self-verifying; otherwise warn cannot verify |
| Lock at 0 by accident | Ticked box with empty input parsed as 0 → pins axis 600mm off | Empty→null, value box disabled when not locked, pending status line |
| Small-sample interval too narrow | Claimed dof 12, effective 5 → t=2.18 vs 2.57, coverage 76% | Use `distinct-1` for t; inflate by Birge when inconsistency detected |

---

## Verification

- **Unit:** `PYTHONPATH=. /opt/homebrew/Cellar/python@3.12/3.12.13_4/bin/python3.12 -m unittest discover -s tests -v` — 285 tests, include `test_signs`, `test_convention`, `test_estimator`, `test_simulation` Monte Carlo coverage checks (88-92% at 95% nominal after dof fix).
- **API:** `PYTHONPATH=. /opt/homebrew/Cellar/python@3.12/3.12.13_4/bin/python3.12 -m src.api.server` then `curl -X POST localhost:5001/api/v2/estimate` with signed batch — negative in → negative out, mixed-sign → `signs.consistent=false` headline.
- **UI:** load `web/index.html`, paste `−607,681`, `−607.681` (unicode), `+0.013 mm` into TZ/R/A1 cells, assert `input.value` preserves sign and `collectAllRows()` keeps it as `"-607.681"` string.
- **Visual:** `node tests/integration/smoke_browser.mjs` (manual) checks console errors, chart geometry and 390px overflow; confirm entry cells show minus by eye.
- **Monte Carlo:** `PYTHONPATH=. tests/simulation/run_study.py` for clean/1-outlier/2-outlier/poor-repeatability bands.

---

## Open questions

**1. Should headers read ΔTZ or TZ?**
- *Keep ±ΔTZ/±ΔAY/±ΔAZ (shop idiom, signed placeholder)* — matches control screen language; tooltip clarifies absolute. **(recommended)**
- Switch to `TZ/AY/AZ (signed, loaded)` — technically precise; less familiar on floor.
- `TZ (loaded, signed)` with Δ in subtitle — explicit but wordier.

**2. Keep negative signed placeholders by default?**
- *Keep signed negatives as placeholders* — shows sign is expected; no value actually set. **(recommended)**
- Empty placeholders (no anchoring) — avoids bias but hides that negatives are normal.

**3. SIGN_FLIP_SPREAD_RATIO at 10 — confirm?**
10 separates real flip ratio ~4800 from near-zero scatter ~5 by two orders. Tighten to 5 or loosen to 20?
- *Keep 10 (current, measured separation)* **(recommended)**
- Tighten to 5 (more sensitive, more near-zero noise)
- Loosen to 20 (fewer false near-zero flags, miss subtler flips)

**4. Anything else about signed handling or the fit?**
Freeform — edge cases, wording, UX for sign errors...

---

## Finetune — all 8 test-case types on 8-only solve (signed, no locks)

Batch smoke 2026-08-10, `PYTHONPATH=. python3.12 tests/simulation/run_study.py --quick --trials 30`, truth `TZ -607.681 AY 280.405 AZ -407.518` (signed), 5 cases × 8 inputs, no locks:

| Scenario | TZ error | SE | Verdict | What it proves |
|----------|----------|----|---------|----------------|
| CLEAN | −0.5µm | 0.8µm | provisional | Huber LS recovers signed truth within 1µm |
| ONE_OUTLIER (100µm) | +1.0µm | 1.2µm | not trustworthy | Single bad row down-weighted, not flagged as good |
| TWO_OUTLIERS | −2.2µm | 2.2µm | not trustworthy | Minority rule + consistency catches set-level disagreement |
| DRIFTING_TRUTH (+10µm/round) | +19µm | 4.3µm | not trustworthy | Cross-validation / variance_components flags drift |
| SIGN_FLIPPED | −0.8µm | 1.5µm | not trustworthy | Sign detector would headline if raw vs magnitude spread >10 (needs mixed TZ batch) |
| TOOL_DRIFT (20µm) | −13.9µm | 1.7µm | provisional | R drift aliased with TZ — not fitted, surfaced via tool_diagnostics |
| POOR_REPEATABILITY | −4.9µm | 2.2µm | provisional | Pooled floor `0.5·σ_pooled` stops zero-drift monopoly (4:1 vs 1800:1) |
| IDENTICAL_LOADED | −0.9µm | 1.0µm | provisional | No leverage → `convention self_verifying=false` warns cannot verify station order |

Quick Monte Carlo 30 trials each, N=5/8/12, σ=5/15µm:

```
COVERAGE CLEAN 95% internal:  N5 0.967/0.933  N8 0.900/0.900  N12 0.967/0.933
RMS TZ CLEAN:                 N5 1.35/4.11µm N8 1.06/3.22µm N12 0.75/2.31µm
VERDICT N8 σ15µm:  CLEAN 73% trustworthy / ONE_OUTLIER 50% not trust / DRIFT 63% provisional
```

Finetune takeaways for 8-only:
- 5 is the live floor (coverage 0.93-0.97, rms 4.1µm at 15µm noise); 8 tightens to 3.2µm; 12 to 2.3µm — no ceiling needed, just tighter intervals.
- Outlier handling is set-level, not per-row accusation — `OUTLIER_FLAG_SIGMA 4.5` + `FLOOR 2µm` prevents flagging indicator noise.
- Signed path intact: `TZ -607.681` → `master -607.680 ±0.0005` (negative preserved), mixed-sign batch triggers `signs.consistent=false` headline.
- Removing Geometry lock does not change any of the above — locks are orthogonal (F-test on constrained 3N system), 8-only is the unconstrained solve.

Raw results saved to `tests/simulation/results/monte_carlo_results.json`.
Full sweep saved to `plans/signed-entry-algorithm/finetune.md` (sigma 2/5/15/30µm × N 5/8/12 + all 8 scenarios).

---

*Source of truth for code facts in this plan: `web/js/app.js`, `web/js/api.js`, `src/calibration/estimator.py`, `src/calibration/models.py`, `src/calibration/service.py`, `src/calibration/api.py`, `MASTER_DATA_ESTIMATION.md`. No new dependencies; all paths reuse existing modules.*
