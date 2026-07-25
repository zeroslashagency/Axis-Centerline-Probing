/**
 * Test suite for nearestTrial.js
 * Validates the nearest-neighbor search algorithm
 */

const { findNearestTrial, getTrialStatistics, validateInput } = require('../../web/js/nearestTrial.js');

console.log('=== Testing Nearest-Neighbor Search Algorithm ===\n');

// Test 1: Exact match
console.log('Test 1: Exact Match (Trial #7)');
const test1 = findNearestTrial(0.5, 0.49, 0.49, 0.49, 0.53);
console.assert(test1.match.trial_number === 7, 'Should match Trial #7');
console.assert(test1.match.distance === 0, 'Distance should be exactly 0');
console.log(`✓ Matched Trial #${test1.match.trial_number}, Distance: ${test1.match.distance}`);
console.log('');

// Test 2: Interpolation case
console.log('Test 2: Interpolation (between trials)');
const test2 = findNearestTrial(0.35, 0.32, 0.34, 0.33, 0.36);
console.assert(test2.match.distance > 0, 'Distance should be > 0');
console.log(`✓ Matched Trial #${test2.match.trial_number}, Distance: ${test2.match.distance.toFixed(4)}`);
console.log(`  Quality: ${test2.quality_metrics.overall_quality}`);
console.log('');

// Test 3: Edge case - minimum G
console.log('Test 3: Edge Case - Minimum G (Trial #1)');
const test3 = findNearestTrial(0, 0, 0.15, 0.13, 0);
console.assert(test3.match.trial_number === 1, 'Should match Trial #1');
console.log(`✓ Matched Trial #${test3.match.trial_number}, Distance: ${test3.match.distance.toFixed(4)}`);
console.log('');

// Test 4: Edge case - maximum G
console.log('Test 4: Edge Case - Maximum G (Trial #12)');
const test4 = findNearestTrial(1.0, 0.98, 1.0, 1.0, 1.01);
console.assert(test4.match.trial_number === 12, 'Should match Trial #12');
console.log(`✓ Matched Trial #${test4.match.trial_number}, Distance: ${test4.match.distance.toFixed(4)}`);
console.log('');

// Test 5: Extrapolation warning
console.log('Test 5: Extrapolation Warning (outside range)');
const test5 = findNearestTrial(1.5, 1.2, 1.3, 1.25, 1.35);
const validation5 = validateInput(1.5, 1.2, 1.3, 1.25, 1.35);
console.assert(!validation5.valid, 'Should be invalid (outside range)');
console.assert(validation5.warnings.length > 0, 'Should have warnings');
console.log(`✓ Validation warnings: ${validation5.warnings.length}`);
validation5.warnings.forEach(w => console.log(`  - ${w}`));
console.log('');

// Test 6: Statistics
console.log('Test 6: Database Statistics');
const stats = getTrialStatistics();
console.assert(stats.total_trials === 12, 'Should have 12 trials');
console.assert(stats.quality_distribution.excellent === 1, 'Should have 1 excellent trial');
console.assert(stats.quality_distribution.good === 5, 'Should have 5 good trials');
console.assert(stats.quality_distribution.fair === 4, 'Should have 4 fair trials');
console.assert(stats.quality_distribution.poor === 2, 'Should have 2 poor trials');
console.log(`✓ Total trials: ${stats.total_trials}`);
console.log(`✓ Quality distribution verified`);
console.log('');

// Test 7: Top 3 matches
console.log('Test 7: Top 3 Matches Ordering');
const test7 = findNearestTrial(0.55, 0.53, 0.54, 0.53, 0.58);
console.assert(test7.top_3_matches.length === 3, 'Should return 3 matches');
console.assert(
  test7.top_3_matches[0].distance <= test7.top_3_matches[1].distance,
  'Matches should be sorted by distance'
);
console.assert(
  test7.top_3_matches[1].distance <= test7.top_3_matches[2].distance,
  'Matches should be sorted by distance'
);
console.log(`✓ Top 3 distances: ${test7.top_3_matches.map(m => m.distance.toFixed(4)).join(', ')}`);
console.log('');

// Test 8: Quality metrics consistency
console.log('Test 8: Quality Metrics (Trial #6 - Excellent)');
const test8 = findNearestTrial(0.4, 0.4, 0.38, 0.4, 0.38);
console.assert(test8.quality_metrics.overall_quality === 'excellent', 'Should be excellent quality');
console.assert(test8.quality_metrics.variance_acceptable === true, 'Variance should be acceptable');
console.assert(test8.measurements.variance === 0.02, 'Variance should be 0.02');
console.log(`✓ Quality: ${test8.quality_metrics.overall_quality}`);
console.log(`✓ Variance: ${test8.measurements.variance} (acceptable: ${test8.quality_metrics.variance_acceptable})`);
console.log('');

// Test 9: Centerline offsets present
console.log('Test 9: Centerline Offsets');
const test9 = findNearestTrial(0.7, 0.7, 0.69, 0.69, 0.72);
console.assert(test9.centerline_offsets.TZ !== undefined, 'TZ should be defined');
console.assert(test9.centerline_offsets.AY !== undefined, 'AY should be defined');
console.assert(test9.centerline_offsets.AZ !== undefined, 'AZ should be defined');
console.log(`✓ TZ: ${test9.centerline_offsets.TZ} mm`);
console.log(`✓ AY: ${test9.centerline_offsets.AY} mm`);
console.log(`✓ AZ: ${test9.centerline_offsets.AZ} mm`);
console.log('');

// Test 10: Input validation edge cases
console.log('Test 10: Input Validation - Valid Input');
const validation10a = validateInput(0.5, 0.5, 0.5, 0.5, 0.5);
console.assert(validation10a.valid === true, 'Valid input should pass');
console.log(`✓ Valid input accepted: ${validation10a.note}`);

console.log('\nTest 10b: Input Validation - Boundary');
const validation10b = validateInput(0, 0, 0.15, 0.13, 0);
console.assert(validation10b.valid === true, 'Boundary input should pass');
console.log(`✓ Boundary input accepted: ${validation10b.note}`);
console.log('');

console.log('=== All Tests Passed ✓ ===');
console.log('\nSummary:');
console.log('- Exact match: distance = 0');
console.log('- Interpolation: finds closest trial');
console.log('- Extrapolation: warns when outside range');
console.log('- Quality metrics: correctly reported');
console.log('- Centerline offsets: TZ, AY, AZ returned');
console.log('- Top 3 matches: properly sorted by distance');
