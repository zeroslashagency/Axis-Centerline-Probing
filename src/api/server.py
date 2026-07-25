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

from src.calibration.api import build_blueprint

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


def create_app() -> Flask:
    app = Flask(__name__, static_folder=None)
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

    return app


app = create_app()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5001"))
    print("=" * 62)
    print("  Rotary Centerline Calibrator")
    print(f"  Open http://localhost:{port}/")
    print("=" * 62)
    app.run(host="127.0.0.1", port=port, debug=True)
