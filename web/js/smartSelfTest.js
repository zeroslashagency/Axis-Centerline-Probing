/*
 * smartSelfTest.js — self-validation harness for the Smart Solver.
 *
 * Feeds each of the 12 historical trials back through SmartSolver.solve() with G withheld
 * and asserts the four correctness properties from the research spec:
 *   A. G recovery   — |G_pred - trial.G| <= 0.045 mm
 *   B. Label match  — predicted verdict === trial.quality (exact, all 12)
 *   C. Self-nearest — the trial's own readings rank it #1 at distance ~0
 *   D. Monotonic    — G_pred non-decreasing in avg across T3..T12
 *
 * Dual export: window.SmartSelfTest.run() in a browser, module.exports.run() in node.
 */
(function (global) {
  "use strict";
  var S = (typeof window !== "undefined") ? window.SmartSolver : require("./smartSolver.js");

  function run() {
    var trials = S.getTrials();
    var rows = [];
    var A = 0, B = 0, C = 0, maxErr = 0, prevG = -Infinity, dOk = true;

    trials.forEach(function (t) {
      var r = S.solve({ A1: t.A1, A2: t.A2, B1: t.B1, B2: t.B2 });
      var dG = Math.abs(r.predictedG - t.G);
      if (dG > maxErr) maxErr = dG;
      var aPass = dG <= 0.045;
      var bPass = r.quality.verdict === t.quality;
      var cPass = r.nearest.trial.trial === t.trial && r.nearest.distance <= 1e-6;
      if (aPass) A++;
      if (bPass) B++;
      if (cPass) C++;
      if (t.trial >= 3) { if (r.predictedG < prevG - 1e-9) dOk = false; prevG = r.predictedG; }
      rows.push({
        trial: t.trial, trueG: t.G, predG: r.predictedG, dG: dG,
        trueQuality: t.quality, predQuality: r.quality.verdict,
        nearest: r.nearest.trial.trial, nearestDist: r.nearest.distance,
        aPass: aPass, bPass: bPass, cPass: cPass,
        pass: aPass && bPass && cPass
      });
    });

    var summary = {
      total: 12,
      gRecovery: A, labelMatch: B, selfNearest: C, monotonic: dOk,
      maxError: maxErr,
      allPass: A === 12 && B === 12 && C === 12 && dOk
    };
    return { rows: rows, summary: summary };
  }

  var API = { run: run };
  if (typeof module !== "undefined" && module.exports) module.exports = API;
  else global.SmartSelfTest = API;
})(typeof window !== "undefined" ? window : globalThis);
