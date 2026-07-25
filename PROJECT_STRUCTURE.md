# Project Structure

Rotary centerline calibration system for 4/5-axis machines (Hurco WinMax, VMX SR).
A Python core does the math, a Flask API exposes it, and a static web UI drives the
operator workflow.

## Layout

```
y2/
├── README.md                 Project overview and how to run things
├── PROJECT_STRUCTURE.md      This file
├── requirements.txt          Python dependencies (Flask, flask-cors, Werkzeug)
├── LICENSE
│
├── src/                      Application source
│   ├── core/                 Calibration math (no I/O, no framework deps)
│   │   ├── centerline.py         VMXFieldCalc / BCCenterlineCalc formulas
│   │   ├── fit.py                Circle, sphere, and rotary-center fitting
│   │   ├── inverse_solver.py     Gain-matrix inverse problem solver
│   │   ├── vmx_integration.py    VMX spreadsheet formula integration
│   │   └── deep_analysis_engine.py  Multi-pass measurement analysis
│   │
│   ├── algorithms/           Two-phase workflow orchestration
│   │   ├── phase_models.py            Session and trial data models
│   │   ├── gsweep_orchestrator.py     Phase 1: G-offset sweep
│   │   ├── refinement_orchestrator.py Phase 2: TZ/AY/AZ refinement
│   │   └── ml_calibration_research.py Experimental ML prediction layer
│   │
│   └── api/
│       └── server.py         Flask REST API (port 5001)
│
├── web/                      Browser front end (static, no build step)
│   ├── index.html                Main solver interface
│   ├── calibrate.html            Guided two-phase walkthrough (needs the API)
│   ├── comparison.html           Reference-vs-measured comparison view
│   ├── deep_analysis.html        Deep analysis view
│   ├── test.html                 In-browser test runner
│   ├── style.css, comparison.css
│   ├── js/                       All front-end modules
│   ├── prototypes/               Standalone design explorations, not wired in
│   └── demos/                    Self-contained feature demos
│
├── tests/
│   ├── unit/                 Pure logic tests, no server needed
│   └── integration/          Require the API server on port 5001
│
├── tools/                    Standalone CLI utilities and demos
│   ├── diagnostic_tool.py        Diagnose centerline deviation
│   ├── demo_complete.py          Full forward/inverse demo
│   └── demo_visualization.py     Generate visualization sample data
│
├── data/
│   └── samples/              Sample and historical trial JSON
│
├── docs/                     All documentation (see docs/README.md)
│   ├── guides/               How to operate the system
│   ├── research/             Math, theory, feasibility
│   ├── reference/            Per-module documentation
│   ├── plans/                Active planning documents
│   └── archive/              Superseded status reports and old READMEs
│
└── extracted/                Source material: Hurco/VMX spreadsheets, video, extracted formulas
```

## Conventions

Python is a package rooted at the repository root, so all imports are absolute
from `src`:

```python
from src.core.centerline import VMXFieldCalc
from src.core.inverse_solver import solve_inverse
from src.algorithms.phase_models import CalibrationSession
```

Run everything from the repository root so those imports resolve:

```bash
PYTHONPATH=. python3 tests/unit/test_centerline.py
python3 -m src.api.server
```

`src/core/` stays dependency-free and side-effect-free: it is math only, which
keeps it directly testable. Framework and I/O concerns live in `src/api/`, and
anything interactive or one-off lives in `tools/`.

## Where things belong

| Adding | Put it in |
| --- | --- |
| A calibration formula or solver | `src/core/` |
| Workflow or phase logic | `src/algorithms/` |
| An HTTP endpoint | `src/api/server.py` |
| Front-end logic | `web/js/` |
| A design experiment not yet wired in | `web/prototypes/` |
| A test needing no server | `tests/unit/` |
| A test needing the API | `tests/integration/` |
| A one-off script | `tools/` |
| Documentation | the matching `docs/` subdirectory, and link it in `docs/README.md` |

Status reports and "COMPLETE" summaries do not belong at the repository root.
Progress goes in `docs/plans/`, and superseded documents move to `docs/archive/`.
