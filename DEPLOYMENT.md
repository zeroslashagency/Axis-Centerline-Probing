# Deploying to Vercel

The calibrator is a static front-end plus one Python serverless function. There is
no build step and no framework.

## How it maps onto Vercel

| Piece | Path | Served by |
| --- | --- | --- |
| Calibrator UI | `web/calibrator/` | Vercel static hosting (`outputDirectory: "web"`) |
| Calibration API | `api/index.py` | Vercel Python function, all `/api/*` routes |
| The maths | `src/calibration/` | imported by the function |

`api/index.py` exposes the existing Flask app; it contains no logic of its own, so
what runs in production is exactly what the tests cover.

## Setup

1. Import `zeroslashagency/Axis-Centerline-Probing` in the Vercel dashboard.
2. Framework preset: **Other**. Leave the build command empty.
3. Deploy. `vercel.json` handles the rest.

Or from the CLI:

```bash
vercel          # preview deployment
vercel --prod   # production
```

## Environment variables

None are required. Three are available:

| Variable | Default | Purpose |
| --- | --- | --- |
| `CALIBRATION_RUN_DIR` | `/tmp/calibration-runs` on Vercel, `data/runs/` locally | Where run history is written |
| `CALIBRATION_ALLOWED_ORIGINS` | unset | Comma-separated extra CORS origins. Not needed for same-origin. |
| `CALIBRATION_SAME_ORIGIN` | unset | Forces same-origin CORS outside Vercel |

## Two things to know about serverless

**Run history is best-effort.** Serverless filesystems are read-only apart from
`/tmp`, and `/tmp` is per-instance and not shared between invocations. So a saved
run may not be there on a later request.

This does not affect the answer. Estimation is stateless: a batch of test cases is
fitted in one request and the result never depends on stored state. `RunStore`
degrades to memory-only if even `/tmp` is unwritable, rather than failing the
request. If you want durable history, point `CALIBRATION_RUN_DIR` at a mounted
volume or swap `RunStore` for a database.

**Cold starts.** The function imports Flask only, no numpy, so cold starts are
short. `maxDuration` is 30s, far above what a fit of a few hundred rows needs.

## CORS

`CORS(app)` with no arguments allows every origin. That is fine bound to
localhost, but on a public URL it would let any page on the internet drive the API
from a visitor's browser. So:

- **On Vercel** the UI and API share an origin and no CORS headers are sent.
- **Locally** only `localhost:8080` and `localhost:5001` are allowed, because the
  static dev server runs on a different port than Flask.

## Authentication

There is none. Anyone who can reach the URL can create runs and read calibration
records. It stores machine geometry, not credentials or personal data, but if the
deployment should not be public, put Vercel's Password Protection or
Authentication in front of it (Project → Settings → Deployment Protection).

## What is not deployed

`.vercelignore` keeps prototypes, demos, test suites, research docs and the 86MB
source video out of the upload. They stay in git.

`web/prototypes/inverse_solver_premium.html` is excluded deliberately: it computes
a predicted angle in the browser from invented weights, so it would display
numbers no Python model produced.

## Running locally

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

PYTHONPATH=. python3 -m src.api.server     # API on :5001
cd web && python3 -m http.server 8080      # UI on :8080
```

Then open <http://localhost:8080/calibrator/>.

## Verifying a deployment

```bash
curl https://<your-deployment>/api/v2/health
```

Expect `"status": "healthy"` and `"trial_limit": null`. Then open the root URL,
fill five rows, and confirm the fitted master data appears with error bars.
