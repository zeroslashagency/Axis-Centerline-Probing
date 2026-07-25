/*
 * visualization.js — Interactive quality gauges, historical trial comparison,
 * and centerline offset trend visualization
 *
 * Three main visualizations:
 * 1. Quality gauges (variance, rotation match, symmetry) with color-coded thresholds
 * 2. Historical trial comparison chart (all 12 trials + current input highlighted)
 * 3. Centerline offset trend visualization over calibration trials
 */
(function (global) {
  "use strict";

  // Quality thresholds matching CALIBRATION_WORKFLOW_COMPLETE.md
  var THRESHOLDS = {
    variance: {
      excellent: 0.030,  // < 30 µm
      good: 0.050,       // < 50 µm
      // poor: >= 50 µm
    },
    rotationMatch: {
      excellent: 0.020,  // < 20 µm
      good: 0.050,       // < 50 µm
      // poor: >= 50 µm
    },
    symmetry: {
      excellent: 0.020,  // < 20 µm
      good: 0.050,       // < 50 µm
      // poor: >= 50 µm
    }
  };

  // Historical trial data from Centerline_Hurco_4th_AXIS_Data.json
  var HISTORICAL_TRIALS = [
    { trial: 1, date: "2014-02-14", G: 0.0, A1: 0.00, A2: 0.15, B1: 0.13, B2: 0.00, variance: 0.150, rotationMatch: 0.020, symmetry: 0.280, quality: "poor" },
    { trial: 2, date: "2014-02-14", G: 0.0, A1: 0.00, A2: 0.16, B1: 0.13, B2: 0.02, variance: 0.160, rotationMatch: 0.030, symmetry: 0.270, quality: "poor" },
    { trial: 3, date: "2014-02-14", G: 0.1, A1: 0.09, A2: 0.15, B1: 0.13, B2: 0.13, variance: 0.060, rotationMatch: 0.020, symmetry: 0.060, quality: "fair" },
    { trial: 4, date: "2014-02-15", G: 0.2, A1: 0.21, A2: 0.16, B1: 0.18, B2: 0.25, variance: 0.090, rotationMatch: 0.020, symmetry: 0.120, quality: "fair" },
    { trial: 5, date: "2014-02-15", G: 0.3, A1: 0.28, A2: 0.28, B1: 0.30, B2: 0.34, variance: 0.060, rotationMatch: 0.020, symmetry: 0.040, quality: "fair" },
    { trial: 6, date: "2014-02-15", G: 0.4, A1: 0.40, A2: 0.38, B1: 0.40, B2: 0.38, variance: 0.020, rotationMatch: 0.020, symmetry: 0.000, quality: "excellent" },
    { trial: 7, date: "2014-02-16", G: 0.5, A1: 0.49, A2: 0.49, B1: 0.49, B2: 0.53, variance: 0.040, rotationMatch: 0.000, symmetry: 0.040, quality: "good" },
    { trial: 8, date: "2014-02-16", G: 0.6, A1: 0.61, A2: 0.57, B1: 0.56, B2: 0.65, variance: 0.090, rotationMatch: 0.010, symmetry: 0.130, quality: "fair" },
    { trial: 9, date: "2014-02-16", G: 0.7, A1: 0.70, A2: 0.69, B1: 0.69, B2: 0.72, variance: 0.030, rotationMatch: 0.000, symmetry: 0.040, quality: "good" },
    { trial: 10, date: "2014-02-16", G: 0.8, A1: 0.80, A2: 0.79, B1: 0.79, B2: 0.83, variance: 0.040, rotationMatch: 0.000, symmetry: 0.050, quality: "good" },
    { trial: 11, date: "2014-02-17", G: 0.9, A1: 0.90, A2: 0.89, B1: 0.89, B2: 0.93, variance: 0.040, rotationMatch: 0.000, symmetry: 0.050, quality: "good" },
    { trial: 12, date: "2014-02-17", G: 1.0, A1: 0.98, A2: 1.00, B1: 1.00, B2: 1.01, variance: 0.030, rotationMatch: 0.000, symmetry: 0.010, quality: "good" }
  ];

  // Color palette matching style.css
  var COLORS = {
    excellent: "#3fb950",  // --ok (green)
    good: "#d29922",       // --warn (yellow)
    poor: "#f85149",       // --bad (red)
    accent: "#4da3ff",     // --accent (blue)
    muted: "#9aa7bd",      // --muted (grey)
    panel: "#171d2b",      // --panel (dark bg)
    border: "#2a3245"      // --border
  };

  // =========================================================================
  // 1. QUALITY GAUGE RENDERING
  // =========================================================================

  /**
   * Calculate quality metrics from current measurements
   * @param {Object} measurements - {A1, A2, B1, B2} in mm
   * @returns {Object} - {variance, rotationMatch, symmetry} in mm
   */
  function calculateQualityMetrics(measurements) {
    var vals = [measurements.A1, measurements.A2, measurements.B1, measurements.B2];
    var variance = Math.max.apply(null, vals) - Math.min.apply(null, vals);
    var rotationMatch = Math.abs(measurements.B1 - measurements.A2);
    var symmetry = Math.abs((measurements.A1 + measurements.B2) - (measurements.A2 + measurements.B1));
    
    return {
      variance: variance,
      rotationMatch: rotationMatch,
      symmetry: symmetry
    };
  }

  /**
   * Determine quality level (excellent/good/poor) for a metric
   */
  function getQualityLevel(value, metricType) {
    var thresh = THRESHOLDS[metricType];
    if (value < thresh.excellent) return "excellent";
    if (value < thresh.good) return "good";
    return "poor";
  }

  /**
   * Draw a single gauge (arc with needle)
   * @param {CanvasRenderingContext2D} ctx
   * @param {number} cx - center X
   * @param {number} cy - center Y
   * @param {number} radius
   * @param {number} value - metric value in mm
   * @param {string} metricType - 'variance', 'rotationMatch', or 'symmetry'
   * @param {string} label
   */
  function drawGauge(ctx, cx, cy, radius, value, metricType, label) {
    var thresh = THRESHOLDS[metricType];
    var maxVal = thresh.good * 2; // Scale: 2× good threshold
    var level = getQualityLevel(value, metricType);
    var color = COLORS[level];

    // Background arc segments (colored threshold zones)
    var startAngle = Math.PI * 0.75;  // 135° (bottom-left)
    var endAngle = Math.PI * 2.25;    // 405° (bottom-right)
    var span = endAngle - startAngle;

    // Excellent zone (green): 0 to excellent threshold
    var excellentEnd = startAngle + (thresh.excellent / maxVal) * span;
    ctx.strokeStyle = COLORS.excellent;
    ctx.lineWidth = 8;
    ctx.beginPath();
    ctx.arc(cx, cy, radius, startAngle, excellentEnd);
    ctx.stroke();

    // Good zone (yellow): excellent to good threshold
    var goodEnd = startAngle + (thresh.good / maxVal) * span;
    ctx.strokeStyle = COLORS.good;
    ctx.beginPath();
    ctx.arc(cx, cy, radius, excellentEnd, goodEnd);
    ctx.stroke();

    // Poor zone (red): good threshold to max
    ctx.strokeStyle = COLORS.poor;
    ctx.beginPath();
    ctx.arc(cx, cy, radius, goodEnd, endAngle);
    ctx.stroke();

    // Needle pointing to current value
    var needleAngle = startAngle + Math.min(value / maxVal, 1.0) * span;
    var needleLen = radius - 15;
    ctx.strokeStyle = color;
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.moveTo(cx, cy);
    ctx.lineTo(
      cx + needleLen * Math.cos(needleAngle),
      cy + needleLen * Math.sin(needleAngle)
    );
    ctx.stroke();

    // Center dot
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.arc(cx, cy, 6, 0, 2 * Math.PI);
    ctx.fill();

    // Label
    ctx.fillStyle = COLORS.muted;
    ctx.font = "12px system-ui, sans-serif";
    ctx.textAlign = "center";
    ctx.fillText(label, cx, cy + radius + 20);

    // Value text
    ctx.fillStyle = color;
    ctx.font = "bold 16px ui-monospace, monospace";
    ctx.fillText((value * 1000).toFixed(1) + " µm", cx, cy + radius + 38);

    // Quality badge
    ctx.font = "11px system-ui, sans-serif";
    ctx.fillText(level.toUpperCase(), cx, cy + radius + 54);
  }

  /**
   * Render all three quality gauges
   * @param {string} canvasId
   * @param {Object} measurements - {A1, A2, B1, B2}
   */
  function renderQualityGauges(canvasId, measurements) {
    var canvas = document.getElementById(canvasId);
    if (!canvas) return;

    var ctx = canvas.getContext("2d");
    var W = canvas.width;
    var H = canvas.height;

    ctx.clearRect(0, 0, W, H);

    var metrics = calculateQualityMetrics(measurements);
    var spacing = W / 3;
    var cy = H / 2 - 10;
    var radius = 60;

    drawGauge(ctx, spacing * 0.5, cy, radius, metrics.variance, "variance", "Variance");
    drawGauge(ctx, spacing * 1.5, cy, radius, metrics.rotationMatch, "rotationMatch", "Rotation Match");
    drawGauge(ctx, spacing * 2.5, cy, radius, metrics.symmetry, "symmetry", "Symmetry");
  }

  // =========================================================================
  // 2. HISTORICAL TRIAL COMPARISON CHART
  // =========================================================================

  /**
   * Draw bar chart comparing current input against all 12 historical trials
   * @param {string} canvasId
   * @param {Object} currentMeasurements - {A1, A2, B1, B2}
   * @param {number} currentG - calibration offset G value
   */
  function renderTrialComparison(canvasId, currentMeasurements, currentG) {
    var canvas = document.getElementById(canvasId);
    if (!canvas) return;

    var ctx = canvas.getContext("2d");
    var W = canvas.width;
    var H = canvas.height;

    ctx.clearRect(0, 0, W, H);

    var currentMetrics = calculateQualityMetrics(currentMeasurements);
    var padTop = 40, padBottom = 60, padLeft = 50, padRight = 20;
    var chartH = H - padTop - padBottom;
    var chartW = W - padLeft - padRight;

    // Find max variance for scaling
    var allVariances = HISTORICAL_TRIALS.map(function (t) { return t.variance; }).concat([currentMetrics.variance]);
    var maxVariance = Math.max.apply(null, allVariances);
    var scale = chartH / (maxVariance * 1.1); // 10% headroom

    // Y-axis
    ctx.strokeStyle = COLORS.border;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(padLeft, padTop);
    ctx.lineTo(padLeft, H - padBottom);
    ctx.lineTo(W - padRight, H - padBottom);
    ctx.stroke();

    // Y-axis labels
    ctx.fillStyle = COLORS.muted;
    ctx.font = "11px system-ui, sans-serif";
    ctx.textAlign = "right";
    for (var i = 0; i <= 4; i++) {
      var val = (maxVariance / 4) * i;
      var y = H - padBottom - val * scale;
      ctx.fillText((val * 1000).toFixed(0), padLeft - 8, y + 4);
      // Grid line
      ctx.strokeStyle = "rgba(42, 50, 69, 0.5)";
      ctx.beginPath();
      ctx.moveTo(padLeft, y);
      ctx.lineTo(W - padRight, y);
      ctx.stroke();
    }

    // Y-axis label
    ctx.save();
    ctx.translate(18, padTop + chartH / 2);
    ctx.rotate(-Math.PI / 2);
    ctx.fillStyle = COLORS.muted;
    ctx.font = "12px system-ui, sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("Variance (µm)", 0, 0);
    ctx.restore();

    // Title
    ctx.fillStyle = "#e6ebf5";
    ctx.font = "bold 14px system-ui, sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("Historical Trial Comparison", W / 2, 24);

    // Bar width
    var barCount = HISTORICAL_TRIALS.length + 1; // +1 for current
    var barSpacing = chartW / barCount;
    var barWidth = barSpacing * 0.7;

    // Draw historical trial bars
    HISTORICAL_TRIALS.forEach(function (trial, idx) {
      var x = padLeft + idx * barSpacing + barSpacing / 2 - barWidth / 2;
      var barH = trial.variance * scale;
      var y = H - padBottom - barH;

      // Determine if this trial matches current G (highlight it)
      var isMatch = Math.abs(trial.G - currentG) < 0.01;
      var barColor = isMatch ? COLORS.accent : COLORS.muted;
      var alpha = isMatch ? 1.0 : 0.4;

      ctx.fillStyle = barColor;
      ctx.globalAlpha = alpha;
      ctx.fillRect(x, y, barWidth, barH);
      ctx.globalAlpha = 1.0;

      // X-axis label (trial number)
      ctx.fillStyle = isMatch ? COLORS.accent : COLORS.muted;
      ctx.font = isMatch ? "bold 10px system-ui" : "10px system-ui";
      ctx.textAlign = "center";
      ctx.fillText("T" + trial.trial, x + barWidth / 2, H - padBottom + 14);

      // G value below
      ctx.fillStyle = COLORS.muted;
      ctx.font = "9px ui-monospace";
      ctx.fillText(trial.G.toFixed(1), x + barWidth / 2, H - padBottom + 28);
    });

    // Draw current input bar (highlighted)
    var xCurrent = padLeft + HISTORICAL_TRIALS.length * barSpacing + barSpacing / 2 - barWidth / 2;
    var barHCurrent = currentMetrics.variance * scale;
    var yCurrent = H - padBottom - barHCurrent;

    ctx.fillStyle = COLORS.excellent;
    ctx.fillRect(xCurrent, yCurrent, barWidth, barHCurrent);

    // Border for current
    ctx.strokeStyle = COLORS.excellent;
    ctx.lineWidth = 2;
    ctx.strokeRect(xCurrent, yCurrent, barWidth, barHCurrent);

    // Label
    ctx.fillStyle = COLORS.excellent;
    ctx.font = "bold 10px system-ui";
    ctx.textAlign = "center";
    ctx.fillText("CURRENT", xCurrent + barWidth / 2, H - padBottom + 14);
    ctx.font = "9px ui-monospace";
    ctx.fillText("G=" + currentG.toFixed(2), xCurrent + barWidth / 2, H - padBottom + 28);

    // Threshold lines
    var excellentY = H - padBottom - THRESHOLDS.variance.excellent * scale;
    var goodY = H - padBottom - THRESHOLDS.variance.good * scale;

    ctx.strokeStyle = COLORS.excellent;
    ctx.lineWidth = 1;
    ctx.setLineDash([4, 4]);
    ctx.beginPath();
    ctx.moveTo(padLeft, excellentY);
    ctx.lineTo(W - padRight, excellentY);
    ctx.stroke();

    ctx.fillStyle = COLORS.excellent;
    ctx.font = "10px system-ui";
    ctx.textAlign = "left";
    ctx.fillText("Excellent", W - padRight - 60, excellentY - 4);

    ctx.strokeStyle = COLORS.good;
    ctx.beginPath();
    ctx.moveTo(padLeft, goodY);
    ctx.lineTo(W - padRight, goodY);
    ctx.stroke();

    ctx.fillStyle = COLORS.good;
    ctx.fillText("Good", W - padRight - 60, goodY - 4);

    ctx.setLineDash([]);
  }

  // =========================================================================
  // 3. CENTERLINE OFFSET TREND VISUALIZATION
  // =========================================================================

  /**
   * Draw trend line showing centerline offset evolution across trials
   * @param {string} canvasId
   * @param {number} currentOffset - current centerline offset in mm
   * @param {number} currentG - calibration offset G value
   */
  function renderOffsetTrend(canvasId, currentOffset, currentG) {
    var canvas = document.getElementById(canvasId);
    if (!canvas) return;

    var ctx = canvas.getContext("2d");
    var W = canvas.width;
    var H = canvas.height;

    ctx.clearRect(0, 0, W, H);

    var padTop = 40, padBottom = 50, padLeft = 50, padRight = 20;
    var chartH = H - padTop - padBottom;
    var chartW = W - padLeft - padRight;

    // Calculate centerline offset for each trial: (B1 - A2) / 2
    var trialsWithOffset = HISTORICAL_TRIALS.map(function (t) {
      return {
        trial: t.trial,
        G: t.G,
        offset: (t.B1 - t.A2) / 2,
        quality: t.quality
      };
    });

    // Find offset range for Y scaling
    var allOffsets = trialsWithOffset.map(function (t) { return t.offset; }).concat([currentOffset]);
    var minOffset = Math.min.apply(null, allOffsets);
    var maxOffset = Math.max.apply(null, allOffsets);
    var offsetRange = maxOffset - minOffset || 0.01; // Avoid div-by-zero
    var yScale = chartH / (offsetRange * 1.2); // 20% padding

    // X scale
    var xScale = chartW / (HISTORICAL_TRIALS.length + 1);

    // Axes
    ctx.strokeStyle = COLORS.border;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(padLeft, padTop);
    ctx.lineTo(padLeft, H - padBottom);
    ctx.lineTo(W - padRight, H - padBottom);
    ctx.stroke();

    // Zero line (target centerline = 0 offset)
    var zeroY = H - padBottom - (0 - minOffset) * yScale;
    if (zeroY >= padTop && zeroY <= H - padBottom) {
      ctx.strokeStyle = COLORS.accent;
      ctx.lineWidth = 2;
      ctx.setLineDash([6, 3]);
      ctx.beginPath();
      ctx.moveTo(padLeft, zeroY);
      ctx.lineTo(W - padRight, zeroY);
      ctx.stroke();
      ctx.setLineDash([]);

      ctx.fillStyle = COLORS.accent;
      ctx.font = "11px system-ui";
      ctx.textAlign = "right";
      ctx.fillText("Target (0 mm)", padLeft - 8, zeroY - 6);
    }

    // Y-axis labels
    ctx.fillStyle = COLORS.muted;
    ctx.font = "10px system-ui";
    ctx.textAlign = "right";
    for (var i = 0; i <= 4; i++) {
      var offsetVal = minOffset + (offsetRange / 4) * i;
      var y = H - padBottom - (offsetVal - minOffset) * yScale;
      ctx.fillText((offsetVal * 1000).toFixed(1), padLeft - 8, y + 3);
    }

    // Y-axis label
    ctx.save();
    ctx.translate(16, padTop + chartH / 2);
    ctx.rotate(-Math.PI / 2);
    ctx.fillStyle = COLORS.muted;
    ctx.font = "12px system-ui";
    ctx.textAlign = "center";
    ctx.fillText("Centerline Offset (µm)", 0, 0);
    ctx.restore();

    // Title
    ctx.fillStyle = "#e6ebf5";
    ctx.font = "bold 14px system-ui";
    ctx.textAlign = "center";
    ctx.fillText("Centerline Offset Trend", W / 2, 24);

    // Plot line connecting historical trials
    ctx.strokeStyle = COLORS.muted;
    ctx.lineWidth = 2;
    ctx.beginPath();
    trialsWithOffset.forEach(function (t, idx) {
      var x = padLeft + (idx + 0.5) * xScale;
      var y = H - padBottom - (t.offset - minOffset) * yScale;
      if (idx === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.stroke();

    // Plot points (colored by quality)
    trialsWithOffset.forEach(function (t, idx) {
      var x = padLeft + (idx + 0.5) * xScale;
      var y = H - padBottom - (t.offset - minOffset) * yScale;

      var pointColor = t.quality === "excellent" ? COLORS.excellent :
                       t.quality === "good" ? COLORS.good :
                       t.quality === "fair" ? COLORS.good :
                       COLORS.poor;

      ctx.fillStyle = pointColor;
      ctx.beginPath();
      ctx.arc(x, y, 5, 0, 2 * Math.PI);
      ctx.fill();

      // Highlight trial 6 (optimal)
      if (t.trial === 6) {
        ctx.strokeStyle = COLORS.excellent;
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.arc(x, y, 8, 0, 2 * Math.PI);
        ctx.stroke();
      }

      // X-axis labels
      ctx.fillStyle = COLORS.muted;
      ctx.font = "9px system-ui";
      ctx.textAlign = "center";
      ctx.fillText("T" + t.trial, x, H - padBottom + 12);
      ctx.font = "8px ui-monospace";
      ctx.fillText(t.G.toFixed(1), x, H - padBottom + 24);
    });

    // Plot current point
    var xCurrent = padLeft + (HISTORICAL_TRIALS.length + 0.5) * xScale;
    var yCurrent = H - padBottom - (currentOffset - minOffset) * yScale;

    // Connect last trial to current
    var xLast = padLeft + (HISTORICAL_TRIALS.length - 0.5) * xScale;
    var yLast = H - padBottom - (trialsWithOffset[trialsWithOffset.length - 1].offset - minOffset) * yScale;
    ctx.strokeStyle = COLORS.excellent;
    ctx.lineWidth = 2;
    ctx.setLineDash([4, 4]);
    ctx.beginPath();
    ctx.moveTo(xLast, yLast);
    ctx.lineTo(xCurrent, yCurrent);
    ctx.stroke();
    ctx.setLineDash([]);

    // Current point (larger, with border)
    ctx.fillStyle = COLORS.excellent;
    ctx.beginPath();
    ctx.arc(xCurrent, yCurrent, 7, 0, 2 * Math.PI);
    ctx.fill();

    ctx.strokeStyle = COLORS.excellent;
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.arc(xCurrent, yCurrent, 10, 0, 2 * Math.PI);
    ctx.stroke();

    // Label
    ctx.fillStyle = COLORS.excellent;
    ctx.font = "bold 9px system-ui";
    ctx.textAlign = "center";
    ctx.fillText("NOW", xCurrent, H - padBottom + 12);
    ctx.font = "8px ui-monospace";
    ctx.fillText("G=" + currentG.toFixed(2), xCurrent, H - padBottom + 24);

    // Legend
    var legendX = W - padRight - 140;
    var legendY = padTop + 10;
    var legendItems = [
      { color: COLORS.excellent, label: "Excellent" },
      { color: COLORS.good, label: "Good/Fair" },
      { color: COLORS.poor, label: "Poor" }
    ];

    legendItems.forEach(function (item, idx) {
      var y = legendY + idx * 18;
      ctx.fillStyle = item.color;
      ctx.beginPath();
      ctx.arc(legendX, y, 4, 0, 2 * Math.PI);
      ctx.fill();

      ctx.fillStyle = COLORS.muted;
      ctx.font = "10px system-ui";
      ctx.textAlign = "left";
      ctx.fillText(item.label, legendX + 10, y + 4);
    });
  }

  // =========================================================================
  // PUBLIC API
  // =========================================================================

  var API = {
    renderQualityGauges: renderQualityGauges,
    renderTrialComparison: renderTrialComparison,
    renderOffsetTrend: renderOffsetTrend,
    calculateQualityMetrics: calculateQualityMetrics,
    getQualityLevel: getQualityLevel,
    HISTORICAL_TRIALS: HISTORICAL_TRIALS,
    THRESHOLDS: THRESHOLDS,
    COLORS: COLORS
  };

  if (typeof module !== "undefined" && module.exports) {
    module.exports = API;
  } else {
    global.Visualization = API;
  }
})(typeof window !== "undefined" ? window : globalThis);
