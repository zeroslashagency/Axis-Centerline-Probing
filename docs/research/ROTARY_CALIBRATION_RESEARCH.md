# 4-Axis Rotary Centerline Calibration Tools - Research Report

**Research Date:** 2026-07-24  
**Focus:** CNC rotary table calibration tools, web calculators, interactive calibration interfaces, and probe measurement systems

---

## Executive Summary

This research identifies several commercial tools, open-source web calculators, and industrial calibration systems for 4-axis and 5-axis rotary centerline calibration. The primary methods involve:

1. **Sphere probing with least-squares fitting** - Mounting a calibration sphere off-center on the rotary table, probing at multiple rotary positions, and using mathematical fitting to determine the axis center of rotation
2. **Machine Rotary Zero Point (MRZP) calibration** - Establishing reference offsets for Dynamic Work Offsets (DWO) and Tool Center Point Control (TCPC)
3. **Hardware calibration tools** - Physical gauge blocks, calibration spheres, and precision measurement devices

---

## Web-Based Interactive Calculators

### 1. **MyCNCApps Kinematic Calculator Suite**
**URL:** https://mycncapps.com/

**Overview:**  
Free, browser-based 5-axis CNC calibration tools with interactive interfaces, real-time 3D visualization, and least-squares fitting algorithms.

#### **Single Axis Calculator**
- **URL:** https://mycncapps.com/single-axis
- **Purpose:** 3+1 / 4-axis calibration with one rotary axis (C, B, or A)
- **Key Features:**
  - Probe calibration sphere at 3+ rotary positions
  - Automatic least-squares circle fitting
  - Real-time results with quality statistics
  - Import probe log data (paste `DATA,C=120.0000,X=...,Y=...,Z=...` format)
  - 3D visualization of probe points and fitted axis center
  - Export results for machine configuration
- **Units:** Metric (mm) or Imperial (inches)
- **Data Entry:** Manual coordinate entry or bulk paste from probe output
- **Recommended Workflow:**
  1. Mount calibration sphere off-center on rotary table
  2. Probe sphere center at first position (e.g., C=0°)
  3. Rotate C axis and probe again (e.g., C=120°, C=240°)
  4. Enter 3+ distinct angle measurements
  5. Calculator provides X, Y, Z center of rotation coordinates

#### **Table-Table Calculator (Trunnion)**
- **URL:** https://mycncapps.com/table-table
- **Purpose:** Trunnion kinematics - both rotary axes on the table (B/C configuration)
- **Key Features:**
  - Separate calibration for C axis (rotation around Z) and B axis (tilt around Y)
  - Calculates **delta offset** between C and B axis centers (critical for RTCP/TCP accuracy)
  - Supports probe program templates (FANUC 30i G-code, Sinumerik 810)
  - Import/export probe log data
  - 3D visualization of both axis centers and offset vector
- **Workflow:**
  1. Set B axis to 0°, probe sphere at 3+ C positions
  2. Return C to 0°, probe sphere at 3+ B positions (e.g., -30°, 0°, +30°)
  3. System calculates both axis centers and inter-axis offset

#### **Additional Calculators**
- **Head-Head:** https://mycncapps.com/head-head (rotary axes on spindle head)
- **Table-Head:** https://mycncapps.com/table-head (mixed configuration)
- **Kinematics Tuner:** https://mycncapps.com/tuner (fine-tuning existing calibration)
- **Plane Converter:** https://mycncapps.com/plane-converter (coordinate transformation tool)

**Technology Stack:** Modern web application, client-side computation, no data sent to servers  
**Version:** v2.0.0 (as of research date)  
**Cost:** Free

---

### 2. **i-Logic 5-Axis Rotation Calculator**
**URL:** https://i-logic.com/utilities/rotarycalc.htm

**Overview:**  
Simple web calculator for determining rotary axis angles needed to mill surfaces at specific orientations.

**Key Features:**
- Calculate A and C axis angles from a perpendicular line to target surface
- Simplified interface for quick angle calculations
- Useful for 5-axis positioning rather than calibration

**Note:** URL returned 403 error during scraping attempt - may have bot protection or access restrictions.

---

## Commercial Hardware & Software Systems

### 3. **Haas Rotary-Axis Calibration Tool**
**URL:** https://www.haascnc.com/productivity/probe-system/rotary-axis-cal-tool.html

**Product:** Physical calibration kit for Haas CNC machines  
**Part Number:** ROTARY-AXIS CAL TOOL  
**Market:** Available for China market (CNY only listing)

#### **Components:**
1. **Precision calibration ball** (tooling ball) - ground and measured gauge sphere
2. **Master gauge-length tool** - matches machine taper (CAT/BT)
3. **Mounting hardware** - multiple base configurations for different rotary models
4. **Heavy-duty carrying case**

#### **Compatible Haas Rotary Models:**
- HRT series (HRT160, HRT210, HRT310, HRT450, HRT600)
- TR series (TR160, TR210, TR310)
- TRT series (TRT70, TRT100, TRT210)
- UMC series (UMC-750, UMC-1000)
- T5C, HA5C series
- VF-TR models (VF-2TR, VF-5TR, VF-6TR)

#### **Requirements:**
- Wireless Intuitive Probing System (WIPS)
- Macros (G65, G66)
- Spindle Orientation
- Coordinate Rotation and Scaling
- Visual Programming System (VPS)
- **Dynamic Work Offsets/Tool Center Point Control (DWO/TCPC)** option

#### **VPS Templates Included:**
- **Rough Set:** Initial C-axis center finding (when Settings 255-257 are empty)
- **Finish Set:** Refinement pass (when approximate values exist)
- **Single Axis:** For 4-axis rotaries or 5-axis where tilt doesn't reach ±90°
- **Trunnion:** For TRT and TR series table-table configurations

#### **Calibration Workflow:**
1. Calibrate probe system using gauge-length tool
2. Mount calibration sphere on rotary table (specific base for each model)
3. Run VPS template to probe sphere at multiple rotary positions
4. System calculates MRZP offsets (Machine Rotary Zero Point)
5. Values written to Settings 255, 256, 257 (C-axis) or equivalent for B/A axes

**Purpose:** Enables DWO/TCPC for simplified 3+2, 4+1, and simultaneous 4/5-axis machining  
**Accuracy Impact:** Improves overall positioning accuracy and allows automatic work offset transformation

**Cost:** Included with DWO/TCPC option purchase, or available separately  
**Note:** Taper of master tool must match machine spindle taper

---

### 4. **Renishaw XR20 Rotary Axis Calibrator**
**URL:** https://www.renishaw.com/en/xr20-rotary-axis-calibrator--15763

**Product Type:** Laser-based measurement system for rotary axis calibration  
**Accuracy:** ±1 arc second

#### **Key Features:**
- Direct measurement of rotary axis positioning errors
- Works with Renishaw XL-80 laser interferometer or XM-60 multi-axis calibrator
- **CARTO software suite** for data collection and analysis
- Compliant with international standards (ISO, ASME, etc.)
- Off-axis measurement capability

#### **CARTO Software Suite Components:**
- **Capture:** Collect laser measurement data
- **Explore:** Powerful analysis to international standards
- **Report:** Generate calibration reports

**Applications:**
- Machine tool rotary axis calibration
- Rotary stages and jigs
- 5-axis machine tool performance verification
- Quality assurance and preventive maintenance

**Market Position:** Professional/industrial grade system  
**Cost:** High-end (pricing not publicly listed, contact vendor)

**Additional Resources:**
- CARTO 3.0 software: https://www.renishaw.com/en/43600.aspx
- Datasheet: https://www.renishaw.com/media/pdf/en/13681e6b22ad4a598dde101c986c2644.pdf

---

### 5. **API Swivelcheck™ Portable CNC Rotary Calibration System**
**URL:** Video demonstration: https://www.youtube.com/watch?v=H5Sc3TmAYEo  
**Manufacturer:** Automated Precision Inc. (API)

**Product Type:** Portable measurement system for rotary axis and swivel table calibration

**Key Features:**
- Measures rotary axes and tilt tables during CNC calibration process
- Portable design for on-machine measurement
- Evaluates vertical rotary axes and table performance
- One-of-a-kind instrument for swivel axis and tilt table measurement

**Applications:**
- Multi-axis machine tool centers
- Swivel axes calibration
- Tilt table performance evaluation
- On-site calibration services

**Market Position:** Industrial/service provider tool  
**Cost:** Professional grade (pricing not publicly available)

---

### 6. **IBS Precision Engineering Rotary Analyzer**
**URL:** https://www.ibspe.com/machine-qualification/rotary-analyzer

**Product Type:** Comprehensive 5-axis machine tool diagnostic system

**Key Features:**
- Full capability for 5-axis machine tool analysis and diagnostics
- Software application included
- Precision measurement for rotary axis performance
- Machine qualification and verification

**Target Market:** Machine shops, OEMs, calibration service providers

---

## Industrial CNC Calibration Software

### 7. **API VeriComp Software**
**URL:** https://apimetrology.com/calibration/

**Product Type:** All-in-one CNC machine calibration software

**Key Features:**
- Gather and generate performance data on CNC machines
- Ensure machines perform to highest quality standards and accuracy
- Machine tool calibration capabilities
- Robotic calibration support
- Performance data reporting

**Use Cases:**
- Regular machine tool calibration cycles
- Quality assurance documentation
- Performance tracking over time

---

### 8. **Attocube Axis Calibration Software**
**URL:** https://www.attocube.com/en/products/laser-displacement-sensor/features/axis-calibration-software

**Product Type:** Software for standardized CNC and CMM calibration

**Key Features:**
- User-friendly interface
- Standardized calibration workflows
- Define any type of machine or axis system
- Works with laser displacement sensors
- Supports CNC machines and Coordinate Measuring Machines (CMMs)

---

## Educational & Community Resources

### 9. **Practical Machinist Forum - Rotary Calibration Threads**

#### **Calibrating and compensating a CNC rotary table**
- **URL:** https://www.practicalmachinist.com/forum/threads/calibrating-and-compensating-a-cnc-rotary-table.248301/
- Discussion of practical methods for leveling and aligning rotary tables
- Community-shared experiences and troubleshooting

#### **Finding center of tilting rotary table (quick method)**
- **URL:** https://www.practicalmachinist.com/forum/threads/quickly-finding-center-of-tilting-rotary-table.347120/
- **Method:** Load tooling ball on rotary, locate at 3 different rotation angles, calculate center from 3 points
- Practical shop-floor technique

#### **4th Axis Alignment/Finding Center**
- **URL:** https://www.practicalmachinist.com/forum/threads/4th-axis-alignment-finding-center.202246/
- Methods for aligning 4th axis rotary indexer on 3-axis mill

---

### 10. **Avid CNC Rotary Calibration Documentation**
**URL:** https://www.avidcnc.com/support/instructions/rotary/calibration_m4/

**Target Audience:** Hobby/prosumer CNC users

**Key Points:**
- Step-by-step calibration procedures
- Must be completed each time rotary assembly is installed
- Alignment, centering, and steps-per-degree configuration
- Accessible instructions for non-industrial users

**Video Tutorial:** https://www.youtube.com/watch?v=dJZ4IF69yu0

---

### 11. **Haas CYCLE9960 - 4th Axis Dynamic Offset Calibration**
**URL:** Video tutorial: https://www.youtube.com/watch?v=o7iAJugS6aE

**Purpose:** Built-in calibration cycle for Haas machines

**Workflow:**
1. Initial 4th axis rotary table setup on vertical machining center
2. Use CYCLE9960 to calibrate centerline automatically
3. Compensate for rotary axis offsets
4. System writes offsets to machine parameters

**Advantages:**
- No external software needed
- Integrated with Haas control
- Automated probe measurement routine

---

## CNC Calculator Resources

### 12. **Learn Your CNC - CNC Calculators**
**URL:** https://www.learnyourcnc.com/cnc-calculators

**Calculators Available:**
- Steps Per MM Calculator (for rotary axis resolution)
- Speed and feed calculators
- Accuracy adjustment tools

**Rotary Relevance:** Steps-per-mm settings determine how far CNC rotary moves when instructed to travel specific degrees

---

### 13. **Maker Hardware - Steps Per mm Calibration Calculator**
**URL:** https://makerhardware.net/steps-per-mm-calibration-calculator/

**Purpose:** Calibrate stepper motor rotary axes for hobby CNC

**Method:**
1. Command specific rotation distance
2. Measure actual rotation achieved
3. Calculate corrected steps/mm (or steps/degree for rotary)
4. Update firmware configuration

---

## Academic & Technical Papers

### 14. **"Identification of geometric errors of rotary axis on multi-axis machine tool"**
**Source:** ScienceDirect  
**URL:** https://www.sciencedirect.com/science/article/abs/pii/S089069551730113X

**Key Topics:**
- Geometric errors of rotary axes identified through kinematic analysis
- Double ball bar measurement method
- Least squares fitting for Position Independent Geometric Errors (PIGEs)
- Mathematical foundation for calibration algorithms

---

### 15. **"A machining test to calibrate rotary axis error motions"**
**Authors:** S. Ibaraki et al. (2014)  
**Source:** ScienceDirect  
**Citations:** 79+  
**URL:** https://www.sciencedirect.com/science/article/abs/pii/S0890695514000996

**Summary:**
- Proposes machining test to parameterize error motions
- Position-dependent geometric errors of rotary axes in 5-axis machines
- Validates calibration through actual cutting tests

---

### 16. **"19ENG07 Met4Wind D8 Report on in-situ machine tool calibration"**
**Source:** PTB (Physikalisch-Technische Bundesanstalt)  
**URL:** https://www.ptb.de/empir2020/fileadmin/documents/empir-2020/Met4Wind/19ENG07_Met4Wind_D8_final.pdf

**Key Topics:**
- Ball plate calibration for machine tool rotary axes
- Least squares separation of different deviations
- Probe measurement speed optimization for accuracy
- Research-grade calibration methodologies

---

## Probe Systems & Accessories

### 17. **Renishaw Machine Tool Probing Systems**

#### **ACS-1 Advanced Calibration Sphere**
- **URL:** https://www.renishaw.com/en/acs-1-advanced-calibration-sphere-for-machine-tool-probes--47296
- Fast probe calibration (length and ball diameter in minutes)
- Reduces human error
- Standard accessory for probe system setup

#### **Machine Tool Probe Calibration Guide**
- **URL:** https://www.renishaw.com/media/pdf/en/16e3072937914b54968e8476692b76e4.pdf
- Overview of probe calibration sequence and importance
- Best practices for workpiece inspection probe setup

---

### 18. **Hexagon PC-DMIS Rotary Table Calibration**
**URL:** https://nexus.hexagon.com/documentationcenter/en-US/bundle/pcdmis-2025.1-nc/page/Step_3_Calibrating_the_Rotary_Table.htm

**Purpose:** CMM (Coordinate Measuring Machine) rotary table calibration

**Workflow:**
1. Create new empty measurement routine
2. Specify probing parameters
3. Execute calibration cycle
4. System stores rotary table alignment and center point

**Forum Discussion:** https://nexus.hexagon.com/community/public/pc-dmis/f/pc-dmis-for-cmms/111755/rotary-table-calibration

---

## Key Calibration Methodologies

### Method 1: Sphere Probing with Least-Squares Fitting
**Most Common Approach**

**Steps:**
1. Mount precision calibration sphere (tooling ball) off-center on rotary table
2. Probe sphere center at reference position (e.g., C=0°)
3. Rotate axis to multiple positions (minimum 3, recommended 5-12)
4. Record X, Y, Z coordinates at each rotation angle
5. Apply least-squares circle fit to determine axis center of rotation
6. Calculate distance from machine home position to rotary axis center

**Mathematical Basis:**
- Rotary axis traces circular path in space as it rotates
- Center of circle = center of rotation
- Least-squares minimizes sum of squared residuals for best fit
- More measurement points improve accuracy by averaging probe noise

**Advantages:**
- Accurate and repeatable
- Standard industry practice
- Works with any probe system
- Provides quality statistics (standard deviation, fit error)

---

### Method 2: Machine Rotary Zero Point (MRZP) Calibration
**Haas-Specific Implementation**

**Purpose:** Define rotary axis centers relative to linear axis home positions

**Stored Parameters:**
- **Settings 255-257:** C-axis center (X, Y, Z from home)
- **Settings 258-260:** B-axis center (X, Y, Z from home)
- **Settings 261-263:** A-axis center (X, Y, Z from home)

**Benefits:**
- Enables Dynamic Work Offsets (DWO) for 3+2 indexing
- Enables Tool Center Point Control (TCPC) for simultaneous 5-axis
- Automatic coordinate transformation
- Simplified setup and programming

**Calibration Frequency:**
- After machine installation
- After rotary table removal/reinstallation
- After machine crash affecting rotary
- Periodic verification (environmental factors)

---

### Method 3: Direct Laser Measurement
**High-Precision Industrial Method**

**Equipment:**
- Laser interferometer (e.g., Renishaw XL-80)
- Rotary axis calibrator (e.g., Renishaw XR20)
- Multi-axis calibrator option (XM-60)

**Measurements:**
- Position accuracy
- Bidirectional repeatability
- Backlash
- Cyclic errors
- Angular positioning error

**Standards Compliance:**
- ISO 230-1, ISO 230-7
- ASME B5.54, B5.57
- VDI/DGQ 3441

**Advantages:**
- Highest accuracy (arc second level)
- Comprehensive diagnostics
- Compliance certification
- Identifies specific error sources

---

## Comparison Matrix

| **Tool/System** | **Type** | **Cost** | **Accuracy** | **User Level** | **Interactive** |
|-----------------|----------|----------|--------------|----------------|-----------------|
| MyCNCApps Kinematic Calculator | Web App | Free | Good (depends on probe quality) | All levels | Yes - Real-time 3D |
| i-Logic Rotation Calculator | Web App | Free | Calculation only | Intermediate | Basic |
| Haas Rotary Cal Tool | Hardware Kit | Mid-range | High (probe-dependent) | Haas users | Via VPS interface |
| Renishaw XR20 + CARTO | Laser System | High ($$$) | ±1 arc second | Professional | Yes - CARTO software |
| API Swivelcheck | Portable System | High ($$$) | Professional grade | Service providers | Via software |
| Avid CNC Documentation | Tutorial | Free | Hobbyist level | Entry/Hobby | Manual process |
| Hexagon PC-DMIS | CMM Software | High ($$$) | Metrology grade | Metrology labs | Yes - PC-DMIS UI |

---

## Implementation Recommendations

### For Hobbyists / Small Shops:
1. **MyCNCApps Single Axis Calculator** (free, easy to use)
2. **Avid CNC calibration procedures** (step-by-step guidance)
3. Basic probe or dial indicator for measurements

### For Production Shops with Haas Machines:
1. **Haas Rotary-Axis Calibration Tool** with WIPS probe
2. **DWO/TCPC option** for simplified programming
3. **VPS templates** for automated calibration
4. Regular verification schedule (monthly/quarterly)

### For High-Precision / Aerospace Applications:
1. **Renishaw XR20 with CARTO software**
2. **Laser interferometer** measurement
3. Full ISO/ASME compliance documentation
4. Annual or semi-annual calibration cycles
5. Environmental compensation

### For Multi-Machine Facilities:
1. **API Swivelcheck** or similar portable system
2. Dedicated calibration technician/team
3. **VeriComp** or equivalent software for tracking
4. Standardized procedures across machine fleet

---

## Key Findings & Trends

### 1. **Free Web-Based Tools Are Mature**
The MyCNCApps Kinematic Calculator suite represents a significant open-source contribution to the CNC community. It provides industrial-grade algorithms (least-squares fitting) in an accessible browser interface without cost.

### 2. **Sphere Probing Is Industry Standard**
Nearly all calibration methods rely on probing a precision sphere (tooling ball) at multiple rotary positions. This approach is mathematically sound, accessible, and repeatable.

### 3. **Automation Through Built-In Cycles**
Modern CNC controls (Haas, Fanuc, Siemens) include dedicated calibration cycles that automate the sphere probing and calculation process, reducing setup time and user error.

### 4. **DWO/TCPC Requires Accurate MRZP**
Dynamic work offsets and tool center point control depend on precisely knowing rotary axis center locations. Poor calibration degrades 5-axis accuracy significantly.

### 5. **Laser Systems for Validation**
While probe-based calibration is sufficient for most work, laser interferometry provides independent verification and diagnostic capabilities for high-value machines or precision requirements.

### 6. **3+ Points Minimum, 5-12 Optimal**
Mathematical fitting requires minimum 3 measurement points, but 5-12 points provide better averaging of probe noise and more reliable quality statistics.

---

## Gaps Identified

### Missing Tools:
1. **Real-time web calculator with live probe data streaming** - Most calculators require manual data entry rather than live connection to CNC control
2. **Mobile app versions** - No iOS/Android apps found for on-machine calibration
3. **Open-source probe program generator** - Limited availability of ready-to-run probe programs for different control types
4. **Budget hardware kits** - Gap between DIY methods and $10K+ professional systems

### Potential Development Opportunities:
1. **Enhanced MyCNCApps-style tool with:**
   - Probe program generator (multi-control support)
   - Live serial/network data import from CNC
   - Machine-specific parameter output (Haas settings, Fanuc params, etc.)
   - Historical calibration tracking
   - Drift analysis over time

2. **Budget calibration sphere kit with:**
   - Pre-measured tooling ball with certificate
   - Universal mounting bases (3D printable designs)
   - Step-by-step procedures for common machines

---

## Conclusion

The CNC rotary calibration landscape includes:

- **Excellent free web tools** (MyCNCApps) for software/calculation needs
- **Commercial hardware kits** (Haas, Renishaw) for turnkey solutions on specific machines  
- **High-end laser systems** (Renishaw XR20, API Swivelcheck) for precision applications
- **Strong community knowledge base** (Practical Machinist, manufacturer forums)

The core methodology (sphere probing + least-squares fitting) is well-established and accessible at all budget levels. The primary barrier is not calculation software (which is free and capable) but rather:
1. Access to precision calibration spheres
2. Probe systems for automated measurement
3. Understanding of calibration procedures
4. Integration with specific machine controls

For a new web-based calibration tool project, the opportunity lies in **integration and automation** rather than calculation algorithms - specifically connecting probe data directly from CNC controls to browser-based calculators and generating machine-specific configuration output.

---

## URLs Summary

**Free Web Calculators:**
- https://mycncapps.com/single-axis
- https://mycncapps.com/table-table
- https://mycncapps.com/head-head
- https://mycncapps.com/table-head
- https://i-logic.com/utilities/rotarycalc.htm

**Commercial Systems:**
- https://www.haascnc.com/productivity/probe-system/rotary-axis-cal-tool.html
- https://www.renishaw.com/en/xr20-rotary-axis-calibrator--15763
- https://www.renishaw.com/en/43600.aspx (CARTO 3.0)
- https://www.ibspe.com/machine-qualification/rotary-analyzer
- https://apimetrology.com/calibration/
- https://www.attocube.com/en/products/laser-displacement-sensor/features/axis-calibration-software

**Educational Resources:**
- https://www.avidcnc.com/support/instructions/rotary/calibration_m4/
- https://www.learnyourcnc.com/cnc-calculators
- https://www.practicalmachinist.com/forum/threads/calibrating-and-compensating-a-cnc-rotary-table.248301/
- https://www.practicalmachinist.com/forum/threads/quickly-finding-center-of-tilting-rotary-table.347120/

**Video Tutorials:**
- https://www.youtube.com/watch?v=o7iAJugS6aE (Haas CYCLE9960)
- https://www.youtube.com/watch?v=H5Sc3TmAYEo (API Swivelcheck)
- https://www.youtube.com/watch?v=dJZ4IF69yu0 (Avid CNC)

---

## Additional Technical Resources

### 19. **LinuxCNC 5-Axis Kinematics & Rotary Calibration**

#### **5-Axis Kinematics Documentation**
- **URL:** https://linuxcnc.org/docs/html/motion/5-axis-kinematics.html
- **Purpose:** Open-source CNC control system with rotary axis support
- **Key Concepts:**
  - Rotary axis coordinate systems (trivkins, gantrykins, 5axiskins)
  - Rot-point values (offset from machine zero to rotary center)
  - Kinematics types: BOTH, IDENTITY, FORWARD_ONLY

#### **LinuxCNC Forum - Calibrating A-Axis**
- **URL:** https://www.forum.linuxcnc.org/38-general-linuxcnc-questions/53911-calibrating-a-axis
- **Key Points:**
  - Scale parameter in steps/degree for rotary axes
  - Example: 200 step motor with 8x microstepping = 1600 steps/360° = 4.444 steps/degree
  - Motor tuning and backlash compensation

#### **Setting Up Rotational Axis Offsets and "Rot-Points"**
- **URL:** https://forum.linuxcnc.org/10-advanced-configuration/41146-setting-up-rotational-axis-offsets-and-rot-points
- **Discussion Topics:**
  - Understanding rotary axis offset calibration for 5-axis kinematics
  - Z-rot-point: distance from Z-machine-zero to primary rotary axis center
  - Practical calibration challenges and community solutions

**LinuxCNC Advantages:**
- Free and open-source
- Full source code access for custom kinematics
- Active community support
- Flexible configuration for experimental setups

**Limitations:**
- Requires technical expertise to configure
- Limited GUI-based calibration tools compared to commercial controls
- Documentation assumes programming/Linux knowledge

---

### 20. **Python/SciPy Least Squares Implementation Resources**

#### **SciPy optimize.least_squares**
- **URL:** https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.least_squares.html
- **Purpose:** Robust least-squares minimization with bounds
- **Key Features:**
  - Handles nonlinear least squares problems
  - Multiple loss functions (linear, soft_l1, huber, cauchy, arctan)
  - Bounds on variables
  - Jacobian approximation

**Example Application to Rotary Calibration:**
```python
import numpy as np
from scipy.optimize import least_squares

def residuals(center, points):
    """Calculate distance from each point to center minus mean radius"""
    distances = np.sqrt(np.sum((points - center)**2, axis=1))
    mean_radius = np.mean(distances)
    return distances - mean_radius

# Example: 5 probe measurements at different C angles
# Each row: [X, Y, Z] coordinates
probe_points = np.array([
    [100.0, 50.0, 25.0],   # C=0°
    [70.71, 70.71, 25.0],  # C=45°
    [50.0, 100.0, 25.0],   # C=90°
    [0.0, 100.0, 25.0],    # C=135°
    [-50.0, 50.0, 25.0]    # C=180°
])

# Initial guess for circle center
x0 = np.mean(probe_points, axis=0)

# Fit circle center
result = least_squares(residuals, x0, args=(probe_points,))
center = result.x
print(f"Rotary axis center: X={center[0]:.4f}, Y={center[1]:.4f}, Z={center[2]:.4f}")
```

#### **NumPy Linear Least Squares**
- **URL:** https://pythonnumericalmethods.studentorg.berkeley.edu/notebooks/chapter16.04-Least-Squares-Regression-in-Python.html
- **Methods:**
  - `numpy.linalg.lstsq` - Direct solver
  - `numpy.linalg.pinv` - Pseudoinverse method
  - `scipy.optimize.curve_fit` - Curve fitting wrapper

**Circle Fitting Algorithm:**
For 2D circle fitting (X-Y plane for C-axis):
```python
import numpy as np

def fit_circle_2d(points):
    """Fit circle to 2D points using algebraic method"""
    x = points[:, 0]
    y = points[:, 1]
    
    # Set up linear system
    A = np.column_stack([2*x, 2*y, np.ones(len(x))])
    b = x**2 + y**2
    
    # Solve least squares
    params = np.linalg.lstsq(A, b, rcond=None)[0]
    
    # Extract center and radius
    xc = params[0]
    yc = params[1]
    r = np.sqrt(params[2] + xc**2 + yc**2)
    
    return xc, yc, r
```

---

### 21. **Open Source & Community Software**

#### **Renishaw RotaryXL (Free Download)**
- **URL:** https://www.renishaw.com/en/calibration-software-downloads--38649
- **Purpose:** Original software for XR20 rotary axis calibrator with XL-80/ML10 laser systems
- **Status:** Legacy software, replaced by CARTO 3.0 but still available
- **Requirements:** Renishaw XR20 hardware
- **Cost:** Free download (requires hardware)

#### **CARTO 3.0 (Free with Hardware)**
- **URL:** https://www.designworldonline.com/carto-3-0-software-simplifies-rotary-axis-calibration/
- **Features:**
  - Quick capture and analyze machine performance data
  - User-friendly interface
  - ISO standard compliance
  - Report generation
- **Availability:** Free download with Renishaw hardware purchase
- **Latest version improvements:** Simplified workflow, enhanced visualization

#### **Reddit r/Metrology Discussion - Open Source Calibration Software**
- **URL:** https://www.reddit.com/r/Metrology/comments/1l8ditc/open_source_calibration_software/
- **Community Consensus:**
  - Limited true open-source metrology calibration software
  - Excel-based solutions common for simple needs
  - Commercial software dominates professional metrology
  - Python/R scripts for custom applications

**Gap Analysis:**
The metrology community lacks comprehensive open-source calibration software comparable to commercial offerings. This represents an opportunity for development.

---

## Mathematical Deep Dive: Circle Fitting Algorithms

### Geometric vs. Algebraic Circle Fitting

#### **Geometric Fitting (Recommended for Calibration)**
Minimizes geometric distance from points to circle:

**Objective Function:**
```
minimize: Σ(√((xi - xc)² + (yi - yc)²) - r)²
```

Where:
- (xc, yc) = circle center
- r = circle radius
- (xi, yi) = measured points

**Advantages:**
- Invariant to coordinate system
- More accurate for calibration applications
- Better handling of measurement noise

**Implementation:** Requires nonlinear optimization (e.g., Levenberg-Marquardt)

#### **Algebraic Fitting (Faster, Less Accurate)**
Minimizes algebraic distance:

**Objective Function:**
```
minimize: Σ((xi - xc)² + (yi - yc)² - r²)²
```

**Advantages:**
- Linear problem, direct solution
- Very fast computation
- Good initial estimate for geometric fitting

**Disadvantages:**
- Not invariant to coordinate transformation
- Biased toward certain point distributions
- Less accurate than geometric method

### Two-Step Hybrid Approach (Industry Best Practice)

**Step 1:** Algebraic fit for initial estimate (fast)
**Step 2:** Geometric fit starting from algebraic solution (accurate)

This approach combines speed and accuracy, commonly used in commercial calibration software.

---

## Calibration Quality Metrics

### Essential Quality Indicators

1. **Standard Deviation of Fit (σ)**
   - RMS distance from points to fitted circle
   - Good: < 0.001 mm for precision probing
   - Acceptable: < 0.005 mm for production work
   - Warning: > 0.010 mm indicates probe issues or mechanical problems

2. **Maximum Deviation**
   - Largest single-point error from fitted circle
   - Should be < 3σ for normal distribution
   - Outliers may indicate probe trigger errors

3. **Condition Number**
   - Measure of point distribution quality
   - Lower is better (well-distributed points)
   - High condition number = points too close together angularly

4. **Repeatability**
   - Run calibration 3x without moving sphere
   - Centers should agree within 0.002 mm
   - Poor repeatability indicates probe or machine issues

### Recommended Test Procedure

**Initial Calibration:**
1. Run full calibration (8-12 points)
2. Check quality metrics
3. If σ > 0.005 mm, investigate:
   - Probe calibration accuracy
   - Sphere surface condition
   - Machine thermal stability
   - Mechanical looseness

**Verification:**
1. Run second calibration immediately
2. Compare center coordinates (should match < 0.002 mm)
3. Check standard deviation consistency

**Acceptance Criteria:**
- σ < 0.005 mm
- Repeatability < 0.002 mm
- Max deviation < 3σ
- All measurements within ±0.010 mm of fitted circle

---

## Best Practices Summary

### Probe Measurement

1. **Sphere Mounting:**
   - Mount rigidly off-center (not on rotary axis centerline)
   - Typical offset: 50-100 mm from center
   - Larger offset = better sensitivity but longer probe paths

2. **Probe Calibration:**
   - Always calibrate probe immediately before rotary calibration
   - Use same gauge-length tool and sphere if possible
   - Verify probe accuracy < 0.002 mm

3. **Measurement Speed:**
   - Use slowest probe speed for highest accuracy
   - Typical: 50-100 mm/min for precision work
   - Fast probing (>300 mm/min) acceptable for rough calibration only

4. **Number of Points:**
   - Minimum: 3 points (least squares requires n≥3)
   - Recommended: 5-8 points for production
   - High precision: 12+ points for best averaging
   - Diminishing returns beyond 12 points

5. **Angular Distribution:**
   - Spread points evenly around full rotation
   - Example for 5 points: 0°, 72°, 144°, 216°, 288°
   - Avoid clustering (e.g., 0°, 10°, 20° is poor distribution)

### Environmental Considerations

1. **Thermal Stability:**
   - Allow machine warm-up (30-60 min)
   - Perform calibration at operating temperature
   - Avoid calibration during rapid temperature changes
   - Record temperature for documentation

2. **Machine Condition:**
   - Check for mechanical looseness before calibration
   - Verify no chips or debris on rotary table
   - Clean probe and sphere surfaces
   - Check for coolant contamination

3. **Timing:**
   - Best: After machine warm-up, before production
   - Frequency: Monthly for precision work, quarterly for general production
   - After: Machine crash, rotary removal/reinstall, table replacement

### Documentation

**Record for Each Calibration:**
- Date and time
- Machine serial number and rotary model
- Operator name
- Ambient temperature
- Probe serial number and calibration date
- Sphere diameter and serial number (if certified)
- Number of measurement points
- Calculated center coordinates (X, Y, Z)
- Standard deviation of fit
- Maximum deviation
- Any anomalies or issues observed

**Trend Analysis:**
Plot center coordinates over time to detect:
- Thermal drift patterns
- Mechanical wear
- Gradual alignment changes
- Seasonal temperature effects

---

## Troubleshooting Common Issues

### High Standard Deviation (σ > 0.010 mm)

**Possible Causes:**
1. Poor probe calibration
2. Contaminated sphere surface
3. Mechanical looseness in rotary table
4. Probe triggering inconsistency
5. Machine thermal instability

**Diagnostic Steps:**
1. Clean sphere thoroughly, recalibrate
2. Verify probe repeatability on fixed sphere (should be < 0.002 mm)
3. Check rotary table mounting bolts
4. Reduce probe speed and retry
5. Allow longer thermal stabilization

### Poor Repeatability (>0.005 mm between runs)

**Possible Causes:**
1. Machine thermal drift
2. Rotary axis backlash
3. Loose mechanical components
4. Inconsistent probe approach direction

**Solutions:**
1. Allow thermal stabilization
2. Perform backlash compensation calibration
3. Inspect and tighten rotary mounting
4. Use consistent probe approach vectors

### Center Coordinates Outside Expected Range

**Possible Causes:**
1. Sphere mounted on wrong location
2. Rotary table moved since last calibration
3. Machine coordinate system changed
4. Wrong axis selected in software

**Solutions:**
1. Verify sphere mounting position matches procedure
2. Check rotary table is in correct orientation
3. Confirm machine home position
4. Review calibration software axis selection

### Z-Axis Center Coordinate Incorrect

**Specific Issue:** Z coordinate of rotary center seems wrong

**Common Cause:** Sphere not at same Z height as rotary centerline

**Solution:**
- For horizontal rotary (C-axis): Sphere Z should match table surface height
- For tilt axes: Use multiple measurements at different tilt angles
- Verify sphere mounting height with gauge blocks if available

---

## Future Trends & Development Opportunities

### Emerging Technologies

1. **AI-Assisted Calibration:**
   - Automated anomaly detection
   - Predictive maintenance based on calibration drift
   - Optimal point distribution recommendations

2. **Real-Time Monitoring:**
   - Continuous thermal compensation
   - Live calibration drift tracking
   - Automatic re-calibration triggers

3. **Cloud-Based Calibration Management:**
   - Multi-machine fleet tracking
   - Centralized calibration records
   - Automated compliance reporting

4. **Mobile Integration:**
   - Tablet/phone apps for on-machine calibration
   - Bluetooth probe data streaming
   - QR code sphere certificates

### Open Source Development Gaps

**Opportunity Areas:**
1. **Comprehensive calibration suite** (like MyCNCApps but with more features)
2. **Direct CNC control integration** (live probe data import)
3. **Machine parameter generators** (output for Fanuc, Haas, Siemens, etc.)
4. **Historical tracking database** (SQLite-based calibration log)
5. **Mobile-first calibration app** (for shop floor use)

### Recommended Technology Stack for New Tool

**Frontend:**
- React or Vue.js for interactive web UI
- Three.js for 3D visualization
- Plotly.js for quality metric charts
- Progressive Web App (PWA) for offline capability

**Backend:**
- Python FastAPI for calculation engine
- NumPy/SciPy for least-squares fitting
- SQLite for calibration history
- JSON export for machine parameters

**Features to Include:**
- Real-time circle fitting as points are added
- Quality metrics dashboard
- Multiple machine format export (Haas, Fanuc, Siemens, LinuxCNC)
- Probe program generator
- Historical trend analysis
- PDF report generation
- Multi-axis support (single, trunnion, head-head, table-head)

---

## Conclusion & Recommendations

### Key Takeaways

1. **Free Tools Are Sufficient for Most Users:**
   - MyCNCApps provides excellent free web-based calculators
   - Algorithms are well-established (least-squares circle fitting)
   - Barrier is hardware (probe/sphere) not software

2. **Commercial Systems Offer Integration:**
   - Haas, Renishaw, API systems provide turnkey solutions
   - Main value: Integration with specific hardware, not algorithms
   - Premium cost justified for high-volume or precision applications

3. **Open Source Opportunity:**
   - Gap: Direct CNC integration and machine parameter generation
   - MyCNCApps proves browser-based approach is viable
   - Potential for mobile app with live probe streaming

4. **Calibration Is Critical for 5-Axis:**
   - Poor rotary calibration destroys 5-axis accuracy
   - DWO/TCPC requires accurate MRZP values
   - Regular verification prevents drift accumulation

### For Your Project (y2)

Based on the existing `inverse_solver.py` and web interface in this repository:

**Recommended Approach:**
1. **Leverage existing Python backend** for least-squares calculations
2. **Extend web interface** (`inverse_solver_web.html`) with rotary calibration mode
3. **Add circle fitting module** using NumPy/SciPy (similar to existing centerline math)
4. **Implement quality metrics** (standard deviation, max deviation, repeatability)
5. **Generate machine parameter output** (Haas MRZP settings, LinuxCNC rot-points)

**Differentiation from MyCNCApps:**
- **Focus on BobCAD integration** (if that's the target workflow)
- **Add machine parameter templates** (direct copy-paste to control)
- **Include calibration workflow wizard** (step-by-step guidance)
- **Offer offline capability** (PWA with local storage)
- **Historical tracking** (SQLite database of calibration runs)

**Technical Implementation:**
```python
# Add to inverse_solver.py or new rotary_calibration.py
import numpy as np
from scipy.optimize import least_squares

def fit_rotary_axis_center(probe_points, axis='C'):
    """
    Fit rotary axis center from probe measurements
    
    Args:
        probe_points: Nx4 array [angle, X, Y, Z]
        axis: 'C' (Z rotation), 'B' (Y rotation), or 'A' (X rotation)
    
    Returns:
        center: (X, Y, Z) center of rotation
        radius: Mean radius
        std_dev: Standard deviation of fit
        max_dev: Maximum deviation
    """
    # Implementation based on MyCNCApps approach
    # ... circle fitting algorithm ...
    pass
```

---

## Appendix: Quick Reference URLs

**Free Calculators:**
- MyCNCApps Single Axis: https://mycncapps.com/single-axis
- MyCNCApps Trunnion: https://mycncapps.com/table-table

**Commercial Systems:**
- Haas Calibration Tool: https://www.haascnc.com/productivity/probe-system/rotary-axis-cal-tool.html
- Renishaw XR20: https://www.renishaw.com/en/xr20-rotary-axis-calibrator--15763

**Technical References:**
- LinuxCNC 5-Axis Kinematics: https://linuxcnc.org/docs/html/motion/5-axis-kinematics.html
- SciPy Least Squares: https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.least_squares.html

**Video Tutorials:**
- Haas CYCLE9960: https://www.youtube.com/watch?v=o7iAJugS6aE
- Avid CNC Calibration: https://www.youtube.com/watch?v=dJZ4IF69yu0

---

**End of Report**
