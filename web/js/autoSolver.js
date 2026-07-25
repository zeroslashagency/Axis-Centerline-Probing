/*
 * autoSolver.js — Autonomous test solver for rotary centerline calibration.
 *
 * Given 3-4 test inputs from the user, the system:
 *   1. Calculates centerline offset using (B1-A2)/2
 *   2. Computes quality metrics (variance, rotation match, symmetry)
 *   3. Finds nearest matching trial from historical data
 *   4. Suggests optimal calibration offset
 *   5. Shows predicted vs actual comparison
 *
 * Dual export: attaches to window.AutoSolver in a browser, module.exports in node.
 */
(function (global) {
  "use strict";

  // Historical trial database (from Centerline_Hurco_4th_AXIS_Data.json)
  var HISTORICAL_TRIALS = [
    { trial: 1, offset: 0.0, A1: 0, A2: 0.15, B1: 0.13, B2: 0, variance: 0.15, a2_b1_diff: 0.02, symmetry_diff: 0.28, quality: "poor" },
    { trial: 2, offset: 0.0, A1: 0, A2: 0.16, B1: 0.13, B2: 0.02, variance: 0.16, a2_b1_diff: 0.03, symmetry_diff: 0.27, quality: "poor" },
    { trial: 3, offset: 0.1, A1: 0.09, A2: 0.15, B1: 0.13, B2: 0.13, variance: 0.06, a2_b1_diff: 0.02, symmetry_diff: 0.06, quality: "fair" },
    { trial: 4, offset: 0.2, A1: 0.21, A2: 0.16, B1: 0.18, B2: 0.25, variance: 0.09, a2_b1_diff: 0.02, symmetry_diff: 0.12, quality: "fair" },
    { trial: 5, offset: 0.3, A1: 0.28, A2: 0.28, B1: 0.3, B2: 0.34, variance: 0.06, a2_b1_diff: 0.02, symmetry_diff: 0.04, quality: "fair" },
    { trial: 6, offset: 0.4, A1: 0.4, A2: 0.38, B1: 0.4, B2: 0.38, variance: 0.02, a2_b1_diff: 0.02, symmetry_diff: 0.0, quality: "excellent" },
    { trial: 7, offset: 0.5, A1: 0.49, A2: 0.49, B1: 0.49, B2: 0.53, variance: 0.04, a2_b1_diff: 0.0, symmetry_diff: 0.04, quality: "good" },
    { trial: 8, offset: 0.6, A1: 0.61, A2: 0.57, B1: 0.56, B2: 0.65, variance: 0.09, a2_b1_diff: 0.01, symmetry_diff: 0.13, quality: "fair" },
    { trial: 9, offset: 0.7, A1: 0.7, A2: 0.69, B1: 0.69, B2: 0.72, variance: 0.03, a2_b1_diff: 0.0, symmetry_diff: 0.04, quality: "good" },
    { trial: 10, offset: 0.8, A1: 0.8, A2: 0.79, B1: 0.79, B2: 0.83, variance: 0.04, a2_b1_diff: 0.0, symmetry_diff: 0.05, quality: "good" },
    { trial: 11, offset: 0.9, A1: 0.9, A2: 0.89, B1: 0.89, B2: 0.93, variance: 0.04, a2_b1_diff: 0.0, symmetry_diff: 0.05, quality: "good" },
    { trial: 12, offset: 1.0, A1: 0.98, A2: 1.0, B1: 1.0, B2: 1.01, variance: 0.03, a2_b1_diff: 0.0, symmetry_diff: 0.01, quality: "good" }
  ];

  // Quality thresholds (from measurement protocol)
  var THRESHOLDS = {
    variance: 0.05,
    rotationMatch: 0.02,
    symmetry: 0.05
  };

  /**
   * Parse test input string (3-4 measurements, space/comma separated)
   * @param {string} input - "A1 A2 B1 [B2]" or "A1, A2, B1, B2"
   * @returns {Object} { A1, A2, B1, B2? }
   */
  function parseTestInput(input) {
    var values = input
      .trim()
      .split(/[,\s]+/)
      .map(parseFloat)
      .filter(function (v) { return !isNaN(v); });

    if (values.length < 3 || values.length > 4) {
      throw new Error("Expected 3-4 measurement values, got " + values.length);
    }

    return {
      A1: values[0],
      A2: values[1],
      B1: values[2],
      B2: values.length === 4 ? values[3] : null
    };
  }

  /**
   * Calculate centerline offset: (B1 - A2) / 2
   * This is the core formula for rotary axis calibration.
   */
  function calculateCenterlineOffset(measurements) {
    return (measurements.B1 - measurements.A2) / 2.0;
  }

  /**
   * Compute quality metrics
   */
  function computeQualityMetrics(measurements) {
    var values = [measurements.A1, measurements.A2, measurements.B1];
    if (measurements.B2 !== null) values.push(measurements.B2);

    var avg = values.reduce(function (sum, v) { return sum + v; }, 0) / values.length;
    var variance = Math.max.apply(null, values) - Math.min.apply(null, values);
    var a2_b1_diff = Math.abs(measurements.A2 - measurements.B1);
    var symmetry_diff = measurements.B2 !== null 
      ? Math.abs((measurements.A1 + measurements.B2) / 2 - (measurements.A2 + measurements.B1) / 2)
      : 0;

    // Quality assessment
    var variance_ok = variance <= THRESHOLDS.variance;
    var rotation_ok = a2_b1_diff <= THRESHOLDS.rotationMatch;
    var symmetry_ok = measurements.B2 === null || symmetry_diff <= THRESHOLDS.symmetry;

    var passCount = [variance_ok, rotation_ok, symmetry_ok].filter(Boolean).length;
    var quality = passCount === 3 ? "excellent" : passCount === 2 ? "good" : passCount === 1 ? "fair" : "poor";

    return {
      average: avg,
      variance: variance,
      a2_b1_diff: a2_b1_diff,
      symmetry_diff: symmetry_diff,
      variance_ok: variance_ok,
      rotation_ok: rotation_ok,
      symmetry_ok: symmetry_ok,
      quality: quality,
      passCount: passCount
    };
  }

  /**
   * Find nearest matching trial from historical data
   * Uses weighted distance metric based on:
   *   - Centerline offset similarity
   *   - Variance similarity
   *   - A2-B1 difference similarity
   */
  function findNearestTrial(centerlineOffset, metrics) {
    var best = null;
    var bestDist = Infinity;

    HISTORICAL_TRIALS.forEach(function (trial) {
      // Weighted distance metric
      var offsetDist = Math.abs(trial.offset - centerlineOffset) * 10; // offset is most important
      var varianceDist = Math.abs(trial.variance - metrics.variance) * 2;
      var diffDist = Math.abs(trial.a2_b1_diff - metrics.a2_b1_diff) * 5;

      var totalDist = offsetDist + varianceDist + diffDist;

      if (totalDist < bestDist) {
        bestDist = totalDist;
        best = trial;
      }
    });

    return { trial: best, distance: bestDist };
  }

  /**
   * Suggest optimal calibration offset based on historical patterns
   * Strategy: Find the offset range where quality = "excellent" or "good"
   */
  function suggestOptimalOffset(currentOffset, metrics) {
    // Find all "good" or "excellent" trials
    var goodTrials = HISTORICAL_TRIALS.filter(function (t) {
      return t.quality === "excellent" || t.quality === "good";
    });

    if (goodTrials.length === 0) {
      return {
        suggestion: currentOffset,
        confidence: "low",
        reason: "No high-quality trials in historical data"
      };
    }

    // Find the sweet spot: average of excellent trials, or fallback to good trials
    var excellentTrials = goodTrials.filter(function (t) { return t.quality === "excellent"; });
    var targetTrials = excellentTrials.length > 0 ? excellentTrials : goodTrials;

    var avgOffset = targetTrials.reduce(function (sum, t) { return sum + t.offset; }, 0) / targetTrials.length;
    var direction = avgOffset > currentOffset ? "increase" : "decrease";
    var delta = Math.abs(avgOffset - currentOffset);

    // If current quality is already good/excellent, suggest fine-tuning
    if (metrics.quality === "excellent" || metrics.quality === "good") {
      return {
        suggestion: currentOffset,
        confidence: "high",
        reason: "Current measurements show " + metrics.quality + " quality",
        fineTune: delta < 0.05 ? null : avgOffset
      };
    }

    return {
      suggestion: avgOffset,
      confidence: "medium",
      reason: direction + " offset by ~" + (delta * 1000).toFixed(0) + " µm to reach historical sweet spot",
      delta: delta,
      direction: direction
    };
  }

  /**
   * Predict outputs based on nearest trial patterns
   */
  function predictOutputs(measurements, nearestTrial) {
    // Simple linear interpolation based on calibration offset relationship
    var currentOffset = calculateCenterlineOffset(measurements);
    var trialOffset = nearestTrial.offset;
    var offsetRatio = trialOffset !== 0 ? currentOffset / trialOffset : 1;

    return {
      predicted_variance: nearestTrial.variance * offsetRatio,
      predicted_quality: nearestTrial.quality,
      confidence: offsetRatio > 0.8 && offsetRatio < 1.2 ? "high" : "medium"
    };
  }

  /**
   * Main solver function
   * @param {string|Object} input - Either a string "A1 A2 B1 [B2]" or object {A1, A2, B1, B2?}
   * @returns {Object} Complete analysis result
   */
  function solve(input) {
    // Parse input
    var measurements = typeof input === "string" ? parseTestInput(input) : input;

    // Step 1: Calculate centerline offset
    var centerlineOffset = calculateCenterlineOffset(measurements);

    // Step 2: Compute quality metrics
    var metrics = computeQualityMetrics(measurements);

    // Step 3: Find nearest matching trial
    var nearest = findNearestTrial(centerlineOffset, metrics);

    // Step 4: Suggest optimal calibration offset
    var suggestion = suggestOptimalOffset(centerlineOffset, metrics);

    // Step 5: Predict outputs
    var prediction = predictOutputs(measurements, nearest.trial);

    return {
      input: measurements,
      centerlineOffset: centerlineOffset,
      metrics: metrics,
      nearestTrial: nearest.trial,
      trialDistance: nearest.distance,
      suggestion: suggestion,
      prediction: prediction,
      timestamp: new Date().toISOString()
    };
  }

  /**
   * Batch solve multiple test sets
   */
  function solveBatch(inputArray) {
    return inputArray.map(function (input) {
      try {
        return solve(input);
      } catch (e) {
        return { error: e.message, input: input };
      }
    });
  }

  /**
   * Get historical trial by number
   */
  function getHistoricalTrial(trialNumber) {
    return HISTORICAL_TRIALS.find(function (t) { return t.trial === trialNumber; });
  }

  /**
   * Get all historical trials
   */
  function getHistoricalTrials() {
    return HISTORICAL_TRIALS.slice(); // return a copy
  }

  /**
   * Get quality thresholds
   */
  function getThresholds() {
    return Object.assign({}, THRESHOLDS);
  }

  // Export API
  var API = {
    solve: solve,
    solveBatch: solveBatch,
    parseTestInput: parseTestInput,
    calculateCenterlineOffset: calculateCenterlineOffset,
    computeQualityMetrics: computeQualityMetrics,
    findNearestTrial: findNearestTrial,
    suggestOptimalOffset: suggestOptimalOffset,
    predictOutputs: predictOutputs,
    getHistoricalTrial: getHistoricalTrial,
    getHistoricalTrials: getHistoricalTrials,
    getThresholds: getThresholds
  };

  if (typeof module !== "undefined" && module.exports) {
    module.exports = API;
  } else {
    global.AutoSolver = API;
  }
})(typeof window !== "undefined" ? window : globalThis);
