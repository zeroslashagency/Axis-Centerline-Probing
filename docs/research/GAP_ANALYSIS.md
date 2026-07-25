# GAP ANALYSIS: PLAN.md vs Current Implementation

**Analysis Date**: 2026-07-24  
**Project**: Rotary Centerline Calibration — Two-Phase Workflow  
**Analyst**: Kiro Subagent (Codebase Exploration Specialist)

---

## EXECUTIVE SUMMARY

**Current State**: The system has a **single-phase workflow** focused on analyzing individual measurements and predicting optimal G values. The historical database contains Phase 1 G-sweep data (12 trials, G=0.0→1.0 mm), but the web interface and backend do NOT distinguish between Phase 1 and Phase 2.

**Required State** (per PLAN.md): A **two-phase workflow**:
- **Phase 1**: G-Offset Sweep — test G values from 0.0→1.0 mm with fixed TZ/AY/AZ, identify optimal G
- **Phase 2**: TZ/AY/AZ Refinement — use optimal G (fixed), adjust TZ/AY/AZ via inverse solver until convergence

**Gap Severity**: **HIGH** — The specification describes a fundamentally different workflow than what exists.

---

## 1. DETAILED COMPONENT ANALYSIS

### 1.1 Python Backend

| Component | What Exists | What's Needed | Gap Severity |
|-----------|-------------|---------------|--------------|
| **deep_analysis_engine.py** | ✅ Single measurement analysis<br>✅ Quality metrics<br>✅ Autonomous loop (generic)<br>✅ Nearest trial matching | ❌ Phase 1: G-sweep batch processor<br>❌ Phase 2: TZ/AY/AZ refinement loop<br>❌ Phase distinction in data model<br>❌ G-sweep optimal selector | **HIGH** |
| **inverse_solver.py** | ✅ Inverse calculation (decoupled)<br>✅ VMX field model<br>✅ Gain matrix | ✅ **READY** for Phase 2<br>⚠️ Needs integration into refinement loop | **LOW** |
| **vmx_integration.py** | ✅ VMX formula calculator<br>✅ Sensitivity analysis<br>✅ Error propagation<br>✅ Geometric corrections | ✅ **READY** for both phases<br>⚠️ Needs phase-aware context | **LOW** |
| **centerline.py** | ✅ VMXFieldCalc<br>✅ BCCenterlineCalc<br>✅ Gain matrix | ✅ **READY** — core math correct | **NONE** |

**Backend Summary**:
- Core calculation engines are ready
- Missing: Phase 1 G-sweep orchestration
- Missing: Phase 2 refinement orchestration with inverse solver
- Missing: Phase-aware data models and API endpoints

---

### 1.2 Web Interface

#### 1.2.1 Main Interface (`web/index.html`)

**Current Tabs**:
1. ★ Smart Solver — single measurement → predict G
2. Forward calc — VMX field calculator
3. Least-squares fit — multi-angle circle fit
4. Sensitivity — gain table viewer
5. Inverse solver — underdetermined inverse problem
6. **Hurco Calibrator** — 4-station measurement with G slider
7. Auto solver — autonomous test solver

**What's Missing**:
- ❌ **Phase 1 Tab**: G-Sweep Workflow
  - Batch input table for multiple G trials
  - G-sweep results aggregation
  - Optimal G selection interface
  - Sweep visualization (G vs centerline chart)
  
- ❌ **Phase 2 Tab**: TZ/AY/AZ Refinement Workflow
  - Fixed G input (from Phase 1)
  - TZ/AY/AZ adjustment interface
  - Inverse solver integration
  - Convergence tracker
  - Iteration history display

**Gap Severity**: **HIGH** — The two-phase workflow is completely absent from the UI.

---

#### 1.2.2 Deep Analysis Interface (`web/deep_analysis.html`)

**What Exists**:
- ✅ Master Data input (TZ, AY, AZ)
- ✅ Measurement input (A1, A2, B1, B2)
- ✅ Quality metrics display
- ✅ Autonomous loop button (simulation only)

**What's Missing**:
- ❌ Phase 1: G-sweep configuration and execution
- ❌ Phase 2: Distinction from Phase 1
- ❌ Phase-aware UI state management
- ❌ API integration (currently runs autoSolver.js client-side only)

**Gap Severity**: **MEDIUM** — Has basic structure but needs phase separation.

---

#### 1.2.3 JavaScript Modules

| Module | Phase Support | Gap Analysis |
|--------|---------------|--------------|
| **smartSolver.js** | ❌ Single-phase | Predicts G from measurements (Phase 1 output)<br>❌ No G-sweep batch support<br>❌ No Phase 2 awareness |
| **autoSolver.js** | ❌ Single-phase | Similar to smartSolver<br>❌ No phase distinction<br>❌ Works on individual measurements only |
| **hurco.js** | ⚠️ Hybrid | Has G slider (Phase 1 concept)<br>Has TZ/AY/AZ inputs (Phase 2 concept)<br>❌ Mixes both phases without separation<br>❌ No phase workflow logic |
| **inverse.js** | ⚠️ Phase 2 ready | Implements inverse solver UI<br>✅ Could support Phase 2<br>❌ Not integrated into workflow |
| **visualization.js** | ✅ Phase-agnostic | Generic charting — usable for both phases |
| **centerline.js** | ✅ Phase-agnostic | Core math — usable for both phases |

**JavaScript Summary**:
- **smartSolver.js** and **autoSolver.js** are single-measurement analyzers (conceptually Phase 1 endpoint, but don't orchestrate sweep)
- **hurco.js** inadvertently mixes Phase 1 and Phase 2 concepts without workflow structure
- **inverse.js** exists but is isolated, not integrated into Phase 2 workflow
- ❌ **Missing**: G-sweep orchestrator module
- ❌ **Missing**: Phase 2 refinement loop controller

---

### 1.3 Historical Database

**What Exists** (`web/hurco_trials.json`):
- ✅ 12 trials with G values: 0.0, 0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0
- ✅ TZ/AY/AZ parameters for each trial
- ✅ Measurements: A1, A2, B1, B2
- ✅ Quality assessments
- ✅ Metadata confirms: "Manual 4-axis rotary centerline calibration record"

**Analysis**:
- ✅ Data shows TZ/AY/AZ **nearly constant** across trials 1-12:
  - TZ: 607.640 → 607.681 mm (Δ = 0.041 mm)
  - AY: 280.390 → 280.405 mm (Δ = 0.015 mm)
  - AZ: 407.518 → 407.690 mm (Δ = 0.172 mm)
- ✅ G value **systematically swept** from 0.0 → 1.0 mm
- ✅ This confirms **Phase 1 G-sweep** was performed historically

**What's Missing**:
- ❌ **Phase tagging**: Trials not marked as "phase1" vs "phase2"
- ❌ **Phase 2 trials**: No historical data for TZ/AY/AZ refinement iterations
- ❌ **Linkage**: No explicit connection between Phase 1 optimal G and Phase 2 refinement runs

**Gap Severity**: **MEDIUM** — Data supports Phase 1, but schema doesn't distinguish phases.

---

## 2. FEATURE-BY-FEATURE GAP MATRIX

### Phase 1: G-Offset Sweep

| Feature | Spec (PLAN.md) | Current Implementation | Status | Priority |
|---------|----------------|------------------------|--------|----------|
| **Baseline Setup** | Set fixed TZ, AY, AZ | Manual input exists (deep_analysis.html) | ⚠️ Partial | P1 |
| **G-Sweep Configuration** | Define G range (start, end, step) | ❌ Not implemented | ❌ Missing | P0 |
| **Batch G Trial Execution** | For each G: input → measure → record | ❌ Not implemented | ❌ Missing | P0 |
| **Per-Trial Analysis** | Calculate centerline, variance, quality for each G | ✅ Available (autoSolver.js) | ⚠️ Not in batch mode | P1 |
| **G-Sweep Results Aggregation** | Compare all G trials in table/chart | ❌ Not implemented | ❌ Missing | P0 |
| **Optimal G Selection** | Identify G with min centerline + min variance | ❌ Not implemented | ❌ Missing | P0 |
| **G vs Centerline Chart** | Visualize sweep results | ❌ Not implemented | ❌ Missing | P1 |
| **Phase 1 Completion Marker** | Save optimal G, proceed to Phase 2 | ❌ Not implemented | ❌ Missing | P0 |

**Phase 1 Gap Summary**: **8 features**, **0 complete**, **2 partial**, **6 missing**

---

### Phase 2: TZ/AY/AZ Refinement

| Feature | Spec (PLAN.md) | Current Implementation | Status | Priority |
|---------|----------------|------------------------|--------|----------|
| **Apply Optimal G** | Use G from Phase 1 (fixed) | ❌ Not implemented | ❌ Missing | P0 |
| **Measure with Fixed G** | Input A1, A2, B1, B2 at optimal G | ✅ Measurement input exists | ⚠️ Not phase-aware | P1 |
| **Centerline Calculation** | (B1-A2)/2 | ✅ Implemented (centerline.js) | ✅ Ready | P0 |
| **Quality Gates Check** | Variance, rotation, symmetry | ✅ Implemented (autoSolver.js) | ✅ Ready | P0 |
| **Inverse Solver for Adjustment** | Calculate ΔTZ, ΔAY, ΔAZ from centerline error | ✅ Implemented (inverse_solver.py) | ⚠️ Not integrated | P0 |
| **TZ/AY/AZ Application** | Apply adjustment → re-measure | ❌ Not implemented | ❌ Missing | P0 |
| **Convergence Detection** | A1≈A2≈B1≈B2, variance<0.03, centerline≈0 | ⚠️ Quality check exists | ⚠️ Not in loop context | P1 |
| **Iteration Tracker** | Show refinement history (iteration #, TZ/AY/AZ, quality) | ❌ Not implemented | ❌ Missing | P1 |
| **Autonomous Refinement Loop** | Auto-iterate until convergence | ⚠️ Generic loop exists (deep_analysis_engine.py) | ⚠️ Not Phase 2-specific | P1 |
| **Phase 2 Success Criteria** | A2≈B1, centerline≈0, variance<0.03 | ✅ Thresholds defined | ⚠️ Not in workflow | P1 |

**Phase 2 Gap Summary**: **10 features**, **2 complete**, **5 partial**, **3 missing**

---

## 3. DATA MODEL GAPS

### 3.1 Current Data Structures

**Python** (`deep_analysis_engine.py`):
```python
@dataclass
class Measurement:
    A1, A2, B1, B2
    timestamp
    # ❌ Missing: phase_id, g_value, sweep_id
```

**JavaScript** (`autoSolver.js`):
```javascript
HISTORICAL_TRIALS = [
  { trial: 1, offset: 0.0, A1: 0, A2: 0.15, ... }
  // ❌ Missing: phase, tz, ay, az (not used)
]
```

### 3.2 Required Data Structures

**Phase 1 Sweep Session**:
```python
@dataclass
class GSweepConfig:
    sweep_id: str
    baseline_tz: float
    baseline_ay: float
    baseline_az: float
    g_start: float
    g_end: float
    g_step: float
    timestamp: str

@dataclass
class GSweepTrial:
    sweep_id: str
    trial_number: int
    g_value: float
    measurement: Measurement  # A1, A2, B1, B2
    centerline: float
    variance: float
    quality: str
```

**Phase 2 Refinement Session**:
```python
@dataclass
class RefinementConfig:
    refinement_id: str
    optimal_g: float  # from Phase 1
    initial_tz: float
    initial_ay: float
    initial_az: float
    max_iterations: int

@dataclass
class RefinementIteration:
    refinement_id: str
    iteration: int
    tz: float
    ay: float
    az: float
    measurement: Measurement
    centerline: float
    quality: str
    converged: bool
```

**Gap Severity**: **HIGH** — Data models lack phase awareness entirely.

---

## 4. API ENDPOINT GAPS

### 4.1 Current API State
❌ **No Python API backend exists** — all computation is client-side JavaScript

### 4.2 Required API Endpoints (from PLAN.md)

**Phase 1 APIs**: **6 endpoints missing**
- `POST /api/phase1/g-sweep/configure`
- `POST /api/phase1/g-sweep/start`
- `GET /api/phase1/g-sweep/status/:sweep_id`
- `POST /api/phase1/g-sweep/record-trial`
- `GET /api/phase1/g-sweep/results/:sweep_id`
- `POST /api/phase1/g-sweep/select-optimal`

**Phase 2 APIs**: **5 endpoints missing**
- `POST /api/phase2/analyze`
- `POST /api/phase2/refine/start`
- `POST /api/phase2/refine/iterate`
- `GET /api/phase2/refine/status/:refinement_id`
- `POST /api/phase2/autonomous-loop`

**Shared APIs**: **3 endpoints missing**
- `GET /api/historical-trials` (phase-aware)
- `GET /api/trial/:id`
- `POST /api/export`

**Gap Severity**: **CRITICAL** — Entire API layer missing.

---

## 5. WORKFLOW LOGIC GAPS

### 5.1 Current Workflow

```
User enters measurements → Analyze → Show quality + suggest G → Done
```

**Characteristics**:
- Single-shot analysis
- No iterative workflow
- No phase progression
- G is OUTPUT, not an input to test

### 5.2 Required Workflow (PLAN.md)

```
PHASE 1: G-SWEEP
├─ Set baseline TZ, AY, AZ
├─ Configure G sweep (0.0 → 1.0, step 0.1)
├─ For each G value:
│  ├─ Operator measures A1, A2, B1, B2
│  ├─ System calculates centerline, variance, quality
│  └─ Record trial
├─ Compare all G trials
├─ Select optimal G (min centerline + min variance)
└─ Save optimal G for Phase 2

PHASE 2: TZ/AY/AZ REFINEMENT
├─ Apply optimal G (fixed)
├─ Measure A1, A2, B1, B2
├─ Check: A2 ≈ B1? centerline ≈ 0?
├─ If NO:
│  ├─ Inverse solver calculates ΔTZ, ΔAY, ΔAZ
│  ├─ Apply adjustment to CNC
│  ├─ Re-measure
│  └─ Repeat (max 10 iterations)
└─ If YES: Calibration complete ✓
```

**Gap Severity**: **CRITICAL** — Fundamental workflow mismatch.

---

## 6. PRIORITY RANKING

### P0 (Critical — Core Two-Phase Workflow)
1. **Phase 1: G-Sweep Batch Processor**
   - Backend: `GSweepOrchestrator` class
   - API: 6 Phase 1 endpoints
   - Frontend: G-sweep configuration UI
   - Frontend: G-sweep results table + chart

2. **Phase 2: TZ/AY/AZ Refinement Loop**
   - Backend: `RefinementOrchestrator` class
   - Backend: Integrate `inverse_solver.py`
   - API: 5 Phase 2 endpoints
   - Frontend: Refinement iteration UI

3. **Phase-Aware Data Models**
   - Add `phase`, `sweep_id`, `refinement_id` to all entities
   - Update historical database schema

4. **API Backend Creation**
   - Flask or FastAPI server
   - All 14 endpoints

### P1 (High — Essential Features)
5. **Phase Transition Logic**
   - Save Phase 1 result → load into Phase 2
   - Phase state management

6. **Visualization Enhancements**
   - G vs centerline chart (Phase 1)
   - TZ/AY/AZ convergence chart (Phase 2)
   - Iteration history display

7. **Autonomous Loop Adaptation**
   - Phase 1: Auto-sweep G values
   - Phase 2: Auto-refine TZ/AY/AZ

### P2 (Medium — Usability)
8. **Historical Database Enhancement**
   - Tag existing trials by phase
   - Add Phase 2 historical examples
   - Link Phase 1 → Phase 2 sessions

9. **Export Functionality**
   - Phase-separated reports
   - PDF calibration certificate

10. **UI/UX Polish**
    - Phase progress indicator
    - Validation and error handling
    - Help tooltips

### P3 (Low — Optional)
11. **Advanced ML Predictions** (already researched, optional)
12. **Multi-user Authentication**
13. **Real-time Collaboration**

---

## 7. RECOMMENDED IMPLEMENTATION ORDER

### Sprint 1: Phase 1 Foundation (Week 1)
- [ ] Create `GSweepOrchestrator` class in Python
- [ ] Add Phase 1 data models (`GSweepConfig`, `GSweepTrial`)
- [ ] Implement Phase 1 backend logic (batch processor)
- [ ] Create Flask/FastAPI skeleton with 6 Phase 1 endpoints
- [ ] Build Phase 1 UI tab (G-sweep configuration + results)

### Sprint 2: Phase 2 Foundation (Week 2)
- [ ] Create `RefinementOrchestrator` class
- [ ] Integrate `inverse_solver.py` into refinement loop
- [ ] Add Phase 2 data models (`RefinementConfig`, `RefinementIteration`)
- [ ] Implement 5 Phase 2 endpoints
- [ ] Build Phase 2 UI tab (refinement tracker)

### Sprint 3: Integration & Workflow (Week 3)
- [ ] Phase transition logic (Phase 1 → Phase 2)
- [ ] Phase-aware state management (frontend)
- [ ] Connect frontend to Python API (replace client-side JS)
- [ ] Historical database schema update
- [ ] End-to-end workflow testing

### Sprint 4: Polish & Validation (Week 4)
- [ ] Visualization enhancements (charts)
- [ ] Export functionality
- [ ] Documentation updates
- [ ] Validation against historical data (12 trials)
- [ ] User acceptance testing

**Total Estimated Time**: 4 weeks (1 developer, full-time)

---

## 8. RISK ASSESSMENT

### High Risk
1. **Architectural Shift**: Moving from single-shot analysis to multi-phase workflow
   - Mitigation: Implement phases sequentially, keep existing features operational

2. **API Backend Creation**: Entire server-side missing
   - Mitigation: Use Flask (simpler) over FastAPI initially

3. **State Management**: Multi-step workflow across phases
   - Mitigation: Use session storage + database persistence

### Medium Risk
4. **Historical Data Migration**: Existing trials need phase tagging
   - Mitigation: Script to auto-tag based on TZ/AY/AZ variance

5. **UI/UX Complexity**: Two-phase interface vs current single-page
   - Mitigation: Tab-based design (already used in index.html)

### Low Risk
6. **Core Math**: VMX formulas, inverse solver already validated
   - Mitigation: None needed — math is correct

---

## 9. WHAT WORKS & SHOULD BE PRESERVED

✅ **Keep These**:
1. **Core calculation engines**: `centerline.js`, `inverse_solver.py`, `vmx_integration.py`
2. **Quality metrics logic**: Variance, rotation match, symmetry thresholds
3. **Historical trial database**: 12 trials (add phase tags, don't replace)
4. **Smart Solver model**: R² = 0.996 fit (useful for Phase 1 endpoint)
5. **Visualization.js**: Generic charting library (adapt for both phases)
6. **Tab-based UI structure**: Extend with Phase 1 & Phase 2 tabs

---

## 10. CRITICAL MISMATCHES TO ADDRESS

### Mismatch #1: G as Output vs Input
- **Current**: G is predicted from measurements (output)
- **Spec Phase 1**: G is an input you test (sweep 0.0→1.0)
- **Resolution**: Both are valid — Phase 1 tests multiple G values, smartSolver predicts which G to try next

### Mismatch #2: TZ/AY/AZ Role
- **Current**: TZ/AY/AZ are "Master Data" inputs (display only)
- **Spec Phase 2**: TZ/AY/AZ are adjustment targets (iterate until convergence)
- **Resolution**: Add Phase 2 "refinement mode" where TZ/AY/AZ are outputs of inverse solver

### Mismatch #3: Single vs Multi-Step Workflow
- **Current**: One measurement → one analysis → done
- **Spec**: Multi-trial Phase 1 → optimal G → multi-iteration Phase 2 → converged
- **Resolution**: Add workflow orchestration layer (state machine)

---

## 11. SUMMARY: WHAT EXISTS VS WHAT'S NEEDED

### What Exists ✅
- Core VMX formula calculations
- Quality metrics (variance, rotation, symmetry)
- Inverse solver (mathematical foundation)
- Historical database (12 G-sweep trials)
- Single-measurement analysis UI
- Smart Solver G prediction model
- Visualization tools

### What's Missing ❌
- Phase 1: G-sweep batch orchestration
- Phase 1: Optimal G selection algorithm
- Phase 2: TZ/AY/AZ refinement loop
- Phase 2: Inverse solver integration
- Phase-aware data models
- Python API backend (14 endpoints)
- Two-phase UI workflow
- Phase transition logic
- Convergence detection & tracking

### Modification Needed ⚠️
- `deep_analysis_engine.py`: Add phase-specific orchestrators
- `web/index.html`: Add Phase 1 & Phase 2 tabs
- `web/deep_analysis.html`: Split into phase-specific interfaces
- `autoSolver.js` / `smartSolver.js`: Adapt for batch mode
- Historical database: Add phase tagging

---

## 12. FINAL RECOMMENDATION

**Approach**: **Incremental Addition (NOT Rewrite)**

1. **Keep existing single-phase interfaces** (Smart Solver, Auto Solver, Hurco Calibrator) — they work and are useful
2. **Add new Phase 1 & Phase 2 tabs** alongside existing tabs
3. **Build Python API backend** to support new two-phase workflow
4. **Adapt existing engines** (don't replace) — wrap them in phase orchestrators
5. **Enhance historical database** (don't rebuild) — add phase tags + Phase 2 examples

**Estimated Effort**:
- Backend: 2 weeks (API + orchestrators)
- Frontend: 1.5 weeks (two new tabs + integration)
- Testing & Polish: 0.5 week
- **Total**: 4 weeks (1 developer)

**Critical Path**:
1. Python API backend (blocks everything)
2. Phase 1 orchestrator + UI
3. Phase 2 orchestrator + UI
4. Integration & validation

---

## 13. CONCLUSION

**Gap Severity**: **HIGH**  
**Alignment with PLAN.md**: **~30%**

The current implementation is a **single-phase measurement analyzer** with excellent mathematical foundations. The PLAN.md specification describes a **two-phase workflow system** (G-sweep → TZ/AY/AZ refinement) that requires:

- **14 new API endpoints**
- **2 workflow orchestrators**
- **Phase-aware UI redesign**
- **Multi-step state management**

The good news: **Core math is correct** and historical data confirms the two-phase approach. The gap is in **workflow orchestration and UI structure**, not in fundamental algorithms.

**Next Action**: Present this analysis to the main agent and get approval to proceed with implementation plan.

---

**End of Gap Analysis**

---

## APPENDIX A: FILE-BY-FILE MODIFICATION CHECKLIST

### Python Files

#### ✅ Ready (No Changes Needed)
- `centerline.py` — Core VMX/BC calculations
- `fit.py` — Circle fitting algorithms

#### ⚠️ Extend (Add Phase Support)
- `inverse_solver.py`
  - [ ] Add `solve_for_tz_ay_az_adjustment()` wrapper for Phase 2
  - [ ] Add convergence detection helper
  
- `vmx_integration.py`
  - [ ] Add `phase` parameter to analysis functions
  - [ ] Add Phase 2 adjustment calculator
  
- `deep_analysis_engine.py`
  - [ ] Add `GSweepConfig`, `GSweepTrial` dataclasses
  - [ ] Add `RefinementConfig`, `RefinementIteration` dataclasses
  - [ ] Add `GSweepOrchestrator` class
  - [ ] Add `RefinementOrchestrator` class
  - [ ] Modify `AutonomousCalibrationLoop` to support both phases

#### ❌ Create (New Files)
- `api_server.py` (Flask/FastAPI)
  - [ ] Phase 1 endpoints (6)
  - [ ] Phase 2 endpoints (5)
  - [ ] Shared endpoints (3)
  
- `phase_manager.py`
  - [ ] Phase state machine
  - [ ] Phase transition logic
  - [ ] Session persistence

---

### JavaScript Files

#### ✅ Ready (No Changes Needed)
- `centerline.js` — Core calculations
- `fit.js` — Circle fitting
- `visualization.js` — Generic charts

#### ⚠️ Adapt (Enhance for Phases)
- `smartSolver.js`
  - [ ] Add batch mode support
  - [ ] Add phase awareness
  
- `autoSolver.js`
  - [ ] Add G-sweep batch processor
  - [ ] Add phase tagging
  
- `inverse.js`
  - [ ] Integrate into Phase 2 UI
  - [ ] Add adjustment calculator UI

#### ❌ Create (New Files)
- `gSweepController.js`
  - [ ] G-sweep configuration UI
  - [ ] Batch trial manager
  - [ ] Results aggregator
  - [ ] Optimal G selector
  
- `refinementController.js`
  - [ ] Phase 2 workflow controller
  - [ ] Iteration tracker
  - [ ] Convergence monitor
  
- `phaseAPI.js`
  - [ ] API client for Phase 1 endpoints
  - [ ] API client for Phase 2 endpoints
  - [ ] Error handling & retry logic

---

### HTML Files

#### ⚠️ Modify
- `web/index.html`
  - [ ] Add "Phase 1: G-Sweep" tab after "Hurco Calibrator"
  - [ ] Add "Phase 2: Refinement" tab
  - [ ] Update navigation logic
  
- `web/deep_analysis.html`
  - [ ] Add phase selector (Phase 1 / Phase 2)
  - [ ] Conditional UI rendering based on phase
  - [ ] Connect to API endpoints

#### ❌ Create (Optional)
- `web/phase1_gsweep.html` (standalone Phase 1 interface)
- `web/phase2_refine.html` (standalone Phase 2 interface)

---

### Data Files

#### ⚠️ Enhance
- `web/hurco_trials.json`
  - [ ] Add `"phase": "phase1"` to all 12 existing trials
  - [ ] Add `"sweep_id"` field
  - [ ] Create Phase 2 example trials

#### ❌ Create
- `data/calibration/sweeps/` (directory for Phase 1 sessions)
- `data/calibration/refinements/` (directory for Phase 2 sessions)

---

## APPENDIX B: TESTING STRATEGY

### Unit Tests (New)
- [ ] `test_gsweep_orchestrator.py`
- [ ] `test_refinement_orchestrator.py`
- [ ] `test_phase_manager.py`
- [ ] `test_api_endpoints.py`

### Integration Tests (New)
- [ ] `test_phase1_workflow.py` (end-to-end G-sweep)
- [ ] `test_phase2_workflow.py` (end-to-end refinement)
- [ ] `test_phase_transition.py` (Phase 1 → Phase 2)

### Validation Tests (Update)
- [ ] Validate against 12 historical trials (Phase 1)
- [ ] Create synthetic Phase 2 scenarios
- [ ] Test convergence detection

### UI Tests (New)
- [ ] Phase 1 UI interaction (Selenium/Playwright)
- [ ] Phase 2 UI interaction
- [ ] Phase transition in browser

---

## APPENDIX C: DATABASE SCHEMA (Future)

### Phase 1 Tables
```sql
CREATE TABLE g_sweeps (
    sweep_id TEXT PRIMARY KEY,
    baseline_tz REAL,
    baseline_ay REAL,
    baseline_az REAL,
    g_start REAL,
    g_end REAL,
    g_step REAL,
    optimal_g REAL,
    created_at TIMESTAMP,
    completed_at TIMESTAMP
);

CREATE TABLE g_sweep_trials (
    trial_id TEXT PRIMARY KEY,
    sweep_id TEXT REFERENCES g_sweeps(sweep_id),
    trial_number INTEGER,
    g_value REAL,
    a1 REAL, a2 REAL, b1 REAL, b2 REAL,
    centerline REAL,
    variance REAL,
    quality TEXT,
    timestamp TIMESTAMP
);
```

### Phase 2 Tables
```sql
CREATE TABLE refinements (
    refinement_id TEXT PRIMARY KEY,
    sweep_id TEXT REFERENCES g_sweeps(sweep_id),
    optimal_g REAL,
    initial_tz REAL,
    initial_ay REAL,
    initial_az REAL,
    final_tz REAL,
    final_ay REAL,
    final_az REAL,
    converged BOOLEAN,
    iterations INTEGER,
    created_at TIMESTAMP,
    completed_at TIMESTAMP
);

CREATE TABLE refinement_iterations (
    iteration_id TEXT PRIMARY KEY,
    refinement_id TEXT REFERENCES refinements(refinement_id),
    iteration INTEGER,
    tz REAL, ay REAL, az REAL,
    a1 REAL, a2 REAL, b1 REAL, b2 REAL,
    centerline REAL,
    variance REAL,
    quality TEXT,
    converged BOOLEAN,
    timestamp TIMESTAMP
);
```

---

## APPENDIX D: API REQUEST/RESPONSE EXAMPLES

### Phase 1: Configure G-Sweep

**Request**:
```http
POST /api/phase1/g-sweep/configure
Content-Type: application/json

{
  "baseline_tz": 607.681,
  "baseline_ay": 280.405,
  "baseline_az": 407.518,
  "g_start": 0.0,
  "g_end": 1.0,
  "g_step": 0.1
}
```

**Response**:
```json
{
  "sweep_id": "sweep_20260724_214530",
  "trial_count": 11,
  "estimated_duration_minutes": 30,
  "g_values": [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0]
}
```

---

### Phase 1: Record Trial

**Request**:
```http
POST /api/phase1/g-sweep/record-trial
Content-Type: application/json

{
  "sweep_id": "sweep_20260724_214530",
  "trial_number": 6,
  "g_value": 0.5,
  "measurement": {
    "A1": 0.49,
    "A2": 0.49,
    "B1": 0.49,
    "B2": 0.53
  }
}
```

**Response**:
```json
{
  "trial_id": "trial_20260724_214612",
  "centerline": 0.000,
  "variance": 0.04,
  "quality": "good",
  "metrics": {
    "rotation_match": 0.00,
    "symmetry": 0.04,
    "pass_count": 3
  }
}
```

---

### Phase 1: Get Sweep Results

**Request**:
```http
GET /api/phase1/g-sweep/results/sweep_20260724_214530
```

**Response**:
```json
{
  "sweep_id": "sweep_20260724_214530",
  "status": "completed",
  "trials": [
    {
      "trial_number": 1,
      "g_value": 0.0,
      "centerline": -0.010,
      "variance": 0.15,
      "quality": "poor"
    },
    {
      "trial_number": 6,
      "g_value": 0.5,
      "centerline": 0.000,
      "variance": 0.04,
      "quality": "good"
    }
  ],
  "optimal_g": 0.5,
  "recommendation": {
    "g_value": 0.5,
    "reason": "Best centerline (0.000 mm) with acceptable variance (0.04 mm)",
    "confidence": "high"
  },
  "chart_data": {
    "g_values": [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0],
    "centerlines": [-0.010, -0.005, 0.001, 0.000, 0.000, 0.000, 0.001, 0.000, 0.000, 0.000, 0.000],
    "variances": [0.15, 0.06, 0.09, 0.06, 0.02, 0.04, 0.09, 0.03, 0.04, 0.04, 0.03]
  }
}
```

---

### Phase 2: Analyze Measurement

**Request**:
```http
POST /api/phase2/analyze
Content-Type: application/json

{
  "g_value": 0.5,
  "master_data": {
    "TZ": 607.681,
    "AY": 280.405,
    "AZ": 407.518
  },
  "measurement": {
    "A1": 0.49,
    "A2": 0.52,
    "B1": 0.48,
    "B2": 0.51
  }
}
```

**Response**:
```json
{
  "centerline": 0.020,
  "quality": "fair",
  "converged": false,
  "adjustment_needed": true,
  "suggested_tz_ay_az": {
    "TZ": 607.661,
    "AY": 280.395,
    "AZ": 407.508,
    "delta_tz": -0.020,
    "delta_ay": -0.010,
    "delta_az": -0.010
  },
  "metrics": {
    "variance": 0.04,
    "rotation_match": 0.04,
    "symmetry": 0.02
  }
}
```

---

### Phase 2: Start Refinement

**Request**:
```http
POST /api/phase2/refine/start
Content-Type: application/json

{
  "g_value": 0.5,
  "initial_tz": 607.681,
  "initial_ay": 280.405,
  "initial_az": 407.518,
  "max_iterations": 10
}
```

**Response**:
```json
{
  "refinement_id": "refine_20260724_215030",
  "status": "ready",
  "optimal_g": 0.5,
  "initial_parameters": {
    "TZ": 607.681,
    "AY": 280.405,
    "AZ": 407.518
  }
}
```

---

## APPENDIX E: UI WIREFRAMES (Text-Based)

### Phase 1: G-Sweep Interface

```
┌─────────────────────────────────────────────────────────────────┐
│ Phase 1: G-Offset Sweep                                         │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│ Step 1: Baseline Setup                                         │
│ ┌───────────────────────────────────────────────────────────┐ │
│ │ TZ (mm):  [ 607.681 ]   AY (mm):  [ 280.405 ]            │ │
│ │ AZ (mm):  [ 407.518 ]                                     │ │
│ └───────────────────────────────────────────────────────────┘ │
│                                                                 │
│ Step 2: G-Sweep Configuration                                  │
│ ┌───────────────────────────────────────────────────────────┐ │
│ │ G Start: [ 0.0  ] mm                                      │ │
│ │ G End:   [ 1.0  ] mm                                      │ │
│ │ G Step:  [ 0.1  ] mm                                      │ │
│ │                                                           │ │
│ │ Trials: 11   Estimated Time: 30 minutes                  │ │
│ │                                                           │ │
│ │ [Start G-Sweep]                                           │ │
│ └───────────────────────────────────────────────────────────┘ │
│                                                                 │
│ Step 3: Trial Recording (7/11 completed)                       │
│ ┌───────────────────────────────────────────────────────────┐ │
│ │ Trial #  │ G Value │ A1    │ A2    │ B1    │ B2    │ Act. │ │
│ │──────────┼─────────┼───────┼───────┼───────┼───────┼──────│ │
│ │ 1 ✓      │ 0.0     │ 0.00  │ 0.15  │ 0.13  │ 0.00  │ View │ │
│ │ 2 ✓      │ 0.1     │ 0.09  │ 0.15  │ 0.13  │ 0.13  │ View │ │
│ │ ...                                                        │ │
│ │ 7 ⏸      │ 0.6     │ [   ] │ [   ] │ [   ] │ [   ] │Enter │ │
│ │ 8 ⏳     │ 0.7     │  ...  │  ...  │  ...  │  ...  │ ...  │ │
│ └───────────────────────────────────────────────────────────┘ │
│                                                                 │
│ Step 4: Results Analysis                                       │
│ ┌───────────────────────────────────────────────────────────┐ │
│ │ [Chart: G vs Centerline]                                  │ │
│ │                                                           │ │
│ │   Centerline (mm)                                         │ │
│ │   0.02 ┤                                                  │ │
│ │   0.01 ┤     ●                                            │ │
│ │   0.00 ┼───────●━━●━━●━━●──●──●──●──●  ← Optimal Zone    │ │
│ │  -0.01 ┤                                                  │ │
│ │        └─────────────────────────────                     │ │
│ │         0.0  0.2  0.4  0.6  0.8  1.0  G (mm)             │ │
│ │                                                           │ │
│ │ ★ Optimal G: 0.4 mm (Trial 6)                            │ │
│ │   Centerline: 0.000 mm, Variance: 0.02 mm, Quality: ★★★  │ │
│ │                                                           │ │
│ │ [Select & Proceed to Phase 2]                            │ │
│ └───────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────┘
```

---

### Phase 2: Refinement Interface

```
┌─────────────────────────────────────────────────────────────────┐
│ Phase 2: TZ/AY/AZ Refinement                                    │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│ Optimal G (from Phase 1): 0.400 mm [Fixed]                     │
│                                                                 │
│ Current Parameters                                              │
│ ┌───────────────────────────────────────────────────────────┐ │
│ │ TZ: 607.681 mm   AY: 280.405 mm   AZ: 407.518 mm         │ │
│ └───────────────────────────────────────────────────────────┘ │
│                                                                 │
│ Current Measurement                                             │
│ ┌───────────────────────────────────────────────────────────┐ │
│ │ A1: [ 0.40 ]  A2: [ 0.42 ]  B1: [ 0.38 ]  B2: [ 0.39 ]  │ │
│ │                                                           │ │
│ │ Centerline: 0.020 mm  ⚠️ NOT CONVERGED                   │ │
│ │ Variance: 0.04 mm     Quality: Fair (2/3 gates)          │ │
│ │                                                           │ │
│ │ [Analyze & Suggest Adjustment]                            │ │
│ └───────────────────────────────────────────────────────────┘ │
│                                                                 │
│ Suggested Adjustment (Inverse Solver)                          │
│ ┌───────────────────────────────────────────────────────────┐ │
│ │ ΔTZ: -0.020 mm  →  New TZ: 607.661 mm                    │ │
│ │ ΔAY: -0.010 mm  →  New AY: 280.395 mm                    │ │
│ │ ΔAZ: -0.010 mm  →  New AZ: 407.508 mm                    │ │
│ │                                                           │ │
│ │ [Apply to CNC & Re-Measure] [Manual Adjust]              │ │
│ └───────────────────────────────────────────────────────────┘ │
│                                                                 │
│ Iteration History                                               │
│ ┌───────────────────────────────────────────────────────────┐ │
│ │ Iter │ TZ      │ AY      │ AZ      │ Centerline │ Quality │ │
│ │──────┼─────────┼─────────┼─────────┼────────────┼─────────│ │
│ │ 1    │ 607.681 │ 280.405 │ 407.518 │  0.020     │ Fair    │ │
│ │ 2    │ 607.661 │ 280.395 │ 407.508 │  0.008     │ Good    │ │
│ │ 3 ⏸  │ [Next]  │ [Next]  │ [Next]  │  [Meas]    │ [Meas]  │ │
│ └───────────────────────────────────────────────────────────┘ │
│                                                                 │
│ Convergence Chart                                               │
│ ┌───────────────────────────────────────────────────────────┐ │
│ │ Centerline (mm)                                           │ │
│ │  0.04 ┤ ●                                                 │ │
│ │  0.02 ┤   ●                                               │ │
│ │  0.00 ┼─────●━━━━━━━━━━━━ ← Target                        │ │
│ │       └─────────────────                                  │ │
│ │        1   2   3  (iteration)                             │ │
│ │                                                           │ │
│ │ Status: Converging... 2 more iterations estimated         │ │
│ └───────────────────────────────────────────────────────────┘ │
│                                                                 │
│ [Run Autonomous Loop] [Export Results]                         │
└─────────────────────────────────────────────────────────────────┘
```

---

## APPENDIX F: QUICK REFERENCE

### Key Differences: Phase 1 vs Phase 2

| Aspect | Phase 1: G-Sweep | Phase 2: Refinement |
|--------|------------------|---------------------|
| **Fixed Parameters** | TZ, AY, AZ | G (optimal from Phase 1) |
| **Variable** | G (0.0 → 1.0 mm) | TZ, AY, AZ |
| **Goal** | Find optimal G | Minimize centerline |
| **Success Criteria** | Min centerline at some G | A1≈A2≈B1≈B2, centerline≈0 |
| **Iterations** | 10-11 G trials | Until convergence (max 10) |
| **Solver Used** | Quality metrics | Inverse solver |
| **Output** | Optimal G value | Final TZ/AY/AZ |

---

**END OF APPENDICES**
