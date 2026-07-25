# BobCAD 5-Axis Center of Rotation Resources

## Forum Discussion
**URL:** https://forum.bobcad.com/t/how-to-find-the-center-of-rotation-on-a-tilt-rotary-5-axis-unit/788

## Tutorial Article  
**URL:** https://bobcad.com/how-to-find-the-center-of-rotation-on-a-5-axistable-table-milling-machine-with-a-tilt-rotary-unit/

## Key Concepts

### What is Center of Rotation?
The center of rotation is the pivot point where the rotary axis turns. For a 4-axis or 5-axis machine, this is critical for:
- Accurate multi-axis machining
- Tool path calculations
- Part positioning
- Collision avoidance

### Manual Method (Based on Standard Practice)

#### Step 1: Mount Indicator
- Mount a dial indicator in the spindle
- Set up a reference sphere or master ball on the table

#### Step 2: Measure at Multiple Angles
For a tilt/rotary axis (A-axis):
1. **Position 1: A = 0°**
   - Touch off sphere center
   - Record X, Y, Z positions

2. **Position 2: A = 90°** (or intermediate angle)
   - Rotate axis to 90°
   - Touch off sphere center again
   - Record X, Y, Z positions

3. **Position 3: A = 180°** (if using 3-point method)
   - Rotate to 180°
   - Touch off and record

#### Step 3: Calculate Center
The center of rotation is calculated from the arc traced by the sphere center positions.

**Difference-and-Halve Method (2 points):**
```
For A-axis (X-Z plane):
Center_X = (X_0° + X_90°) / 2
Center_Z = (Z_0° + Z_90°) / 2
```

**Circle Fit Method (3+ points):**
- Fit a circle through all measured points
- Circle center = center of rotation
- More accurate than 2-point method

#### Step 4: Enter into CAM Software
In BobCAD (and other CAM software):
- Go to Machine Setup
- Enter Rotary Axis Parameters
- Input the calculated X, Z coordinates for center of rotation

### Verification
After entering the center of rotation:
1. Create a simple test program
2. Touch off the sphere at different rotary angles
3. All positions should read the same Z height
4. If not, adjust center of rotation values and repeat

### Comparison with Inverse Solver

| Manual Method (BobCAD) | Inverse Solver (Our Tool) |
|------------------------|---------------------------|
| Measure X,Y,Z at angles | Input measured X,Y,Z |
| Calculate center manually | Predict expected angle (A) |
| Enter into CAM | Diagnostic - which measurement is off? |
| For setup | For troubleshooting |

### Integration Notes

The BobCAD method describes the **forward process**:
- Measure → Calculate → Setup

Our inverse solver handles the **diagnostic process**:
- Have reference → Measure deviates → Which input is wrong?

Both are complementary workflows for 4/5-axis calibration.

