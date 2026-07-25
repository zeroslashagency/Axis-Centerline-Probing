"""
Vercel serverless entry point.

Vercel's Python runtime looks for a WSGI callable named `app` in a file under
`api/`, so this module's only job is to expose the Flask app.  It holds no logic
of its own, which means production runs exactly the code the tests cover.

Run history goes to `/tmp`, the only writable location in a serverless
filesystem.  `/tmp` is per-instance and not shared between invocations, so
persistence is best-effort here.  That is fine: estimation is stateless, a batch
of test cases is fitted in a single request, and the answer never depends on
stored state.
"""

import os
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

os.environ.setdefault("CALIBRATION_RUN_DIR", "/tmp/calibration-runs")

from src.api.server import app  # noqa: E402  (path setup must run first)

__all__ = ["app"]
