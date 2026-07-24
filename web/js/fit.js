/*
 * fit.js — browser/node port of fit.py
 *
 * Least-squares best-fit of a circle (2D) and sphere (3D), pure JS.
 * The vendor-endorsed way to find a rotary-axis center: probe the sphere
 * center at many angles, fit a circle, the fitted center is the pivot.
 */
(function (global) {
  "use strict";

  // Solve A x = b by Gaussian elimination with partial pivoting.
  function solve(A, b) {
    var n = A.length;
    var M = A.map(function (row, i) { return row.slice().concat([b[i]]); });
    for (var col = 0; col < n; col++) {
      var piv = col;
      for (var r = col + 1; r < n; r++) {
        if (Math.abs(M[r][col]) > Math.abs(M[piv][col])) piv = r;
      }
      if (Math.abs(M[piv][col]) < 1e-15) throw new Error("singular system: collinear/coplanar points");
      var tmp = M[col]; M[col] = M[piv]; M[piv] = tmp;
      for (var rr = 0; rr < n; rr++) {
        if (rr === col) continue;
        var f = M[rr][col] / M[col][col];
        for (var c = col; c <= n; c++) M[rr][c] -= f * M[col][c];
      }
    }
    var x = new Array(n);
    for (var i = 0; i < n; i++) x[i] = M[i][n] / M[i][i];
    return x;
  }

  // Algebraic (Kasa) least-squares circle fit in centered coordinates.
  // points: [[u,v], ...]  ->  {u, v, r, rms}
  function fitCircle(points) {
    var pts = points.map(function (p) { return [+p[0], +p[1]]; });
    var n = pts.length;
    if (n < 3) throw new Error("need at least 3 points to fit a circle");

    var ubar = 0, vbar = 0, i, u, v;
    for (i = 0; i < n; i++) { ubar += pts[i][0]; vbar += pts[i][1]; }
    ubar /= n; vbar /= n;

    var Suu = 0, Suv = 0, Svv = 0, Suuu = 0, Svvv = 0, Suvv = 0, Svuu = 0;
    for (i = 0; i < n; i++) {
      u = pts[i][0] - ubar; v = pts[i][1] - vbar;
      Suu += u * u; Svv += v * v; Suv += u * v;
      Suuu += u * u * u; Svvv += v * v * v;
      Suvv += u * v * v; Svuu += v * u * u;
    }
    var uc_vc = solve([[Suu, Suv], [Suv, Svv]], [0.5 * (Suuu + Suvv), 0.5 * (Svvv + Svuu)]);
    var uc = uc_vc[0], vc = uc_vc[1];
    var a = uc + ubar, b = vc + vbar;
    var r = Math.sqrt(Math.max(uc * uc + vc * vc + (Suu + Svv) / n, 0.0));

    var ss = 0;
    for (i = 0; i < n; i++) {
      var d = Math.hypot(pts[i][0] - a, pts[i][1] - b) - r;
      ss += d * d;
    }
    return { u: a, v: b, r: r, rms: Math.sqrt(ss / n) };
  }

  // Algebraic least-squares sphere fit. points: [[x,y,z],...] -> {x,y,z,r,rms}
  function fitSphere(points) {
    var pts = points.map(function (p) { return [+p[0], +p[1], +p[2]]; });
    var n = pts.length;
    if (n < 4) throw new Error("need at least 4 points to fit a sphere");

    var GtG = [[0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]];
    var Gtf = [0, 0, 0, 0];
    for (var k = 0; k < n; k++) {
      var x = pts[k][0], y = pts[k][1], z = pts[k][2];
      var g = [x, y, z, 1.0];
      var f = x * x + y * y + z * z;
      for (var i = 0; i < 4; i++) {
        Gtf[i] += g[i] * f;
        for (var j = 0; j < 4; j++) GtG[i][j] += g[i] * g[j];
      }
    }
    var p = solve(GtG, Gtf); // [2a, 2b, 2c, d]
    var a = p[0] / 2, b = p[1] / 2, c = p[2] / 2, d = p[3];
    var r = Math.sqrt(Math.max(d + a * a + b * b + c * c, 0.0));

    var ss = 0;
    for (var m = 0; m < n; m++) {
      var dist = Math.sqrt(
        Math.pow(pts[m][0] - a, 2) + Math.pow(pts[m][1] - b, 2) + Math.pow(pts[m][2] - c, 2)
      ) - r;
      ss += dist * dist;
    }
    return { x: a, y: b, z: c, r: r, rms: Math.sqrt(ss / n) };
  }

  // Fit a rotary-axis center from sphere-center positions at several angles.
  // samples: [[x,y,z],...]; plane 'XZ' (B/tilt) or 'XY' (C/rotary).
  // returns {c1, c2, rms} in that plane's two axes.
  function rotaryCenterFromAngles(samples, plane) {
    var proj;
    if (plane === "XZ") proj = samples.map(function (s) { return [s[0], s[2]]; });
    else if (plane === "XY") proj = samples.map(function (s) { return [s[0], s[1]]; });
    else throw new Error("plane must be 'XZ' (B axis) or 'XY' (C axis)");
    var f = fitCircle(proj);
    return { c1: f.u, c2: f.v, r: f.r, rms: f.rms };
  }

  var API = { solve: solve, fitCircle: fitCircle, fitSphere: fitSphere, rotaryCenterFromAngles: rotaryCenterFromAngles };
  if (typeof module !== "undefined" && module.exports) module.exports = API;
  else global.Fit = API;
})(typeof window !== "undefined" ? window : globalThis);
