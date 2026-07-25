# Hurco Calibrator - Quick Start Guide

## Opening the Interface

### Option 1: Local Web Server (Recommended)
```bash
cd /Users/xoxo/Documents/Projects/y2/web
python3 -m http.server 8080
```
Then open: **http://localhost:8080**

### Option 2: Direct File Open
Open `web/index.html` directly in your browser (some features may be limited)

## Using the Calibrator

### Step 1: Navigate to the Tab
Click **"Hurco Calibrator"** in the top navigation bar

### Step 2: Try Sample Data
1. Click **"Load sample data"** button
2. Observe all fields populate with realistic calibration values
3. Watch quality indicators update in real-time

### Step 3: Enter Your Measurements

#### A1 (0° Reference Position)
- **TZ (X)**: Enter X-axis machine coordinate
- **AY (Y)**: Enter Y-axis machine coordinate  
- **AZ (Z)**: Enter Z-axis machine coordinate

#### A2 (-90° Rotation)
Repeat for second measurement at -90° rotation

#### B1 (+90° Rotation)
Repeat for third measurement at +90° rotation

#### B2 (Final Position)
Repeat for fourth measurement at final position

### Step 4: Adjust Calibration Offset
- Use the **G slider** (-10 to +10 mm) or type exact value
- Watch quality metrics update instantly

### Step 5: Read Results

#### Quality Indicators (Middle Column)
- **Overall Score**: Aim for >80% (Excellent)
- **Position Variance**: Target < 0.005 mm
- **Rotation Match**: Higher = more consistent
- **Symmetry Index**: Higher = better balance
- **Centerline Stability**: Shows G-offset sensitivity

#### Nearest Match (Right Column)
- Shows closest calibration trial from database
- Top 5 matches with similarity scores
- Best match highlighted

#### Computed Centerline (Right Column Bottom)
- **X offset**: Final X centerline value
- **Y offset**: Final Y centerline value
- **Z offset**: Final Z centerline value

### Step 6: Visualize
Check the **3D Position Visualization** at bottom:
- Blue = A1 (0°)
- Green = A2 (-90°)
- Orange = B1 (+90°)
- Red = B2 (final)
- Red cross = computed centerline

Toggle display options:
- ☑ Show rotation path
- ☑ Show centerline
- ☐ Show error vectors

## Workflow Example

### Typical Calibration Session

```
1. Mount calibration sphere on machine table
2. Probe sphere at A1 (0°) → record X, Y, Z
3. Rotate to -90° → probe → record X, Y, Z
4. Rotate to +90° → probe → record X, Y, Z
5. Rotate to final position → probe → record X, Y, Z
6. Enter all 12 values into Hurco Calibrator
7. Adjust G slider until Overall Score > 80%
8. Check Nearest Match for validation
9. Record final Centerline offsets (X, Y, Z)
10. Enter offsets into machine control system
```

## Understanding the Metrics

### Overall Score
- **Excellent (>80%)**: Ready for production use
- **Good (60-80%)**: Acceptable, but could improve
- **Needs Adjustment (<60%)**: Re-check measurements or adjust G

### Position Variance
- Measures how scattered your measurements are
- Lower = more repeatable probing
- High variance suggests:
  - Probing technique issues
  - Machine backlash
  - Sphere not properly mounted

### Rotation Match
- Compares A-axis rotation distance vs B-axis
- Should be similar if axes are calibrated
- Low score suggests:
  - One axis needs adjustment
  - Measurement error
  - Mechanical issue

### Symmetry Index
- Checks if A-axis and B-axis are balanced around center
- High asymmetry suggests:
  - Systematic offset in one axis
  - Center of rotation shifted

### Centerline Stability
- Shows how sensitive solution is to G offset
- Lower stability means small G changes have big effects
- Ideal: stable solution with G near zero

## Nearest Match Explained

The calibrator compares your current measurements against a database of known-good calibration trials.

**Match Score** considers:
- How close your G offset is to the trial (40% weight)
- How similar your variance is (high weight)
- How well rotation consistency matches (30% weight)
- How similar symmetry is (30% weight)

**Use cases:**
- Validate your calibration against past successes
- Identify which historical setup is closest
- Detect anomalies (no good matches = potential issue)

## Tips for Best Results

### Before Measuring
- ✓ Ensure sphere is securely mounted
- ✓ Verify probe is calibrated
- ✓ Check machine is warmed up (20+ min runtime)
- ✓ Clean sphere surface

### During Measurement
- ✓ Use same probing speed for all 4 positions
- ✓ Probe same location on sphere (top center)
- ✓ Take multiple readings and average if possible
- ✓ Record values immediately (don't rely on memory)

### In the Calibrator
- ✓ Start with G = 0 and adjust incrementally
- ✓ Watch for variance < 0.005 mm
- ✓ Aim for rotation match > 90%
- ✓ Check visualization for obvious outliers
- ✓ Match score > 85% indicates good calibration

### Troubleshooting
- **High variance**: Re-probe, check sphere mounting
- **Low rotation match**: Check one axis needs recalibration
- **Low symmetry**: Investigate systematic offset
- **No good matches**: Measurements may be unusual, verify sphere

## Keyboard Shortcuts

- **Tab**: Navigate between input fields
- **Arrow keys**: Fine-tune slider position
- **Enter**: Confirm numeric input
- **Escape**: Blur current input

## Reset Options

- **Reset all**: Clears all inputs back to zero
- **Load sample**: Loads example data for testing

## Exporting Results

Currently manual (future versions may add export):
1. Record the three Centerline offset values
2. Screenshot the quality indicators
3. Note the best match trial name
4. Document in your calibration log

## Mobile Support

The interface is fully responsive:
- Three columns on desktop (>1200px)
- Single column stack on mobile/tablet
- All features work on touch devices
- Slider works with touch gestures

## Browser Compatibility

✓ Chrome/Chromium (recommended)
✓ Firefox
✓ Safari
✓ Edge
✗ Internet Explorer (not supported)

## Data Privacy

All calculations happen in your browser:
- No data sent to external servers
- No network requests
- Works completely offline
- Database is hardcoded sample data

## Next Steps

After successful calibration:
1. Enter the Centerline offsets into your machine control
2. Run a test part to verify
3. Document the calibration in your records
4. Schedule next calibration (typically quarterly)

## Support

For technical issues or questions, refer to:
- `HURCO_CALIBRATOR_UI.md` - Full feature documentation
- `HURCO_UI_VERIFICATION.md` - Technical verification report
- Browser console (F12) for error messages
