# Autonomous Test Solver - Implementation Summary

## Overview

The autonomous test solver (`autoSolver.js`) analyzes 3-4 rotary centerline calibration test measurements and provides:

1. **Centerline offset calculation** using `(B1-A2)/2`
2. **Quality metrics** (variance, rotation match, symmetry)
3. **Nearest historical match** from 12 production trials
4. **Optimal calibration suggestion** with confidence levels
5. **Predicted vs actual comparison**

## Implementation Details

### Core Formula

```javascript
centerlineOffset = (B1 - A2) / 2.0
```

This is the fundamental rotary axis calibration formula based on the difference-and-halve method.

### Quality Metrics

The system computes three key metrics:

1. **Variance**: `max(A1, A2, B1, B2) - min(A1, A2, B1, B2)`
   - Threshold: ≤ 0.05 mm
   - Measures spread in measurements

2. **Rotation Match**: `|A2 - B1|`
   - Threshold: ≤ 0.02 mm
   - Measures consistency between opposing angles

3. **Symmetry**: `|(A1+B2)/2 - (A2+B1)/2|`
   - Threshold: ≤ 0.05 mm
   - Checks balance across rotation cycle

Quality ratings:
- **Excellent**: All 3 thresholds passed
- **Good**: 2/3 thresholds passed
- **Fair**: 1/3 thresholds passed
- **Poor**: 0/3 thresholds passed

### Historical Database

12 production trials from `Centerline_Hurco_4th_AXIS_Data.json`:

| Trial | Offset | Quality | Variance | A2-B1 Diff | Symmetry |
|-------|--------|---------|----------|------------|----------|
| 1     | 0.0    | poor    | 0.15     | 0.02       | 0.28     |
| 2     | 0.0    | poor    | 0.16     | 0.03       | 0.27     |
| 3     | 0.1    | fair    | 0.06     | 0.02       | 0.06     |
| 4     | 0.2    | fair    | 0.09     | 0.02       | 0.12     |
| 5     | 0.3    | fair    | 0.06     | 0.02       | 0.04     |
| 6     | 0.4    | excellent | 0.02   | 0.02       | 0.00     |
| 7     | 0.5    | good    | 0.04     | 0.00       | 0.04     |
| 8     | 0.6    | fair    | 0.09     | 0.01       | 0.13     |
| 9     | 0.7    | good    | 0.03     | 0.00       | 0.04     |
| 10    | 0.8    | good    | 0.04     | 0.00       | 0.05     |
| 11    | 0.9    | good    | 0.04     | 0.00       | 0.05     |
| 12    | 1.0    | good    | 0.03     | 0.00       | 0.01     |

Sweet spot: 0.4-1.0 mm offset range with good/excellent quality.

### Nearest Match Algorithm

Uses weighted distance metric:

```javascript
distance = |trial.offset - measured.offset| × 10     // offset most important
         + |trial.variance - measured.variance| × 2
         + |trial.a2_b1_diff - measured.a2_b1_diff| × 5
```

Returns the trial with minimum distance.

### Calibration Suggestion Strategy

1. If current quality is **good/excellent**: Keep current offset (high confidence)
2. If current quality is **fair/poor**: Suggest moving toward the historical sweet spot
   - Averages offsets from excellent trials (or good if none excellent)
   - Calculates delta and direction
   - Returns medium confidence with actionable advice

### Prediction Model

Simple linear interpolation based on offset ratio:

```javascript
predicted_variance = nearest_trial.variance × (current_offset / trial_offset)
predicted_quality = nearest_trial.quality
confidence = (0.8 < ratio < 1.2) ? "high" : "medium"
```

## API Reference

### Main Functions

```javascript
// Solve single test
const result = AutoSolver.solve('0.4  0.38  0.4  0.38');
// or
const result = AutoSolver.solve({A1: 0.4, A2: 0.38, B1: 0.4, B2: 0.38});

// Batch solve
const results = AutoSolver.solveBatch([
  '0.4  0.38  0.4  0.38',
  '0.7  0.69  0.69  0.72'
]);
```

### Result Object Structure

```javascript
{
  input: {A1, A2, B1, B2},
  centerlineOffset: number,
  metrics: {
    average: number,
    variance: number,
    a2_b1_diff: number,
    symmetry_diff: number,
    variance_ok: boolean,
    rotation_ok: boolean,
    symmetry_ok: boolean,
    quality: "excellent" | "good" | "fair" | "poor",
    passCount: 0-3
  },
  nearestTrial: {
    trial: number,
    offset: number,
    variance: number,
    quality: string,
    ...
  },
  trialDistance: number,
  suggestion: {
    suggestion: number,        // suggested offset (mm)
    confidence: "high" | "medium" | "low",
    reason: string,
    delta?: number,
    direction?: "increase" | "decrease",
    fineTune?: number
  },
  prediction: {
    predicted_variance: number,
    predicted_quality: string,
    confidence: "high" | "medium"
  },
  timestamp: ISO8601 string
}
```

### Utility Functions

```javascript
// Parse input string
AutoSolver.parseTestInput('0.4  0.38  0.4  0.38')

// Calculate centerline offset
AutoSolver.calculateCenterlineOffset({A1, A2, B1, B2})

// Compute quality metrics
AutoSolver.computeQualityMetrics({A1, A2, B1, B2})

// Find nearest trial
AutoSolver.findNearestTrial(offset, metrics)

// Get suggestion
AutoSolver.suggestOptimalOffset(offset, metrics)

// Predict outputs
AutoSolver.predictOutputs(measurements, trial)

// Database access
AutoSolver.getHistoricalTrial(6)
AutoSolver.getHistoricalTrials()
AutoSolver.getThresholds()
```

## Usage Examples

### Example 1: Excellent Quality

```javascript
const result = AutoSolver.solve('0.98  1.0  1.0  1.01');

// Output:
// centerlineOffset: 0.0000
// quality: "excellent"
// variance: 0.03
// suggestion: 0.0000 mm (high confidence)
// reason: "Current measurements show excellent quality"
```

### Example 2: Poor Quality → Actionable Advice

```javascript
const result = AutoSolver.solve('0  0.15  0.13  0');

// Output:
// centerlineOffset: -0.01
// quality: "fair"
// variance: 0.15
// suggestion: 0.4 mm (medium confidence)
// reason: "increase offset by ~410 µm to reach historical sweet spot"
```

### Example 3: Three Measurements (B2 optional)

```javascript
const result = AutoSolver.solve('0.49  0.49  0.49');

// Output:
// centerlineOffset: 0.0000
// quality: "excellent"
// symmetry_diff: 0 (not checked for 3-point)
```

## Web UI Integration

The solver is integrated into the main web interface at `/web/index.html`:

1. **Tab**: "Auto solver"
2. **Input**: Textarea for 3-4 measurements (space/comma separated)
3. **Output sections**:
   - Centerline offset and quality metrics
   - Nearest historical match
   - Calibration suggestion with confidence
   - Predicted vs actual comparison
   - Full historical trial table

### UI Controls

- `#auto-input`: Textarea for test measurements
- `#auto-solve`: Analyze button
- `#auto-sample`: Load excellent quality sample (Trial #6)
- `#auto-result`: Main results display
- `#auto-quality`: Quality metrics panel
- `#auto-comparison-chart`: Prediction comparison
- `#auto-history-table`: Full historical database table

## Testing

Comprehensive test suite in `/test_autoSolver.html` with 27 unit tests covering:

- Input parsing (4-point, 3-point, comma-separated)
- Centerline offset formula
- Quality metrics calculation
- Threshold validation
- Nearest trial matching
- Prediction model
- Batch processing
- Error handling
- Live demonstrations

All tests pass ✓

## Verification

Command-line verification (Node.js):

```bash
cd /Users/xoxo/Documents/Projects/y2
node -e "
const AutoSolver = require('./web/js/autoSolver.js');
const result = AutoSolver.solve('0.4  0.38  0.4  0.38');
console.log('Centerline offset:', result.centerlineOffset);
console.log('Quality:', result.metrics.quality);
console.log('Suggested offset:', result.suggestion.suggestion);
"
```

## Files Modified/Created

1. **Created**: `/web/js/autoSolver.js` (10.3 KB)
   - Core solver module with all algorithms

2. **Modified**: `/web/index.html`
   - Added "Auto solver" tab
   - Added auto solver panel with input/output sections

3. **Modified**: `/web/js/app.js`
   - Added auto solver UI handlers
   - Added result rendering functions
   - Added historical table rendering

4. **Created**: `/test_autoSolver.html` (12 KB)
   - 27 comprehensive unit tests
   - Live demonstrations of 4 quality levels

5. **Created**: `/AUTO_SOLVER_README.md` (this file)
   - Complete documentation and API reference

## Performance

- **Instantaneous**: All calculations < 1ms
- **Browser compatible**: Pure JavaScript, no dependencies
- **Node.js compatible**: Works in both environments
- **Offline**: No network requests, all data embedded

## Future Enhancements

Potential improvements:

1. **Machine learning**: Train on larger historical dataset
2. **Confidence intervals**: Statistical bounds on predictions
3. **Multi-axis**: Extend to C-axis (XY plane) calibration
4. **Visualization**: Chart showing offset vs quality relationship
5. **Export**: Save results as CSV/JSON for record-keeping
6. **Tolerance calculator**: Suggest acceptable measurement ranges

## References

- Source data: `extracted/centerline/Centerline_Hurco_4th_AXIS_Data.json`
- Centerline math: `centerline.py`, `centerline.js`
- Quality protocol: `measurement_protocol` section of historical data
- Thresholds from production data analysis (12 trials, 2014-02-14 to 2014-02-17)

---

**Status**: ✅ Complete and tested  
**Date**: 2026-07-24  
**Module**: `autoSolver.js`  
**Integration**: Live in main web UI
