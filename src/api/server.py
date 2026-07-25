"""
Flask API Server — Two-Phase Calibration Workflow

RESTful API backend for:
- Phase 1: G-Offset Sweep
- Phase 2: TZ/AY/AZ Refinement

Run with: python src/api/server.py
Default port: 5000
"""

from flask import Flask, request, jsonify
from flask_cors import CORS
import os
import sys

# Repository root (two levels up from src/api/server.py) must be importable
# so that `src.*` package imports resolve when running this file directly.
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, REPO_ROOT)

from src.algorithms.gsweep_orchestrator import GSweepOrchestrator
from src.algorithms.refinement_orchestrator import RefinementOrchestrator
from src.algorithms.phase_models import CalibrationSession, generate_session_id
from src.calibration.api import build_blueprint as build_calibration_blueprint

# Initialize Flask app
app = Flask(__name__)

# CORS: wide open locally, same-origin only once deployed.
#
# `CORS(app)` allows every origin, which is harmless when the API is bound to
# localhost but not when it is reachable on a public URL -- any page on the
# internet could then drive it from a visitor's browser. On Vercel the UI and the
# API share an origin, so cross-origin access is not needed at all; extra origins
# can be allowed explicitly through CALIBRATION_ALLOWED_ORIGINS.
_allowed_origins = [
    origin.strip()
    for origin in os.environ.get('CALIBRATION_ALLOWED_ORIGINS', '').split(',')
    if origin.strip()
]

if _allowed_origins:
    CORS(app, origins=_allowed_origins)
elif os.environ.get('VERCEL') or os.environ.get('CALIBRATION_SAME_ORIGIN'):
    # Same-origin deployment: no CORS headers, so no cross-site access.
    pass
else:
    # Local development: the static server runs on a different port than Flask.
    CORS(app, origins=['http://localhost:8080', 'http://127.0.0.1:8080',
                       'http://localhost:5001', 'http://127.0.0.1:5001'])

# Initialize orchestrators (singleton instances)
gsweep_orch = GSweepOrchestrator()
refinement_orch = RefinementOrchestrator()

# Session storage (in-memory for MVP, use database in production)
calibration_sessions = {}

# v2 calibration API: unbounded trials, per-trial machine base + tool output.
# Runs persist so a browser refresh or server restart does not lose a calibration
# that took an hour of machine time to collect.  The location is overridable
# because serverless platforms mount the deployment read-only and only allow
# writes to /tmp; RunStore degrades to memory-only if the path is unusable.
CALIBRATION_RUN_DIR = os.environ.get(
    'CALIBRATION_RUN_DIR', os.path.join(REPO_ROOT, 'data', 'runs')
)

app.register_blueprint(
    build_calibration_blueprint(storage_dir=CALIBRATION_RUN_DIR)
)


@app.get('/')
def index():
    """Send the bare domain to the calibrator instead of a 404.

    On Vercel the static files are served by the platform, so this only fires
    when the Flask app is reached directly (local `python -m src.api.server`).
    """
    return jsonify({
        'service': 'Axis Centerline Probing',
        'calibrator': '/calibrator/',
        'api_health': '/api/v2/health',
    }), 200


# ============================================================================
# PHASE 1: G-SWEEP ENDPOINTS
# ============================================================================

@app.route('/api/phase1/g-sweep/configure', methods=['POST'])
def phase1_configure():
    """
    Configure a new G-sweep session.
    
    POST /api/phase1/g-sweep/configure
    Body: {
        "baseline_tz": float,
        "baseline_ay": float,
        "baseline_az": float,
        "g_start": float (default 0.0),
        "g_end": float (default 1.0),
        "g_step": float (default 0.1)
    }
    
    Returns: {
        "sweep_id": str,
        "trial_count": int,
        "estimated_duration": str,
        "g_values": [float, ...]
    }
    """
    try:
        data = request.json
        
        baseline_tz = data.get('baseline_tz')
        baseline_ay = data.get('baseline_ay')
        baseline_az = data.get('baseline_az')
        g_start = data.get('g_start', 0.0)
        g_end = data.get('g_end', 1.0)
        g_step = data.get('g_step', 0.1)
        
        # Validate required parameters
        if None in [baseline_tz, baseline_ay, baseline_az]:
            return jsonify({"error": "Missing required parameters: baseline_tz, baseline_ay, baseline_az"}), 400
        
        # Configure sweep
        session = gsweep_orch.configure_sweep(
            baseline_tz=baseline_tz,
            baseline_ay=baseline_ay,
            baseline_az=baseline_az,
            g_start=g_start,
            g_end=g_end,
            g_step=g_step
        )
        
        g_values = session.config.get_g_values()
        trial_count = len(g_values)
        
        return jsonify({
            "sweep_id": session.config.sweep_id,
            "trial_count": trial_count,
            "estimated_duration": f"{trial_count * 2} minutes (estimated)",
            "g_values": g_values,
            "config": {
                "baseline_tz": baseline_tz,
                "baseline_ay": baseline_ay,
                "baseline_az": baseline_az,
                "g_start": g_start,
                "g_end": g_end,
                "g_step": g_step
            }
        }), 200
    
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route('/api/phase1/g-sweep/record-trial', methods=['POST'])
def phase1_record_trial():
    """
    Record a single G-sweep trial.
    
    POST /api/phase1/g-sweep/record-trial
    Body: {
        "sweep_id": str,
        "g_value": float,
        "measurement": {
            "A1": float,
            "A2": float,
            "B1": float,
            "B2": float
        }
    }
    
    Returns: {
        "trial_number": int,
        "g_value": float,
        "centerline": float,
        "variance": float,
        "quality": str,
        "measurement": {...}
    }
    """
    try:
        data = request.json
        
        sweep_id = data.get('sweep_id')
        g_value = data.get('g_value')
        measurement = data.get('measurement', {})
        
        A1 = measurement.get('A1')
        A2 = measurement.get('A2')
        B1 = measurement.get('B1')
        B2 = measurement.get('B2')
        
        # Validate
        if not sweep_id or g_value is None:
            return jsonify({"error": "Missing sweep_id or g_value"}), 400
        if None in [A1, A2, B1, B2]:
            return jsonify({"error": "Missing measurement values (A1, A2, B1, B2)"}), 400
        
        # Record trial
        trial = gsweep_orch.record_trial(sweep_id, g_value, A1, A2, B1, B2)
        
        return jsonify({
            "trial_number": trial.trial_number,
            "g_value": trial.g_value,
            "centerline": trial.centerline,
            "variance": trial.variance,
            "quality": trial.quality_metrics.overall_quality,
            "quality_metrics": trial.quality_metrics.to_dict(),
            "measurement": trial.measurement.to_dict()
        }), 200
    
    except ValueError as e:
        return jsonify({"error": str(e)}), 404
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route('/api/phase1/g-sweep/results/<sweep_id>', methods=['GET'])
def phase1_get_results(sweep_id):
    """
    Get G-sweep analysis results.
    
    GET /api/phase1/g-sweep/results/<sweep_id>
    
    Returns: {
        "sweep_id": str,
        "trial_count": int,
        "trials": [...],
        "optimal_g": float,
        "optimal_trial_number": int,
        "reasoning": str,
        "charts_data": {...}
    }
    """
    try:
        results = gsweep_orch.analyze_sweep(sweep_id)
        return jsonify(results), 200
    
    except ValueError as e:
        return jsonify({"error": str(e)}), 404
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route('/api/phase1/g-sweep/select-optimal', methods=['POST'])
def phase1_select_optimal():
    """
    Select optimal G value for the sweep.
    
    POST /api/phase1/g-sweep/select-optimal
    Body: {
        "sweep_id": str,
        "g_value": float (optional, auto-selects if omitted)
    }
    
    Returns: {
        "sweep_id": str,
        "optimal_g": float,
        "optimal_trial_number": int,
        "phase1_complete": true,
        "proceed_to_phase2": true
    }
    """
    try:
        data = request.json
        sweep_id = data.get('sweep_id')
        g_value = data.get('g_value')  # Optional
        
        if not sweep_id:
            return jsonify({"error": "Missing sweep_id"}), 400
        
        # Select optimal G
        session = gsweep_orch.select_optimal_g(sweep_id, g_value)
        
        return jsonify({
            "sweep_id": sweep_id,
            "optimal_g": session.optimal_g,
            "optimal_trial_number": session.optimal_trial_number,
            "phase1_complete": True,
            "proceed_to_phase2": True,
            "completion_status": session.completion_status
        }), 200
    
    except ValueError as e:
        return jsonify({"error": str(e)}), 404
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ============================================================================
# PHASE 2: TZ/AY/AZ REFINEMENT ENDPOINTS
# ============================================================================

@app.route('/api/phase2/configure', methods=['POST'])
def phase2_configure():
    """
    Configure Phase 2 refinement session.
    
    POST /api/phase2/configure
    Body: {
        "optimal_g": float,
        "initial_tz": float,
        "initial_ay": float,
        "initial_az": float,
        "max_iterations": int (default 10),
        "convergence_threshold": float (default 0.01)
    }
    
    Returns: {
        "refinement_id": str,
        "optimal_g": float,
        "max_iterations": int,
        "convergence_threshold": float
    }
    """
    try:
        data = request.json
        
        optimal_g = data.get('optimal_g')
        initial_tz = data.get('initial_tz')
        initial_ay = data.get('initial_ay')
        initial_az = data.get('initial_az')
        max_iterations = data.get('max_iterations', 10)
        convergence_threshold = data.get('convergence_threshold', 0.01)
        
        # Validate
        if None in [optimal_g, initial_tz, initial_ay, initial_az]:
            return jsonify({"error": "Missing required parameters"}), 400
        
        # Configure refinement
        session = refinement_orch.configure_refinement(
            optimal_g=optimal_g,
            initial_tz=initial_tz,
            initial_ay=initial_ay,
            initial_az=initial_az,
            max_iterations=max_iterations,
            convergence_threshold=convergence_threshold
        )
        
        return jsonify({
            "refinement_id": session.config.refinement_id,
            "optimal_g": session.config.optimal_g,
            "initial_tz": initial_tz,
            "initial_ay": initial_ay,
            "initial_az": initial_az,
            "max_iterations": max_iterations,
            "convergence_threshold": convergence_threshold
        }), 200
    
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route('/api/phase2/analyze', methods=['POST'])
def phase2_analyze():
    """
    Analyze current measurement and suggest adjustments.
    
    POST /api/phase2/analyze
    Body: {
        "refinement_id": str,
        "tz": float,
        "ay": float,
        "az": float,
        "measurement": {
            "A1": float,
            "A2": float,
            "B1": float,
            "B2": float
        }
    }
    
    Returns: {
        "centerline": float,
        "quality": str,
        "converged": bool,
        "suggested_adjustment": {...} or null
    }
    """
    try:
        data = request.json
        
        refinement_id = data.get('refinement_id')
        tz = data.get('tz')
        ay = data.get('ay')
        az = data.get('az')
        measurement = data.get('measurement', {})
        
        A1 = measurement.get('A1')
        A2 = measurement.get('A2')
        B1 = measurement.get('B1')
        B2 = measurement.get('B2')
        
        # Validate
        if not refinement_id or None in [tz, ay, az, A1, A2, B1, B2]:
            return jsonify({"error": "Missing required parameters"}), 400
        
        # Analyze
        result = refinement_orch.analyze(refinement_id, tz, ay, az, A1, A2, B1, B2)
        
        return jsonify(result), 200
    
    except ValueError as e:
        return jsonify({"error": str(e)}), 404
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route('/api/phase2/refine/iterate', methods=['POST'])
def phase2_iterate():
    """
    Record a refinement iteration.
    
    POST /api/phase2/refine/iterate
    Body: {
        "refinement_id": str,
        "tz": float,
        "ay": float,
        "az": float,
        "measurement": {
            "A1": float,
            "A2": float,
            "B1": float,
            "B2": float
        }
    }
    
    Returns: {
        "iteration": int,
        "converged": bool,
        "next_tz": float or null,
        "next_ay": float or null,
        "next_az": float or null
    }
    """
    try:
        data = request.json
        
        refinement_id = data.get('refinement_id')
        tz = data.get('tz')
        ay = data.get('ay')
        az = data.get('az')
        measurement = data.get('measurement', {})
        
        A1 = measurement.get('A1')
        A2 = measurement.get('A2')
        B1 = measurement.get('B1')
        B2 = measurement.get('B2')
        
        # Validate
        if not refinement_id or None in [tz, ay, az, A1, A2, B1, B2]:
            return jsonify({"error": "Missing required parameters"}), 400
        
        # Record iteration
        iteration = refinement_orch.iterate(refinement_id, tz, ay, az, A1, A2, B1, B2)
        
        # Calculate next parameters
        next_tz = tz + iteration.delta_tz if iteration.delta_tz is not None else None
        next_ay = ay + iteration.delta_ay if iteration.delta_ay is not None else None
        next_az = az + iteration.delta_az if iteration.delta_az is not None else None
        
        return jsonify({
            "iteration": iteration.iteration,
            "converged": iteration.converged,
            "convergence_reason": iteration.convergence_reason,
            "centerline": iteration.centerline,
            "quality": iteration.quality_metrics.overall_quality,
            "quality_metrics": iteration.quality_metrics.to_dict(),
            "delta_tz": iteration.delta_tz,
            "delta_ay": iteration.delta_ay,
            "delta_az": iteration.delta_az,
            "next_tz": next_tz,
            "next_ay": next_ay,
            "next_az": next_az
        }), 200
    
    except ValueError as e:
        return jsonify({"error": str(e)}), 404
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route('/api/phase2/refine/status/<refinement_id>', methods=['GET'])
def phase2_get_status(refinement_id):
    """
    Get refinement session status.
    
    GET /api/phase2/refine/status/<refinement_id>
    
    Returns: {
        "iterations": int,
        "converged": bool,
        "completion_status": str,
        "latest_iteration": {...},
        "final_parameters": {...} or null
    }
    """
    try:
        status = refinement_orch.get_status(refinement_id)
        return jsonify(status), 200
    
    except ValueError as e:
        return jsonify({"error": str(e)}), 404
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ============================================================================
# SHARED ENDPOINTS
# ============================================================================

@app.route('/api/historical-trials', methods=['GET'])
def get_historical_trials():
    """
    Get historical trial database.
    
    GET /api/historical-trials
    
    Returns: {
        "trials": [...],
        "count": int
    }
    """
    try:
        # Load from hurco_trials.json
        import json
        trials_path = os.path.join(REPO_ROOT, 'data', 'samples', 'hurco_trials.json')
        
        if not os.path.exists(trials_path):
            return jsonify({"trials": [], "count": 0}), 200

        with open(trials_path, 'r') as f:
            data = json.load(f)

        # hurco_trials.json wraps the trial list alongside metadata/parameters.
        # Accept either the wrapper or a bare list.
        if isinstance(data, dict):
            trials = data.get('trials', [])
            metadata = data.get('metadata', {})
        else:
            trials = data
            metadata = {}

        return jsonify({
            "trials": trials,
            "count": len(trials),
            "metadata": metadata
        }), 200
    
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route('/api/export', methods=['POST'])
def export_data():
    """
    Export calibration data.
    
    POST /api/export
    Body: {
        "format": "json" | "csv",
        "sweep_id": str (optional),
        "refinement_id": str (optional)
    }
    
    Returns: {
        "download_url": str (or inline data)
    }
    """
    try:
        data = request.json
        format_type = data.get('format', 'json')
        sweep_id = data.get('sweep_id')
        refinement_id = data.get('refinement_id')
        
        export_data = {}
        
        if sweep_id:
            export_data['phase1'] = gsweep_orch.export_session(sweep_id)
        
        if refinement_id:
            export_data['phase2'] = refinement_orch.export_session(refinement_id)
        
        if format_type == 'json':
            return jsonify(export_data), 200
        else:
            return jsonify({"error": "CSV export not implemented yet"}), 501
    
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ============================================================================
# HEALTH CHECK
# ============================================================================

@app.route('/api/health', methods=['GET'])
def health():
    """Health check endpoint."""
    return jsonify({
        "status": "healthy",
        "service": "Two-Phase Calibration API",
        "version": "1.0.0"
    }), 200


@app.route('/', methods=['GET'])
def root():
    """Root endpoint with API documentation."""
    return jsonify({
        "service": "Two-Phase Calibration API",
        "version": "1.0.0",
        "endpoints": {
            "phase1": [
                "POST /api/phase1/g-sweep/configure",
                "POST /api/phase1/g-sweep/record-trial",
                "GET /api/phase1/g-sweep/results/<sweep_id>",
                "POST /api/phase1/g-sweep/select-optimal"
            ],
            "phase2": [
                "POST /api/phase2/configure",
                "POST /api/phase2/analyze",
                "POST /api/phase2/refine/iterate",
                "GET /api/phase2/refine/status/<refinement_id>"
            ],
            "shared": [
                "GET /api/historical-trials",
                "POST /api/export"
            ]
        }
    }), 200


# ============================================================================
# MAIN
# ============================================================================

if __name__ == '__main__':
    print("=" * 70)
    print("  Two-Phase Calibration API Server")
    print("=" * 70)
    print(f"  Phase 1: G-Sweep endpoints ready")
    print(f"  Phase 2: TZ/AY/AZ Refinement endpoints ready")
    print(f"  Listening on: http://localhost:5001")
    print("=" * 70)
    
    app.run(debug=True, host='127.0.0.1', port=5001)
