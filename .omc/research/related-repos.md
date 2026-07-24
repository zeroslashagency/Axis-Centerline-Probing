# Rotary-Axis Centerline / Center-of-Rotation Calibration — Prior Art

All open-source GitHub repos related to **probing a few points at different rotation angles, running a least-squares fit, and recovering the exact center-of-rotation + axis vector** (down to micron / sub-micron precision).

Compiled from four parallel search streams: CNC/RTCP, turntable/3D-scan, robot/hand-eye, and math primitives.
Format: ⭐ stars · repo · language · license · method.

---

## Tier 1 — Directly recover a rotary axis (center + direction) from a few points

| ⭐ | Repo | Lang | License | Method |
|---|------|------|---------|--------|
| 130 | [bqlabs/horus](https://github.com/bqlabs/horus) | Python | GPL-2.0 | **Canonical open recipe** (bq Ciclop): solvePnP a board at many turntable angles → SVD `fit_plane` (normal = axis dir) + `fit_circle` (center = axis point) |
| 46 | [neuebot/Kinematic-Calibration](https://github.com/neuebot/Kinematic-Calibration) | MATLAB | GPL-3.0 | **Closest algorithmic match**: sweep one joint, capture EE points, fit 3D circle + dual-vector geometry → axis center & direction → DH params |
| 36 | [fdev31/thot](https://github.com/fdev31/thot) | Python | none | Clean re-impl of Horus/Ciclop: per-angle solvePnP point set → `fit_plane` + `fit_circle` → `platform_rotation` (axis) + `platform_translation` (center) |
| 21 | [RuiWang6188/Monovision-3D-Reconstruction-System](https://github.com/RuiWang6188/Monovision-3D-Reconstruction-System) | C++ | none | Reconstructs center-marker 3D points via laser-plane intersection, `cv::fitLine` (L2) fits rotation axis directly |
| ~1 | [colinzhenli/robocloth](https://github.com/colinzhenli/robocloth) | Python | none | **Most mathematically complete**: Umeyama Sim(3) → stacked linear `(I−R)p` center solve → Levenberg-Marquardt axis refinement on S² across all angles |
| 0 | [qicecrem/TurntableLaser3DScanner](https://github.com/qicecrem/TurntableLaser3DScanner) | C++/C | none | `fit3DCircle`: ArUco/solvePnP centers → SVD plane fit → `cv::solve(DECOMP_SVD)` circle-center LS; axis_dir = plane normal, center = circle center |

---

## Tier 2 — Math primitives (the "3-4 points → solve" fitter itself)

### Circle / axis-of-rotation fitters

| ⭐ | Repo | Lang | License | Method |
|---|------|------|---------|--------|
| 663 | [leomariga/pyRANSAC-3D](https://github.com/leomariga/pyRANSAC-3D) | Python | Apache-2.0 | RANSAC fit of line/plane/sphere/cylinder/circle — cylinder/circle axis = rotation axis, outlier-robust |
| 11 | [CristianoPizzamiglio/circle-fitting-3d](https://github.com/CristianoPizzamiglio/circle-fitting-3d) | Python | BSD-2-Clause | PCA/SVD plane (normal = axis dir) + Kåsa algebraic circle LS → center + radius |
| 11 | [DLuensch/Least-Squares-Circle-Fitting-Kasa-Method-](https://github.com/DLuensch/Least-Squares-Circle-Fitting-Kasa-Method-) | C++ | none | Kåsa algebraic LS circle fit (2D) — the core after plane projection |
| 9 | [feanor12/CircleFit.jl](https://github.com/feanor12/CircleFit.jl) | Julia | MIT | Algebraic + geometric LS circle fit; 3D yields plane normal (axis) + center |
| 9 | [acraig5075/best-fit](https://github.com/acraig5075/best-fit) | C++ | none | Least-squares adjustment of x,y data to best line / circle / ellipse |
| 8 | [WangKuin/SpatialCircleFitting-](https://github.com/WangKuin/SpatialCircleFitting-) | MATLAB | none | Spatial 3D circle LS: fit plane then circle, returns center + normal |
| 7 | [RobMa/circle_fit](https://github.com/RobMa/circle_fit) | C++ | none | C++ LS circle fitting library (algebraic + geometric) |
| 5 | [ermiaetemadi/Least-Squares-Fitting-of-Circles-and-Ellipses](https://github.com/ermiaetemadi/Least-Squares-Fitting-of-Circles-and-Ellipses) | Jupyter | none | Companion to Gander-Golub-Strebel classic (geometric LM + algebraic) |
| 5 | [horchler/circfit](https://github.com/horchler/circfit) | MATLAB | none | Closed-form LS X-Y circle fit |
| 2 | [dvida/GreatCircleFit](https://github.com/dvida/GreatCircleFit) | Python | MIT | Fits great circle (plane through origin) to 3D points via SVD — normal = rotation-axis direction |

### Sphere fitters (center = center of rotation)

| ⭐ | Repo | Lang | License | Method |
|---|------|------|---------|--------|
| 0 | [pajeeloy/LeastSquaresSphereFitting](https://github.com/pajeeloy/LeastSquaresSphereFitting) | Python | MIT | Closed-form linear LS sphere fit (algebraic) → center |
| 0 | [kangkabseok2021/geometric_primitive_fitting](https://github.com/kangkabseok2021/geometric_primitive_fitting) | C++ | none | Custom LM sphere fit minimizing Σ(‖pᵢ−c‖−r)² for CMM-style noisy points |

### Cylinder / line fitters (axis direction)

| ⭐ | Repo | Lang | License | Method |
|---|------|------|---------|--------|
| 30 | [xmba15/ransac_lines_fitting_gpu](https://github.com/xmba15/ransac_lines_fitting_gpu) | C++ | none | GPU RANSAC multi-line fitting on 2D/3D point clouds |
| 20 | [mahirkabir/point-cloud-cylinder-fitting](https://github.com/mahirkabir/point-cloud-cylinder-fitting) | C++ | none | Fits a cylinder to 3D points (cylinder axis = rotation axis) |
| 6 | [soumyadeep94/Line-Fitting](https://github.com/soumyadeep94/Line-Fitting) | C++ | none | Best-fit line of 3D points via LS |
| 0 | [cuixing158/SVD-Fit-Line](https://github.com/cuixing158/SVD-Fit-Line) | - | none | SVD linear LS straight-line fit (2D/3D) — line direction = axis direction |
| 0 | [Someityhuihui/PointCloud_Cylinder_Fitting](https://github.com/Someityhuihui/PointCloud_Cylinder_Fitting) | - | none | Robust cylinder fit via (Weighted) Randomized Least Trimmed Squares, outlier-robust |

### Helical / screw axis (direct axis recovery between poses)

| ⭐ | Repo | Lang | License | Method |
|---|------|------|---------|--------|
| 4 | [jdlaurence/XROMM_HelicalAxis](https://github.com/jdlaurence/XROMM_HelicalAxis) | MATLAB | GPL-3.0 | Instantaneous helical/screw axis of rotation between two rigid-body poses |
| 2 | [exanvub/HelicalAxisProject](https://github.com/exanvub/HelicalAxisProject) | Python | none | Helical-axis estimation from motion-capture rigid-body data (biomech AoR) |
| 2 | [NaomiOrlandi/axis_of_rotation](https://github.com/NaomiOrlandi/axis_of_rotation) | Python | none | Small utility for computing an axis of rotation |
| 0 | [AnyBody/iaor](https://github.com/AnyBody/iaor) | - | NOASSERTION | Instantaneous axis of rotation in the AnyBody modeling system |

---

## Tier 3 — Turntable axis via plane/RANSAC + registration (axis used, partially fit)

| ⭐ | Repo | Lang | License | Method |
|---|------|------|---------|--------|
| 209 | [mariolukas/FabScanPi-Server](https://github.com/mariolukas/FabScanPi-Server) | Python/JS | GPL-2.0 | RANSAC + SVD plane fit (Hesse normal form) + ArUco `solvePnP` to establish turntable plane + laser geometry |
| 1 | [sankalp-s/depth-based-rotation-estimation](https://github.com/sankalp-s/depth-based-rotation-estimation) | Python | MIT | Per-frame RANSAC plane fit on depth cloud, tracks dominant normal across frames → object rotation axis |
| 0 | [xss3009/rk3588-furniture-3d-measurement](https://github.com/xss3009/rk3588-furniture-3d-measurement) | Python | none | Stores axis as point+direction+angle_sign; `np.linalg.lstsq` base-plane fit + ICP-registration to resolve angle sign |
| 0 | [WuWingKit/plant3d](https://github.com/WuWingKit/plant3d) | Python | MIT | Kinect + turntable; solvePnP + Open3D FPFH/RANSAC → ICP pose-graph (registration substitute, no explicit axis) |

---

## Tier 4 — CNC-specific (adjacent, NOT a rotary-centerline solver)

| ⭐ | Repo | Lang | License | Method |
|---|------|------|---------|--------|
| 10 | [bhowiebkr/awesome-ballbar](https://github.com/bhowiebkr/awesome-ballbar) | Python | MIT | Ballbar circularity; swept circle + `scipy curve_fit` for machine geometric error. Has `linuxcnc_ballbar_check.py` |
| 2 | [4r19415/5-axis-Rotation-tool-center-point-RTCP-](https://github.com/4r19415/5-axis-Rotation-tool-center-point-RTCP-) | NCL | none | **Empty repo** titled 5-axis RTCP — nobody filled the gap |
| 0 | [MG0203/ballbar-calibration](https://github.com/MG0203/ballbar-calibration) | Python | none | Bare ballbar-data calibration scripts (no README) |
| 0 | [asaelrios/qc20-readings](https://github.com/asaelrios/qc20-readings) | Python | GPL-3.0 | Parses Renishaw QC20 ballbar readings |
| — | [vlachoudis/bCNC](https://github.com/vlachoudis/bCNC) | Python | GPL-3.0 | grbl sender; XYZ boss/bore center probing only — no rotary center-of-rotation |
| — | [chottabich/QtWoodpecker](https://github.com/chottabich/QtWoodpecker-master-1360x768_XXL) | Python | — | LinuxCNC `probe_routines.py`: XY boss/pocket center probing, no rotary/kinematic fit |
| 0 | [bildobodo/lcnc-suite](https://github.com/bildobodo/lcnc-suite) | Vue/Py | — | LinuxCNC WebSocket gateway UI, not calibration |

---

## Tier 5 — Robot serial-manipulator kinematic calibration (same math, articulated targets)

### POE / DH nonlinear least-squares parameter ID

| ⭐ | Repo | Lang | License | Method |
|---|------|------|---------|--------|
| 219 | [Sarrasor/RoboticManipulators](https://github.com/Sarrasor/RoboticManipulators) | Python | MIT | FK/IK/Jacobian + geometric calibration for manipulators |
| 116 | [platonics-delft/kinematics_calibration](https://github.com/platonics-delft/kinematics_calibration) | Python | MIT | Cobot calibration without external metrology (MUKCa) |
| 64 | [PhilNad/robot-arm-kinematic-calibration](https://github.com/PhilNad/robot-arm-kinematic-calibration) | Python | MIT | POE-based calibration in axis-configuration-space with adjoint error model; minimal-parameter nonlinear LS |
| 59 | [cursi36/Kalibrot](https://github.com/cursi36/Kalibrot) | MATLAB | MIT | Nonlinear LS DH-parameter identification from pose data with Jacobian iteration |
| 24 | [tu-darmstadt-ros-pkg/hector_calibration](https://github.com/tu-darmstadt-ros-pkg/hector_calibration) | C++ | none | ROS kinematics/camera/LIDAR calibration suite |
| 23 | [drliaowu/Minimal_Robot_Calibration_Using_Position](https://github.com/drliaowu/Minimal_Robot_Calibration_Using_Position) | MATLAB | none | Minimal POE model from position-only measurements (Wu et al., IEEE T-ASE 2015) |
| 22 | [JuliaRobotics/MotionCaptureJointCalibration.jl](https://github.com/JuliaRobotics/MotionCaptureJointCalibration.jl) | Julia | NOASSERTION | Kinematic calibration from mocap marker data (nonlinear optimization over joint params) |
| 18 | [Alcatrazee/Robot_calibration_algorithm](https://github.com/Alcatrazee/Robot_calibration_algorithm) | MATLAB | none | POE calibration via axis configuration space + adjoint error model |
| 14 | [ctu-vras/multirobot-calibration](https://github.com/ctu-vras/multirobot-calibration) | MATLAB | none | Multi-sensor MATLAB toolbox for robot kinematic calibration |
| 13 | [drliaowu/Minimal_Robot_Calibration](https://github.com/drliaowu/Minimal_Robot_Calibration) | MATLAB | none | Minimal POE-formula serial-robot calibration (Yang et al., RCIM 2014) |
| 8 | [drliaowu/Robot_Base_Frame_Calibration](https://github.com/drliaowu/Robot_Base_Frame_Calibration) | MATLAB | none | Finds robot base frame by hand-eye calibration using 3D position data |
| 5 | [haoyihan/Cali_Matlab](https://github.com/haoyihan/Cali_Matlab) | MATLAB | none | Kinematic parameter calibration for 6-axis industrial manipulators |
| 3 | [marcope-98/kinematic-calibration](https://github.com/marcope-98/kinematic-calibration) | C++ | MIT | C++17 nonlinear LS kinematic calibration aligning model to real poses |
| 1 | [CemSToker/HMC-](https://github.com/CemSToker/HMC-) | Python | none | Bayesian DH-param calibration (PyMC/NumPyro/JAX, parallel tempering) with full uncertainty |
| 1 | [FangZhanglz/Calibration-of-DH-Parameters-for-Robotic-Arm](https://github.com/FangZhanglz/Calibration-of-DH-Parameters-for-Robotic-Arm) | - | none | DH-parameter calibration code (minimal docs) |
| 0 | [the2nake/arm-calibration](https://github.com/the2nake/arm-calibration) | Rust | none | DH-param calibration from reference points via gravitational search (metaheuristic) |
| 0 | [Mashal-Asif/6-DOF-Industrial-Robot-Kinematic-Calibration-Trajectory-Control](https://github.com/Mashal-Asif/6-DOF-Industrial-Robot-Kinematic-Calibration-Trajectory-Control) | Python | none | 6-DOF DH optimization + trajectory framework |

### Hand-eye / robot-world AX=XB (pose-pair axis-consistent estimation)

| ⭐ | Repo | Lang | License | Method |
|---|------|------|---------|--------|
| 1160 | [IFL-CAMP/easy_handeye](https://github.com/IFL-CAMP/easy_handeye) | Python | NOASSERTION | Automated hand-eye calibration wrapping OpenCV/Tsai-Lenz AX=XB solvers |
| 614 | [jhu-lcsr/handeye_calib_camodocal](https://github.com/jhu-lcsr/handeye_calib_camodocal) | C++ | BSD-2-Clause | Accurate AX=XB via CamOdoCal (rotation from quaternion/screw-congruence, then translation LS) |
| 283 | [marcoesposito1988/easy_handeye2](https://github.com/marcoesposito1988/easy_handeye2) | Python | LGPL-3.0 | ROS2 port of easy_handeye AX=XB calibration |
| 246 | [RealManRobot/hand_eye_calibration](https://github.com/RealManRobot/hand_eye_calibration) | Python | none | Eye-in/eye-to-hand AX=XB tutorial + impl for RealMan arm + D435 |
| 204 | [moveit/moveit_calibration](https://github.com/moveit/moveit_calibration) | C++ | BSD-3-Clause | MoveIt hand-eye calibration tools (AX=XB, OpenCV backends) |
| 163 | [ahundt/grl](https://github.com/ahundt/grl) | C++ | BSD-2-Clause | Robotics C++11 lib incl. hand-eye calibration + constrained-optimization IK |
| 162 | [zhixy/SolveAXXB](https://github.com/zhixy/SolveAXXB) | CMake | none | C++ lib solving AX=XB via Kronecker-product linear LS (Andreff-style) |
| 69 | [amy-tabb/RWHEC-Tabb-AhmadYousef](https://github.com/amy-tabb/RWHEC-Tabb-AhmadYousef) | C++ | MIT | Robot-world/hand-eye simultaneous calibration (nonlinear cost, multiple parameterizations) |
| 60 | [ZiqiChai/simplified_eye_hand_calibration](https://github.com/ZiqiChai/simplified_eye_hand_calibration) | C++ | none | Eye-in/eye-to-hand AX=XB CMake project |
| 49 | [portgasray/ur5_realsense_calibration](https://github.com/portgasray/ur5_realsense_calibration) | C++ | none | Automatic UR5↔RealSense hand-eye calibration |
| 46 | [hongtaowu67/calibration_toolbox](https://github.com/hongtaowu67/calibration_toolbox) | Python | none | Robot hand-eye calibration toolbox |
| 45 | [zjulion/handeyecat](https://github.com/zjulion/handeyecat) | C++ | MIT | Fast Tsai hand-eye AX=XB implementation |
| 43 | [ihtishamaliktk/RWHE-Calib](https://github.com/ihtishamaliktk/RWHE-Calib) | MATLAB | none | Comparative study of simultaneous robot-world/hand-eye methods |
| 29 | [zarathustr/hand_eye_SO4](https://github.com/zarathustr/hand_eye_SO4) | MATLAB | none | SO(4)-based solution to AX=XB |
| 13 | [zarathustr/hand_eye_corr](https://github.com/zarathustr/hand_eye_corr) | MATLAB | none | Correspondence matching for AX=XB |
| 11 | [yanhaoy/MiniTripodHeads](https://github.com/yanhaoy/MiniTripodHeads) | Python | none | Gradient-descent solution of AX=XB |
| 10 | [jaymwong/seline](https://github.com/jaymwong/seline) | C++ | BSD-2-Clause | 6-DOF eye-hand pose estimation/calibration from kinematics |
| 7 | [dectrfov/Hand-eye-calibration](https://github.com/dectrfov/Hand-eye-calibration) | MATLAB | none | Base-frame hand-eye calibration from 3D position data |
| 6 | [MobileManipulation/eye_hand_calibration](https://github.com/MobileManipulation/eye_hand_calibration) | Python | BSD-3-Clause | Simultaneous camera intrinsic + extrinsic calibration using precise FK |

---

## Tier 6 — Hardware-only turntables (no axis math — context only)

Known/encoder axis or pure automation, no fit:
[willi19/paradex](https://github.com/willi19/paradex) (encoder axis → COLMAP), [tbuser/spinscan](https://github.com/tbuser/spinscan) (assumes centered axis), [MGX3D/Turntable](https://github.com/MGX3D/Turntable) (hardware), plus ~20 Arduino/ESP photogrammetry rigs: mstevenson/PhotogrammetryTurntable, kexibq-official/photogrammetry-turntable, joehrz/PhotoPi, Snowblxnd/AutomatedTurntable, neixlo/3DScanner, meduag/Rotary-Turntable-for-3D-Scanning, fluetke/RotaTable, benklop/libciclops, LibreScanner/ciclop, smoreira/CiclopArduino.

---

## Bottom line

1. **No single high-star, purpose-built "probe a few points → recover one rotary centerline + direction to sub-micron" library exists.** The CNC/machine-tool version is owned by proprietary controls (Heidenhain KinematicsOpt, Fanuc, Renishaw AxiSet). The empty `4r19415/...RTCP-` repo is almost poetic.
2. **Everyone re-derives the same two-step math by hand:** algebraic seed (Kåsa circle fit / SVD plane) → geometric Levenberg-Marquardt refinement. The one repo doing it rigorously standalone (`colinzhenli/robocloth`) has ~1 star.
3. **The dominant open recipe (bq Horus/Ciclop) is turntable/vision-scoped and GPL-2.0** — nobody has lifted the clean "plane-fit + circle-fit + LM refine" core into a general, permissively-licensed, source-agnostic precision axis-of-rotation library.

**The opening:** a small MIT/Apache, source-agnostic library taking N probed points at K angles → center + axis vector + fit residuals + honest uncertainty. Closest references to study/borrow: `neuebot/Kinematic-Calibration` (geometry) and `colinzhenli/robocloth` (refinement).
