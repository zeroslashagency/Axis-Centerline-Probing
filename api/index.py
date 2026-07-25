"""
Vercel serverless entry point.

Vercel's Python runtime looks for a WSGI/ASGI callable named `app` in a file
under `api/`, so this module's only job is to expose the existing Flask app.  All
routing, validation and maths stay in `src/` -- nothing here is deployment-only
logic that could drift from what the tests exercise.

Two things differ from running locally:

  * `sys.path` needs the repository root, because Vercel invokes this file
    directly rather than as part of the `src` package.

  * Run persistence goes to `/tmp`, the only writable location in a serverless
    filesystem.  `/tmp` is per-instance and not shared between invocations, so
    persistence is best-effort here.  That is acceptable because the estimator is
    stateless: a batch of test cases is fitted in a single request, and the
    answer never depends on stored state.  `RunStore` degrades to memory-only if
    even `/tmp` is unavailable.
"""

import os
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

# Point run storage at the only writable path before the app is imported, since
# the blueprint is registered at import time.
os.environ.setdefault("CALIBRATION_RUN_DIR", "/tmp/calibration-runs")

from src.api.server import app  # noqa: E402  (path setup must run first)

__all__ = ["app"]
