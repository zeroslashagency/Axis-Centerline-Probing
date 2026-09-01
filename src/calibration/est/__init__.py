"""Internals of the master-data estimator, split by single purpose.

`src.calibration.estimator` is the public face of this package and is a pure
re-export shim: it carries the method documentation and imports every public and
private name from here, so no caller ever needs to know these modules exist.
Import from `src.calibration.estimator`, not from here.

THE ONE-WAY DEPENDENCY RULE
--------------------------
Modules are layered.  A module may import ONLY from modules earlier in this
list, never from a later one, and never from `src.calibration.estimator`.  That
keeps the package provably free of import cycles.

     0  constants     thresholds and the rationale for each one
     1  stats         t/F tables, quantiles, correlation, robust centre/scale
     2  linalg        small dense solve / invert / condition estimate
     3  modes         the orthogonal reading decomposition, pooled sigma
     4  trials        loaded and reference master data off trials
     5  locks         operator-declared axis and tool constraints
     6  estimate      the result payload
     7  fit           the weighted robust constrained least-squares fit
     8  forward       predicted readings, candidate evaluation
     9  uncertainty   effective dof, consistency, variance, intervals, LOO
    10  diagnostics   convention, sign, lock and tool diagnostics
    11  charts        chart payloads for the UI
    12  verdict       the operator-facing verdict
    13  core          estimate_master_data, which drives all of the above

Layers 0-2 are pure numerics and depend on nothing in the package.

The seam worth knowing about is `fit`.  Both `uncertainty._cross_validate` and
`diagnostics._dual_fit_sign_gate` re-run the fit, so those two modules depend on
`fit` and `fit` must never reach back into them.  That is what pins the
direction of the import graph permanently.
"""
