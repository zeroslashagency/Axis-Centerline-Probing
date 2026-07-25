# Documentation Index

Every document in the project, grouped by purpose. Start with `guides/` if you
want to use the system, `research/` if you want to understand the math.

## guides/ — how to operate the system

| Document | What it covers |
| --- | --- |
| [START_HERE.md](guides/START_HERE.md) | First stop: what the system does and how to run it |
| [QUICK_START.md](guides/QUICK_START.md) | Minimal setup and first calibration run |
| [QUICK_REFERENCE.md](guides/QUICK_REFERENCE.md) | Cheat sheet of commands and values |
| [HURCO_CALIBRATOR_GUIDE.md](guides/HURCO_CALIBRATOR_GUIDE.md) | Full Hurco WinMax calibration procedure |
| [HURCO_CALIBRATOR_QUICK_START.md](guides/HURCO_CALIBRATOR_QUICK_START.md) | Condensed Hurco walkthrough |
| [CALIBRATION_WORKFLOW_COMPLETE.md](guides/CALIBRATION_WORKFLOW_COMPLETE.md) | End-to-end two-phase workflow (G-sweep → refinement) |
| [VISUALIZATION_QUICK_START.md](guides/VISUALIZATION_QUICK_START.md) | Using the visualization views |
| [IMPLEMENTATION_GUIDE_ML.md](guides/IMPLEMENTATION_GUIDE_ML.md) | How to build the optional ML prediction layer |
| [РУКОВОДСТВО_RU.md](guides/РУКОВОДСТВО_RU.md) | Russian-language guide |

## research/ — math, theory, and feasibility

| Document | What it covers |
| --- | --- |
| [INVERSE_MATH.md](research/INVERSE_MATH.md) | Gain-matrix formulation and the inverse problem |
| [COSINE.md](research/COSINE.md) | Cosine/trigonometric derivations |
| [ROTARY_CENTERLINE.md](research/ROTARY_CENTERLINE.md) | Rotary centerline geometry |
| [ROTARY_CALIBRATION_RESEARCH.md](research/ROTARY_CALIBRATION_RESEARCH.md) | Survey of rotary calibration methods |
| [CONCEPT.md](research/CONCEPT.md) | Original system concept |
| [GAP_ANALYSIS.md](research/GAP_ANALYSIS.md) | What is missing versus the target system |
| [ML_FEASIBILITY_REPORT.md](research/ML_FEASIBILITY_REPORT.md) | Whether ML is viable for this problem |
| [ML_RESEARCH_SUMMARY.md](research/ML_RESEARCH_SUMMARY.md) | ML findings summary |
| [ML_RESEARCH_FINAL_SUMMARY.txt](research/ML_RESEARCH_FINAL_SUMMARY.txt) | ML findings, plain text |
| [INDEX_ML_RESEARCH.md](research/INDEX_ML_RESEARCH.md) | Index of the ML research set |
| [bobcad_resources.md](research/bobcad_resources.md) | External CAM references |

## reference/ — module and component documentation

| Document | Describes |
| --- | --- |
| [INVERSE_SOLVER_README.md](reference/INVERSE_SOLVER_README.md) | `src/core/inverse_solver.py` |
| [AUTO_SOLVER_README.md](reference/AUTO_SOLVER_README.md) | `web/js/autoSolver.js` |
| [AUTO_SOLVER_DEMO.md](reference/AUTO_SOLVER_DEMO.md) | Auto-solver demo walkthrough |
| [README_nearestTrial.md](reference/README_nearestTrial.md) | `web/js/nearestTrial.js` |
| [VISUALIZATION_README.md](reference/VISUALIZATION_README.md) | `web/js/visualization.js` |
| [COMPARISON_VIEW.md](reference/COMPARISON_VIEW.md) | Comparison view UI |
| [HURCO_CALIBRATOR_UI.md](reference/HURCO_CALIBRATOR_UI.md) | Hurco calibrator UI |
| [TEST_VALIDATOR_README.md](reference/TEST_VALIDATOR_README.md) | `web/js/testValidator.js` |

## plans/ — active planning documents

| Document | What it covers |
| --- | --- |
| [PLAN.md](plans/PLAN.md) | Detailed two-phase implementation plan |
| [IMPLEMENTATION_STRATEGY.md](plans/IMPLEMENTATION_STRATEGY.md) | Build order and technical strategy |
| [HANDOFF.md](plans/HANDOFF.md) | Context handoff notes between work sessions |

## archive/ — superseded documents

Kept for history, not maintained. `archive/status/` holds the point-in-time
"COMPLETE" and "STATUS" reports that accumulated during development;
`archive/legacy-readmes/` holds READMEs and indexes replaced by the root
`README.md` and this index.
