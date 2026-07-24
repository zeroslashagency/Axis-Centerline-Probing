/*
 * inverse.js — browser/node port of inverse_solver.py
 *
 * The INVERSE problem: given observed centerline output deltas (measured minus
 * reference), reconstruct the input measurement deltas that explain them.
 *
 * HONEST MATH: with 2 outputs (B_centerline_X, B_centerline_Z) and 4 field
 * inputs, the system is UNDERDETERMINED — infinitely many input sets produce
 * the same outputs. We therefore return:
 *   - minimumNorm: the smallest-total-change solution (Moore-Penrose)
 *   - singleFault: the candidate set that blames one input at a time
 * plus a forward check that confirms each solution reproduces the target
 * OUTPUTS exactly (that is the only thing an underdetermined solve guarantees).
 *
 * The model decouples: B_centerline_X sees only Z-measurements, B_centerline_Z
 * sees only X-measurements. So it splits into two independent 1x2 subsystems.
 */
(function (global) {
  "use strict";

  var Centerline = (typeof module !== "undefined" && module.exports)
    ? require("./centerline.js") : global.Centerline;
  var VMXFieldCalc = Centerline.VMXFieldCalc;

  // Moore-Penrose pseudo-inverse of a 1x2 row [g1,g2] -> minimum-norm solution
  // to g.x = b.  x = [g1,g2] * b / (g1^2+g2^2)
  function pinv1x2(g1, g2, b) {
    var nsq = g1 * g1 + g2 * g2;
    if (nsq < 1e-15) throw new Error("zero row in gain matrix");
    return [g1 / nsq * b, g2 / nsq * b];
  }

  // Minimum-norm solution for the 4 field inputs from the two output deltas.
  function solveMinimumNorm(outputDeltas) {
    var dX = outputDeltas.B_centerline_X || 0.0;
    var dZ = outputDeltas.B_centerline_Z || 0.0;
    // Subsystem 1: dX = +0.5*dz_neg - 0.5*dz_pos
    var s1 = pinv1x2(0.5, -0.5, dX);
    // Subsystem 2: dZ = -0.5*dx_neg + 0.5*dx_pos
    var s2 = pinv1x2(-0.5, 0.5, dZ);
    return {
      z_at_bneg90_to_gauge: s1[0],
      z_at_bpos90_to_gauge: s1[1],
      x_at_bneg90_to_sphere: s2[0],
      x_at_bpos90_to_sphere: s2[1]
    };
  }

  // Enumerate single-fault-per-axis scenarios. The model decouples: ΔX is
  // explained by exactly one z-measurement, ΔZ by exactly one x-measurement.
  // A COMPLETE scenario that reproduces BOTH outputs therefore pairs one
  // z-candidate with one x-candidate. With 2 z-choices x 2 x-choices there are
  // up to 4 complete single-fault-per-axis scenarios, each of which reproduces
  // the observed outputs exactly.
  function solveSingleFault(outputDeltas) {
    var dX = outputDeltas.B_centerline_X || 0.0;
    var dZ = outputDeltas.B_centerline_Z || 0.0;

    // z-candidates that each explain ΔX alone (empty if ΔX == 0)
    var zCands = dX === 0 ? [null] : [
      { input: "z_at_bneg90_to_gauge", delta: dX / 0.5 },   // dz_pos = 0
      { input: "z_at_bpos90_to_gauge", delta: dX / -0.5 }   // dz_neg = 0
    ];
    // x-candidates that each explain ΔZ alone (empty if ΔZ == 0)
    var xCands = dZ === 0 ? [null] : [
      { input: "x_at_bneg90_to_sphere", delta: dZ / -0.5 }, // dx_pos = 0
      { input: "x_at_bpos90_to_sphere", delta: dZ / 0.5 }   // dx_neg = 0
    ];

    var out = [];
    zCands.forEach(function (zc) {
      xCands.forEach(function (xc) {
        var deltas = {}, faults = [];
        if (zc) { deltas[zc.input] = zc.delta; faults.push(zc); }
        if (xc) { deltas[xc.input] = xc.delta; faults.push(xc); }
        out.push({ faults: faults, deltas: deltas });
      });
    });
    return out;
  }

  // Apply input deltas to a reference calc and return a new calc.
  function reconstruct(reference, inputDeltas) {
    var over = {};
    VMXFieldCalc.INPUT_KEYS.forEach(function (k) {
      over[k] = reference[k] + (inputDeltas[k] || 0.0);
    });
    return new VMXFieldCalc(over);
  }

  // Forward check: do reconstructed inputs reproduce the TARGET OUTPUTS?
  // (This is the only guarantee for an underdetermined solve — not that the
  // recovered inputs equal the true inputs.)
  function forwardCheck(reference, inputDeltas, targetOutputDeltas) {
    var recon = reconstruct(reference, inputDeltas);
    var refOut = reference.results();
    var reconOut = recon.results();
    var maxErr = 0.0, errs = {};
    ["B_centerline_X", "B_centerline_Z"].forEach(function (key) {
      var achieved = reconOut[key] - refOut[key];
      var target = targetOutputDeltas[key] || 0.0;
      var e = Math.abs(achieved - target);
      errs[key] = e;
      if (e > maxErr) maxErr = e;
    });
    return { maxErrorMm: maxErr, errorsMm: errs, ok: maxErr <= 1e-9 };
  }

  // Full solve bundle for the UI.
  function solve(referenceCalc, outputDeltas) {
    var ref = referenceCalc || new VMXFieldCalc();
    var mn = solveMinimumNorm(outputDeltas);
    return {
      minimumNorm: mn,
      minimumNormCheck: forwardCheck(ref, mn, outputDeltas),
      singleFault: solveSingleFault(outputDeltas).map(function (scen) {
        return {
          faults: scen.faults,   // [{input, delta}, ...]
          deltas: scen.deltas,
          check: forwardCheck(ref, scen.deltas, outputDeltas)
        };
      })
    };
  }

  var API = {
    solveMinimumNorm: solveMinimumNorm,
    solveSingleFault: solveSingleFault,
    reconstruct: reconstruct,
    forwardCheck: forwardCheck,
    solve: solve
  };
  if (typeof module !== "undefined" && module.exports) module.exports = API;
  else global.Inverse = API;
})(typeof window !== "undefined" ? window : globalThis);
