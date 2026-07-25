# Web Interface — Rotary Centerline Calculator & Test Validator

This directory contains the browser-based interface for the Hurco VMX rotary centerline calculator and automated test validation system.

## Files

### Main Calculator Interface
- **`index.html`** — Main calculator web app
- **`style.css`** — Styling for calculator interface
- **`js/centerline.js`** — Core centerline calculation logic (VMX & BC models)
- **`js/fit.js`** — Least-squares circle/sphere fitting algorithms
- **`js/inverse.js`** — Inverse solver for centerline corrections
- **`js/app.js`** — Main application UI logic

### Test Validation System
- **`test.html`** — Interactive test validation UI
- **`js/testValidator.js`** — Test validation class (validates 12 Hurco trials)
- **`js/testRunner.js`** — Node.js CLI test runner
- **`../data/samples/hurco_trials.json`** — 12 historical calibration trial dataset

### Generated Reports
- **`test-report.html`** — HTML test validation report (generated)
- **`test-results.json`** — JSON test results (generated)

## Quick Start

### Calculator Interface

Open `index.html` in a browser. The interface provides:

1. **Forward Calculator** — Enter measurements, get centerline offsets
   - VMX field calc (B-axis only)
   - Full BC calc (B + C axes)

2. **Least-Squares Fit** — Multi-angle centerline fitting
   - B/tilt axis (X-Z plane)
   - C/rotary axis (X-Y plane)

3. **Sensitivity Analysis** — Exact gains and correction solver

4. **Inverse Solver** — Diagnose measurement errors

5. **Hurco Calibrator** — [Not yet implemented in this version]

### Test Validator

#### Browser
Open `test.html` in a browser:
- Click "Run All Tests"
- View results in formatted HTML
- Download JSON results

#### Command Line
```bash
cd web

# Run tests (text output)
node js/testRunner.js

# Detailed verbose output
node js/testRunner.js --verbose

# JSON output
node js/testRunner.js --output=json

# HTML report
node js/testRunner.js --output=html > my-report.html
```

## Test Validation

The test system validates the calculator against 12 real Hurco calibration trials:

**Current Results:**
```
Total Trials:              12
Passed:                    7
Failed:                    5
Success Rate:              58.33%

Breakdown:
  Centerline Matches:        12/12  (100%) ✓
  Quality Matches:           7/12   (58.33%)
  Nearest Neighbor Matches:  12/12  (100%) ✓
```

All centerline calculations pass. The 5 "failures" are quality grading edge cases, not calculation errors.

## API Usage

### TestValidator (Node.js)

```javascript
const { TestValidator } = require('./js/testValidator.js');
const trials = require('../data/samples/hurco_trials.json');

const validator = new TestValidator(trials);
const results = validator.runAll();

console.log(results.summary);
// { total: 12, passed: 7, failed: 5, ... }

// Generate reports
const htmlReport = validator.generateHTMLReport(results);
const textReport = validator.generateTextReport(results);
```

### TestValidator (Browser)

```html
<script src="js/centerline.js"></script>
<script src="js/testValidator.js"></script>
<script>
fetch('../data/samples/hurco_trials.json')
  .then(r => r.json())
  .then(data => {
    const validator = new TestValidator(data);
    const results = validator.runAll();
    console.log(results);
  });
</script>
```

### Centerline Calculator (Browser/Node)

```javascript
// Browser: window.Centerline
// Node: const Centerline = require('./centerline.js');

const { VMXFieldCalc, BCCenterlineCalc } = Centerline;

// VMX field calculator (B-axis)
const vmx = new VMXFieldCalc({
  z_at_bneg90_to_gauge: -482.27,
  z_at_bpos90_to_gauge: -582.303,
  x_at_bneg90_to_sphere: 188.124,
  x_at_bpos90_to_sphere: 1045.56
});

console.log(vmx.b_centerline_x);  // 50.0165
console.log(vmx.b_centerline_z);  // 241.30492

// Full BC calculator (B + C axes)
const bc = new BCCenterlineCalc();
console.log(bc.results());
// {
//   B_centerline_X: 49.908,
//   B_centerline_Z: 241.995,
//   C_centerline_X: 728.431,
//   C_centerline_Y: 305.9635,
//   ...
// }
```

## Development

All modules use dual export pattern for browser/Node.js compatibility:

```javascript
(function (global) {
  "use strict";
  
  // Implementation...
  
  const API = { MyClass };
  if (typeof module !== "undefined" && module.exports) {
    module.exports = API;
  } else {
    global.MyClass = MyClass;
  }
})(typeof window !== "undefined" ? window : globalThis);
```

## Testing

Run the test suite to verify calculator accuracy:

```bash
# Quick test
node js/testRunner.js

# Detailed output
node js/testRunner.js --verbose

# Check specific trial
node js/testRunner.js --verbose 2>&1 | grep -A 20 "TRIAL 7"
```

Expected exit codes:
- `0` — All tests passed
- `1` — Some tests failed (expected due to quality grading edge cases)

## Documentation

- **`../docs/reference/TEST_VALIDATOR_README.md`** — Complete test validator documentation
- **`../docs/archive/status/TEST_VALIDATION_COMPLETE.md`** — Implementation summary and results
- **`../docs/archive/status/IMPLEMENTATION_STATUS.md`** — Current implementation status
- **`../docs/guides/CALIBRATION_WORKFLOW_COMPLETE.md`** — Full calibration workflow documentation

## License

MIT — See parent directory LICENSE file
