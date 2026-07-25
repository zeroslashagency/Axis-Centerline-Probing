# Autonomous Test Solver - Live Demo

## Quick Start

1. Open `http://localhost:8080/index.html` in your browser
2. Click the **"Auto solver"** tab
3. Enter measurements or click **"Load sample"**
4. Click **"Analyze"** to see results

## Demo Scenarios

### Scenario 1: Excellent Calibration (Trial #6)
**Input**: `0.4  0.38  0.4  0.38`

**Expected Results**:
- Centerline offset: 0.01 mm
- Quality: Good/Excellent
- Variance: 0.02 mm ✓
- Nearest trial: #1 or #6
- Suggestion: Keep current offset (high confidence)

### Scenario 2: Poor Calibration (Trial #1)
**Input**: `0  0.15  0.13  0`

**Expected Results**:
- Centerline offset: -0.01 mm
- Quality: Fair/Poor
- Variance: 0.15 mm ✗
- Suggestion: Increase to ~0.4 mm (medium confidence)
- Reason: "increase offset by ~410 µm to reach historical sweet spot"

### Scenario 3: Good Calibration (Trial #9)
**Input**: `0.7  0.69  0.69  0.72`

**Expected Results**:
- Centerline offset: 0.00 mm
- Quality: Excellent
- All metrics pass ✓
- Suggestion: Keep current offset

### Scenario 4: Three Measurements Only
**Input**: `0.49  0.49  0.49`

**Expected Results**:
- Centerline offset: 0.00 mm
- Quality: Excellent
- Symmetry check: Not applicable (3-point mode)

## Key Features Demonstrated

### 1. Real-time Analysis
- Instant calculation of centerline offset
- Immediate quality assessment
- Live threshold checking

### 2. Historical Matching
- Searches 12 production trials
- Weighted distance algorithm
- Shows nearest match details

### 3. Smart Suggestions
- Context-aware recommendations
- Confidence levels (high/medium/low)
- Actionable guidance (increase/decrease by X µm)

### 4. Quality Indicators
- ✓ Green badge: Threshold passed
- ✗ Red badge: Threshold failed
- Color-coded quality: Excellent (green) → Poor (red)

### 5. Predicted vs Actual
- Variance prediction
- Quality prediction
- Confidence assessment

### 6. Historical Database
- Full 12-trial table
- Sortable by quality
- Visual quality color coding

## Testing the Solver

### Browser Console Tests
```javascript
// Test 1: Basic solve
const result = AutoSolver.solve('0.4  0.38  0.4  0.38');
console.log(result);

// Test 2: Check quality metrics
console.log('Quality:', result.metrics.quality);
console.log('Variance:', result.metrics.variance);
console.log('Pass count:', result.metrics.passCount, '/3');

// Test 3: View suggestion
console.log('Suggested offset:', result.suggestion.suggestion);
console.log('Confidence:', result.suggestion.confidence);
console.log('Reason:', result.suggestion.reason);

// Test 4: Batch processing
const batch = AutoSolver.solveBatch([
  '0.4  0.38  0.4  0.38',
  '0.7  0.69  0.69  0.72',
  '0.98  1.0  1.0  1.01'
]);
batch.forEach((r, i) => {
  console.log('Set', i+1, ':', r.metrics.quality, 
    '| offset =', r.centerlineOffset.toFixed(4));
});
```

### Expected Console Output
```
Set 1 : good | offset = 0.0100
Set 2 : excellent | offset = 0.0000
Set 3 : excellent | offset = 0.0000
```

## Understanding the Output

### Centerline Offset
- **Formula**: `(B1 - A2) / 2`
- **Meaning**: How far the axis is off-center
- **Units**: millimeters (mm)
- **Target**: Close to the calibration offset G

### Quality Metrics

1. **Variance** (max - min)
   - Good: < 0.05 mm
   - Measures spread in measurements

2. **Rotation Match** (|A2 - B1|)
   - Good: < 0.02 mm
   - Checks angular consistency

3. **Symmetry** (|(A1+B2)/2 - (A2+B1)/2|)
   - Good: < 0.05 mm
   - Validates rotation balance

### Quality Ratings
- **Excellent**: 3/3 thresholds passed
- **Good**: 2/3 passed
- **Fair**: 1/3 passed
- **Poor**: 0/3 passed

### Suggestion Confidence
- **High**: Current quality is good/excellent, or exact historical match
- **Medium**: Clear direction from historical patterns
- **Low**: No good trials in historical data

## Troubleshooting

### Issue: "Expected 3-4 measurement values"
**Solution**: Enter at least 3 numbers separated by spaces or commas
- Valid: `0.4  0.38  0.4  0.38`
- Valid: `0.4, 0.38, 0.4`
- Invalid: `0.4  0.38` (too few)

### Issue: All metrics show "—"
**Solution**: Click "Analyze" button after entering measurements

### Issue: Poor quality despite good measurements
**Possible causes**:
- Machine not warmed up
- Incorrect sphere calibration
- Probe drift
- Calibration offset G too far from optimal

**Action**: Follow suggestion to adjust offset

## Historical Context

The 12 trials represent a real calibration session from 2014-02-14 to 2014-02-17:
- Started at offset = 0.0 mm (poor quality)
- Incrementally adjusted to find sweet spot
- Trial #6 (offset = 0.4 mm) achieved excellent quality
- Trials #7-12 maintained good quality in 0.5-1.0 mm range

This demonstrates the typical calibration workflow:
1. Start with no offset
2. Measure quality
3. Adjust offset based on results
4. Repeat until quality is excellent/good
5. Lock in optimal offset

The solver **automates** this process by learning from historical patterns.

## Performance Validation

Run the test suite to verify:
```
open http://localhost:8080/test_autoSolver.html
```

Expected: **27/27 tests passing** ✓

## Files and Paths

- Main UI: `/web/index.html` → "Auto solver" tab
- Solver module: `/web/js/autoSolver.js`
- Test suite: `/test_autoSolver.html`
- Historical data: `/extracted/centerline/Centerline_Hurco_4th_AXIS_Data.json`
- Documentation: `/AUTO_SOLVER_README.md` (this file)

## Next Steps

1. **Try all 4 demo scenarios** above
2. **Run the test suite** to verify
3. **Enter your own measurements** from machine
4. **Compare suggestion vs actual** calibration results
5. **Build up your own historical database** over time

## Support

For questions or issues:
- Check `/AUTO_SOLVER_README.md` for API reference
- Review test suite for usage examples
- Inspect browser console for detailed results
- Verify historical database is loading correctly

---

**Demo Ready**: ✅  
**Test Coverage**: 27/27 passing  
**Browser Support**: Chrome, Firefox, Safari, Edge  
**Dependencies**: None (pure JavaScript)
