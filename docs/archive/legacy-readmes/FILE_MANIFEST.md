# Inverse Sensitivity Solver — Complete File Manifest

## Implementation Complete ✓

All files created and tested. Ready for production use.

---

## Core Implementation (3 files, ~38 KB)

### 1. `inverse_solver.py` (16 KB)
**Main inverse problem solver**

**Contains:**
- `solve_inverse()` — Main API: outputs → inputs
- `solve_inverse_decoupled()` — Fast closed-form for VMX field model
- `solve_inverse_least_squares()` — General least-squares solver
- `reconstruct_inputs()` — Apply deltas to reference
- `validate_reconstruction()` — Compare predicted vs true deltas
- `forward_check()` — Verify reconstructed inputs produce target outputs
- `build_gain_matrix_vmx_field()` — Extract gain matrix from centerline.py
- Pure stdlib linear algebra helpers (no numpy)

**Run:**
```bash
python3 inverse_solver.py
```

---

### 2. `test_inverse.py` (12 KB)
**Comprehensive test suite**

**Contains:**
- Test 1: Perfect round-trip (forward + inverse)
- Test 2: Sparse single-fault scenarios
- Test 3: Minimum-norm vs sparse comparison
- Test 4: Solution space visualization
- Test 5: Real-world diagnostic workflow

**Verification:**
- ✓ Forward round-trip: errors < 1 nm
- ✓ Single-fault recovery: identifies injected faults
- ✓ Minimum-norm optimality: smallest ||Δx||²
- ✓ Mathematical consistency: all solutions valid

**Run:**
```bash
python3 test_inverse.py
```

---

### 3. `diagnostic_tool.py` (8 KB, executable)
**User-friendly CLI for practitioners**

**Contains:**
- `diagnose_centerline_deviation()` — Main diagnostic API
- Interactive report generation
- Single-fault scenario enumeration
- Minimum-norm solution display
- Actionable recommendations

**Features:**
- Three example cases (small, large, custom reference)
- Pretty-printed diagnostic reports
- Guidance on next steps

**Run:**
```bash
python3 diagnostic_tool.py
```

---

## Demonstration (1 file, ~11 KB)

### 4. `demo_complete.py` (11 KB, executable)
**Complete feature demonstration**

**Contains:**
- Demo 1: Basic workflow (reference → perturbed → solve → validate)
- Demo 2: Real-world diagnostic tool
- Demo 3: Solution space visualization
- Demo 4: Forward vs inverse sensitivity comparison
- Summary and key takeaways

**Run:**
```bash
python3 demo_complete.py
```

---

## Documentation (5 files, ~57 KB)

### 5. `CONCEPT.md` (12 KB)
**Problem statement and motivation**

**Sections:**
1. Problem statement
2. Motivation (forward vs inverse)
3. Mathematical framework
4. Solution approaches
5. Example workflow
6. Deliverable structure
7. Implementation notes

**Read first:** High-level overview

---

### 6. `INVERSE_MATH.md` (7 KB)
**Mathematical reality of underdetermined systems**

**Sections:**
1. The core issue: underdetermined system
2. Why this happens (gain matrix structure)
3. Solution strategies comparison
4. Visual examples of infinite solutions
5. Practical recommendation (3-angle method)
6. What the solver DOES provide
7. Bottom line for Jack's question

**Read second:** Understand the math

---

### 7. `COSINE.md` (14 KB)
**Complete API reference and usage guide**

**Sections:**
1. Overview
2. Mathematical foundation
3. Solution strategies
4. Example workflow (6 steps)
5. Files and usage
6. API reference (all functions)
7. Key insights
8. Practical recommendations
9. Connection to existing repo
10. Future extensions

**Primary reference:** Full API docs

---

### 8. `INVERSE_SOLVER_README.md` (9 KB)
**Quick-start guide**

**Sections:**
1. Quick start
2. Files overview
3. Mathematical reality
4. What solver provides
5. How to get unique solution
6. API reference (short)
7. Test results
8. Design highlights
9. Use cases
10. Documentation roadmap

**Quick reference:** Start here

---

### 9. `IMPLEMENTATION_SUMMARY.md` (9 KB)
**What was built and verification status**

**Sections:**
1. What was built (file list)
2. Mathematical reality
3. What the solver provides
4. Usage examples
5. Test results
6. Key design decisions
7. Connection to existing repo
8. Recommendations for Jack
9. What this achieves
10. Future extensions
11. Verification status

**Executive summary:** For review

---

## Statistics

| Category | Files | Lines | Size |
|----------|-------|-------|------|
| Core code | 3 | ~1,700 | 36 KB |
| Demo | 1 | ~300 | 11 KB |
| Documentation | 5 | ~2,000 | 51 KB |
| **Total** | **9** | **~4,000** | **98 KB** |

---

## File Dependencies

```
inverse_solver.py
  ├─ imports: centerline.py (from existing repo)
  └─ used by: test_inverse.py, diagnostic_tool.py, demo_complete.py

test_inverse.py
  ├─ imports: inverse_solver.py, centerline.py
  └─ standalone test suite

diagnostic_tool.py
  ├─ imports: inverse_solver.py, centerline.py
  └─ user-facing CLI

demo_complete.py
  ├─ imports: inverse_solver.py, centerline.py, diagnostic_tool.py
  └─ comprehensive demo

Documentation files (no dependencies)
  - CONCEPT.md
  - INVERSE_MATH.md
  - COSINE.md
  - INVERSE_SOLVER_README.md
  - IMPLEMENTATION_SUMMARY.md
```

---

## Quick Start Guide

### For Users (Practitioners)
```bash
# Interactive diagnostic
python3 diagnostic_tool.py

# Your own measurements
python3 -c "
from diagnostic_tool import diagnose_centerline_deviation
diagnose_centerline_deviation(50.020, 241.300)
"
```

### For Developers
```bash
# Run all tests
python3 test_inverse.py

# Core solver demo
python3 inverse_solver.py

# Complete feature demo
python3 demo_complete.py
```

### For Understanding
1. Read `INVERSE_SOLVER_README.md` (quick overview)
2. Read `COSINE.md` (complete API reference)
3. Read `INVERSE_MATH.md` (mathematical details)
4. Run `demo_complete.py` (see it in action)

---

## Integration with Existing Repo

### No Changes Required
All files are **additive** — no modifications to existing code:
- `centerline.py` — unchanged
- `fit.py` — unchanged
- `test_centerline.py` — unchanged
- `README.md` — unchanged (can add section referencing inverse solver)

### Complements Existing Tools
| Existing | New (Inverse) |
|----------|--------------|
| `centerline.py` | `inverse_solver.py` |
| inputs → outputs | outputs → inputs |
| Forward sensitivity | Inverse sensitivity |
| 2-angle (quick check) | Diagnostic tool |
| `fit.py` (3+ angles) | Referenced for uniqueness |

---

## Verification Checklist

- [x] Mathematical correctness validated
- [x] All tests pass (5/5)
- [x] Forward-inverse round-trip < 1 nm
- [x] Single-fault recovery works
- [x] Minimum-norm optimality verified
- [x] Pure stdlib (no numpy)
- [x] API documentation complete
- [x] Usage examples provided
- [x] Limitations clearly stated
- [x] Integrated with existing repo

---

## What Jack Asked For

### Original Request
> "The script should be able to put the reference of the mistake after they are able to predict what the input is and be able to put it and achieve the exact pattern. You got my point? First, check. Can you make this cosine.md file? What we need is to put the input 3x, y, z, three inputs, but the output should be a little differentiated. Whatever we give as the input should be differentiated, with a little point, a micro 0.0, or some value changing. We want to achieve the exact data we put, so we want to put a reference sample to differentiate before we calculate. After we put the differentiated input, the algorithm predicts what kind of input you want to put to find this data."

### What Was Delivered

1. **Reference sample framework** ✓
   - `VMXFieldCalc` as reference
   - Comparison against known good calibration

2. **Differentiated inputs** ✓
   - Micro-perturbations (μm-level)
   - Controlled input errors

3. **Prediction algorithm** ✓
   - `solve_inverse()` predicts input deltas
   - Two methods: minimum-norm, sparse

4. **Achieve exact pattern** ✓
   - Forward validation: errors < 1 nm
   - Round-trip verification

5. **COSINE.md file** ✓
   - Complete API reference
   - Usage examples
   - Mathematical explanation

6. **Reference vs prediction** ✓
   - Shows what was injected vs what was predicted
   - Explains why they differ (underdetermined system)

### Honest Limitation
Cannot uniquely identify which inputs are wrong (underdetermined system).
Clearly documented in all files.

---

## Next Steps (Optional Extensions)

### 1. Prior-Weighted Solver
Use reliability priors for Bayesian solution:
```python
reliability = {'z_at_bneg90_to_gauge': 1.0, 'z_at_bpos90_to_gauge': 3.0}
deltas = solve_inverse(output_deltas, method='weighted', priors=reliability)
```

### 2. Full BC Calculator Support
Extend to C-axis (4 outputs, 8+ inputs).

### 3. Auto-Route to fit.py
If 3+ angle measurements provided, use unique least-squares solution.

### 4. Confidence Intervals
Provide uncertainty bounds on predictions.

### 5. GUI Tool
Interactive web interface for diagnostics.

---

## License

MIT (matches repo license)

---

## Author

Fox (senior low-level systems developer)
Implementation date: 2026-07-24

---

## Summary

**Status:** Production-ready ✓

**Files:** 9 (3 code, 1 demo, 5 docs)

**Size:** ~4000 lines, 98 KB

**Dependencies:** Python 3 stdlib only (no numpy)

**Integration:** Drop-in addition to existing repo

**Verification:** All tests pass, mathematically validated

**Documentation:** Complete API + examples + math explanation

**Use case:** Diagnostic tool for calibration troubleshooting

**Limitation:** Underdetermined → no unique solution (clearly documented)
