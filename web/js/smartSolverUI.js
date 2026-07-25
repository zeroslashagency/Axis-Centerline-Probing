/* smartSolverUI.js — wires the Smart Solver tab to window.SmartSolver. Vanilla DOM. */
(function () {
  "use strict";
  var S = window.SmartSolver;
  if (!S) return;

  function $(s) { return document.querySelector(s); }
  function el(tag, cls, html) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (html != null) e.innerHTML = html;
    return e;
  }
  function qColor(v) {
    return v === "excellent" ? "var(--ok)" :
           v === "good" ? "var(--accent)" :
           v === "fair" ? "var(--warn)" : "var(--bad)";
  }
  function ok(b) { return b ? '<span class="badge ok">✓</span>' : '<span class="badge bad">✗</span>'; }

  // ---- read the four station inputs ----
  function readInputs() {
    function g(id) { var v = $("#" + id).value.trim(); return v === "" ? null : parseFloat(v); }
    var a1 = g("ss-a1"), a2 = g("ss-a2"), b1 = g("ss-b1"), b2 = g("ss-b2");
    if ([a1, a2, b1].some(function (x) { return x === null || isNaN(x); })) {
      throw new Error("A1, A2 and B1 are required (B2 optional).");
    }
    return { A1: a1, A2: a2, B1: b1, B2: (b2 === null || isNaN(b2)) ? null : b2 };
  }

  function render(r) {
    // ---- headline: predicted G ----
    var head = $("#ss-headline");
    head.innerHTML =
      '<div class="ss-g-card">' +
        '<div class="ss-g-label">Dial in this calibration offset G</div>' +
        '<div class="ss-g-value">' + r.predictedG.toFixed(3) + '<span class="ss-g-unit">mm</span></div>' +
        '<div class="ss-g-conf">Confidence: <strong style="color:' +
          (r.confidence === "high" ? "var(--ok)" : r.confidence === "medium" ? "var(--warn)" : "var(--bad)") +
          '">' + r.confidence.toUpperCase() + '</strong></div>' +
      '</div>';

    // ---- verdict + recommendation ----
    var verdict = $("#ss-verdict");
    verdict.innerHTML =
      '<div class="result-row big"><span class="k">Quality verdict</span>' +
        '<span class="v" style="color:' + qColor(r.quality.verdict) + '">' + r.quality.verdict.toUpperCase() + '</span></div>' +
      '<p class="hint" style="margin-top:10px">' + r.recommendation.text + '</p>';

    // ---- metric breakdown ----
    var q = r.quality;
    var mb = $("#ss-metrics");
    var symRow = q.symmetry === null ? "" :
      '<div class="result-row"><span class="k">Symmetry (A/B balance)</span><span class="v">' +
      q.symmetry.toFixed(3) + ' <span class="u">mm</span> ' + ok(q.symmetryOk) + '</span></div>';
    mb.innerHTML =
      '<div class="result-row"><span class="k">Average deviation</span><span class="v">' + q.average.toFixed(3) + '<span class="u">mm</span></span></div>' +
      '<div class="result-row"><span class="k">Spread (max−min)</span><span class="v">' + q.range.toFixed(3) + ' <span class="u">mm</span> ' + ok(q.rangeOk) + '</span></div>' +
      '<div class="result-row"><span class="k">Rotation match |A2−B1|</span><span class="v">' + q.rotation.toFixed(3) + ' <span class="u">mm</span> ' + ok(q.rotationOk) + '</span></div>' +
      symRow +
      '<p class="hint">Passed ' + q.pass + '/' + q.total + ' thresholds · target spread &lt; ' + S.THRESHOLDS.range +
      ' mm, rotation &lt; ' + S.THRESHOLDS.rotationMatch + ' mm.</p>';

    // ---- nearest matches ----
    var nm = $("#ss-matches");
    var rows = r.topMatches.map(function (m, i) {
      var t = m.trial;
      return '<div class="match-item' + (i === 0 ? ' best' : '') + '">' +
        '<span class="match-item-name">Trial #' + t.trial + ' · G=' + t.G.toFixed(1) + ' mm · ' +
          '<span style="color:' + qColor(t.quality) + '">' + t.quality + '</span></span>' +
        '<span class="match-item-score">dist ' + m.distance.toFixed(3) + '</span></div>';
    }).join("");
    nm.innerHTML = '<div class="match-header">Nearest historical trials (normalized distance)</div>' + rows;

    drawChart(r);
  }

  // ---- chart: your reading vs the 12 trials, on the G axis ----
  function drawChart(r) {
    var cv = $("#ss-canvas"); if (!cv) return;
    var ctx = cv.getContext("2d"), W = cv.width, H = cv.height, pad = 46;
    ctx.clearRect(0, 0, W, H);
    var trials = S.getTrials();
    var gMin = 0, gMax = 1.05;
    var yMin = 0, yMax = 1.1;
    function sx(g) { return pad + (g - gMin) / (gMax - gMin) * (W - 2 * pad); }
    function sy(v) { return H - pad - (v - yMin) / (yMax - yMin) * (H - 2 * pad); }

    // axes
    ctx.strokeStyle = "#2a3245"; ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(pad, sy(0)); ctx.lineTo(W - pad, sy(0)); ctx.moveTo(pad, pad); ctx.lineTo(pad, H - pad); ctx.stroke();
    ctx.fillStyle = "#9aa7bd"; ctx.font = "11px ui-monospace, monospace";
    for (var gg = 0; gg <= 1.0; gg += 0.2) { ctx.fillText(gg.toFixed(1), sx(gg) - 6, sy(0) + 16); }
    ctx.fillText("dialed-in G (mm) →", W - 150, H - 8);
    ctx.save(); ctx.translate(14, pad + 90); ctx.rotate(-Math.PI / 2); ctx.fillText("avg deviation (mm)", 0, 0); ctx.restore();

    // model line avg = slope*G + intercept
    ctx.strokeStyle = "rgba(77,163,255,0.35)"; ctx.lineWidth = 1.5; ctx.setLineDash([5, 4]);
    ctx.beginPath();
    ctx.moveTo(sx(0), sy(S.MODEL.INTERCEPT));
    ctx.lineTo(sx(1.0), sy(S.MODEL.SLOPE * 1.0 + S.MODEL.INTERCEPT));
    ctx.stroke(); ctx.setLineDash([]);

    // trial points colored by quality
    trials.forEach(function (t) {
      var avg = (t.A1 + t.A2 + t.B1 + t.B2) / 4;
      ctx.fillStyle = t.quality === "excellent" ? "#3fb950" : t.quality === "good" ? "#4da3ff" : t.quality === "fair" ? "#d29922" : "#f85149";
      ctx.beginPath(); ctx.arc(sx(t.G), sy(avg), 5, 0, 2 * Math.PI); ctx.fill();
    });

    // the user's reading, placed at predicted G
    var uAvg = r.quality.average, uG = r.predictedG;
    ctx.strokeStyle = "#e6ebf5"; ctx.lineWidth = 2;
    var px = sx(uG), py = sy(uAvg);
    ctx.beginPath(); ctx.moveTo(px - 9, py); ctx.lineTo(px + 9, py); ctx.moveTo(px, py - 9); ctx.lineTo(px, py + 9); ctx.stroke();
    ctx.fillStyle = "#e6ebf5"; ctx.fillText("you → G=" + uG.toFixed(3), px + 12, py - 8);
  }

  function run() {
    var box = $("#ss-headline");
    try {
      var m = readInputs();
      render(S.solve(m));
    } catch (e) {
      box.innerHTML = '<div class="result-row"><span class="k">Error</span><span class="v" style="color:var(--bad)">' + e.message + '</span></div>';
      $("#ss-verdict").innerHTML = ""; $("#ss-metrics").innerHTML = ""; $("#ss-matches").innerHTML = "";
      var cv = $("#ss-canvas"); if (cv) cv.getContext("2d").clearRect(0, 0, cv.width, cv.height);
    }
  }

  function setInputs(a1, a2, b1, b2) {
    $("#ss-a1").value = a1; $("#ss-a2").value = a2; $("#ss-b1").value = b1; $("#ss-b2").value = b2 == null ? "" : b2;
  }

  // wire up
  ["ss-a1", "ss-a2", "ss-b1", "ss-b2"].forEach(function (id) {
    var e = $("#" + id); if (e) e.addEventListener("input", run);
  });
  var solveBtn = $("#ss-solve"); if (solveBtn) solveBtn.addEventListener("click", run);
  var sample = $("#ss-sample"); if (sample) sample.addEventListener("click", function () { setInputs(0.40, 0.38, 0.40, 0.38); run(); });

  // ---- self-test ----
  var selfBtn = $("#ss-selftest");
  if (selfBtn && window.SmartSelfTest) {
    selfBtn.addEventListener("click", function () {
      var res = window.SmartSelfTest.run();
      var s = res.summary;
      var head =
        '<div class="result-row big"><span class="k">Result</span><span class="v" style="color:' +
        (s.allPass ? "var(--ok)" : "var(--bad)") + '">' + (s.allPass ? "ALL PASS ✓" : "FAILURES") + '</span></div>' +
        '<div class="result-row"><span class="k">G recovery (≤0.045mm)</span><span class="v">' + s.gRecovery + '/12 ' + ok(s.gRecovery === 12) + '</span></div>' +
        '<div class="result-row"><span class="k">Exact quality label</span><span class="v">' + s.labelMatch + '/12 ' + ok(s.labelMatch === 12) + '</span></div>' +
        '<div class="result-row"><span class="k">Nearest self-identity</span><span class="v">' + s.selfNearest + '/12 ' + ok(s.selfNearest === 12) + '</span></div>' +
        '<div class="result-row"><span class="k">G monotonic in avg</span><span class="v">' + (s.monotonic ? "yes" : "no") + ' ' + ok(s.monotonic) + '</span></div>' +
        '<p class="hint">Max G recovery error: ' + s.maxError.toFixed(3) + ' mm.</p>';

      var tbl = '<table class="ss-table" style="margin-top:10px"><thead><tr>' +
        '<th>Trial</th><th style="text-align:right">true G</th><th style="text-align:right">pred G</th><th style="text-align:right">ΔG</th>' +
        '<th>true quality</th><th>pred quality</th><th style="text-align:right">near</th><th>pass</th></tr></thead><tbody>';
      res.rows.forEach(function (r) {
        tbl += '<tr>' +
          '<td>#' + r.trial + '</td>' +
          '<td style="text-align:right">' + r.trueG.toFixed(2) + '</td>' +
          '<td style="text-align:right">' + r.predG.toFixed(3) + '</td>' +
          '<td style="text-align:right">' + r.dG.toFixed(3) + '</td>' +
          '<td style="color:' + qColor(r.trueQuality) + '">' + r.trueQuality + '</td>' +
          '<td style="color:' + qColor(r.predQuality) + '">' + r.predQuality + '</td>' +
          '<td style="text-align:right">#' + r.nearest + '</td>' +
          '<td>' + (r.pass ? '<span class="badge ok">✓</span>' : '<span class="badge bad">✗</span>') + '</td>' +
          '</tr>';
      });
      tbl += '</tbody></table>';
      $("#ss-selftest-result").innerHTML = head + tbl;
    });
  }

  // load the trial table
  (function fillTrialTable() {
    var tb = $("#ss-trial-body"); if (!tb) return;
    S.getTrials().forEach(function (t) {
      var tr = el("tr");
      tr.style.cursor = "pointer";
      tr.innerHTML =
        '<td>#' + t.trial + '</td><td style="text-align:right">' + t.G.toFixed(1) + '</td>' +
        '<td style="text-align:right">' + t.A1.toFixed(2) + '</td><td style="text-align:right">' + t.A2.toFixed(2) + '</td>' +
        '<td style="text-align:right">' + t.B1.toFixed(2) + '</td><td style="text-align:right">' + t.B2.toFixed(2) + '</td>' +
        '<td style="color:' + qColor(t.quality) + '">' + t.quality + '</td>';
      tr.addEventListener("click", function () { setInputs(t.A1, t.A2, t.B1, t.B2); run(); });
      tb.appendChild(tr);
    });
  })();

  // initial run with sample
  setInputs(0.40, 0.38, 0.40, 0.38);
  run();
})();
