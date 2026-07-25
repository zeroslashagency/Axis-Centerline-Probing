# Visualization Module - Quick Start Guide

## 30-Second Demo

Open `web/index.html` in your browser and:

1. Click **"Auto solver"** tab
2. The sample data (Trial 6) is already loaded: `0.4  0.38  0.4  0.38`
3. Click **"Analyze"** button
4. See three interactive visualizations render instantly:
   - **Quality Gauges**: Three arc gauges showing variance, rotation match, symmetry
   - **Trial Comparison**: Bar chart with your input vs 12 historical trials
   - **Offset Trend**: Line plot showing centerline offset evolution

---

## 5-Minute Tutorial

### Step 1: Load Sample Data

Click **"Load sample"** button to populate with Trial 6 (optimal calibration):
```
A1 = 0.4
A2 = 0.38
B1 = 0.4
B2 = 0.38
G = 0.4 mm
```

### Step 2: Analyze

Click **"Analyze"** to see:

**Quality Gauges**:
- All three needles in green/yellow zones
- Variance: 20 µm (EXCELLENT)
- Rotation Match: 20 µm (EXCELLENT)
- Symmetry: 0 µm (EXCELLENT)

**Trial Comparison**:
- Your bar is the rightmost one (green with border)
- Trial 6 is highlighted in blue (same G value)
- Your variance matches Trial 6 (lowest of all trials)

**Offset Trend**:
- Your point appears as large green circle at the end
- Centerline offset: +10 µm (very close to zero target line)
- Trial 6 is highlighted with ring (optimal reference)

### Step 3: Try Different Scenarios

**Poor Quality** (Trial 1):
```
A1 = 0
A2 = 0.15
B1 = 0.13
B2 = 0
G = 0.0 mm
```
Watch variance gauge needle swing to red zone (150 µm).

**Good Quality** (Trial 7):
```
A1 = 0.49
A2 = 0.49
B1 = 0.49
B2 = 0.53
G = 0.5 mm
```
Perfect rotation match (0 µm), but variance in yellow zone (40 µm).

---

## Understanding the Visualizations

### Quality Gauges (Top)

Each gauge has three colored zones:

🟢 **Green (Excellent)**:
- Variance < 30 µm
- Rotation Match < 20 µm
- Symmetry < 20 µm

🟡 **Yellow (Good)**:
- Variance < 50 µm
- Rotation Match < 50 µm
- Symmetry < 50 µm

🔴 **Red (Poor)**:
- Above good thresholds

The needle points to your current value. Lower is better.

### Trial Comparison (Middle)

**Bars**:
- Grey bars: Historical trials (12 from Feb 2014)
- Blue bar: Trial matching your G value
- Green bar: Your current measurement

**Horizontal lines**:
- Lower line (green): Excellent threshold (30 µm)
- Upper line (yellow): Good threshold (50 µm)

**Goal**: Keep your bar below the yellow line.

### Offset Trend (Bottom)

**Line plot**:
- Connects all 12 historical trial offsets
- Shows progression as G increases from 0.0 to 1.0 mm

**Points**:
- 🟢 Green: Excellent quality
- 🟡 Yellow: Good/Fair quality
- 🔴 Red: Poor quality
- ⭕ Ring: Trial 6 (optimal)

**Zero line (dashed blue)**:
- Target for perfect alignment
- Centerline offset should be close to 0

**Your point**:
- Large green circle at the right
- Shows where your measurement lands

**Goal**: Get as close to zero line as possible.

---

## Real-World Workflow

### Scenario: You're Calibrating a CNC Machine

**Step 1: Take Measurements**

Probe the sphere at four positions:
- A1: Reference position (0°)
- A2: -90° rotation
- B1: +90° rotation
- B2: Return to 0° (verification)

Write down the values, e.g., `0.35  0.33  0.34  0.36`

**Step 2: Enter Data**

In the Auto Solver tab:
1. Type measurements in textarea: `0.35  0.33  0.34  0.36`
2. Enter current G offset: `0.35` mm
3. Click "Analyze"

**Step 3: Interpret Results**

**Quality Gauges Show**:
- Variance: 30 µm (at excellent/good boundary)
- Rotation Match: 10 µm (excellent)
- Symmetry: 20 µm (excellent)
- Overall: GOOD quality

**Trial Comparison Shows**:
- Your bar is medium height
- Slightly above Trial 6 but well below threshold
- Trial closest to your G=0.35 is Trial 5 (G=0.3)

**Offset Trend Shows**:
- Your point is slightly above zero line
- Centerline offset: +5 µm
- Close to optimal range

**Step 4: Decision**

✅ **Accept Calibration**: Variance under 50 µm, offset within ±10 µm
- Your calibration is GOOD
- Machine is ready for production

❌ **Adjust and Retry**: If variance > 50 µm or offset > 20 µm
- Try G = 0.4 mm (optimal from Trial 6)
- Re-measure and analyze

---

## Quick Reference

### Color Meanings

| Color | Quality | Variance | Rotation Match | Symmetry |
|-------|---------|----------|----------------|----------|
| 🟢 Green | Excellent | < 30 µm | < 20 µm | < 20 µm |
| 🟡 Yellow | Good | < 50 µm | < 50 µm | < 50 µm |
| 🔴 Red | Poor | ≥ 50 µm | ≥ 50 µm | ≥ 50 µm |

### Metrics Explained

**Variance** = max(A1,A2,B1,B2) - min(A1,A2,B1,B2)
- Measures measurement spread
- Lower = more consistent measurements

**Rotation Match** = |B1 - A2|
- Measures opposite-angle consistency
- Should be near 0 for centered axis

**Symmetry** = |(A1+B2) - (A2+B1)|
- Measures diagonal pairing balance
- Perfect calibration shows 0

**Centerline Offset** = (B1 - A2) / 2
- The actual offset to enter in machine control
- Target: 0 mm (perfectly centered)

### Optimal Trial (Reference Standard)

**Trial 6** (Feb 15, 2014):
- G = 0.4 mm
- Variance: 20 µm (BEST)
- Rotation Match: 20 µm
- Symmetry: 0 µm (PERFECT)
- Measurements: 0.40, 0.38, 0.40, 0.38

This is the gold standard. Try to match or beat these numbers.

---

## Troubleshooting

### "Visualizations Not Rendering"

**Check**:
1. Browser console for errors (F12)
2. Canvas elements exist in DOM
3. `visualization.js` loaded before `app.js`

**Fix**:
```html
<!-- Correct load order in index.html -->
<script src="js/visualization.js"></script>
<script src="js/app.js"></script>
```

### "Quality Looks Wrong"

**Verify Input Format**:
- 3 or 4 numbers
- Space or comma separated
- Valid decimals

❌ Wrong: `0.4, 0.38, 0.4`  
✅ Right: `0.4  0.38  0.4  0.38`

### "Charts Look Distorted"

**Check Canvas Size**:
- Quality Gauges: 900×200 px
- Trial Comparison: 900×320 px
- Offset Trend: 900×280 px

**CSS Override Issue**:
If CSS `max-width` causes distortion, adjust:
```css
canvas { 
  max-width: 100%; 
  height: auto; /* Add this */
}
```

---

## Tips & Tricks

### Finding Your Optimal G Value

1. **Start at G=0.4** (Trial 6 baseline)
2. **Analyze your measurements**
3. **Compare to Trial 6**:
   - If variance higher → try adjacent G values (0.3 or 0.5)
   - If offset far from zero → adjust G in direction of offset
4. **Iterate** until variance < 50 µm and offset < 10 µm

### Reading the Trend Chart

**Pattern Recognition**:
- **U-shaped curve**: Optimal G is at the valley (Trial 6-7)
- **Flat near zero**: Calibration is stable across G range
- **Spiky/erratic**: Poor measurement repeatability

**Your Point Position**:
- Above zero line → increase G
- Below zero line → decrease G
- On zero line → perfect! (but check variance)

### Quality vs Offset Trade-off

Sometimes you can't optimize both:

**Scenario A**: Variance=25µm, Offset=15µm
- Excellent variance, but offset a bit high
- **Decision**: Adjust G to reduce offset

**Scenario B**: Variance=45µm, Offset=5µm
- Good variance, excellent offset
- **Decision**: Accept (offset more critical than variance)

**Rule of Thumb**: Prioritize offset < 10 µm, then minimize variance.

---

## Advanced Usage

### Comparing Multiple Runs

Take screenshots of visualizations after each run:
1. Run 1: G=0.3, analyze, screenshot
2. Run 2: G=0.4, analyze, screenshot
3. Run 3: G=0.5, analyze, screenshot
4. Compare side-by-side to find best G

### Exporting Data

Open browser console (F12) and run:
```javascript
// Get metrics for current input
var metrics = Visualization.calculateQualityMetrics({
  A1: 0.40, A2: 0.38, B1: 0.40, B2: 0.38
});
console.log(JSON.stringify(metrics, null, 2));
```

### Programmatic Access

```javascript
// Access historical trials
var trials = Visualization.HISTORICAL_TRIALS;
console.log(trials[5]); // Trial 6 (index 5)

// Check thresholds
var thresholds = Visualization.THRESHOLDS;
console.log(thresholds.variance.excellent); // 0.030
```

---

## Next Steps

1. **Read Full Documentation**: `VISUALIZATION_README.md`
2. **View Implementation Details**: `VISUALIZATION_IMPLEMENTATION_COMPLETE.md`
3. **Try Demo Scenarios**: Open `visualization_demo.html`
4. **Explore Python Integration**: Run `python3 demo_visualization.py`

---

## Support & Feedback

**Found a bug?** Check browser console for errors.

**Need help?** Review:
- `CALIBRATION_WORKFLOW_COMPLETE.md` for measurement protocol
- `VISUALIZATION_README.md` for API reference
- `INVERSE_README.md` for inverse solver math

**Want to customize?** Edit:
- `THRESHOLDS` in `visualization.js` for quality criteria
- `COLORS` for color scheme
- Canvas dimensions in `index.html`

---

**Happy Calibrating! 🎯**
