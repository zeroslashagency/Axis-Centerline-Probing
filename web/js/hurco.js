/* hurco.js — Hurco Calibrator logic */
(function () {
  "use strict";

  // Mock calibration database for nearest-match finder
  var CALIBRATION_DB = [
    { name: "Trial A", g: 0.15, variance: 0.0032, rotation: 0.95, symmetry: 0.88 },
    { name: "Trial B", g: -0.22, variance: 0.0048, rotation: 0.91, symmetry: 0.85 },
    { name: "Trial C", g: 0.08, variance: 0.0025, rotation: 0.97, symmetry: 0.92 },
    { name: "Trial D", g: 0.35, variance: 0.0061, rotation: 0.89, symmetry: 0.81 },
    { name: "Trial E", g: -0.10, variance: 0.0038, rotation: 0.93, symmetry: 0.87 },
    { name: "Trial F", g: 0.42, variance: 0.0055, rotation: 0.90, symmetry: 0.84 },
    { name: "Trial G", g: -0.05, variance: 0.0029, rotation: 0.96, symmetry: 0.90 }
  ];

  var state = {
    a1: { x: 0, y: 0, z: 0 },
    a2: { x: 0, y: 0, z: 0 },
    b1: { x: 0, y: 0, z: 0 },
    b2: { x: 0, y: 0, z: 0 },
    g: 0
  };

  function $(sel) { return document.querySelector(sel); }
  function $$(sel) { return Array.from(document.querySelectorAll(sel)); }

  // Compute quality metrics from current measurements
  function computeQuality() {
    var pts = [state.a1, state.a2, state.b1, state.b2];
    
    // Check if all points have non-zero values
    var hasData = pts.some(function(p) { 
      return p.x !== 0 || p.y !== 0 || p.z !== 0; 
    });
    
    if (!hasData) {
      return {
        score: 0,
        variance: 0,
        rotation: 0,
        symmetry: 0,
        stability: 0,
        valid: false
      };
    }

    // Variance: compute std dev of all coordinates
    var allCoords = [];
    pts.forEach(function(p) {
      allCoords.push(p.x, p.y, p.z);
    });
    var mean = allCoords.reduce(function(s, v) { return s + v; }, 0) / allCoords.length;
    var variance = Math.sqrt(
      allCoords.reduce(function(s, v) { return s + (v - mean) * (v - mean); }, 0) / allCoords.length
    );

    // Rotation match: compare distances between pairs
    var d_a1a2 = distance3d(state.a1, state.a2);
    var d_b1b2 = distance3d(state.b1, state.b2);
    var d_avg = (d_a1a2 + d_b1b2) / 2;
    var rotation = d_avg > 0.001 ? 1 - Math.abs(d_a1a2 - d_b1b2) / d_avg : 0;
    rotation = Math.max(0, Math.min(1, rotation));

    // Symmetry: compare A-axis vs B-axis deviation from mean
    var mean_a = { 
      x: (state.a1.x + state.a2.x) / 2,
      y: (state.a1.y + state.a2.y) / 2,
      z: (state.a1.z + state.a2.z) / 2
    };
    var mean_b = {
      x: (state.b1.x + state.b2.x) / 2,
      y: (state.b1.y + state.b2.y) / 2,
      z: (state.b1.z + state.b2.z) / 2
    };
    var dev_a = distance3d(mean_a, { x: mean, y: mean, z: mean });
    var dev_b = distance3d(mean_b, { x: mean, y: mean, z: mean });
    var symmetry = (dev_a + dev_b) > 0.001 ? 1 - Math.abs(dev_a - dev_b) / (dev_a + dev_b) : 1;
    symmetry = Math.max(0, Math.min(1, symmetry));

    // Stability: inverse of G-offset magnitude (normalized)
    var stability = Math.max(0, 1 - Math.abs(state.g) / 5);

    // Overall score (weighted average)
    var score = (
      (variance < 0.005 ? 0.3 : 0.3 * (0.01 / (variance + 0.005))) +
      rotation * 0.3 +
      symmetry * 0.2 +
      stability * 0.2
    );
    score = Math.max(0, Math.min(1, score));

    return {
      score: score,
      variance: variance,
      rotation: rotation,
      symmetry: symmetry,
      stability: stability,
      valid: true
    };
  }

  function distance3d(p1, p2) {
    var dx = p1.x - p2.x;
    var dy = p1.y - p2.y;
    var dz = p1.z - p2.z;
    return Math.sqrt(dx * dx + dy * dy + dz * dz);
  }

  // Compute centerline from measurements
  function computeCenterline() {
    // Simple difference method: centerline = (pos1 - pos2) / 2
    var cx = (state.a1.x - state.a2.x) / 2 + state.g;
    var cy = (state.b1.y - state.b2.y) / 2 + state.g;
    var cz = (state.a1.z + state.a2.z + state.b1.z + state.b2.z) / 4;
    
    return { x: cx, y: cy, z: cz };
  }

  // Find nearest match in calibration database
  function findNearestMatch() {
    var quality = computeQuality();
    if (!quality.valid) return null;

    var matches = CALIBRATION_DB.map(function(trial) {
      // Distance metric in quality space
      var d_g = Math.abs(trial.g - state.g);
      var d_var = Math.abs(trial.variance - quality.variance);
      var d_rot = Math.abs(trial.rotation - quality.rotation);
      var d_sym = Math.abs(trial.symmetry - quality.symmetry);
      
      var distance = Math.sqrt(
        d_g * d_g * 0.4 +
        d_var * d_var * 1000 +
        d_rot * d_rot * 0.3 +
        d_sym * d_sym * 0.3
      );
      
      return {
        name: trial.name,
        distance: distance,
        score: Math.max(0, 100 - distance * 10)
      };
    });

    matches.sort(function(a, b) { return a.distance - b.distance; });
    return matches;
  }

  // Update UI
  function updateUI() {
    var quality = computeQuality();
    
    if (quality.valid) {
      // Overall score
      $("#hurco-score").textContent = (quality.score * 100).toFixed(1) + "%";
      $("#hurco-score-bar").style.width = (quality.score * 100) + "%";
      
      if (quality.score > 0.8) {
        $("#hurco-score-status").textContent = "Excellent calibration";
        $("#hurco-score-status").style.color = "var(--ok)";
      } else if (quality.score > 0.6) {
        $("#hurco-score-status").textContent = "Good calibration";
        $("#hurco-score-status").style.color = "var(--warn)";
      } else {
        $("#hurco-score-status").textContent = "Needs adjustment";
        $("#hurco-score-status").style.color = "var(--bad)";
      }

      // Individual metrics
      $("#hurco-variance").textContent = quality.variance.toFixed(5) + " mm";
      $("#hurco-rotation").textContent = (quality.rotation * 100).toFixed(1) + "%";
      $("#hurco-symmetry").textContent = (quality.symmetry * 100).toFixed(1) + "%";
      $("#hurco-stability").textContent = (quality.stability * 100).toFixed(1) + "%";

      // Centerline outputs
      var center = computeCenterline();
      $("#hurco-out-x").textContent = center.x.toFixed(4);
      $("#hurco-out-y").textContent = center.y.toFixed(4);
      $("#hurco-out-z").textContent = center.z.toFixed(4);

      // Nearest match
      var matches = findNearestMatch();
      if (matches && matches.length > 0) {
        var best = matches[0];
        var resultBox = $("#hurco-match-result");
        resultBox.innerHTML = 
          '<div class="match-best">' +
          '<div class="match-best-header">' +
          '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="20 6 9 17 4 12"/></svg>' +
          'Best Match' +
          '</div>' +
          '<div class="match-best-name">' + best.name + '</div>' +
          '<div class="match-best-score">Match score: <span>' + best.score.toFixed(1) + '%</span></div>' +
          '</div>';

        var listHtml = '<div class="match-header">Top 5 Closest Trials</div>';
        matches.slice(0, 5).forEach(function(m, i) {
          listHtml += 
            '<div class="match-item' + (i === 0 ? ' best' : '') + '">' +
            '<span class="match-item-name">' + m.name + '</span>' +
            '<span class="match-item-score">' + m.score.toFixed(1) + '%</span>' +
            '</div>';
        });
        $("#hurco-match-list").innerHTML = listHtml;
      }

      // Draw visualization
      drawVisualization();
    } else {
      // Reset to placeholder state
      $("#hurco-score").textContent = "—";
      $("#hurco-variance").textContent = "—";
      $("#hurco-rotation").textContent = "—";
      $("#hurco-symmetry").textContent = "—";
      $("#hurco-stability").textContent = "—";
      $("#hurco-out-x").textContent = "—";
      $("#hurco-out-y").textContent = "—";
      $("#hurco-out-z").textContent = "—";
      $("#hurco-score-bar").style.width = "0%";
      $("#hurco-score-status").textContent = "Enter measurements to begin";
      $("#hurco-score-status").style.color = "var(--muted)";
    }
  }

  // Draw 3D visualization
  function drawVisualization() {
    var canvas = $("#hurco-canvas");
    var ctx = canvas.getContext("2d");
    var w = canvas.width;
    var h = canvas.height;

    ctx.clearRect(0, 0, w, h);

    var pts = [
      { p: state.a1, label: "A1 (0°)", color: "#4da3ff" },
      { p: state.a2, label: "A2 (-90°)", color: "#3fb950" },
      { p: state.b1, label: "B1 (+90°)", color: "#d29922" },
      { p: state.b2, label: "B2", color: "#f85149" }
    ];

    // Find bounds
    var coords = pts.map(function(item) { return item.p; });
    var xs = coords.map(function(p) { return p.x; });
    var ys = coords.map(function(p) { return p.y; });
    var zs = coords.map(function(p) { return p.z; });

    var minX = Math.min.apply(null, xs);
    var maxX = Math.max.apply(null, xs);
    var minY = Math.min.apply(null, ys);
    var maxY = Math.max.apply(null, ys);
    var minZ = Math.min.apply(null, zs);
    var maxZ = Math.max.apply(null, zs);

    var spanX = maxX - minX || 1;
    var spanZ = maxZ - minZ || 1;
    var span = Math.max(spanX, spanZ);

    var pad = 60;

    function project(p) {
      // Simple 2D projection (X-Z plane, Y affects size/opacity)
      var x = pad + ((p.x - minX - spanX / 2) / span + 0.5) * (w - 2 * pad);
      var z = h - (pad + ((p.z - minZ - spanZ / 2) / span + 0.5) * (h - 2 * pad));
      return { x: x, y: z };
    }

    // Draw center if enabled
    if ($("#hurco-show-center").checked) {
      var center = computeCenterline();
      var cp = project(center);
      ctx.strokeStyle = "#f85149";
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(cp.x - 12, cp.y);
      ctx.lineTo(cp.x + 12, cp.y);
      ctx.moveTo(cp.x, cp.y - 12);
      ctx.lineTo(cp.x, cp.y + 12);
      ctx.stroke();
      
      ctx.font = "11px monospace";
      ctx.fillStyle = "#f85149";
      ctx.fillText("Center", cp.x + 16, cp.y - 8);
    }

    // Draw rotation path if enabled
    if ($("#hurco-show-path").checked && pts.length > 1) {
      ctx.strokeStyle = "rgba(155, 167, 189, 0.3)";
      ctx.lineWidth = 1;
      ctx.setLineDash([4, 4]);
      ctx.beginPath();
      var p0 = project(pts[0].p);
      ctx.moveTo(p0.x, p0.y);
      for (var i = 1; i < pts.length; i++) {
        var pi = project(pts[i].p);
        ctx.lineTo(pi.x, pi.y);
      }
      ctx.stroke();
      ctx.setLineDash([]);
    }

    // Draw points
    pts.forEach(function(item) {
      var pp = project(item.p);
      
      // Point
      ctx.fillStyle = item.color;
      ctx.beginPath();
      ctx.arc(pp.x, pp.y, 6, 0, 2 * Math.PI);
      ctx.fill();
      
      ctx.strokeStyle = "#0f1420";
      ctx.lineWidth = 2;
      ctx.stroke();

      // Label
      ctx.font = "12px system-ui";
      ctx.fillStyle = "#e6ebf5";
      ctx.fillText(item.label, pp.x + 10, pp.y - 10);
    });

    // Draw error vectors if enabled
    if ($("#hurco-show-errors").checked) {
      var center = computeCenterline();
      pts.forEach(function(item) {
        var pp = project(item.p);
        var cp = project(center);
        
        ctx.strokeStyle = "rgba(248, 81, 73, 0.4)";
        ctx.lineWidth = 1;
        ctx.setLineDash([2, 2]);
        ctx.beginPath();
        ctx.moveTo(pp.x, pp.y);
        ctx.lineTo(cp.x, cp.y);
        ctx.stroke();
        ctx.setLineDash([]);
      });
    }

    // Draw axes labels
    ctx.font = "11px monospace";
    ctx.fillStyle = "#9aa7bd";
    ctx.fillText("X (TZ)", 10, h - 10);
    ctx.fillText("Z (AZ)", 10, 20);
  }

  // Wire up inputs
  function setupInputs() {
    ["a1", "a2", "b1", "b2"].forEach(function(key) {
      ["x", "y", "z"].forEach(function(axis) {
        var id = "#hurco-" + key + "-" + axis;
        $(id).addEventListener("input", function() {
          var val = parseFloat($(id).value);
          if (!isNaN(val)) {
            state[key][axis] = val;
            updateUI();
          }
        });
      });
    });

    // G-offset slider and input sync
    $("#hurco-g-slider").addEventListener("input", function() {
      var val = parseFloat($("#hurco-g-slider").value);
      state.g = val;
      $("#hurco-g-value").value = val.toFixed(2);
      updateUI();
    });

    $("#hurco-g-value").addEventListener("input", function() {
      var val = parseFloat($("#hurco-g-value").value);
      if (!isNaN(val)) {
        state.g = val;
        $("#hurco-g-slider").value = val;
        updateUI();
      }
    });

    // Visualization controls
    $("#hurco-show-path").addEventListener("change", updateUI);
    $("#hurco-show-center").addEventListener("change", updateUI);
    $("#hurco-show-errors").addEventListener("change", updateUI);

    // Load sample data
    $("#hurco-load-sample").addEventListener("click", function() {
      // Sample data from a typical calibration run
      state.a1 = { x: 150.234, y: 200.125, z: 50.567 };
      state.a2 = { x: 150.189, y: 200.098, z: 50.523 };
      state.b1 = { x: 150.267, y: 200.156, z: 50.589 };
      state.b2 = { x: 150.223, y: 200.134, z: 50.545 };
      state.g = 0.15;

      // Update input fields
      ["a1", "a2", "b1", "b2"].forEach(function(key) {
        ["x", "y", "z"].forEach(function(axis) {
          $("#hurco-" + key + "-" + axis).value = state[key][axis].toFixed(3);
        });
      });
      $("#hurco-g-slider").value = state.g;
      $("#hurco-g-value").value = state.g.toFixed(2);

      updateUI();
    });

    // Reset
    $("#hurco-reset").addEventListener("click", function() {
      state = {
        a1: { x: 0, y: 0, z: 0 },
        a2: { x: 0, y: 0, z: 0 },
        b1: { x: 0, y: 0, z: 0 },
        b2: { x: 0, y: 0, z: 0 },
        g: 0
      };

      $$(".hurco-input").forEach(function(inp) { inp.value = "0"; });
      $("#hurco-g-slider").value = "0";
      $("#hurco-g-value").value = "0";

      updateUI();
    });
  }

  // Export
  window.Hurco = {
    init: function() {
      setupInputs();
      updateUI();
    }
  };
})();
