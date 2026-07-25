/**
 * Nearest-Neighbor Trial Search for Hurco 4th Axis Centerline Calibration
 * 
 * Finds the closest matching trial from historical test data based on user inputs
 * using Euclidean distance in 5-dimensional measurement space (G, A1, A2, B1, B2).
 */

// Load the 12 Hurco trial test cases
const trialsData = require('../../extracted/centerline/Centerline_Hurco_4th_AXIS_Data.json');

/**
 * Calculate Euclidean distance between two points in 5D space
 * @param {Object} point1 - First point with {G, A1, A2, B1, B2}
 * @param {Object} point2 - Second point with {G, A1, A2, B1, B2}
 * @returns {number} Euclidean distance
 */
function euclideanDistance(point1, point2) {
  const dG = point1.G - point2.G;
  const dA1 = point1.A1 - point2.A1;
  const dA2 = point1.A2 - point2.A2;
  const dB1 = point1.B1 - point2.B1;
  const dB2 = point1.B2 - point2.B2;
  
  return Math.sqrt(dG*dG + dA1*dA1 + dA2*dA2 + dB1*dB1 + dB2*dB2);
}

/**
 * Find the nearest trial match from the historical test cases
 * @param {number} G - Calibration offset G
 * @param {number} A1 - Measurement at position A1
 * @param {number} A2 - Measurement at position A2 (-90 degrees)
 * @param {number} B1 - Measurement at position B1 (+90 degrees)
 * @param {number} B2 - Measurement at position B2
 * @returns {Object} Nearest trial with metadata, distance, and recommendations
 */
function findNearestTrial(G, A1, A2, B1, B2) {
  const userInput = { G, A1, A2, B1, B2 };
  
  let minDistance = Infinity;
  let nearestTrial = null;
  let allDistances = [];
  
  // Search through all 12 trials
  for (const trial of trialsData.trials) {
    const trialPoint = {
      G: trial.input.calibration_offset_G,
      A1: trial.measurements.A1,
      A2: trial.measurements.A2,
      B1: trial.measurements.B1,
      B2: trial.measurements.B2
    };
    
    const distance = euclideanDistance(userInput, trialPoint);
    
    allDistances.push({
      trial_number: trial.trial_number,
      distance: distance,
      trial: trial
    });
    
    if (distance < minDistance) {
      minDistance = distance;
      nearestTrial = trial;
    }
  }
  
  // Sort all trials by distance for additional context
  allDistances.sort((a, b) => a.distance - b.distance);
  
  // Extract key information from the nearest trial
  const result = {
    match: {
      trial_number: nearestTrial.trial_number,
      date: nearestTrial.date,
      distance: minDistance
    },
    input_comparison: {
      user: userInput,
      trial: {
        G: nearestTrial.input.calibration_offset_G,
        A1: nearestTrial.measurements.A1,
        A2: nearestTrial.measurements.A2,
        B1: nearestTrial.measurements.B1,
        B2: nearestTrial.measurements.B2
      }
    },
    measurements: {
      average: nearestTrial.measurements.average,
      variance: nearestTrial.measurements.variance,
      a2_b1_difference: nearestTrial.measurements.a2_b1_difference,
      symmetry_difference: nearestTrial.measurements.symmetry_difference
    },
    quality_metrics: {
      variance_acceptable: nearestTrial.quality_assessment.variance_acceptable,
      rotation_match_acceptable: nearestTrial.quality_assessment.rotation_match_acceptable,
      symmetry_acceptable: nearestTrial.quality_assessment.symmetry_acceptable,
      overall_quality: nearestTrial.quality_assessment.overall_quality
    },
    centerline_offsets: {
      TZ: nearestTrial.outputs.TZ,
      AY: nearestTrial.outputs.AY,
      AZ: nearestTrial.outputs.AZ
    },
    quality_thresholds: trialsData.measurement_protocol.quality_criteria,
    top_3_matches: allDistances.slice(0, 3).map(d => ({
      trial_number: d.trial_number,
      distance: d.distance,
      overall_quality: d.trial.quality_assessment.overall_quality,
      G: d.trial.input.calibration_offset_G
    }))
  };
  
  return result;
}

/**
 * Get summary statistics about all trials
 * @returns {Object} Statistics about the trial database
 */
function getTrialStatistics() {
  const stats = {
    total_trials: trialsData.metadata.total_trials,
    quality_distribution: {
      excellent: 0,
      good: 0,
      fair: 0,
      poor: 0
    },
    G_range: {
      min: Infinity,
      max: -Infinity
    },
    measurement_ranges: {
      A1: { min: Infinity, max: -Infinity },
      A2: { min: Infinity, max: -Infinity },
      B1: { min: Infinity, max: -Infinity },
      B2: { min: Infinity, max: -Infinity }
    }
  };
  
  for (const trial of trialsData.trials) {
    // Count quality distribution
    stats.quality_distribution[trial.quality_assessment.overall_quality]++;
    
    // Track G range
    const G = trial.input.calibration_offset_G;
    if (G < stats.G_range.min) stats.G_range.min = G;
    if (G > stats.G_range.max) stats.G_range.max = G;
    
    // Track measurement ranges
    const m = trial.measurements;
    for (const key of ['A1', 'A2', 'B1', 'B2']) {
      if (m[key] < stats.measurement_ranges[key].min) {
        stats.measurement_ranges[key].min = m[key];
      }
      if (m[key] > stats.measurement_ranges[key].max) {
        stats.measurement_ranges[key].max = m[key];
      }
    }
  }
  
  return stats;
}

/**
 * Validate user input against known trial ranges
 * @param {number} G - Calibration offset G
 * @param {number} A1 - Measurement at position A1
 * @param {number} A2 - Measurement at position A2
 * @param {number} B1 - Measurement at position B1
 * @param {number} B2 - Measurement at position B2
 * @returns {Object} Validation result with warnings
 */
function validateInput(G, A1, A2, B1, B2) {
  const stats = getTrialStatistics();
  const warnings = [];
  
  if (G < stats.G_range.min || G > stats.G_range.max) {
    warnings.push(`G=${G} is outside historical range [${stats.G_range.min}, ${stats.G_range.max}]`);
  }
  
  const measurements = { A1, A2, B1, B2 };
  for (const [key, value] of Object.entries(measurements)) {
    const range = stats.measurement_ranges[key];
    if (value < range.min || value > range.max) {
      warnings.push(`${key}=${value} is outside historical range [${range.min}, ${range.max}]`);
    }
  }
  
  return {
    valid: warnings.length === 0,
    warnings: warnings,
    note: warnings.length > 0 ? 'Input outside training data range - extrapolation may be less accurate' : 'Input within training data range'
  };
}

// Export functions
module.exports = {
  findNearestTrial,
  getTrialStatistics,
  validateInput,
  trialsData
};

// CLI interface when run directly
if (require.main === module) {
  const args = process.argv.slice(2);
  
  if (args.length === 0) {
    console.log('Nearest-Neighbor Trial Search - Hurco 4th Axis Calibration');
    console.log('\nUsage:');
    console.log('  node nearestTrial.js <G> <A1> <A2> <B1> <B2>');
    console.log('\nExample:');
    console.log('  node nearestTrial.js 0.5 0.49 0.49 0.49 0.53');
    console.log('\nStatistics:');
    console.log('  node nearestTrial.js --stats');
    console.log('');
    
    const stats = getTrialStatistics();
    console.log('Database Info:');
    console.log(`  Total trials: ${stats.total_trials}`);
    console.log(`  Quality distribution:`, stats.quality_distribution);
    console.log(`  G range: [${stats.G_range.min}, ${stats.G_range.max}]`);
    console.log('');
    process.exit(0);
  }
  
  if (args[0] === '--stats') {
    const stats = getTrialStatistics();
    console.log(JSON.stringify(stats, null, 2));
    process.exit(0);
  }
  
  if (args.length !== 5) {
    console.error('Error: Expected 5 arguments (G, A1, A2, B1, B2)');
    process.exit(1);
  }
  
  const [G, A1, A2, B1, B2] = args.map(parseFloat);
  
  if ([G, A1, A2, B1, B2].some(isNaN)) {
    console.error('Error: All arguments must be valid numbers');
    process.exit(1);
  }
  
  // Validate input
  const validation = validateInput(G, A1, A2, B1, B2);
  
  console.log('\n=== Nearest-Neighbor Trial Search ===\n');
  console.log('User Input:', { G, A1, A2, B1, B2 });
  console.log('\nValidation:', validation.note);
  if (validation.warnings.length > 0) {
    console.log('Warnings:');
    validation.warnings.forEach(w => console.log(`  - ${w}`));
  }
  
  // Find nearest trial
  const result = findNearestTrial(G, A1, A2, B1, B2);
  
  console.log('\n--- Nearest Match ---');
  console.log(`Trial #${result.match.trial_number} (${result.match.date})`);
  console.log(`Euclidean Distance: ${result.match.distance.toFixed(4)}`);
  
  console.log('\n--- Trial Input ---');
  console.log(result.input_comparison.trial);
  
  console.log('\n--- Quality Metrics ---');
  console.log(`Overall Quality: ${result.quality_metrics.overall_quality.toUpperCase()}`);
  console.log(`Variance: ${result.measurements.variance} (acceptable: ${result.quality_metrics.variance_acceptable})`);
  console.log(`Rotation Match (A2-B1): ${result.measurements.a2_b1_difference} (acceptable: ${result.quality_metrics.rotation_match_acceptable})`);
  console.log(`Symmetry Difference: ${result.measurements.symmetry_difference} (acceptable: ${result.quality_metrics.symmetry_acceptable})`);
  
  console.log('\n--- Centerline Offsets ---');
  console.log(`TZ (Part Kinematics Z Reference): ${result.centerline_offsets.TZ} mm`);
  console.log(`AY (Rotary Centerline Y): ${result.centerline_offsets.AY} mm`);
  console.log(`AZ (Rotary Centerline Z): ${result.centerline_offsets.AZ} mm`);
  
  console.log('\n--- Top 3 Matches ---');
  result.top_3_matches.forEach((match, idx) => {
    console.log(`${idx + 1}. Trial #${match.trial_number} (G=${match.G}) - Distance: ${match.distance.toFixed(4)} - Quality: ${match.overall_quality}`);
  });
  
  console.log('\n');
}
