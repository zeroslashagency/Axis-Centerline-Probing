"""
Flask app for the rotary centerline calibrator.

Thin by design: this module wires up HTTP and nothing else.  All arithmetic lives
in `src/calibration/`, so the same code paths run locally and in production.

Run locally:
    PYTHONPATH=. python3 -m src.api.server
"""

from __future__ import annotations

import logging
import os

from flask import Flask, jsonify, send_from_directory
from flask_cors import CORS

from src.calibration.routes import build_blueprint

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WEB_DIR = os.path.join(REPO_ROOT, "web")

logging.basicConfig(level=logging.INFO)


def _configure_cors(app: Flask) -> None:
    """Allow cross-origin requests only where they are actually needed.

    `CORS(app)` with no arguments allows every origin.  That is harmless when the
    API is bound to localhost, but on a public URL it lets any page on the
    internet drive this API from a visitor's browser.

    Deployed, the UI and the API share an origin, so no CORS headers are needed
    at all.  Locally the static dev server runs on a different port than Flask,
    so those two origins are allowed explicitly.
    """
    configured = [
        origin.strip()
        for origin in os.environ.get("CALIBRATION_ALLOWED_ORIGINS", "").split(",")
        if origin.strip()
    ]

    if configured:
        CORS(app, origins=configured)
    elif os.environ.get("VERCEL") or os.environ.get("CALIBRATION_SAME_ORIGIN"):
        pass  # Same-origin deployment: sending no CORS headers is the safe default.
    else:
        CORS(app, origins=[
            "http://localhost:8080", "http://127.0.0.1:8080",
            "http://localhost:5001", "http://127.0.0.1:5001",
        ])


#: Largest request body we will read, in bytes.  /estimate is unauthenticated and
#: accepts a list of test cases whose cross-validation cost grows with the square
#: of the list length, so an oversized body is not just memory -- it is CPU that
#: runs past the 30s function limit in vercel.json.  256 KiB is far more than a
#: real batch needs (a 30-round set is a few KiB) while keeping a single request
#: cheap to reject.  Flask answers anything larger with 413 before the route runs.
MAX_REQUEST_BYTES = 256 * 1024


def create_app() -> Flask:
    app = Flask(__name__, static_folder=None)
    app.config["MAX_CONTENT_LENGTH"] = MAX_REQUEST_BYTES
    _configure_cors(app)

    # Where run history is written.  Overridable because serverless platforms
    # mount the deployment read-only and permit writes only to /tmp; RunStore
    # degrades to memory-only if the path is unusable rather than failing
    # requests, which is safe because estimation is stateless.
    storage_dir = os.environ.get(
        "CALIBRATION_RUN_DIR", os.path.join(REPO_ROOT, "data", "runs")
    )
    app.register_blueprint(build_blueprint(storage_dir=storage_dir))

    # -- static hosting ------------------------------------------------------ #
    #
    # Vercel serves web/ directly, so these routes only fire when Flask is run
    # on its own.  Having them means `python -m src.api.server` is a complete
    # working app with no second server to start.

    @app.get("/")
    def index():
        return send_from_directory(WEB_DIR, "index.html")

    @app.get("/<path:filename>")
    def static_files(filename: str):
        # send_from_directory rejects traversal outside WEB_DIR itself.
        return send_from_directory(WEB_DIR, filename)

    @app.errorhandler(404)
    def not_found(_error):
        return jsonify({"error": "not found"}), 404

    @app.errorhandler(413)
    def too_large(_error):
        # Werkzeug's default 413 body is HTML; the UI parses every API response
        # as JSON, so answer in the same shape as every other error.
        return jsonify({
            "error": "request body too large",
            "fields": {"body": f"must be under {MAX_REQUEST_BYTES // 1024} KiB"},
        }), 413

    return app


app = create_app()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5001"))
    print("=" * 62)
    print("  Rotary Centerline Calibrator")
    print(f"  Open http://localhost:{port}/")
    print("=" * 62)
    # Off by default: the Werkzeug debugger is a remote shell for anyone who can
    # reach it, and the host above is easy to change to 0.0.0.0 in a hurry.
    debug = os.environ.get("CALIBRATION_DEBUG", "").lower() in ("1", "true", "yes")
    app.run(host="127.0.0.1", port=port, debug=debug)
