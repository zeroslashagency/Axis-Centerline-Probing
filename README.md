# Rotary Centerline Calibrator

Fits the rotary centerline master data (**TZ**, **AY**, **AZ**) for a Hurco 4th
axis from a table of probing rounds, with error bars.

Enter five or more test cases. Each row is eight numbers: the master data loaded
in the control, the tool input, and the four indicator readings that came back.
One button fits all rows at once.

Key or paste values as plain ASCII with a full stop decimal separator. The
entry cells repair the common variants copied from a control screen or a
spreadsheet — comma decimals, a unicode minus sign, a leading plus, trailing
units — but plain ASCII with a full stop is what the control itself expects.

```
Loaded master data (TZ, AY, AZ)  +  Tool input (R)
                    +
    Tool output (A1, A2, B1, B2)
                    ↓
        Estimated master data  ±  95% interval
```

## Running it

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

PYTHONPATH=. python3 -m src.api.server
```

Open <http://localhost:5001/>. One server hosts both the UI and the API.

## How the maths works

The four readings are projected onto an **orthogonal basis**, so each mode
carries information the others do not:

| Mode | Expression | Physical meaning | Determines |
| --- | --- | --- | --- |
| common | `(A1+A2+B1+B2)/4` | all stations offset together — a Z datum shift | **TZ** |
| differential | `(B1−A2)/2` | halved difference between opposite stations | **AZ** |
| symmetry | `((A1+B2)−(A2+B1))/4` | zero stations against 90° stations | **AY** |
| drift | `B2−A1` | same station probed twice — pure noise | *nothing* |

The differential term is the expression from cell B20 of the VMX workbook, so the
centerline maths is the shop's own formula, not a new one.

Each test case then contributes three observation equations of the form
`truth = loaded − observed_error`. N rounds give 3N equations in 3 unknowns,
solved as **weighted robust least squares**:

- **Inverse-variance weights.** Each round's noise is measured from its own drift
  mode. A sloppy round is trusted less, not discarded.
- **Huber reweighting.** One mis-keyed cell loses influence instead of dragging
  the answer.
- **Real uncertainty.** Every parameter reports a standard error and a 95%
  interval, so the answer can be judged rather than trusted.

Full derivation, including the failure modes that shaped it, is in
[MASTER_DATA_ESTIMATION.md](MASTER_DATA_ESTIMATION.md).

### Why five test cases minimum

Three is the algebraic minimum for three unknowns, but a fit with no spare
information cannot separate real geometry from measurement scatter and cannot
identify a bad row. Five is where every safeguard is live. More rounds keep
tightening the intervals, and there is no practical limit for real shop use,
but the endpoint does enforce a hard ceiling of 200 test cases, because the
cross-validation in the fit is quadratic in round count and the endpoint is
unauthenticated.

### Flagging a bad row takes three gates

Each exists because of an observed wrong answer:

1. **A majority to disagree with.** An outlier is by definition a minority.
2. **More than one indicator division (2 µm).** Statistical significance is not
   physical significance — with tight repeatability, a row differing by two
   microns can clear the sigma threshold. That is the instrument, not a mistake.
3. **A strict minority of rows.** If most rows disagree, the *set* is reported as
   inconsistent instead of accusing four of five rows that actually agreed.

## Deploying

Import the repo in Vercel, framework preset **Other**, no build command.
`vercel.json` handles the rest.

| Variable | Default | Purpose |
| --- | --- | --- |
| `CALIBRATION_RUN_DIR` | `/tmp/calibration-runs` on Vercel | Where run history is written |
| `CALIBRATION_ALLOWED_ORIGINS` | unset | Extra CORS origins, comma-separated |

Two notes on serverless:

**Run history is best-effort.** `/tmp` is per-instance. This does not affect any
answer, because estimation is stateless — a batch is fitted in one request.

**There is no authentication.** Anyone who can reach the URL can read and create
calibration records. It stores machine geometry, not credentials, but if the
deployment should not be public use Vercel's Deployment Protection.

## Tests

```bash
PYTHONPATH=. python3 -m unittest discover -s tests   # 285 tests as of this writing, grows over time
node tests/integration/test_calibrator_ui.mjs        # 258 checks as of this writing, needs the server
node tests/integration/smoke_browser.mjs             # manual, needs headless Chrome on port 9333
```

The UI tests load the real front-end modules into a DOM stub built from the
actual `index.html`, so a field renamed in the markup but not in the controller
fails there. The visual check drives a real headless browser over the DevTools
Protocol and writes screenshots to `.verify/`.

The estimator is validated against the historical trials in the Hurco workbook.

## Layout

```
api/index.py           Vercel entry point (exposes the Flask app, no logic)
src/api/server.py      HTTP wiring and static hosting
src/calibration/       all the maths
  models.py            validation and data shapes
  metrics.py           quality gates, single source of truth
  estimator.py         the joint fit
  solver.py            single-round correction control law
  service.py           workflow layer
  store.py             run persistence
  routes.py            Flask blueprint at /api/v2
  api.py               deprecated re-export shim for routes.py
web/                   the front-end (no build step)
```

Dependency flow through `src/calibration/` is one-way:
`models → metrics → estimator/solver → store → service → api`.

## What this does not model

- **Rotary angle deviation.** The maths assumes A2 and B1 are exactly opposite
  and the zero stations are at zero. Angles are recorded and warned about, but
  not corrected for. Probing off-nominal invalidates the halved difference.
- **Thermal drift within a round.** Captured only as noise.
- **Tool-length change between rounds.** Recorded and surfaced, not yet fitted.
