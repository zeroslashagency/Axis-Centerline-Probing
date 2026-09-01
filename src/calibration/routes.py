"""
HTTP layer for the calibration service.

A Flask blueprint, mounted at /api/v2.  This module does exactly three things:
parse the request, delegate to the service, serialise the result.  No arithmetic
lives here.

Error contract, consistent across every route:

    400  {"error": "...", "fields": {"readings.A1": "required"}}
    404  {"error": "unknown run: ..."}      (a missing run or trial)
    500  {"error": "internal error"}        (details logged, never leaked)

The old server mapped a "max iterations reached" business rule to HTTP 404 and
echoed raw exception strings to the client.  Both are fixed here.

Security note: this blueprint has NO authentication, exactly like the rest of
this project's API.  It is a local shop-floor tool bound to localhost.  Do not
expose it on a network without putting auth in front of it -- anyone who can
reach it can read and modify calibration records.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Tuple

from flask import Blueprint, Response, jsonify, request

from src.calibration.models import ValidationError
from src.calibration.service import CalibrationService
from src.calibration.store import RUN_ID_RE, RunStore, is_valid_run_id

__all__ = ["build_blueprint"]

log = logging.getLogger(__name__)


def _json_body() -> Dict[str, Any]:
    """Read a JSON body without letting a malformed one produce a 500."""
    body = request.get_json(silent=True)
    if body is None:
        raise ValidationError(
            "expected a JSON body", {"body": "missing or not valid JSON"}
        )
    if not isinstance(body, dict):
        raise ValidationError("expected a JSON object", {"body": "not an object"})
    return body


def _checked_run_id(run_id: str) -> str:
    """Reject any run id that this server could not have generated.

    The id arrives from the URL path and, on the CSV route, leaves again inside a
    quoted `Content-Disposition` filename parameter.  Traversal was already
    contained in the store and Werkzeug refuses CR/LF in a header value, so the
    remaining exposure is header-PARAMETER injection: an id containing a double
    quote closes the quoted filename early and appends attacker-chosen
    Content-Disposition parameters.  Validating the whole string against the
    generated format (`store.RUN_ID_RE`) closes that at the boundary and costs
    nothing, because no real id has anything but hex digits and hyphens in it.

    Returns the normal 404 shape rather than a 400: a malformed id is by
    definition not a run that exists, and answering "not found" avoids telling a
    prober which of its inputs the parser choked on.
    """
    if not is_valid_run_id(run_id):
        raise ValidationError(
            f"unknown run: {run_id}",
            {"run_id": f"must match {RUN_ID_RE.pattern}"},
            not_found=True,
        )
    return run_id


def build_blueprint(service: CalibrationService | None = None,
                    storage_dir: str | None = None) -> Blueprint:
    """Create the blueprint.  Tests inject their own service to stay isolated."""
    svc = service or CalibrationService(store=RunStore(directory=storage_dir))
    bp = Blueprint("calibration_v2", __name__, url_prefix="/api/v2")

    # -- error handling ----------------------------------------------------- #

    @bp.errorhandler(ValidationError)
    def _on_validation_error(exc: ValidationError) -> Tuple[Response, int]:
        # A missing run or trial is a 404; bad input is a 400.  The service
        # layer flags which one it is, so this never guesses from message text.
        return jsonify(exc.to_dict()), 404 if exc.not_found else 400

    @bp.errorhandler(Exception)
    def _on_unexpected(exc: Exception) -> Tuple[Response, int]:
        log.exception("unhandled error in calibration API")
        return jsonify({"error": "internal error"}), 500

    # -- meta --------------------------------------------------------------- #

    @bp.get("/health")
    def health() -> Response:
        return jsonify(
            {
                "status": "healthy",
                "api": "calibration/v2",
                "trial_limit": None,
                "readings_per_trial": 5,
                "capabilities": [
                    "unbounded trials",
                    "per-trial machine base (x, y, z)",
                    "per-trial tool output",
                    "editable and deletable trials",
                    "csv export",
                ],
            }
        )

    @bp.get("/schema")
    def schema() -> Response:
        """Self-describing payload contract.

        The front-end reads this instead of hardcoding field names, so a schema
        change cannot leave the UI silently posting the wrong keys.
        """
        return jsonify(
            {
                "trial": {
                    "machine": {
                        "x": "float, mm -- DRO X the round was taken from",
                        "y": "float, mm -- DRO Y",
                        "z": "float, mm -- DRO Z",
                    },
                    "master": {
                        "TZ": "float, mm -- part kinematics Z reference on the control",
                        "AY": "float, mm -- rotary centerline Y on the control",
                        "AZ": "float, mm -- rotary centerline Z on the control",
                    },
                    "readings": {
                        "tool_output": "float, mm -- tool setter / indicator length",
                        "A1": "float, mm -- indicator at 0 deg",
                        "A2": "float, mm -- indicator at -90 deg",
                        "B1": "float, mm -- indicator at +90 deg",
                        "B2": "float, mm -- indicator back at 0 deg",
                        "angles": (
                            "object, optional -- actual rotary angle in degrees per "
                            "station, e.g. {\"A1\": 0, \"A2\": -90, \"B1\": 90, "
                            "\"B2\": 0}. Defaults to nominal; recorded so a "
                            "station probed at the wrong angle is auditable."
                        ),
                    },
                    "g_value": "float, mm, optional -- offset under test",
                    "label": "text, optional -- free-form note",
                },
                "required": ["machine", "master", "readings"],
                "estimate_request": {
                    "test_cases": "list of trial objects, at least the minimum",
                    "locks": (
                        "object, optional -- {\"TZ\": 607.6800, \"AY\": null, "
                        "\"AZ\": null}. A number holds that axis at exactly that "
                        "value and removes it from the fit; null or absent leaves "
                        "it free. The unconstrained fit is still computed and "
                        "reported, so a lock that disagrees with the readings is "
                        "flagged rather than absorbed."
                    ),
                    "tool_lock": (
                        "object, optional -- {\"nominal\": 127.0050, "
                        "\"tolerance\": 0.005}. Declares the reference tool "
                        "reading R. R is never fitted: it is perfectly aliased "
                        "with TZ inside one round, so the estimator reports which "
                        "rounds drifted from the nominal and whether R correlates "
                        "with the common mode instead."
                    ),
                },
                "adjust_request": {
                    "test_cases": "list of trial objects, at least the minimum",
                    "candidate": (
                        "object, required -- {\"TZ\": 607.6107, \"AY\": 280.4747, "
                        "\"AZ\": 407.5284}. All three axes are required: a "
                        "candidate is a complete alternative answer, so a missing "
                        "axis would silently score something other than what was "
                        "asked about. The response reports, per round and per "
                        "station, what the machine would have read under this "
                        "candidate against what it actually read."
                    ),
                },
                "estimate_response_validation": {
                    "verdict": (
                        "object -- grade (trustworthy | provisional | not "
                        "trustworthy), headline, detail, and the list of checks "
                        "with their statistics. Eight checks: any red one pulls "
                        "the grade down."
                    ),
                    "signs": (
                        "object -- {\"consistent\": bool, \"suspect_axes\": [...], "
                        "\"by_axis\": {\"TZ\": {\"sign\": negative | positive | "
                        "mixed | zero, \"rounds_to_check\": [...], ...}}, "
                        "\"note\": text}. Master data is accepted signed and used "
                        "as entered -- negative TZ and AZ are normal control "
                        "values. What this reports is one axis carrying OPPOSITE "
                        "signs at the same magnitude across rounds, which is a "
                        "dropped minus sign while re-keying rather than anything "
                        "the machine did. It owns the verdict headline when it "
                        "fires, because the fit cannot absorb a flipped sign and "
                        "the other checks all fail as a consequence."
                    ),
                    "convention": (
                        "object -- {\"self_verifying\": bool, \"leverage_ratio\": "
                        "float, \"leverage_by_axis\": {...}, \"detectable\": "
                        "{...}, \"note\": text}. Whether THIS set of rounds could "
                        "detect a reversed station order. It can only do so when "
                        "the loaded master data varies between rounds; with "
                        "identical loaded values a reversed setup returns an "
                        "answer wrong by twice the current offset and every other "
                        "check still passes, so the tool says it cannot verify the "
                        "setup rather than implying it did."
                    ),
                    "uncertainty_floor": (
                        "object -- {\"floored\": bool, \"floor_um\": float, "
                        "\"axes\": [...]}. True when a reported standard error was "
                        "raised to the instrument's resolution because the fit "
                        "came out tighter than the indicator can resolve. The "
                        "listed axes carry a floor, not a measured spread, and are "
                        "never rendered as an exact answer."
                    ),
                    "effective_dof": (
                        "object -- {\"fit\": int, \"interval\": int, "
                        "\"distinct_rounds\": int, \"duplicate_groups\": [[...]]}. "
                        "A round supplies three observation rows but only one "
                        "reading of its own noise, and duplicated rounds supply "
                        "none, so intervals are drawn on the effective count "
                        "rather than the row count."
                    ),
                    "consistency": "object -- reduced chi-square, Birge ratio, "
                    "and the externally consistent (inflated) error bars",
                    "variance_components": "object -- repeatability within a "
                    "round against reproducibility between rounds",
                    "cross_validation": "object -- leave-one-out prediction of "
                    "each held-out round",
                    "prediction": "object -- what the NEXT round should read",
                },
            }
        )

    # -- runs --------------------------------------------------------------- #

    @bp.post("/runs")
    def create_run() -> Tuple[Response, int]:
        body = request.get_json(silent=True) or {}
        if not isinstance(body, dict):
            raise ValidationError("expected a JSON object", {"body": "not an object"})
        return jsonify(svc.start_run(body)), 201

    @bp.get("/runs")
    def list_runs() -> Response:
        return jsonify(svc.list_runs())

    @bp.get("/runs/<run_id>")
    def get_run(run_id: str) -> Response:
        # Not format-checked on purpose: this route only echoes the id inside a
        # JSON body, where jsonify escapes it, and the store already refuses a
        # traversing id.  `_checked_run_id` is applied where the id leaves the
        # JSON envelope -- see export_run.
        return jsonify(svc.get_run(run_id))

    @bp.get("/runs/<run_id>/export.csv")
    def export_run(run_id: str) -> Response:
        # Validate BEFORE the id reaches either the store or the header.  A
        # malformed id already produced a 404 from the store, so the observable
        # behaviour is unchanged for real clients; what changes is that an id
        # containing a double quote can no longer reach the interpolation below
        # and break out of the quoted filename parameter.
        run_id = _checked_run_id(run_id)
        csv_text = svc.export_csv(run_id)
        return Response(
            csv_text,
            mimetype="text/csv",
            headers={
                "Content-Disposition": f'attachment; filename="{run_id}.csv"'
            },
        )

    # -- trials ------------------------------------------------------------- #

    @bp.post("/estimate")
    def estimate() -> Response:
        """Fit TZ/AY/AZ jointly from a batch of test cases.

        Stateless on purpose: the table in the browser is the input, so an
        operator can re-key a value and re-fit without recording anything.
        """
        return jsonify(svc.estimate(_json_body()))

    @bp.post("/adjust")
    def adjust() -> Response:
        """Score a hand-adjusted master data set against the measured rounds.

        Runs the estimator's physics FORWARDS: given candidate values, what should
        each round have read?  That makes a nudged value checkable instead of a
        guess, and it cannot disagree with the fit because it shares the same basis.
        """
        return jsonify(svc.adjust(_json_body()))

    @bp.post("/runs/<run_id>/preview")
    def preview_trial(run_id: str) -> Response:
        return jsonify(svc.preview(run_id, _json_body()))

    @bp.post("/runs/<run_id>/trials")
    def add_trial(run_id: str) -> Tuple[Response, int]:
        return jsonify(svc.add_trial(run_id, _json_body())), 201

    @bp.put("/runs/<run_id>/trials/<int:index>")
    def update_trial(run_id: str, index: int) -> Response:
        return jsonify(svc.update_trial(run_id, index, _json_body()))

    @bp.delete("/runs/<run_id>/trials/<int:index>")
    def delete_trial(run_id: str, index: int) -> Response:
        return jsonify(svc.delete_trial(run_id, index))

    return bp
