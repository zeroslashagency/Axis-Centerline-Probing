# IMPLEMENTATION STRATEGY — Two-Phase Calibration System

**Date**: 2026-07-25  
**Project**: Hurco 4-Axis Rotary Centerline Calibration  
**Based On**: GAP_ANALYSIS.md findings  
**Status**: Ready to Execute

---

## 🎯 EXECUTIVE SUMMARY

**Approach**: **Incremental Addition** (NOT Rewrite)  
**Rationale**: Current single-phase tools work well and provide value. Add two-phase workflow alongside existing features rather than replacing them.

**Key Decisions**:
1. ✅ Keep all existing tabs (Smart Solver, Hurco Calibrator, etc.)
2. ✅ Add 2 new tabs: "Phase 1: G-Sweep" and "Phase 2: Refinement"
3. ✅ Build Python API backend (Flask) to support both phases
4. ✅ Wrap existing engines in phase-aware orchestrators
5. ✅ Preserve historical trial database, add phase metadata

**Timeline**: 4 weeks (estimated)  
**Risk Level**: Low (incremental, preserves working code)

---

## 📊 IMPLEMENTATION PRIORITIES

### P0 — Critical (Must Have)
1. **Phase 1 G-Sweep Orchestrator** (Python)
   - Batch processor for multiple G trials
   - Optimal G selector algorithm
   - G-sweep results aggregator

2. **Phase 2 Refinement Orchestrator** (Python)
   - TZ/AY/AZ adjustment loop
   - Inverse solver integration
   - Convergence detector

3. **Flask API Backend**
   - 14 endpoints (Phase 1: 6, Phase 2: 6, Shared: 2)
   - Phase-aware data models
   - Session management

4. **Web UI — Phase 1 Tab**
   - G-sweep configuration form
   - Batch trial input table
   - Results visualization (G vs centerline chart)
   - Optimal G selection interface

5. **Web UI — Phase 2 Tab**
   - Fixed G display (from Phase 1)
   - TZ/AY/AZ adjustment interface
   - Iteration history tracker
   - Convergence status display

### P1 — High (Should Have)
6. Phase transition logic (Phase 1 → Phase 2)
7. Real-time visualization updates
8. Autonomous loop UI controls
9. Enhanced historical database (phase tagging)
10. Export functionality (both phases)

### P2 — Medium (Nice to Have)
11. Advanced charts (3D visualization)
12. Database persistence (SQLite)
13. Session resume capability
14. Quality trend analysis

### P3 — Low (Future)
15. ML predictions
16. Multi-user authentication
17. Collaborative features
18. Cloud sync

---

## 🏗️ ARCHITECTURE OVERVIEW

```
┌──────────────────────────────────────────────────────────────┐
│                     WEB INTERFACE                             │
│  (web/index.html + 2 new tabs)                               │
├──────────────────────────────────────────────────────────────┤
│  Existing:                    New:                           │
│  • Smart Solver               • Phase 1: G-Sweep             │
│  • Hurco Calibrator           • Phase 2: Refinement          │
│  • Auto Solver                                               │
│  • Forward/Fit/Inverse        (Preserve all existing)        │
└──────────────────────────────────────────────────────────────┘
                              ▼
┌──────────────────────────────────────────────────────────────┐
│                  JAVASCRIPT LAYER (NEW)                       │
│  web/js/                                                      │
├──────────────────────────────────────────────────────────────┤
│  • phase1_gsweep.js      ← NEW: G-sweep orchestration        │
│  • phase2_refinement.js  ← NEW: Refinement workflow          │
│  • phaseAPI.js           ← NEW: API client wrapper           │
│                                                               │
│  Existing modules (unchanged):                               │
│  • smartSolver.js, autoSolver.js, hurco.js, etc.            │
└──────────────────────────────────────────────────────────────┘
                              ▼
┌──────────────────────────────────────────────────────────────┐
│                  FLASK API BACKEND (NEW)                      │
│  api_server.py                                                │
├──────────────────────────────────────────────────────────────┤
│  Phase 1 Endpoints:                                          │
│  • POST /api/phase1/g-sweep/configure                        │
│  • POST /api/phase1/g-sweep/record-trial                     │
│  • GET  /api/phase1/g-sweep/results/:id                      │
│  • POST /api/phase1/g-sweep/select-optimal                   │
│                                                               │
│  Phase 2 Endpoints:                                          │
│  • POST /api/phase2/analyze                                  │
│  • POST /api/phase2/refine/iterate                           │
│  • POST /api/phase2/autonomous-loop                          │
│  • GET  /api/phase2/refine/status/:id                        │
│                                                               │
│  Shared:                                                     │
│  • GET /api/historical-trials                                │
│  • POST /api/export                                          │
└──────────────────────────────────────────────────────────────┘
                              ▼
┌──────────────────────────────────────────────────────────────┐
│             ORCHESTRATION LAYER (NEW)                         │
│  orchestrators/                                               │
├──────────────────────────────────────────────────────────────┤
│  • gsweep_orchestrator.py    ← NEW: Phase 1 workflow         │
│  • refinement_orchestrator.py ← NEW: Phase 2 workflow        │
│  • phase_models.py            ← NEW: Phase-aware data models │
└──────────────────────────────────────────────────────────────┘
                              ▼
┌──────────────────────────────────────────────────────────────┐
│              CORE ENGINES (EXISTING - REUSE)                  │
│  Unchanged:                                                   │
├──────────────────────────────────────────────────────────────┤
│  • deep_analysis_engine.py   ← Quality metrics, analysis     │
│  • inverse_solver.py         ← TZ/AY/AZ calculation          │
│  • vmx_integration.py        ← VMX formulas                  │
│  • centerline.py             ← Core math                     │
└──────────────────────────────────────────────────────────────┘
```

---

## 📅 4-WEEK IMPLEMENTATION ROADMAP

### **Week 1: Phase 1 Foundation** (Days 1-7)

#### Day 1-2: Python Backend — Phase 1 Orchestrator
- [ ] Create `orchestrators/phase_models.py`
  - GSweepConfig, GSweepTrial, GSweepSession dataclasses
  - Phase-aware measurement wrapper
- [ ] Create `orchestrators/gsweep_orchestrator.py`
  - GSweepOrchestrator class
  - Methods: configure(), record_trial(), analyze_sweep(), select_optimal()
- [ ] Unit tests for orchestrator

#### Day 3-4: Flask API — Phase 1 Endpoints
- [ ] Create `api_server.py` (Flask app)
- [ ] Implement Phase 1 endpoints:
  - POST /api/phase1/g-sweep/configure
  - POST /api/phase1/g-sweep/record-trial
  - GET /api/phase1/g-sweep/results/:id
  - POST /api/phase1/g-sweep/select-optimal
- [ ] Add CORS support for local development
- [ ] Session storage (in-memory dict for MVP)

#### Day 5-6: Web UI — Phase 1 Tab
- [ ] Create `web/js/phase1_gsweep.js`
  - UI controller for G-sweep workflow
  - Trial table manager
  - Chart data formatter
- [ ] Create `web/js/phaseAPI.js`
  - API client wrapper (fetch calls)
- [ ] Add Phase 1 tab to `web/index.html`:
  - Baseline setup (TZ, AY, AZ)
  - G-sweep config (start, end, step)
  - Trial input table (G, A1, A2, B1, B2)
  - Results chart (G vs centerline)
  - Optimal G selector

#### Day 7: Integration & Testing
- [ ] End-to-end Phase 1 workflow test
- [ ] Manual testing with historical trial 6 data
- [ ] Bug fixes and polish

---

### **Week 2: Phase 2 Foundation** (Days 8-14)

#### Day 8-9: Python Backend — Phase 2 Orchestrator
- [ ] Extend `orchestrators/phase_models.py`
  - RefinementConfig, RefinementIteration, RefinementSession
- [ ] Create `orchestrators/refinement_orchestrator.py`
  - RefinementOrchestrator class
  - Methods: analyze(), calculate_adjustment(), iterate(), check_convergence()
  - Integrate inverse_solver.py
- [ ] Unit tests for refinement logic

#### Day 10-11: Flask API — Phase 2 Endpoints
- [ ] Implement Phase 2 endpoints:
  - POST /api/phase2/analyze
  - POST /api/phase2/refine/iterate
  - POST /api/phase2/autonomous-loop
  - GET /api/phase2/refine/status/:id
- [ ] Add shared endpoints:
  - GET /api/historical-trials
  - POST /api/export
- [ ] Session linkage (Phase 1 → Phase 2)

#### Day 12-13: Web UI — Phase 2 Tab
- [ ] Create `web/js/phase2_refinement.js`
  - Refinement workflow controller
  - Iteration tracker
  - Convergence display
- [ ] Add Phase 2 tab to `web/index.html`:
  - Optimal G display (from Phase 1)
  - Current TZ/AY/AZ inputs
  - Measurement input (A1, A2, B1, B2)
  - Analysis results display
  - Suggested adjustments (ΔTZ, ΔAY, ΔAZ)
  - Iteration history table
  - Autonomous loop controls

#### Day 14: Integration & Testing
- [ ] End-to-end Phase 2 workflow test
- [ ] Test Phase 1 → Phase 2 transition
- [ ] Manual testing with trial 12 data
- [ ] Bug fixes

---

### **Week 3: Integration & Workflow** (Days 15-21)

#### Day 15-16: Phase Transition Logic
- [ ] Implement phase state management
  - Session storage for cross-phase data
  - Phase 1 completion marker
  - Phase 2 initialization from Phase 1 results
- [ ] Add navigation between phases
  - "Start Phase 2" button on Phase 1 completion
  - "Back to Phase 1" option
- [ ] Phase status indicators

#### Day 17-18: Visualizations
- [ ] Enhanced Phase 1 charts:
  - G vs Centerline line chart
  - G vs Variance scatter plot
  - Quality distribution
- [ ] Enhanced Phase 2 charts:
  - Convergence path (centerline over iterations)
  - TZ/AY/AZ adjustment history
  - Quality improvement trend
- [ ] Integrate `visualization.js` for both phases

#### Day 19-20: Historical Database Enhancement
- [ ] Add phase metadata to `hurco_trials.json`:
  - Tag trials 1-12 as "phase1"
  - Add sweep_id field
  - Group trials by G-sweep session
- [ ] Update database loader
- [ ] Update Smart Solver to use phase-aware data

#### Day 21: System Integration Testing
- [ ] Complete workflow test (Phase 1 → Phase 2)
- [ ] Test with all 12 historical trials
- [ ] Performance testing (response times)
- [ ] Cross-browser testing

---

### **Week 4: Polish & Deployment** (Days 22-28)

#### Day 22-23: UI/UX Refinement
- [ ] Visual design consistency
- [ ] Loading states and progress indicators
- [ ] Error message improvements
- [ ] Help text and tooltips
- [ ] Responsive design testing

#### Day 24-25: Documentation
- [ ] Update all markdown docs with two-phase workflow
- [ ] API documentation (endpoint specs)
- [ ] User guide for Phase 1 and Phase 2
- [ ] Code comments and docstrings
- [ ] Update AGENTS.md if applicable

#### Day 26-27: Testing & Validation
- [ ] Comprehensive test suite:
  - Unit tests (Python)
  - Integration tests (API)
  - E2E tests (full workflow)
- [ ] Validation against PLAN.md requirements
- [ ] Performance optimization

#### Day 28: Deployment Preparation
- [ ] Deployment configuration
  - requirements.txt for Flask
  - Deployment script
  - Environment variables
- [ ] Production readiness checklist
- [ ] Final demo and handoff documentation

---

## 🔧 TECHNICAL SPECIFICATIONS

### Development Environment

**Python Backend**:
```bash
# Flask API server
Flask==3.0.0
flask-cors==4.0.0
python-dotenv==1.0.0

# Existing dependencies
# (stdlib only for core engines)
```

**JavaScript Frontend**:
```javascript
// Pure vanilla ES6+
// No external dependencies
// Fetch API for HTTP requests
```

**Server Setup**:
```bash
# Terminal 1: Flask API (port 5000)
python api_server.py

# Terminal 2: Static file server (port 8080)
cd web && python -m http.server 8080
```

---

## 📝 FILE STRUCTURE (NEW FILES ONLY)

```
/Users/xoxo/Documents/Projects/y2/
├── api_server.py                      ← NEW: Flask API backend
├── orchestrators/                     ← NEW: Orchestration layer
│   ├── __init__.py
│   ├── phase_models.py                ← NEW: Phase-aware data models
│   ├── gsweep_orchestrator.py         ← NEW: Phase 1 orchestrator
│   └── refinement_orchestrator.py     ← NEW: Phase 2 orchestrator
├── tests/                             ← NEW: Test suite
│   ├── test_gsweep_orchestrator.py
│   ├── test_refinement_orchestrator.py
│   └── test_api_endpoints.py
├── web/
│   ├── index.html                     ← MODIFY: Add 2 new tabs
│   └── js/
│       ├── phase1_gsweep.js           ← NEW: Phase 1 UI controller
│       ├── phase2_refinement.js       ← NEW: Phase 2 UI controller
│       └── phaseAPI.js                ← NEW: API client wrapper
├── IMPLEMENTATION_STRATEGY.md         ← THIS FILE
└── (existing files unchanged)
```

---

## 🎨 UI WIREFRAMES (TEXT-BASED)

### Phase 1: G-Sweep Tab

```
╔══════════════════════════════════════════════════════════════════╗
║  Phase 1: G-Offset Sweep                                         ║
╠══════════════════════════════════════════════════════════════════╣
║                                                                  ║
║  📝 BASELINE SETUP (Fixed during sweep)                          ║
║  ┌────────────────────────────────────────────────────────┐     ║
║  │ TZ = [607.681] mm                                      │     ║
║  │ AY = [280.405] mm                                      │     ║
║  │ AZ = [407.518] mm                                      │     ║
║  └────────────────────────────────────────────────────────┘     ║
║                                                                  ║
║  📊 G-SWEEP CONFIGURATION                                        ║
║  ┌────────────────────────────────────────────────────────┐     ║
║  │ Start G: [0.0] mm   End G: [1.0] mm   Step: [0.1] mm  │     ║
║  │ Expected trials: 11                                    │     ║
║  │ [Configure Sweep]                                      │     ║
║  └────────────────────────────────────────────────────────┘     ║
║                                                                  ║
║  📋 TRIAL INPUT TABLE                                            ║
║  ┌────────────────────────────────────────────────────────┐     ║
║  │ Trial │  G   │  A1   │  A2   │  B1   │  B2   │ Center │     ║
║  ├───────┼──────┼───────┼───────┼───────┼───────┼────────┤     ║
║  │   1   │ 0.0  │ [  ] │ [  ] │ [  ] │ [  ] │   —    │     ║
║  │   2   │ 0.1  │ [  ] │ [  ] │ [  ] │ [  ] │   —    │     ║
║  │  ...  │ ...  │ ...  │ ...  │ ...  │ ...  │  ...   │     ║
║  │  11   │ 1.0  │ [  ] │ [  ] │ [  ] │ [  ] │   —    │     ║
║  └────────────────────────────────────────────────────────┘     ║
║  [Record Trial] [Analyze Sweep]                                 ║
║                                                                  ║
║  📈 RESULTS VISUALIZATION                                        ║
║  ┌────────────────────────────────────────────────────────┐     ║
║  │     [G vs Centerline Chart]                            │     ║
║  │                                                        │     ║
║  │     Centerline                                         │     ║
║  │        ↑                                               │     ║
║  │    0.2 │     ●                                         │     ║
║  │    0.1 │   ●   ●                                       │     ║
║  │    0.0 ├───●─────●─────────────●─────────────────→    │     ║
║  │   -0.1 │           ●     ●                  G (mm)    │     ║
║  │        └───────────────────────────────────────→      │     ║
║  │            0.0   0.5              1.0                  │     ║
║  └────────────────────────────────────────────────────────┘     ║
║                                                                  ║
║  ⭐ OPTIMAL G SELECTION                                          ║
║  ┌────────────────────────────────────────────────────────┐     ║
║  │ Recommended: G = 1.0 mm                                │     ║
║  │ Reason: Minimum centerline (0.000), variance 0.03 mm   │     ║
║  │ [Select G = 1.0] [Proceed to Phase 2 →]               │     ║
║  └────────────────────────────────────────────────────────┘     ║
╚══════════════════════════════════════════════════════════════════╝
```

### Phase 2: Refinement Tab

```
╔══════════════════════════════════════════════════════════════════╗
║  Phase 2: TZ/AY/AZ Refinement                                    ║
╠══════════════════════════════════════════════════════════════════╣
║                                                                  ║
║  🔒 OPTIMAL G (From Phase 1)                                     ║
║  ┌────────────────────────────────────────────────────────┐     ║
║  │ G = 1.0 mm (Fixed)                                     │     ║
║  │ Selected from Phase 1 G-sweep                          │     ║
║  └────────────────────────────────────────────────────────┘     ║
║                                                                  ║
║  ⚙️ CURRENT MACHINE PARAMETERS                                   ║
║  ┌────────────────────────────────────────────────────────┐     ║
║  │ TZ = [607.610] mm                                      │     ║
║  │ AY = [280.400] mm                                      │     ║
║  │ AZ = [407.660] mm                                      │     ║
║  └────────────────────────────────────────────────────────┘     ║
║                                                                  ║
║  📊 MEASUREMENT INPUT                                            ║
║  ┌────────────────────────────────────────────────────────┐     ║
║  │ A1 (0°):    [0.98] mm                                  │     ║
║  │ A2 (−90°):  [1.00] mm                                  │     ║
║  │ B1 (+90°):  [1.00] mm                                  │     ║
║  │ B2 (final): [1.01] mm                                  │     ║
║  │ [Analyze]                                              │     ║
║  └────────────────────────────────────────────────────────┘     ║
║                                                                  ║
║  📈 ANALYSIS RESULTS                                             ║
║  ┌────────────────────────────────────────────────────────┐     ║
║  │ Centerline: 0.000 mm ✓                                 │     ║
║  │ Variance: 0.03 mm ✓                                    │     ║
║  │ Rotation Match: |A2-B1| = 0.00 mm ✓                    │     ║
║  │ Quality: EXCELLENT ✓                                   │     ║
║  └────────────────────────────────────────────────────────┘     ║
║                                                                  ║
║  💡 SUGGESTED ADJUSTMENTS                                        ║
║  ┌────────────────────────────────────────────────────────┐     ║
║  │ Status: ✅ CALIBRATED — No adjustment needed           │     ║
║  │ A1≈A2≈B1≈B2 ≈ G (1.0 mm)                               │     ║
║  │ Centerline ≈ 0.000 mm (target achieved)                │     ║
║  └────────────────────────────────────────────────────────┘     ║
║                                                                  ║
║  📋 ITERATION HISTORY                                            ║
║  ┌────────────────────────────────────────────────────────┐     ║
║  │ Iter │   TZ    │   AY    │   AZ    │ Center │ Quality │     ║
║  ├──────┼─────────┼─────────┼─────────┼────────┼─────────┤     ║
║  │  1   │ 607.681 │ 280.405 │ 407.518 │ -0.015 │  Good   │     ║
║  │  2   │ 607.610 │ 280.400 │ 407.660 │  0.000 │  Excel  │     ║
║  └────────────────────────────────────────────────────────┘     ║
║                                                                  ║
║  🤖 AUTONOMOUS REFINEMENT                                        ║
║  ┌────────────────────────────────────────────────────────┐     ║
║  │ [Start Auto Loop] (max 10 iterations)                  │     ║
║  │ Status: Converged after 2 iterations ✓                 │     ║
║  └────────────────────────────────────────────────────────┘     ║
║                                                                  ║
║  📄 [Export Results] [Finalize Calibration]                     ║
╚══════════════════════════════════════════════════════════════════╝
```

---

## 🔐 RISK ASSESSMENT & MITIGATION

### High Risks

**Risk 1: API Integration Complexity**
- **Impact**: Phase 1/2 workflows depend on Python backend
- **Mitigation**: 
  - Implement mock API mode for development
  - Fallback to client-side processing if API unavailable
  - Comprehensive error handling

**Risk 2: Phase Transition State Management**
- **Impact**: Data loss between phases
- **Mitigation**:
  - Use sessionStorage for temporary state
  - Add "Save Progress" checkpoints
  - Implement state recovery on reload

**Risk 3: Inverse Solver Integration**
- **Impact**: Phase 2 depends on complex inverse_solver.py
- **Mitigation**:
  - Extensive unit testing of inverse solver
  - Validate against historical data
  - Add manual override option

### Medium Risks

**Risk 4: Timeline Overrun**
- **Impact**: 4-week estimate may be optimistic
- **Mitigation**:
  - Prioritize P0 features first
  - MVP approach (P1-P3 can be deferred)
  - Daily progress tracking

**Risk 5: User Confusion (Two Workflows)**
- **Impact**: Users may not understand phase separation
- **Mitigation**:
  - Clear UI labels and help text
  - Phase status indicators
  - Workflow diagram in UI
  - Comprehensive user guide

### Low Risks

**Risk 6: Browser Compatibility**
- **Impact**: ES6+ features may not work on old browsers
- **Mitigation**: Target modern browsers (Chrome, Firefox, Safari, Edge latest)

---

## ✅ SUCCESS CRITERIA

### Functional Requirements
- [ ] Phase 1: G-sweep from 0.0→1.0 mm with fixed TZ/AY/AZ works
- [ ] Phase 1: Optimal G selection identifies best trial
- [ ] Phase 2: Refinement loop adjusts TZ/AY/AZ with fixed G
- [ ] Phase 2: Convergence detection (A1≈A2≈B1≈B2, centerline≈0)
- [ ] Complete workflow: Phase 1 → Phase 2 transition seamless
- [ ] Historical trial validation: All 12 trials analyzable

### Performance Requirements
- [ ] Single analysis: < 50ms
- [ ] G-sweep analysis (11 trials): < 500ms
- [ ] API response time: < 200ms
- [ ] Autonomous loop (10 iterations): < 5 seconds

### Quality Requirements
- [ ] Calculation accuracy: ±0.001 mm (1 µm)
- [ ] Quality assessment matches manual evaluation
- [ ] Phase 1 optimal G matches historical Trial 12
- [ ] Phase 2 convergence achieves centerline < 0.01 mm

### Usability Requirements
- [ ] Clear phase separation in UI
- [ ] Help text and tooltips throughout
- [ ] Error messages are user-friendly
- [ ] Workflow progress is visible
- [ ] Results are exportable

---

## 📚 REFERENCES

- **PLAN.md**: Full two-phase workflow specification
- **GAP_ANALYSIS.md**: Detailed gap findings
- **CALIBRATION_WORKFLOW_COMPLETE.md**: Historical Excel analysis
- **deep_analysis_engine.py**: Existing analysis engine
- **inverse_solver.py**: TZ/AY/AZ adjustment calculator
- **vmx_integration.py**: VMX formula implementation

---

## 🚀 NEXT STEPS

### Immediate Actions (Before Starting Week 1)

1. **Review & Approve Strategy**
   - Confirm incremental addition approach
   - Approve 4-week timeline
   - Sign off on priorities (P0-P3)

2. **Choose API Framework**
   - **Recommended**: Flask (simpler, faster setup)
   - Alternative: FastAPI (more features, slightly steeper learning curve)

3. **Set Up Development Environment**
   ```bash
   # Install Flask
   pip install flask flask-cors python-dotenv
   
   # Create orchestrators directory
   mkdir orchestrators tests
   touch orchestrators/__init__.py
   
   # Verify existing engines work
   python -c "import deep_analysis_engine; print('✓')"
   python -c "import inverse_solver; print('✓')"
   ```

4. **Create Development Branch** (if using git)
   ```bash
   git checkout -b feature/two-phase-workflow
   ```

5. **Begin Week 1, Day 1** (Phase 1 Orchestrator)

---

## 📞 SUPPORT & QUESTIONS

If any requirements are unclear or changes are needed:
1. Review PLAN.md sections 41-141 (workflow diagrams)
2. Review GAP_ANALYSIS.md sections 2-4 (feature gaps)
3. Consult historical trial data in `web/hurco_trials.json`
4. Test existing single-phase analyzers for reference

---

**Status**: ✅ Strategy Complete — Ready to Begin Implementation  
**Approval Needed**: Yes — confirm approach before starting Week 1  
**Estimated Completion**: 4 weeks from approval date

---
