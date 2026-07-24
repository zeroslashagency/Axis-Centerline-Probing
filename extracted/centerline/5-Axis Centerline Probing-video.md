# 5-Axis Centerline Probing - Exhaustive Documentation & Analysis

**Video Title:** 5-Axis Centerline Probing  
**Channel:** Hurco SSE  
**Publish Date:** April 22, 2015  
**URL:** [https://youtu.be/qvTrQqTMbyI](https://youtu.be/qvTrQqTMbyI)  
**Video Length:** 09:02 (542 seconds)  
**Document Generated File:** `everything.md`

---

## 1. Executive Summary & Overview

This document provides a complete, line-by-line technical extraction and structured reference guide for performing **5-Axis Centerline Probing** on Hurco CNC machining centers equipped with WinMax control software.

Centerline probing calibrates the exact rotational centerlines of the machine's rotary axes (e.g., the B-axis and C-axis or A-axis and C-axis). Proper calibration ensures that multi-axis simultaneous machining, tilt-plane operations (Transform Plane / G68.2), and 5-axis positional cuts maintain extreme accuracy across the entire working envelope.

---

## 2. Required Equipment & Hardware Specifications

To perform 5-axis centerline probing, the following physical equipment is strictly required:

| Equipment Item | Technical Specifications & Usage |
| :--- | :--- |
| **Tool Gauge** | High-precision length gauge block used for setting Z-reference and probe length. |
| **Travel Indicator** | Dial indicator with **0.0001 in (0.0025 mm / tenth of a thousandth)** resolution. |
| **Reference Sphere** | Precision ground sphere mounted on a rigid base (typically 25.4 mm / 1.000 in diameter). |
| **Master Reference Tool** | Precision solid ground arbor of known, certified gauge length. |
| **Part Probe** | Touch-trigger part probe equipped with an **M4 Ruby Stylus**. |
| **2-4-6 Setup Block** | Required specifically for **SRT (Swivel Head / Rotary Table)** machine configurations to elevate the sphere for adequate Z-axis travel. |

---

## 3. WinMax Control Software Prerequisites & System Configuration

Before starting any physical probing cycles, the machine control must be configured according to strict software and preference settings.

### 3.1 Software Requirements
* **WinMax Version:** Must be **Version 9.1.163 or higher**.
  * *Note:* Earlier versions of WinMax do not support 5-axis centerline probing routines.
* **Option License:** The **Centerline Probing Option** must be installed and active in the OPTIC client (a 30-day trial option can be activated if not permanently purchased).

### 3.2 Machine Settings & User Preferences

1. **Units of Measurement:**
   * **MANDATORY:** Set control to **Millimeters (mm)** for the entire procedure.
   * *Unit Switching:* Toggle between Metric (mm) and Imperial (inches) on the console between the on-screen calculator and the physical keyboard.
   * *Conversion Rule:* All reference tool lengths measured in inches must be converted to millimeters ($1\text{ in} = 25.4\text{ mm}$).

2. **Tool Calibration Mode:**
   * Navigate to: `Tool Setup` $\rightarrow$ `Tool Utilities` $\rightarrow$ `Settings`.
   * Set **Tool Cal Mode** to **Absolute Tool Length**.

3. **Rotary Axis Parameters:**
   * Navigate to: `User Preferences` $\rightarrow$ `More Rotary Axis Parameters`.
   * Set **Rotary Axis ISO Standard** to **YES**.

4. **Thermal Compensation:**
   * Navigate to the **Auto** screen.
   * Disable **Linear Thermal Compensation** by setting its value to **NO**.

---

## 4. Detailed Step-by-Step Calibration Workflow

```
[ Phase 1: Z-Reference Setup ]
               │
               ▼
[ Phase 2: Probe Radial Runout & Length Calibration (G31_6) ]
               │
               ▼
[ Phase 3: Reference Sphere Mounting ]
               │
               ▼
[ Phase 4: Sphere Center Location (Indicator or G31_7) ]
               │
               ▼
[ Phase 5: Probe Deflections Calibration ]
               │
               ▼
[ Phase 6/7: Centerline Probing Cycle (G31_3_4 or Auto) ]
```

---

### Phase 1: Z-Reference Calibration (Master Reference Tool)
* **Goal:** Establish the fundamental Z machine reference point prior to setting probe lengths.
1. Insert the **Master Reference Tool** into the machine spindle.
2. Place the **Tool Gauge** on the table surface and zero its dial gauge.
3. In `Manual Mode`, jog the Master Reference Tool down onto the tool gauge until the indicator dial makes **one full revolution** and stops precisely at **0**.
4. Go to `Tool Setup` $\rightarrow$ `More Tool Measurement Settings`.
5. Highlight the **Reference** field and press the **Store Machine Position** softkey.
6. **Subtract** both the height of the tool gauge and the certified length of the Master Reference Tool (converted to mm) from this value.
7. Press **Enter** to save the Z reference position.

$$\text{Stored Z Ref} = \text{Machine Position Z} - \text{Tool Gauge Height (mm)} - \text{Master Tool Length (mm)}$$

---

### Phase 2: Probe Radial Runout & Tool Length Calibration (`G31_6`)
1. **Radial Runout Adjustment:**
   * Mount the part probe in the spindle.
   * Adjust the probe radial runout using adjustment screws according to the probe manufacturer's manual.
2. **Spindle Orientation:** Orient the spindle with the probe active as the current tool.
3. **Open Program:** Load NC program `probe tool length G31_6`.
4. **Positioning:**
   * In `Manual Mode`, jog the probe tip directly over the ground flat surface of the tool gauge.
   * Position the ruby tip approximately **6 mm** above the flat surface (or roughly the diameter of the stylus).
5. **Execution:**
   * Run `probe tool length G31_6`.
   * The probe will slowly touch down on the tool gauge **3 times**.
   * A dialog box will pop up displaying the updated tool length.
   * Select **YES** to store the calibrated probe tool length.

---

### Phase 3: Reference Sphere Setup
1. **Location:** Securely fasten the reference sphere to the C-table in the **upper-left quadrant**.
2. **SRT Machine Special Requirement:**
   * If using an SRT (Swivel Head) machine, elevate the sphere on at least a **2-4-6 block** to ensure sufficient Z-axis travel when measuring the tilt axis.
3. Set all rotary axes to **0°**.

---

### Phase 4: Sphere Center & Z-Location Calibration

#### Option A: Manual Sweep with Travel Indicator
1. Remove probe; insert Travel Indicator into spindle with unused tool number.
2. **X/Y Center:** Sweep the travel indicator around the sphere in X and Y until the indicator reads zero across $360^\circ$. Store Machine Position in `Part Setup` as **Part Zero for X and Y**.
3. **Z High Point:**
   * Set indicator stylus at a **~15° angle** (almost flat).
   * Jog down until needle reads zero at top of sphere.
   * Sweep across top in X and Y, finding the highest point. Adjust Z in positive direction back to zero and re-sweep until true apex is found.
   * Store Machine Position as **Z Part Zero**.
   * Subtract **12.7 mm** (0.500 in sphere radius) from the stored Z value to establish the physical center of the sphere.

$$\text{Sphere Center Z} = \text{Apex Stored Z} - 12.7\text{ mm}$$

#### Option B: Automated Sphere Location (`G31_7`)
1. Insert Probe into spindle.
2. Jog ruby tip ~6 mm directly above top of sphere.
3. Open and run NC program `probe sphere part0 G31_7`.
4. The probe will automatically locate sphere center in X, Y, and Z and store as **Part Zero**.

---

### Phase 5: Probe Deflections Calibration
1. Jog probe tip ~6 mm above top of reference sphere.
2. Open and run NC program `probe deflections`.
3. The probe measures probe deflection offsets in $+X, -X, +Y, -Y,$ and $-Z$ directions against the sphere, calibrating trigger response.

---

### Phase 6: Manual Centerline Probing (`G31_3_4`)
* **When to use:** When current centerlines are unknown or off by **> 1 mm**.
* **Overrides:** Feed rate **100%**, Rapid override **1%–9%**.
* **Program Setup:** Open `manual probe G31_3_4`. Set `A 0 B 0 C 0` fields for target axis (e.g. `B 0` for B-axis).

#### Probing Cycle Steps (B-Axis Example):
1. **Position 1 ($B = 0^\circ$):**
   * Jog unmeasured axes to 0. Position probe tip ~ruby diameter away from top center of sphere.
   * Run `G31_3_4`. Probe measures location at $0^\circ$ and stores in memory.
2. **Position 2 ($B = 0^\circ \text{ to } 90^\circ$):**
   * Jog B-axis to an intermediate angle (e.g. $45^\circ$).
   * Orient table so probe vector intersects sphere center (~6 mm clearance).
   * Run `G31_3_4` to store Position 2.
3. **Position 3 ($B = 90^\circ$):**
   * Jog B-axis to $90^\circ$.
   * Orient table vector to sphere center (~6 mm clearance).
   * Run `G31_3_4` to store Position 3.
4. **Calculation (`G314`):**
   * Go to Part Programming in `G31_3_4`.
   * Comment out line containing `G313` (change to comment) and uncomment `G314` below it.
   * Set $A, B, C$ fields to `B 0`.
   * Run `manual probe G31_3_4` a 4th time.
   * WinMax calculates 3D arc center from stored points and displays new centerline value for B-axis.
   * Press **YES** to accept and save.

---

### Phase 7: Automatic Centerline Probing
* **When to use:** When centerlines are already known within **1 mm**.
* **Procedure:**
  1. Set rotary axes to zero position.
  2. Jog probe above sphere ~1 stylus diameter away.
  3. Run machine-specific automatic centerline NC program.
  4. Control automatically probes sphere at **5 different angles** for the axis and updates centerlines automatically with higher precision.

---

## 5. Summary Matrix of G-Code NC Programs

| NC Program Name | Purpose | Key Inputs / Parameters |
| :--- | :--- | :--- |
| `probe tool length G31_6` | Calibrates absolute probe length | 6 mm clearance over tool gauge; 3 touches |
| `probe sphere part0 G31_7` | Automated X/Y/Z sphere center location | 6 mm clearance over sphere top |
| `probe deflections` | Calibrates multi-axis trigger deflections | 6 mm clearance over sphere top |
| `manual probe G31_3_4` (G313) | Probes individual point on sphere at rotary position | Axis angle fields (A, B, C); minimum 3 positions |
| `manual probe G31_3_4` (G314) | Calculates rotary centerline from stored points | Comment out G313, activate G314 |
| `Automatic Centerline NC` | High-precision 5-angle automatic calibration | Requires centerline known within 1 mm |

---

## 6. Detailed Visual UI & Setup Layout Diagrams

### 6.1 Physical Equipment & Tool Gauge Zeroing Setup
```
    +-----------------------------------------------+
    |                  SPINDLE                      |
    |          +-----------------------+            |
    |          | Master Reference Tool |            |
    |          +-----------------------+            |
    |                      |                        |
    |                      v                        |
    |             +-----------------+               |
    |             | Tool Gauge Dial |  <-- Dial = 0 |
    |             +-----------------+               |
    |             | Gauge Block     |               |
    |   ==========+=================+==========     |
    |                  MACHINE TABLE                |
    +-----------------------------------------------+
```

### 6.2 Reference Sphere Mounting Location (Top View of C-Table)
```
    +-----------------------------------------------+
    | [ Upper Left Quadrant ]                       |
    |   +-------------------+                       |
    |   |  Reference Sphere |                       |
    |   |     (o)           |                       |
    |   +-------------------+                       |
    |                                               |
    |                 C-AXIS ROTARY TABLE           |
    |                     (0.0000°)                 |
    |                                               |
    +-----------------------------------------------+
```

### 6.3 3-Point Rotary Vector Inspection Angles (B-Axis Probing)
```
  Position 1 (B = 0°)       Position 2 (B = 45°)       Position 3 (B = 90°)

        | Probe                   \ Probe                    -- Probe
        v                          \                          |
       (o) Sphere                   (o) Sphere               (o) Sphere
  +--------------+           +--------------+          +--------------+
  | Table        |           | Table tilted |          | Table vertical|
  +--------------+           +--------------+          +--------------+
```

---

## 7. Complete Verbatim Transcript with Timestamps

Below is the complete, unaltered transcript from the video with exact timestamps:

* **[00:00:08]** When performing centerline probing, there are a few pieces of equipment you will need along with some settings in WinMax we will have to configure for everything to work properly.
* **[00:00:14]** Here is the list of equipment I used for this procedure.
* **[00:00:20]** *(Equipment list displayed on screen)*
* **[00:00:30]** You'll need a tool gauge, a travel indicator with a tenth of a thousandth of an inch resolution, a reference sphere, a master reference tool, and a part probe with an M4 ruby stylus.
* **[00:00:38]** Make sure that you're using at least WinMax version 9.1.163 or higher; earlier versions don't support centerline probing.
* **[00:00:48]** You must have the centerline probing option installed in OPTIC client as well; you can use a 30-day trial.
* **[00:01:06]** You need to be set to absolute tool length for your tool cal mode under Tool Utilities and Settings.
* **[00:01:12]** In User Preferences, go to More Rotary Axis Parameters and in here set Rotary Axis ISO Standard to YES.
* **[00:01:21]** Then in the Auto screen, you will want to disable linear thermal compensation by setting the value to NO.
* **[00:01:30]** Now we will calibrate the probe using a reference sphere and a travel indicator.
* **[00:01:36]** Make sure you are using millimeters and not inches for this entire procedure. You can switch between metric and imperial units on the control between the on-screen calculator and the keyboard.
* **[00:01:44]** First, you will measure your Z reference. This is important to do first before anything.
* **[00:01:52]** Place your master reference tool in the spindle and jog down to the tool gauge until the dial makes one revolution and stops on zero.
* **[00:01:57]** Make sure to zero your gauge dial beforehand.
* **[00:02:09]** Go into Tool Setup -> More Tool Measurement Settings. In here, select the Reference field and hit the Store Machine Position soft key.
* **[00:02:16]** Then in the same field, you will subtract the height of the tool gauge and the length of the master reference tool from this value and hit enter.
* **[00:02:24]** Reference tool lengths are in inches; make sure to convert their length into millimeters for this measurement.
* **[00:02:32]** Make sure you adjust the probe radial runout according to the probe manufacturer's manual.
* **[00:02:40]** With the probe in the spindle and set as the current tool, orient the spindle.
* **[00:02:46]** Open the NC program `probe tool length G31_6`.
* **[00:02:52]** In manual mode, jog the probe over to the tool gauge to where the ruby tip of the probe is directly above the ground flat surface of the gauge, about 6 mm from the tip or the diameter of the stylus.
* **[00:02:57]** Run the `probe tool length` NC program. It will slowly touch the gauge three times, and then a box will pop up with an updated tool length.
* **[00:03:13]** Hit YES, and you will store the probe's tool length.
* **[00:03:21]** Next, we're going to calibrate the probe to the reference sphere. This should be securely fastened to the C-table in the upper left quadrant.
* **[00:03:32]** With an SRT machine, you will need to mount the sphere on at least a 2-4-6 block for the Z-axis to have enough travel when measuring the tilt axis.
* **[00:03:37]** Set rotary axis to zero.
* **[00:03:46]** You will need to find the XY center of the sphere by sweeping it with the travel indicator.
* **[00:03:53]** After removing the probe and magnet, insert the travel indicator and in manual mode tool management, set your tool number to an unused number.
* **[00:04:02]** Adjust your X, Y, and Z positions until the indicator reads zero when swept around the sphere for both X and Y.
* **[00:04:10]** Now store your machine position in Part Setup as Part Zero for X and Y.
* **[00:04:17]** Now we need to find the Z location for the center of the sphere.
* **[00:04:23]** To find this, we will first adjust our indicator so that the stylus tip is at about a 15° angle, almost flat.
* **[00:04:31]** Slowly jog down with the indicator on the sphere until your needle is at zero.
* **[00:04:38]** Sweep across the top in both X and Y positions, stopping at the highest point on each axis each time. Z needs to be adjusted in the positive direction back to zero, and then X and Y need to be swept again to find the high point.
* **[00:04:51]** Once you've found this point without needing to adjust Z, store your machine position for Z as your Part Zero.
* **[00:04:59]** Then subtract 12.7 mm from this value, and you will now have the Z location of the center of the sphere.
* **[00:05:05]** A second option at finding the center of the sphere is to use the `probe sphere part zero` program.
* **[00:05:13]** Jog the ruby tip of the stylus about 6 mm from the tip of the sphere and run `probe sphere part0 G31_7`.
* **[00:05:23]** The probe will locate the center of the sphere, and you will store this as your Part Zero.
* **[00:05:28]** Jog the probe over to the top of the sphere, about 6 mm from the tip of the ruby stylus.
* **[00:05:35]** Run the `probe deflections` NC program. This will measure your probe deflections offset values and calibrate the probe to positive and negative X and Y and negative Z directions on the sphere.
* **[00:05:43]** Use manual centerline probing if your current centerlines are wrong or not known within 1 millimeter.
* **[00:05:50]** Make sure your feed rate is set to 100% and that your rapid override value is between 1 and 9.
* **[00:05:57]** Open `manual probe G31_3_4`.
* **[00:06:06]** Change the A 0, B 0, C 0 fields to correlate with the axis you are measuring. We're measuring the B-axis in this procedure, so we'll want it to be B 0.
* **[00:06:13]** In manual mode, jog the axis you're not measuring to zero if it's not already there.
* **[00:06:20]** Then jog the probe over to the top of the sphere as close to the center as possible and at a distance of about the diameter of the ruby tip from the sphere.
* **[00:06:25]** Then run `manual probe G31_3_4`.
* **[00:06:30]** The control will probe the sphere for its current location and store the values in memory.
* **[00:06:36]** This will need to be run at a minimum of three positions. In this procedure, we are measuring the B-axis.
* **[00:06:42]** We measured the location of the sphere while B was at 0°.
* **[00:06:49]** Now jog the B-axis anywhere between 0 and 90°.
* **[00:06:58]** Then orient the table so that the vector of the part probe intersects the center of the sphere as shown, with the ruby tip of the probe about 6 mm from the sphere.
* **[00:07:03]** Run `manual probe G31_3_4` again. The control will probe this position and store its value in memory.
* **[00:07:14]** Jog the B-axis to 90° and orient the table again so that the vector of the part probe intersects the center of the sphere with about a 6 mm distance between the ruby tip and the sphere.
* **[00:07:22]** Once more, run `manual probe G31_3_4`.
* **[00:07:27]** Now all three positions have been measured and their values stored in memory.
* **[00:07:34]** Now go into Part Programming and change the line that contains G313 to a comment, and un-remark G314 below it.
* **[00:07:41]** Make sure its A 0, B 0, C 0 value is set to B 0.
* **[00:07:50]** Now run `manual probe G31_3_4` a fourth time with the necessary changes.
* **[00:07:59]** The control will calculate all three positions it stored before and give you a centerline value for the B-axis.
* **[00:08:06]** Press YES to accept this new value.
* **[00:08:12]** Use automatic probing if centerlines have been previously measured or are known within 1 millimeter of the actual value. This measurement will have more accurate results than manual centerline probing.
* **[00:08:20]** First, you will set your rotary axes to their zero positions and then jog the probe above the sphere approximately the stylus diameter away.
* **[00:08:27]** Run the NC program from the list that matches the machine type and axis you're measuring.
* **[00:08:36]** The control will measure the sphere at five different angles for the B-axis and then calculate its centerline.
