#!/usr/bin/env node
/**
 * testRunner.js — Node.js test runner for Hurco trial validation
 * 
 * Usage:
 *   node testRunner.js
 *   node testRunner.js --verbose
 *   node testRunner.js --output=json
 *   node testRunner.js --output=html > report.html
 */

const fs = require('fs');
const path = require('path');

// Parse command line arguments
const args = process.argv.slice(2);
const verbose = args.includes('--verbose') || args.includes('-v');
const outputFormat = args.find(a => a.startsWith('--output='))?.split('=')[1] || 'text';

// Load modules
const { TestValidator } = require('./testValidator.js');

// Load trial data
const trialDataPath = path.join(__dirname, '..', 'hurco_trials.json');

if (!fs.existsSync(trialDataPath)) {
  console.error('Error: hurco_trials.json not found');
  console.error('Expected path:', trialDataPath);
  process.exit(1);
}

const trialData = JSON.parse(fs.readFileSync(trialDataPath, 'utf8'));

// Run tests
console.error('Loading trial data...');
console.error(`Found ${trialData.trials.length} trials`);
console.error('Running validation tests...\n');

const validator = new TestValidator(trialData);
const results = validator.runAll();

// Output based on format
if (outputFormat === 'json') {
  console.log(JSON.stringify(results, null, 2));
} else if (outputFormat === 'html') {
  const htmlReport = validator.generateHTMLReport(results);
  const fullHTML = `
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Test Validation Report</title>
<style>
  body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; max-width: 1200px; margin: 0 auto; padding: 20px; background: #f5f5f5; }
  h2, h3, h4, h5 { color: #333; }
  .test-report { background: white; padding: 30px; border-radius: 8px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }
  .timestamp { color: #666; font-size: 14px; font-style: italic; }
  .summary { background: #f8f9fa; padding: 20px; border-radius: 6px; margin: 20px 0; }
  .summary-table { width: 100%; border-collapse: collapse; }
  .summary-table td { padding: 8px 12px; border-bottom: 1px solid #dee2e6; }
  .summary-table td:first-child { font-weight: 600; }
  .pass { color: #28a745; font-weight: bold; }
  .fail { color: #dc3545; font-weight: bold; }
  .trial-result { border: 2px solid #dee2e6; border-radius: 6px; padding: 20px; margin-bottom: 20px; }
  .trial-result.pass { border-left: 6px solid #28a745; }
  .trial-result.fail { border-left: 6px solid #dc3545; }
  .trial-result h4 { display: flex; justify-content: space-between; }
  .status { font-size: 14px; padding: 4px 12px; border-radius: 4px; font-weight: bold; }
  .status.pass { background: #d4edda; color: #155724; }
  .status.fail { background: #f8d7da; color: #721c24; }
  .test-section { margin: 15px 0; padding: 15px; background: #f8f9fa; border-radius: 4px; }
  .details-table { width: 100%; border-collapse: collapse; font-size: 14px; }
  .details-table td { padding: 6px 10px; border-bottom: 1px solid #dee2e6; }
  .details-table tr.pass { background: #d4edda; }
  .details-table tr.fail { background: #f8d7da; }
</style>
</head>
<body>
${htmlReport}
</body>
</html>
  `.trim();
  console.log(fullHTML);
} else {
  // Text format (default)
  const textReport = validator.generateTextReport(results);
  console.log(textReport);
  
  if (verbose) {
    console.log('\n\n─────────────────────────────────────────────────────────');
    console.log('DETAILED RESULTS (VERBOSE MODE)');
    console.log('─────────────────────────────────────────────────────────\n');
    
    results.trials.forEach(trial => {
      console.log(`\n═══ TRIAL ${trial.trial_number} ═══`);
      console.log(`Calibration Offset: ${trial.calibration_offset} mm`);
      console.log(`Date: ${trial.date}`);
      console.log(`Overall Status: ${trial.overall_pass ? 'PASS' : 'FAIL'}`);
      
      console.log('\n--- Centerline Test ---');
      console.log(`Status: ${trial.centerline_test.pass ? 'PASS' : 'FAIL'}`);
      if (trial.centerline_test.output_checks) {
        trial.centerline_test.output_checks.forEach(check => {
          console.log(`  ${check.parameter}: ${check.pass ? '✓' : '✗'} Expected=${check.expected.toFixed(3)}, Nominal=${check.nominal.toFixed(3)}, Error=${check.error.toFixed(6)}`);
        });
      }
      
      console.log('\n--- Quality Test ---');
      console.log(`Status: ${trial.quality_test.pass ? 'PASS' : 'FAIL'}`);
      console.log(`  Variance: ${trial.quality_test.matches.variance ? '✓' : '✗'}`);
      console.log(`  Rotation Match: ${trial.quality_test.matches.rotation_match ? '✓' : '✗'}`);
      console.log(`  Symmetry: ${trial.quality_test.matches.symmetry ? '✓' : '✗'}`);
      console.log(`  Overall Quality: ${trial.quality_test.calculated_quality.overall_quality} (expected: ${trial.quality_test.expected_quality.overall_quality})`);
      
      console.log('\n--- Nearest Neighbor Test ---');
      console.log(`Status: ${trial.nearest_neighbor_test.pass ? 'PASS' : 'FAIL'}`);
      console.log(`  Expected Index: ${trial.nearest_neighbor_test.expected_index}`);
      console.log(`  Found Index: ${trial.nearest_neighbor_test.found_index}`);
      console.log(`  Distance: ${trial.nearest_neighbor_test.distance.toFixed(6)}`);
      console.log('  Top 3 Nearest:');
      trial.nearest_neighbor_test.nearest_trials.slice(0, 3).forEach((nt, i) => {
        console.log(`    ${i+1}. Trial ${nt.trial_number} (index ${nt.index}): distance=${nt.distance}`);
      });
    });
  }
}

// Exit with appropriate code
const exitCode = results.summary.failed === 0 ? 0 : 1;
if (outputFormat !== 'json' && outputFormat !== 'html') {
  console.error(`\n${results.summary.failed > 0 ? '✗' : '✓'} Tests completed: ${results.summary.passed}/${results.summary.total} passed`);
}
process.exit(exitCode);
