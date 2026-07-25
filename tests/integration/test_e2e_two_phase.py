"""
End-to-end test of the two-phase calibration API.

Replays the 12 real Hurco trials from web/hurco_trials.json through
Phase 1 (G-sweep), then drives Phase 2 (TZ/AY/AZ refinement) using the
trial 12 measurement that the historical record shows as calibrated.

Run with the API server up on port 5001:
    python3 -m src.api.server &
    python3 tests/test_e2e_two_phase.py
"""

import json
import os
import sys
import urllib.request

API = "http://127.0.0.1:5001"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TRIALS_PATH = os.path.join(ROOT, "web", "hurco_trials.json")

failures = []


def call(method, path, payload=None):
    url = API + path
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        url, data=data, method=method,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode())


def check(label, condition, detail=""):
    if condition:
        print(f"  PASS  {label}")
    else:
        print(f"  FAIL  {label} {detail}")
        failures.append(label)


def load_trials():
    with open(TRIALS_PATH) as f:
        data = json.load(f)
    return data["trials"], data["parameters"]


def main():
    trials, params = load_trials()
    print(f"Loaded {len(trials)} historical trials\n")

    # ---------------- health ----------------
    print("Health check")
    health = call("GET", "/api/health")
    check("API reports healthy", health.get("status") == "healthy", health)

    # ---------------- historical trials ----------------
    print("\nHistorical trials endpoint")
    hist = call("GET", "/api/historical-trials")
    check("returns 12 trials", hist.get("count") == 12, f"got {hist.get('count')}")
    check("trials is a list", isinstance(hist.get("trials"), list))

    # ---------------- Phase 1: configure ----------------
    print("\nPhase 1 - configure sweep")
    baseline_tz = params["TZ"]["nominal_value"]
    baseline_ay = params["AY"]["nominal_value"]
    baseline_az = params["AZ"]["nominal_value"]

    cfg = call("POST", "/api/phase1/g-sweep/configure", {
        "baseline_tz": baseline_tz,
        "baseline_ay": baseline_ay,
        "baseline_az": baseline_az,
        "g_start": 0.0,
        "g_end": 1.0,
        "g_step": 0.1,
    })
    sweep_id = cfg["sweep_id"]
    check("sweep_id returned", bool(sweep_id))
    check("11 trials expected for 0.0-1.0 step 0.1",
          cfg["trial_count"] == 11, f"got {cfg['trial_count']}")

    # ---------------- Phase 1: replay real trials ----------------
    print("\nPhase 1 - record 12 historical trials")
    for t in trials:
        g = t["input"]["calibration_offset_G"]
        m = t["measurements"]
        res = call("POST", "/api/phase1/g-sweep/record-trial", {
            "sweep_id": sweep_id,
            "g_value": g,
            "measurement": {"A1": m["A1"], "A2": m["A2"], "B1": m["B1"], "B2": m["B2"]},
        })

        # Centerline must match (B1 - A2)/2 exactly.
        expected_centerline = (m["B1"] - m["A2"]) / 2.0
        ok = abs(res["centerline"] - expected_centerline) < 1e-12
        if not ok:
            failures.append(f"trial {t['trial_number']} centerline")
        # Variance must match the spreadsheet's own recorded variance.
        expected_var = m["variance"]
        var_ok = abs(res["variance"] - expected_var) < 1e-9

        print(f"  trial {t['trial_number']:>2}  G={g:<4} "
              f"centerline={res['centerline']:+.4f} "
              f"variance={res['variance']:.3f} "
              f"quality={res['quality']:<9} "
              f"{'ok' if ok and var_ok else 'MISMATCH'}")
        if not var_ok:
            failures.append(f"trial {t['trial_number']} variance "
                            f"(api {res['variance']} vs sheet {expected_var})")

    check("all 12 centerlines match (B1-A2)/2",
          not [f for f in failures if "centerline" in f])
    check("all 12 variances match spreadsheet",
          not [f for f in failures if "variance" in f])

    # ---------------- Phase 1: analyze ----------------
    print("\nPhase 1 - analyze sweep")
    analysis = call("GET", f"/api/phase1/g-sweep/results/{sweep_id}")
    check("analyzed 12 trials", analysis["trial_count"] == 12,
          f"got {analysis['trial_count']}")
    check("optimal_g present", analysis.get("optimal_g") is not None)
    check("charts data present", "g_vs_centerline" in analysis["charts_data"])
    print(f"  optimal G = {analysis['optimal_g']}")
    print(f"  reasoning = {analysis['reasoning']}")

    # The historical record shows G=1.0 (trial 12) as the calibrated result.
    # Trials at G=0.7 and G=1.0 tie exactly on centerline/variance/rotation,
    # so the scorer must break the tie on closeness to G to agree with the
    # spreadsheet. Guards against regressing to order-dependent selection.
    check("optimal G matches historical result (1.0)",
          abs(analysis["optimal_g"] - 1.0) < 1e-9,
          f"got {analysis['optimal_g']}")

    # ---------------- Phase 1: select optimal ----------------
    print("\nPhase 1 - select optimal G")
    sel = call("POST", "/api/phase1/g-sweep/select-optimal", {
        "sweep_id": sweep_id, "g_value": 1.0,
    })
    check("phase1 marked complete", sel["phase1_complete"] is True)
    check("optimal G locked to 1.0", abs(sel["optimal_g"] - 1.0) < 1e-9,
          f"got {sel['optimal_g']}")

    # ---------------- Phase 2: configure ----------------
    print("\nPhase 2 - configure refinement")
    t12 = trials[-1]
    r = call("POST", "/api/phase2/configure", {
        "optimal_g": 1.0,
        "initial_tz": t12["outputs"]["TZ"],
        "initial_ay": t12["outputs"]["AY"],
        "initial_az": t12["outputs"]["AZ"],
        "max_iterations": 10,
        "convergence_threshold": 0.01,
    })
    refinement_id = r["refinement_id"]
    check("refinement_id returned", bool(refinement_id))
    check("optimal G carried into phase 2", abs(r["optimal_g"] - 1.0) < 1e-9)

    # ---------------- Phase 2: analyze the calibrated state ----------------
    print("\nPhase 2 - analyze trial 12 (historically calibrated)")
    m12 = t12["measurements"]
    a = call("POST", "/api/phase2/analyze", {
        "refinement_id": refinement_id,
        "tz": t12["outputs"]["TZ"],
        "ay": t12["outputs"]["AY"],
        "az": t12["outputs"]["AZ"],
        "measurement": {"A1": m12["A1"], "A2": m12["A2"],
                        "B1": m12["B1"], "B2": m12["B2"]},
    })
    print(f"  A1={m12['A1']} A2={m12['A2']} B1={m12['B1']} B2={m12['B2']}")
    print(f"  centerline={a['centerline']:+.6f} variance={a['variance']:.3f} "
          f"quality={a['quality']} converged={a['converged']}")
    check("trial 12 centerline is 0.000",
          abs(a["centerline"]) < 1e-9, f"got {a['centerline']}")
    check("trial 12 converges", a["converged"] is True, a.get("convergence_reason"))

    # ---------------- Phase 2: iterate on a bad measurement ----------------
    print("\nPhase 2 - iterate on an off-centre measurement")
    it = call("POST", "/api/phase2/refine/iterate", {
        "refinement_id": refinement_id,
        "tz": 607.610, "ay": 280.400, "az": 407.660,
        "measurement": {"A1": 0.90, "A2": 0.80, "B1": 1.10, "B2": 0.95},
    })
    print(f"  iteration={it['iteration']} centerline={it['centerline']:+.4f} "
          f"converged={it['converged']}")
    print(f"  suggested next TZ/AY/AZ = {it['next_tz']}, {it['next_ay']}, {it['next_az']}")
    check("off-centre case does NOT converge", it["converged"] is False)
    check("adjustment suggested", it["next_az"] is not None)
    # centerline = (1.10 - 0.80)/2 = +0.15 -> correction must push AZ negative
    check("AZ correction opposes positive centerline error",
          it["delta_az"] < 0, f"delta_az={it['delta_az']}")

    # ---------------- Phase 2: status ----------------
    print("\nPhase 2 - status")
    st = call("GET", f"/api/phase2/refine/status/{refinement_id}")
    check("status reports 1 iteration", st["iterations"] == 1, f"got {st['iterations']}")

    # ---------------- export ----------------
    print("\nExport")
    ex = call("POST", "/api/export", {
        "format": "json", "sweep_id": sweep_id, "refinement_id": refinement_id,
    })
    check("export contains phase1", "phase1" in ex)
    check("export contains phase2", "phase2" in ex)

    # ---------------- summary ----------------
    print("\n" + "=" * 60)
    if failures:
        print(f"FAILED - {len(failures)} problem(s):")
        for f in failures:
            print(f"  - {f}")
        return 1
    print("ALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
