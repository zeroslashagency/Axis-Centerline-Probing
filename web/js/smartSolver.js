/*
 * smartSolver.js — Autonomous nearest-value solver for Hurco 4th-axis rotary centerline calibration.
 *
 * THE PROBLEM (in the operator's words):
 *   You probe a reference sphere at rotary stations A1 (0deg), A2 (-90deg), B1 (+90deg),
 *   and optionally B2 (final check). Each reading is a deviation in mm. You then dial a
 *   calibration offset G into the control and re-probe. Question: given the deviations you
 *   just measured, what G should you dial in — and is the result any good?
 *
 * KEY INSIGHT (verified against the 12-trial dataset, R^2 = 0.996):
 *   The average of the four deviations tracks the dialed-in G almost 1:1
 *   (linear fit: avg = 0.9430*G + 0.0397). So G is an OUTPUT you predict from the
 *   measurements — never a required input. The original nearestTrial.js had this backwards.
 *
 *   Quality is "how tightly the four readings converge":
 *     - range  (max-min)  small  -> low spread          (excellent target < 0.05)
 *     - |A2-B1|           small  -> rotation match       (< 0.02)
 *     - symmetry          small  -> A/B diagonal balance (< 0.05)
 *   Trial 6 (G=0.4, all four ~0.40, range 0.02) is the "excellent" convergence target.
 *
 * Dual export: window.SmartSolver in a browser, module.exports in node.
 */
(function (global) {
  "use strict";

  // ---- Ground-truth trials (from web/hurco_trials.json / Centerline_Hurco_4th_AXIS.csv) ----
  var TRIALS = [
    { trial: 1,  G: 0.0, A1: 0.00, A2: 0.15, B1: 0.13, B2: 0.00, quality: "poor" },
    { trial: 2,  G: 0.0, A1: 0.00, A2: 0.16, B1: 0.13, B2: 0.02, quality: "poor" },
    { trial: 3,  G: 0.1, A1: 0.09, A2: 0.15, B1: 0.13, B2: 0.13, quality: "fair" },
    { trial: 4,  G: 0.2, A1: 0.21, A2: 0.16, B1: 0.18, B2: 0.25, quality: "fair" },
    { trial: 5,  G: 0.3, A1: 0.28, A2: 0.28, B1: 0.30, B2: 0.34, quality: "fair" },
    { trial: 6,  G: 0.4, A1: 0.40, A2: 0.38, B1: 0.40, B2: 0.38, quality: "excellent" },
    { trial: 7,  G: 0.5, A1: 0.49, A2: 0.49, B1: 0.49, B2: 0.53, quality: "good" },
    { trial: 8,  G: 0.6, A1: 0.61, A2: 0.57, B1: 0.56, B2: 0.65, quality: "fair" },
    { trial: 9,  G: 0.7, A1: 0.70, A2: 0.69, B1: 0.69, B2: 0.72, quality: "good" },
    { trial: 10, G: 0.8, A1: 0.80, A2: 0.79, B1: 0.79, B2: 0.83, quality: "good" },
    { trial: 11, G: 0.9, A1: 0.90, A2: 0.89, B1: 0.89, B2: 0.93, quality: "good" },
    { trial: 12, G: 1.0, A1: 0.98, A2: 1.00, B1: 1.00, B2: 1.01, quality: "good" }
  ];

  // Forward line (for the chart):  avg = SLOPE*G + INTERCEPT   (least-squares over all 12 trials)
  // Inverse line (for predicting G, the reported quantity): G = INV_A*avg + INV_B
  // Using the direct-inverse fit minimizes error in G itself rather than in avg.
  var MODEL = { SLOPE: 0.94303, INTERCEPT: 0.03966, INV_A: 1.05583, INV_B: -0.03988, R2: 0.99567, RMS: 0.0219 };

  // Quality thresholds (from the source workbook's measurement protocol)
  var THRESHOLDS = { range: 0.05, rotationMatch: 0.02, symmetry: 0.05 };
  // Guard threshold comparisons against binary-float error (e.g. 0.40-0.38 = 0.020000000000000018).
  var EPS = 1e-9;
  function lte(a, b) { return a <= b + EPS; }

  // Per-feature spread across the dataset, used to normalize the distance metric so
  // one feature can't dominate purely because of its numeric scale.
  var FEATURES = ["A1", "A2", "B1", "B2"];
  var STATS = (function () {
    var s = {};
    FEATURES.forEach(function (f) {
      var xs = TRIALS.map(function (t) { return t[f]; });
      var mean = xs.reduce(function (a, b) { return a + b; }, 0) / xs.length;
      var varr = xs.reduce(function (a, b) { return a + (b - mean) * (b - mean); }, 0) / xs.length;
      s[f] = { mean: mean, std: Math.sqrt(varr) || 1 };
    });
    return s;
  })();

  // ---------- input parsing ----------
  function parseInput(input) {
    if (typeof input !== "string") return normalize(input);
    var v = input.trim().split(/[,\s]+/).map(parseFloat).filter(function (x) { return !isNaN(x); });
    if (v.length < 3 || v.length > 4) {
      throw new Error("Enter 3 or 4 values (A1 A2 B1 [B2]); got " + v.length);
    }
    return { A1: v[0], A2: v[1], B1: v[2], B2: v.length === 4 ? v[3] : null };
  }

  function normalize(m) {
    return {
      A1: num(m.A1), A2: num(m.A2), B1: num(m.B1),
      B2: (m.B2 === null || m.B2 === undefined || m.B2 === "") ? null : num(m.B2)
    };
  }
  function num(x) { var n = parseFloat(x); if (isNaN(n)) throw new Error("bad number: " + x); return n; }

  function present(m) {
    var arr = [m.A1, m.A2, m.B1];
    if (m.B2 !== null && m.B2 !== undefined) arr.push(m.B2);
    return arr;
  }

  // ---------- quality metrics ----------
  function quality(m) {
    var vals = present(m);
    var avg = vals.reduce(function (a, b) { return a + b; }, 0) / vals.length;
    var range = Math.max.apply(null, vals) - Math.min.apply(null, vals);
    var rotation = Math.abs(m.A2 - m.B1);                    // A2 (-90) vs B1 (+90) should match
    var symmetry = m.B2 !== null
      ? Math.abs((m.A1 + m.B2) - (m.A2 + m.B1))              // diagonal balance (sum form, matches workbook)
      : null;

    var rangeOk = lte(range, THRESHOLDS.range);
    var rotationOk = lte(rotation, THRESHOLDS.rotationMatch);
    var symmetryOk = symmetry === null ? null : lte(symmetry, THRESHOLDS.symmetry);

    var checks = [rangeOk, rotationOk];
    if (symmetryOk !== null) checks.push(symmetryOk);
    var pass = checks.filter(Boolean).length;
    var total = checks.length;

    // Verdict ladder — reverse-engineered from the workbook's own per-trial labels
    // (reproduces all 12 exactly). Rotation match is the primary gate; spread (range)
    // separates the tiers; a very tight, symmetric reading earns "excellent".
    //   excellent : range<=0.025 & rotation<=0.02 & symmetry<=0.02  (Trial 6)
    //   good      : range<=0.05  & rotation<=0.02
    //   fair      : rotation<=0.02 & range<=0.10  (rotation holds, moderate spread)
    //   poor      : otherwise
    var symTight = symmetry === null ? true : lte(symmetry, 0.02);
    var verdict;
    if (lte(range, 0.025) && lte(rotation, 0.02) && symTight) {
      verdict = "excellent";
    } else if (rangeOk && rotationOk) {
      verdict = "good";
    } else if (rotationOk && lte(range, 0.10)) {
      verdict = "fair";
    } else {
      verdict = "poor";
    }

    return {
      average: avg, range: range, rotation: rotation, symmetry: symmetry,
      rangeOk: rangeOk, rotationOk: rotationOk, symmetryOk: symmetryOk,
      pass: pass, total: total, verdict: verdict
    };
  }

  // ---------- predict G to dial in ----------
  // Primary: invert the linear model on the average. Robust and matches the data 1:1.
  function predictG(m) {
    var vals = present(m);
    var avg = vals.reduce(function (a, b) { return a + b; }, 0) / vals.length;
    var g = MODEL.INV_A * avg + MODEL.INV_B;      // direct-inverse fit
    return Math.max(0, Math.min(1.0, g));         // dial-in offset is physical; dataset spans [0,1]
  }

  // ---------- normalized nearest-trial search (deviations only; G is NOT an input) ----------
  function nearestTrials(m, k) {
    var ranked = TRIALS.map(function (t) {
      var d = 0, cnt = 0;
      FEATURES.forEach(function (f) {
        if (f === "B2" && m.B2 === null) return;             // skip B2 if operator omitted it
        var diff = (m[f] - t[f]) / STATS[f].std;             // z-normalized so scales are comparable
        d += diff * diff; cnt++;
      });
      return { trial: t, distance: Math.sqrt(d / cnt) };
    });
    ranked.sort(function (a, b) { return a.distance - b.distance; });
    return ranked.slice(0, k || 3);
  }

  // ---------- confidence ----------
  function confidence(predictedG, nearest, q) {
    // Three signals, per the research synthesis:
    //  (1) in-range: predicted G within dataset span
    //  (2) neighbor agreement: nearest trial close AND itself good/excellent
    //  (3) model agreement: predicted G close to the raw identity clamp(avg)
    var inRange = predictedG >= 0 && predictedG <= 1.05;
    var neighborOk = nearest[0].distance < 0.6 &&
      (nearest[0].trial.quality === "excellent" || nearest[0].trial.quality === "good");
    var gIdentity = Math.max(0, Math.min(1, q.average));
    var modelOk = Math.abs(predictedG - gIdentity) <= 0.05;   // ~2σ residual band
    var good = q.verdict === "excellent" || q.verdict === "good";

    if (inRange && neighborOk && modelOk && good) return "high";
    if (!inRange || q.verdict === "poor" || !modelOk) return "low";
    return "medium";
  }

  // ---------- recommendation toward the excellent regime ----------
  function recommend(predictedG, q) {
    // The "excellent" convergence target is Trial 6 (G=0.4). But the true objective is
    // tight convergence at ANY G — a well-converged G=0.7 (Trial 9) is also good.
    // So: if quality already good/excellent, hold G. Otherwise nudge toward tighter spread.
    if (q.verdict === "excellent" || q.verdict === "good") {
      return {
        action: "hold",
        text: "Dial in G = " + predictedG.toFixed(3) + " mm. Measurements already converge (" +
              q.verdict + "). Re-probe to confirm."
      };
    }
    if (!q.rangeOk) {
      return {
        action: "reconverge",
        text: "Spread is " + q.range.toFixed(3) + " mm (target < " + THRESHOLDS.range +
              "). Dial G = " + predictedG.toFixed(3) + " mm, re-probe all stations, and iterate until the four readings agree."
      };
    }
    return {
      action: "adjust",
      text: "Dial G = " + predictedG.toFixed(3) + " mm and re-probe. Watch the A2/B1 pair — they should match within " +
            THRESHOLDS.rotationMatch + " mm."
    };
  }

  // ---------- main ----------
  function solve(input) {
    var m = parseInput(input);
    var q = quality(m);
    var g = predictG(m);
    var near = nearestTrials(m, 3);
    var conf = confidence(g, near, q);
    var rec = recommend(g, q);

    return {
      input: m,
      predictedG: g,
      quality: q,
      nearest: near[0],
      topMatches: near,
      confidence: conf,
      recommendation: rec,
      model: MODEL,
      thresholds: THRESHOLDS,
      timestamp: new Date().toISOString()
    };
  }

  function getTrials() { return TRIALS.map(function (t) { return Object.assign({}, t); }); }
  function getStats() { return STATS; }

  var API = {
    solve: solve,
    parseInput: parseInput,
    quality: quality,
    predictG: predictG,
    nearestTrials: nearestTrials,
    getTrials: getTrials,
    getStats: getStats,
    MODEL: MODEL,
    THRESHOLDS: THRESHOLDS
  };

  if (typeof module !== "undefined" && module.exports) module.exports = API;
  else global.SmartSolver = API;
})(typeof window !== "undefined" ? window : globalThis);
