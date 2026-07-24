/* app.js — UI wiring for the rotary centerline solver. Vanilla DOM, no deps. */
(function () {
  "use strict";
  var VMXFieldCalc = window.Centerline.VMXFieldCalc;
  var BCCenterlineCalc = window.Centerline.BCCenterlineCalc;
  var Fit = window.Fit;
  var Inverse = window.Inverse;

  var $ = function (sel, root) { return (root || document).querySelector(sel); };
  var $$ = function (sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); };

  // Human-readable labels + units for input keys.
  var LABELS = {
    master_ref_tool_len: "Master ref tool length", ref_tool_radius: "Ref tool radius (unused)",
    compression_gauge: "Compression gauge", master_ref_tool_z_calc: "Master ref tool Z calc",
    ind_zcal_to_gauge: "Indicator Z-cal to gauge", gauge_block_under_ind: "Gauge block under indicator",
    sphere_radius: "Sphere radius", z_at_bneg90_to_gauge: "Z @ B-90 to gauge",
    gauge_block_h_neg: "Gauge block height (-90)", z_at_bpos90_to_gauge: "Z @ B+90 to gauge",
    gauge_block_h_pos: "Gauge block height (+90)", x_at_bneg90_to_sphere: "X @ B-90 to sphere",
    x_at_bpos90_to_sphere: "X @ B+90 to sphere",
    tool_setter_height: "Tool setter height", ref_tool_machine_z: "Ref tool machine Z",
    ind_abs_tool_len: "Indicator abs tool length", ind_machine_z_top: "Indicator machine Z at top",
    b0c0_x: "B0/C0 sphere X", b0c0_y: "B0/C0 sphere Y", b0c0_z: "B0/C0 sphere Z",
    ind_tool_len: "Indicator tool length", bneg90_x: "B-90 sphere X", bneg90_y: "B-90 sphere Y",
    bneg90_z: "B-90 sphere Z", c180_x: "C180 sphere X", c180_y: "C180 sphere Y", c180_z: "C180 sphere Z"
  };
  var OUTPUT_LABELS = {
    B_centerline_X: "B centerline X", B_centerline_Z: "B centerline Z",
    C_centerline_X: "C centerline X", C_centerline_Y: "C centerline Y",
    PartKinematics_Z: "Part Kinematics Z", SphereCentre_Z: "Sphere centre Z",
    HeightOnSphere_100: "Height on sphere (#100)"
  };
  var PRIMARY_OUTPUTS = {
    B_centerline_X: 1, B_centerline_Z: 1, C_centerline_X: 1, C_centerline_Y: 1
  };

  function fmt(v, n) { return (typeof v === "number" && isFinite(v)) ? v.toFixed(n == null ? 5 : n) : "—"; }

  // ---------- tabs ----------
  $$(".tab").forEach(function (t) {
    t.addEventListener("click", function () {
      $$(".tab").forEach(function (x) { x.classList.remove("active"); });
      $$(".panel").forEach(function (x) { x.classList.remove("active"); });
      t.classList.add("active");
      $("#" + t.dataset.tab).classList.add("active");
    });
  });

  // ---------- forward ----------
  var fwdState = { model: "vmx", calc: new VMXFieldCalc() };

  function currentModelClass() { return fwdState.model === "vmx" ? VMXFieldCalc : BCCenterlineCalc; }

  function renderForwardInputs() {
    var Cls = currentModelClass();
    var keys = Cls.INPUT_KEYS;
    var box = $("#fwd-inputs");
    box.innerHTML = "<h3>Measured inputs (mm)</h3>";
    keys.forEach(function (k) {
      var lab = document.createElement("label");
      var span = document.createElement("span");
      span.textContent = LABELS[k] || k;
      var inp = document.createElement("input");
      inp.type = "number"; inp.step = "0.0001"; inp.value = fwdState.calc[k];
      inp.dataset.key = k;
      inp.addEventListener("input", function () {
        var v = parseFloat(inp.value);
        if (!isNaN(v)) { fwdState.calc[k] = v; renderForwardOutputs(); }
      });
      lab.appendChild(span); lab.appendChild(inp);
      box.appendChild(lab);
    });
  }

  function renderForwardOutputs() {
    var res = fwdState.calc.results();
    var box = $("#fwd-outputs");
    box.innerHTML = "";
    Object.keys(res).forEach(function (k) {
      if (!(k in OUTPUT_LABELS)) return;
      var big = k in PRIMARY_OUTPUTS;
      var row = document.createElement("div");
      row.className = "result-row" + (big ? " big" : "");
      row.innerHTML = '<span class="k">' + (OUTPUT_LABELS[k] || k) + '</span>' +
        '<span class="v">' + fmt(res[k]) + '<span class="u">mm</span></span>';
      box.appendChild(row);
    });
  }

  function resetForward() {
    var Cls = currentModelClass();
    fwdState.calc = new Cls();
    renderForwardInputs();
    renderForwardOutputs();
  }

  $$('input[name="fwdmodel"]').forEach(function (r) {
    r.addEventListener("change", function () { fwdState.model = r.value; resetForward(); });
  });
  $("#fwd-reset").addEventListener("click", resetForward);

  // ---------- fit ----------
  var SAMPLE_XZ = (function () {
    var cx = 50.0165, cz = 241.30492, R = 30, out = [];
    for (var d = -90; d <= 90; d += 15) {
      var t = d * Math.PI / 180;
      out.push([cx + R * Math.cos(t), 0, cz + R * Math.sin(t)]);
    }
    return out;
  })();

  function parsePoints(text) {
    return text.split(/\n/).map(function (ln) { return ln.trim(); }).filter(Boolean).map(function (ln) {
      var parts = ln.split(/[,\s]+/).map(parseFloat);
      if (parts.length < 3 || parts.some(isNaN)) throw new Error("bad line: " + ln);
      return [parts[0], parts[1], parts[2]];
    });
  }

  function runFit() {
    var plane = $$('input[name="fitplane"]:checked')[0].value;
    var box = $("#fit-result");
    var pts;
    try { pts = parsePoints($("#fit-points").value); }
    catch (e) { box.innerHTML = '<div class="result-row"><span class="k">Error</span><span class="v">' + e.message + '</span></div>'; return; }
    if (pts.length < 3) { box.innerHTML = '<div class="result-row"><span class="k">Error</span><span class="v">need &ge;3 points</span></div>'; return; }
    var res;
    try { res = Fit.rotaryCenterFromAngles(pts, plane); }
    catch (e) { box.innerHTML = '<div class="result-row"><span class="k">Error</span><span class="v">' + e.message + '</span></div>'; return; }
    var a1 = plane === "XZ" ? "X" : "X", a2 = plane === "XZ" ? "Z" : "Y";
    box.innerHTML =
      '<div class="result-row big"><span class="k">Center ' + a1 + '</span><span class="v">' + fmt(res.c1) + '<span class="u">mm</span></span></div>' +
      '<div class="result-row big"><span class="k">Center ' + a2 + '</span><span class="v">' + fmt(res.c2) + '<span class="u">mm</span></span></div>' +
      '<div class="result-row"><span class="k">Fit radius</span><span class="v">' + fmt(res.r) + '<span class="u">mm</span></span></div>' +
      '<div class="result-row"><span class="k">RMS residual</span><span class="v">' + res.rms.toExponential(3) + '<span class="u">mm</span></span></div>';
    drawFit(pts, res, plane);
  }

  function drawFit(pts, res, plane) {
    var cv = $("#fit-canvas"), ctx = cv.getContext("2d");
    var W = cv.width, H = cv.height, pad = 40;
    ctx.clearRect(0, 0, W, H);
    var proj = pts.map(function (p) { return plane === "XZ" ? [p[0], p[2]] : [p[0], p[1]]; });
    var xs = proj.map(function (p) { return p[0]; }).concat([res.c1, res.c1 + res.r, res.c1 - res.r]);
    var ys = proj.map(function (p) { return p[1]; }).concat([res.c2, res.c2 + res.r, res.c2 - res.r]);
    var minX = Math.min.apply(null, xs), maxX = Math.max.apply(null, xs);
    var minY = Math.min.apply(null, ys), maxY = Math.max.apply(null, ys);
    var spanX = (maxX - minX) || 1, spanY = (maxY - minY) || 1, span = Math.max(spanX, spanY);
    function sx(x) { return pad + (x - (minX + maxX) / 2 + span / 2) / span * (W - 2 * pad); }
    function sy(y) { return H - (pad + (y - (minY + maxY) / 2 + span / 2) / span * (H - 2 * pad)); }
    // fitted circle
    ctx.strokeStyle = "#5b6b7a";
    ctx.lineWidth = 1.5; ctx.beginPath();
    for (var a = 0; a <= 360; a += 3) {
      var t = a * Math.PI / 180, px = sx(res.c1 + res.r * Math.cos(t)), py = sy(res.c2 + res.r * Math.sin(t));
      if (a === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
    }
    ctx.stroke();
    // probed points
    ctx.fillStyle = "#4da3ff";
    proj.forEach(function (p) { ctx.beginPath(); ctx.arc(sx(p[0]), sy(p[1]), 4, 0, 2 * Math.PI); ctx.fill(); });
    // center cross
    ctx.strokeStyle = "#f85149"; ctx.lineWidth = 2;
    var cxp = sx(res.c1), cyp = sy(res.c2);
    ctx.beginPath(); ctx.moveTo(cxp - 9, cyp); ctx.lineTo(cxp + 9, cyp);
    ctx.moveTo(cxp, cyp - 9); ctx.lineTo(cxp, cyp + 9); ctx.stroke();
  }

  $("#fit-run").addEventListener("click", runFit);
  $("#fit-sample").addEventListener("click", function () {
    $$('input[name="fitplane"]').forEach(function (r) { r.checked = r.value === "XZ"; });
    $("#fit-points").value = SAMPLE_XZ.map(function (p) {
      return p[0].toFixed(4) + ", " + p[1].toFixed(4) + ", " + p[2].toFixed(4);
    }).join("\n");
    runFit();
  });

  // ---------- sensitivity ----------
  function renderGains() {
    var g = VMXFieldCalc.gains();
    var box = $("#sens-gains");
    box.innerHTML = "";
    Object.keys(g).forEach(function (out) {
      var head = document.createElement("div");
      head.className = "gain-head"; head.textContent = OUTPUT_LABELS[out] || out;
      box.appendChild(head);
      Object.keys(g[out]).forEach(function (k) {
        var row = document.createElement("div");
        row.className = "gain-row";
        var gv = g[out][k];
        row.innerHTML = '<span class="gk">' + (LABELS[k] || k) + '</span><span class="gv">' + (gv > 0 ? "+" : "") + gv.toFixed(1) + '</span>';
        box.appendChild(row);
      });
    });
  }

  function initSensSolver() {
    var g = VMXFieldCalc.gains();
    var outSel = $("#sens-output"), inSel = $("#sens-input");
    outSel.innerHTML = "";
    Object.keys(g).forEach(function (o) {
      var opt = document.createElement("option"); opt.value = o; opt.textContent = OUTPUT_LABELS[o] || o;
      outSel.appendChild(opt);
    });
    function fillInputs() {
      var o = outSel.value; inSel.innerHTML = "";
      Object.keys(g[o]).forEach(function (k) {
        var opt = document.createElement("option"); opt.value = k; opt.textContent = LABELS[k] || k;
        inSel.appendChild(opt);
      });
      var ref = new VMXFieldCalc();
      $("#sens-target").value = ref.results()[o].toFixed(4);
    }
    outSel.addEventListener("change", fillInputs);
    fillInputs();
  }

  $("#sens-solve").addEventListener("click", function () {
    var out = $("#sens-output").value, key = $("#sens-input").value;
    var target = parseFloat($("#sens-target").value);
    var ref = new VMXFieldCalc();
    var g = VMXFieldCalc.gains()[out][key];
    var cur = ref.results()[out];
    var err = cur - target;                 // how far above target
    var move = -err / g;                    // gain * move = -err
    var pert = {}; pert[key] = ref[key] + move;
    var landed = new VMXFieldCalc(pert).results()[out];
    var box = $("#sens-result");
    box.innerHTML =
      '<div class="result-row"><span class="k">Current</span><span class="v">' + fmt(cur) + '<span class="u">mm</span></span></div>' +
      '<div class="result-row"><span class="k">Gain</span><span class="v">' + (g > 0 ? "+" : "") + g.toFixed(1) + '</span></div>' +
      '<div class="result-row big"><span class="k">Move ' + (LABELS[key] || key) + '</span><span class="v">' + (move * 1000 > 0 ? "+" : "") + (move * 1000).toFixed(3) + '<span class="u">&micro;m</span></span></div>' +
      '<div class="result-row"><span class="k">Lands at</span><span class="v">' + fmt(landed) + '<span class="u">mm</span></span></div>';
  });

  // ---------- inverse ----------
  $("#inv-solve").addEventListener("click", function () {
    var dX = parseFloat($("#inv-dx").value) || 0;
    var dZ = parseFloat($("#inv-dz").value) || 0;
    var ref = new VMXFieldCalc();
    var res = Inverse.solve(ref, { B_centerline_X: dX, B_centerline_Z: dZ });
    var box = $("#inv-result");
    var html = "<h3>Minimum-norm solution</h3><div class='result-grid'>";
    Object.keys(res.minimumNorm).forEach(function (k) {
      html += '<div class="result-row"><span class="k">' + (LABELS[k] || k) + '</span><span class="v">' + (res.minimumNorm[k] * 1000 > 0 ? "+" : "") + (res.minimumNorm[k] * 1000).toFixed(3) + '<span class="u">&micro;m</span></span></div>';
    });
    var mnBadge = res.minimumNormCheck.ok ? '<span class="badge ok">forward OK</span>' : '<span class="badge bad">forward FAIL</span>';
    html += '</div><p class="hint">Forward check: reproduces observed outputs to ' + res.minimumNormCheck.maxErrorMm.toExponential(2) + ' mm ' + mnBadge + '</p>';

    html += "<h3>Single-fault-per-axis scenarios</h3>";
    if (res.singleFault.length === 0) {
      html += '<p class="hint">No change entered.</p>';
    }
    res.singleFault.forEach(function (s, i) {
      var desc = s.faults.map(function (f) {
        return (LABELS[f.input] || f.input) + " <span class='tag'>" + (f.delta * 1000 > 0 ? "+" : "") + (f.delta * 1000).toFixed(3) + " &micro;m</span>";
      }).join(" &nbsp;+&nbsp; ");
      var badge = s.check.ok ? '<span class="badge ok">reproduces outputs</span>' : '<span class="badge bad">FAIL</span>';
      html += '<div class="scenario">' + (i + 1) + ". " + desc + badge + '</div>';
    });
    box.innerHTML = html;
  });

  // ---------- init ----------
  renderForwardInputs();
  renderForwardOutputs();
  renderGains();
  initSensSolver();
})();
