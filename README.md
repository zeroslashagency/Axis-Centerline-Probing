# rotary-centerline

A small, dependency-free toolkit for finding the **center of rotation
(centerline / pivot point) of a 5-axis machine's rotary axes** from a probed
calibration sphere.

Mount a precision sphere on the table, probe its center at several rotary
angles, and this computes where the rotary axis actually pivots — the value you
enter back into the control (`Rotary Axes → Centerline`, or MRZP on Haas).

It is **vendor-neutral** and **pure Python standard library** (no numpy), so it
runs anywhere Python does — including a shop-floor laptop with nothing installed.

> Status: reference implementation validated against two real Hurco VMX SR
> (WinMax) calibration workbooks. The mechanism is general (trunnion / table-
> table, head-head, table-head). See
> [`docs/research/ROTARY_CENTERLINE.md`](docs/research/ROTARY_CENTERLINE.md)
> for the full write-up with sources and evidence tags.

## Why this exists

Every OEM has a closed tool for this — Renishaw AxiSet Check-Up, Heidenhain
KinematicsOpt (Cycle 451/452), Haas MRZP, IBS R-test. There is no clean,
vendor-neutral, open-source equivalent that goes from sphere-probe readings to a
B/C centerline. This fills that gap, and adds something the closed tools don't
expose: **exact per-input sensitivity** (how many microns the output moves per
micron of each measurement).

## Two methods, both included

| Method | When to use | Module |
|---|---|---|
| **Difference-and-halve** | 2 opposite angles, quick field check. `offset = (m₊ − m₋)/2` | `src/core/centerline.py` |
| **Least-squares circle/sphere fit** | Many angles, robust — averages out probing noise. This is the vendor-endorsed approach. | `src/core/fit.py` |

Both agree exactly on noise-free, diametrically-opposite points (there's a test
for it). The LS fit wins when you have real, noisy measurements at many angles.

## Layout

```
src/core/              calibration math, stdlib only
  centerline.py        two calculator models (VMX field + full BC), with exact
                       sensitivity gains()
  fit.py               pure-stdlib least-squares circle & sphere fit
  inverse_solver.py    inverse sensitivity solver (underdetermined — honest)
src/algorithms/        two-phase workflow orchestration (G-sweep, refinement)
src/api/server.py      Flask REST API for the guided workflow (port 5001)
web/                   offline browser app (no server, no build, no deps)
  index.html           open this directly in a browser
  js/centerline.js     JS ports of the Python models (validated to ~1e-14)
  js/app.js            UI wiring: forward / fit / sensitivity / inverse tabs
tests/unit/            test suite, no server required
tests/integration/     tests that need the API server running
tools/                 CLI diagnostics and demos
docs/                  all documentation — start at docs/README.md
LICENSE                MIT
```

Full directory reference: [`PROJECT_STRUCTURE.md`](PROJECT_STRUCTURE.md).

## Web app (offline, no dependencies)

`web/index.html` is a self-contained static site — open it directly in any
browser (double-click, or `file://`), no server or build step. It runs the same
math as the Python, ported to JavaScript and validated in Node against the same
known values (~1e-14 mm). Tabs:

- **Forward calc** — type measured values, centerline updates live (VMX or full BC).
- **Least-squares fit** — paste sphere-center points at many angles, get the
  fitted axis center + RMS residual, with a canvas plot of the fit.
- **Sensitivity** — the exact gain table + an exact-correction solver.
- **Inverse solver** — minimum-norm + single-fault-per-axis scenarios, with the
  underdetermined-system caveat shown up front.

## Quick start

The core math is stdlib only — no install needed. Run from the repository root so
`src.*` imports resolve:

```bash
export PYTHONPATH=.
python3 src/core/centerline.py            # validate both models against known values
python3 src/core/fit.py                   # least-squares fit self-check
python3 tests/unit/test_cases.py          # sensitivity + exact-correction demo
python3 -m unittest discover -s tests/unit -p 'test_*.py'   # full test suite
```

The optional API server (used by `web/calibrate.html`) needs Flask:

```bash
pip install -r requirements.txt
python3 -m src.api.server                 # serves on 127.0.0.1:5001
```

The API binds to localhost and has no authentication — it is a local
development server, not something to expose on a network.

### Difference-and-halve (field calculator)

```python
from src.core.centerline import VMXFieldCalc

calc = VMXFieldCalc(
    z_at_bneg90_to_gauge=-482.27,   # Z @ B-90 touching compression gauge
    z_at_bpos90_to_gauge=-582.303,  # Z @ B+90
    gauge_block_h_neg=152.4,
    gauge_block_h_pos=152.4,
    x_at_bneg90_to_sphere=188.124,  # X @ B-90 to sphere
    x_at_bpos90_to_sphere=1045.56,  # X @ B+90
)
print(calc.b_centerline_x)   # 50.0165 mm
print(calc.b_centerline_z)   # 241.30492 mm
```

### Least-squares fit (many angles)

```python
from src.core.fit import rotary_center_from_angles

# measured sphere centers (X, Y, Z) at several B angles
samples = [(x0, y0, z0), (x1, y1, z1), ...]
center_x, center_z, rms = rotary_center_from_angles(samples, plane="XZ")  # B/tilt
center_x, center_y, rms = rotary_center_from_angles(samples, plane="XY")  # C/rotary
```

`rms` is the fit residual — a direct quality indicator for your measurement set.

### Sensitivity ("predict the exact change")

Because every difference-and-halve formula is linear, the output's response to a
tiny input change is an exact constant gain — no approximation:

```python
from src.core.centerline import VMXFieldCalc
gains = VMXFieldCalc.gains()
# {'B_centerline_X': {'z_at_bneg90_to_gauge': +0.5, 'z_at_bpos90_to_gauge': -0.5, ...}, ...}
```

`predicted_output_change = gain * input_change`. To land an output exactly on a
target, solve `gain * move = -error` for the required input move.
`tests/unit/test_cases.py`
demonstrates this to nanometre agreement.

## The "4-axis / 3-input" clarification

The machine is **5-axis**: `X, Y, Z` linear + `B, C` rotary. Each measurement is
**3 linear numbers** (the sphere center's `X, Y, Z`). The rotary axis is the
**station you park at**, not a measured input — so it's "3 linear inputs, indexed
by 1 rotary angle," not a 4th input. Full explanation in `docs/research/ROTARY_CENTERLINE.md`.

## Accuracy / validation

- Both calculator models reproduce their source spreadsheets' cached values to
  floating-point precision (~1e-14 mm).
- The LS circle and sphere fits recover a known center to ~1e-14 / ~1e-9 on
  noise-free synthetic data.
- 12 unit tests cover the models, the fits, the sensitivity gains, the
  exact-correction solve, and LS-vs-difference-and-halve agreement.

## Honesty notes

- The **difference-and-halve** two-point formula is the field shortcut our
  source workbooks use; it is a symmetry argument, not a standards-cited method.
  For rigorous work use the **least-squares fit** over many angles, which is the
  vendor-endorsed approach.
- This tool computes centerline offsets; it does **not** replace a full
  ISO 230-1 / 230-7 machine qualification.
- No public Hurco WinMax centerline procedure could be located online; the
  Hurco-specific framing here is reverse-engineered from the source workbooks.

## License

MIT — see [`LICENSE`](LICENSE).
