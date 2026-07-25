# Nearest-Neighbor Trial Search Algorithm

A JavaScript module for finding the closest matching calibration trial from historical Hurco 4th Axis centerline test data using Euclidean distance in 5-dimensional measurement space.

## Overview

This module analyzes the 12 Hurco trial test cases from `extracted/centerline/Centerline_Hurco_4th_AXIS_Data.json` and provides a nearest-neighbor search algorithm to match user inputs against historical calibration data.

## Features

- **5-Dimensional Euclidean Distance**: Matches trials based on (G, A1, A2, B1, B2) input parameters
- **Quality Metrics**: Returns variance, rotation match, symmetry, and overall quality assessment
- **Centerline Offsets**: Provides TZ, AY, AZ machine parameters from matched trial
- **Input Validation**: Warns when inputs fall outside historical training data range
- **Top-N Matches**: Returns the 3 closest matching trials for context
- **CLI Interface**: Command-line tool for quick lookups

## Installation

```bash
# No installation required - uses Node.js built-in modules
node nearestTrial.js --help
```

## Usage

### Command Line Interface

```bash
# Basic usage
node nearestTrial.js <G> <A1> <A2> <B1> <B2>

# Example: Find nearest trial for G=0.5, measurements (0.49, 0.49, 0.49, 0.53)
node nearestTrial.js 0.5 0.49 0.49 0.49 0.53

# View database statistics
node nearestTrial.js --stats
```

### Programmatic Usage

```javascript
const { findNearestTrial, validateInput, getTrialStatistics } = require('./nearestTrial.js');

// Find nearest matching trial
const result = findNearestTrial(0.5, 0.49, 0.49, 0.49, 0.53);

console.log('Matched Trial:', result.match.trial_number);
console.log('Distance:', result.match.distance);
console.log('Quality:', result.quality_metrics.overall_quality);
console.log('Centerline Offsets:', result.centerline_offsets);

// Validate input before search
const validation = validateInput(0.5, 0.49, 0.49, 0.49, 0.53);
if (!validation.valid) {
  console.warn('Input outside training range:', validation.warnings);
}

// Get database statistics
const stats = getTrialStatistics();
console.log('Total trials:', stats.total_trials);
console.log('Quality distribution:', stats.quality_distribution);
```

## Input Parameters

| Parameter | Description | Historical Range |
|-----------|-------------|------------------|
| **G** | Calibration offset G | [0, 1.0] mm |
| **A1** | Measurement at initial/reference position | [0, 0.98] mm |
| **A2** | Measurement at -90° rotation | [0.15, 1.0] mm |
| **B1** | Measurement at +90° rotation | [0.13, 1.0] mm |
| **B2** | Measurement at final/verification position | [0, 1.01] mm |

## Output Structure

```javascript
{
  match: {
    trial_number: 7,           // Best matching trial ID
    date: "2014-02-16",        // Trial date
    distance: 0.0000           // Euclidean distance
  },
  input_comparison: {
    user: { G, A1, A2, B1, B2 },
    trial: { G, A1, A2, B1, B2 }
  },
  measurements: {
    average: 0.5,              // Average of A1, A2, B1, B2
    variance: 0.04,            // Max - Min
    a2_b1_difference: 0.0,     // |A2 - B1|
    symmetry_difference: 0.04  // |A1 + A2 - B1 - B2|
  },
  quality_metrics: {
    variance_acceptable: true,           // variance <= 0.05
    rotation_match_acceptable: true,     // |A2-B1| <= 0.02
    symmetry_acceptable: true,           // symmetry <= 0.05
    overall_quality: "good"              // excellent/good/fair/poor
  },
  centerline_offsets: {
    TZ: 607.64,                // Part Kinematics Z Reference (mm)
    AY: 280.4,                 // Rotary Centerline Y (mm)
    AZ: 407.668                // Rotary Centerline Z (mm)
  },
  quality_thresholds: {
    variance_threshold: 0.05,
    rotation_match_threshold: 0.02,
    symmetry_threshold: 0.05
  },
  top_3_matches: [
    { trial_number, distance, overall_quality, G },
    ...
  ]
}
```

## Quality Assessment Criteria

Trials are evaluated on three criteria:

1. **Variance Acceptable**: `max(A1,A2,B1,B2) - min(A1,A2,B1,B2) <= 0.05`
2. **Rotation Match Acceptable**: `|A2 - B1| <= 0.02` (symmetry between ±90° rotations)
3. **Symmetry Acceptable**: `|A1 + A2 - B1 - B2| <= 0.05`

**Overall Quality Ratings:**
- **Excellent**: All 3 criteria pass
- **Good**: 2 criteria pass (but not all 3)
- **Fair**: 1 criterion passes
- **Poor**: 0 criteria pass

## Database Statistics

```
Total Trials: 12
Quality Distribution:
  - Excellent: 1 trial (8.3%)
  - Good: 5 trials (41.7%)
  - Fair: 4 trials (33.3%)
  - Poor: 2 trials (16.7%)

G Range: [0, 1.0] mm
Measurement Ranges:
  - A1: [0, 0.98] mm
  - A2: [0.15, 1.0] mm
  - B1: [0.13, 1.0] mm
  - B2: [0, 1.01] mm
```

## Algorithm Details

### Euclidean Distance Formula

```javascript
distance = sqrt(
  (G1 - G2)² +
  (A1₁ - A1₂)² +
  (A2₁ - A2₂)² +
  (B1₁ - B1₂)² +
  (B2₁ - B2₂)²
)
```

All dimensions are equally weighted. The algorithm performs an exhaustive search across all 12 trials (O(n) complexity).

### Validation Logic

- **Interpolation**: Input within historical ranges → high confidence
- **Extrapolation**: Input outside historical ranges → warnings issued, lower confidence

## Examples

### Example 1: Exact Match
```bash
$ node nearestTrial.js 0.5 0.49 0.49 0.49 0.53

Nearest Match: Trial #7
Distance: 0.0000
Quality: GOOD
TZ: 607.64 mm, AY: 280.4 mm, AZ: 407.668 mm
```

### Example 2: Interpolation
```bash
$ node nearestTrial.js 0.35 0.32 0.34 0.33 0.36

Nearest Match: Trial #5
Distance: 0.0949
Quality: FAIR
TZ: 607.661 mm, AY: 280.39 mm, AZ: 407.668 mm
```

### Example 3: Extrapolation Warning
```bash
$ node nearestTrial.js 1.5 1.2 1.3 1.25 1.35

Validation: Input outside training data range
Warnings:
  - G=1.5 is outside historical range [0, 1]
  - A1=1.2 is outside historical range [0, 0.98]
  ... (extrapolation may be less accurate)
```

## Testing

Run the comprehensive test suite:

```bash
node test_nearestTrial.js
```

Tests cover:
- Exact matches (distance = 0)
- Interpolation cases
- Edge cases (min/max G values)
- Extrapolation warnings
- Quality metrics validation
- Centerline offset presence
- Top-N match ordering
- Input validation

## Files

- **nearestTrial.js** - Main module with search algorithm
- **test_nearestTrial.js** - Comprehensive test suite
- **extracted/centerline/Centerline_Hurco_4th_AXIS_Data.json** - Source data (12 trials)

## API Reference

### `findNearestTrial(G, A1, A2, B1, B2)`
Finds the closest matching trial from the database.

**Parameters:**
- `G` (number): Calibration offset G
- `A1`, `A2`, `B1`, `B2` (number): Measurements at four rotation positions

**Returns:** Object with match details, quality metrics, and centerline offsets

### `validateInput(G, A1, A2, B1, B2)`
Validates input against historical data ranges.

**Returns:** `{ valid: boolean, warnings: string[], note: string }`

### `getTrialStatistics()`
Returns summary statistics about the trial database.

**Returns:** Object with trial counts, quality distribution, and measurement ranges

### `trialsData`
Direct access to the raw JSON trial data.

## License

See LICENSE file in project root.

## Related Files

- `inverse_solver.py` - Python inverse kinematics solver
- `CALIBRATION_WORKFLOW_COMPLETE.md` - Full calibration workflow documentation
